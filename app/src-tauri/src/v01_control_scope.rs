//! Private control channel only. The prior 05 discovery populates the peer
//! catalogue. Never request dialogs, history, media, new invites or new access
//! to resolve a name here. The caller must compare both endpoints' IDs before use.
use crate::{
    commands::TelegramState,
    native_scope::{Binding, Policy, Probe, Role},
    workspace::AccountGuard,
};
use grammers_client::{types::Peer, Client};
use grammers_tl_types as tl;
use sha2::{Digest, Sha256};
use std::{collections::HashMap, time::Duration};
use tauri::Manager;

const CONTROL: &str = "04 - Servidores";
const VIDEO: &str = "05 - Películas";
const TITLE: &str = "04 - Servidores [TD]";

// This object stays inside the app. Never derive Serialize or Debug for it.
pub(crate) struct Control {
    pub(crate) owner: i64,
    pub(crate) channel: i64,
    pub(crate) destination: i64,
    pub(crate) client: Client,
    pub(crate) peer: Peer,
    pub(crate) account: AccountGuard,
    state: TelegramState,
    binding: Binding,
    nonce: [u8; 32],
}

fn candidate(peers: &HashMap<i64, Peer>, name: &str) -> Result<(i64, Peer), ()> {
    let folded = name.to_lowercase();
    let mut rows = peers.iter().filter(|(_, peer)| {
        matches!(peer, Peer::Channel(c)
            if crate::api_catalog::folder_display_name(&c.raw.title).to_lowercase() == folded)
    });
    let (&id, peer) = rows.next().ok_or(())?;
    let Peer::Channel(c) = peer else { return Err(()) };
    if rows.next().is_some()
        || id <= 0
        || c.raw.id != id
        || c.raw.title != format!("{name} [TD]")
        || c.raw.access_hash.unwrap_or(0) == 0
    {
        return Err(());
    }
    Ok((id, peer.clone()))
}

async fn targets(state: &TelegramState) -> Result<(i64, Peer, i64), ()> {
    let peers = state.peer_cache.read().await;
    let (channel, peer) = candidate(&peers, CONTROL)?;
    let (destination, _) = candidate(&peers, VIDEO)?;
    if channel == destination {
        return Err(());
    }
    Ok((channel, peer, destination))
}

fn hash_for(peer: &Peer, id: i64) -> Result<i64, ()> {
    match peer {
        Peer::Channel(c) if c.raw.id == id && c.raw.title == TITLE => {
            c.raw.access_hash.filter(|h| *h != 0).ok_or(())
        }
        _ => Err(()),
    }
}

fn pin(
    nonce: [u8; 32],
    role: Role,
    owner: i64,
    channel: i64,
    destination: i64,
    hash: i64,
) -> [u8; 32] {
    Sha256::new()
        .chain_update(b"TD460/control-read-only/04/v1\0")
        .chain_update(nonce)
        .chain_update([if role == Role::Sender { b'A' } else { b'B' }])
        .chain_update(owner.to_be_bytes())
        .chain_update(channel.to_be_bytes())
        .chain_update(destination.to_be_bytes())
        .chain_update(hash.to_be_bytes())
        .finalize()
        .into()
}

pub(crate) async fn inspect(
    app: &tauri::AppHandle,
    role: Role,
    nonce: [u8; 32],
) -> Result<Control, ()> {
    if cfg!(any(debug_assertions, feature = "native-e2e")) || nonce == [0; 32] {
        return Err(());
    }
    let root = app.path().app_data_dir().map_err(|_| ())?;
    let _held = super::freeze(&root, true)?;
    let account = AccountGuard::open(&root, None).map_err(|_| ())?;
    let owner = account.owner;
    let state = app.try_state::<TelegramState>().ok_or(())?.inner().clone();
    tokio::time::timeout(Duration::from_secs(12), async move {
        let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
        let (channel, peer, destination) = targets(&state).await?;
        let hash = hash_for(&peer, channel)?;
        let binding = Binding {
            role,
            generation: 1,
            policy: pin(nonce, role, owner, channel, destination, hash),
        };
        let control = Control {
            owner,
            channel,
            destination,
            client,
            peer,
            account,
            state,
            binding,
            nonce,
        };
        control.recheck().await?;
        Ok(control)
    })
    .await
    .map_err(|_| ())?
}

impl Control {
    async fn pinned(&self) -> Result<i64, ()> {
        self.account.validate().map_err(|_| ())?;
        let (channel, peer, destination) = targets(&self.state).await?;
        let hash = hash_for(&peer, channel)?;
        if self.owner != self.account.owner
            || self.channel != channel
            || self.destination != destination
            || hash_for(&self.peer, channel)? != hash
            || self.binding.policy
                != pin(self.nonce, self.binding.role, self.owner, channel, destination, hash)
        {
            return Err(());
        }
        Ok(hash)
    }

    pub(crate) async fn recheck(&self) -> Result<(), ()> {
        let until = tokio::time::Instant::now() + Duration::from_secs(10);
        tokio::time::timeout_at(until, self.read()).await.map_err(|_| ())??;
        if tokio::time::Instant::now() >= until {
            return Err(());
        }
        Ok(())
    }

    async fn read(&self) -> Result<(), ()> {
        let _held = super::freeze(&self.account.root, true)?;
        let access_hash = self.pinned().await?;
        self.account.validate_client(&self.client).await.map_err(|_| ())?;
        // Only the application's current client can satisfy the full live
        // audience / bot / administrator / invite checks. One policy per read.
        let policy = Policy::pin(&self.account, self.owner, self.channel, self.binding)?;
        let result = self.state.inspect_native_scope(&policy, Probe {
            binding: self.binding,
            challenge: rand::random(),
        }).await;
        policy.revoke();
        result?;
        self.account.validate().map_err(|_| ())?;
        // Independently confirm the raw title and identity on the exact client
        // retained by this handle, even if the cached display name is stale.
        let full = self.client.invoke(&tl::functions::channels::GetFullChannel {
            channel: tl::enums::InputChannel::Channel(tl::types::InputChannel {
                channel_id: self.channel,
                access_hash,
            }),
        }).await.map_err(|_| ())?;
        let tl::enums::messages::ChatFull::Full(full) = full;
        let [tl::enums::Chat::Channel(c)] = full.chats.as_slice() else {
            return Err(());
        };
        let tl::enums::ChatFull::ChannelFull(info) = full.full_chat else {
            return Err(());
        };
        if c.id != self.channel
            || c.access_hash != Some(access_hash)
            || c.title != TITLE
            || !c.creator
            || !c.broadcast
            || c.left
            || c.min
            || c.megagroup
            || c.gigagroup
            || c.has_link
            || c.has_geo
            || c.forum
            || c.monoforum
            || c.linked_monoforum_id.is_some()
            || c.username.is_some()
            || c.usernames.as_ref().is_some_and(|v| !v.is_empty())
            || c.participants_count.is_some_and(|count| count != 1)
            || info.id != self.channel
            || !info.can_view_participants
            || info.participants_hidden
            || info.participants_count != Some(1)
            || info.admins_count != Some(1)
            || info.exported_invite.is_some()
            || info.linked_chat_id.is_some()
            || !info.bot_info.is_empty()
            || info.location.is_some()
            || info.requests_pending.unwrap_or(0) != 0
            || info.ttl_period.unwrap_or(0) != 0
            || info.migrated_from_chat_id.is_some()
        {
            return Err(());
        }
        self.pinned().await?;
        self.account.validate().map_err(|_| ())
    }
}
