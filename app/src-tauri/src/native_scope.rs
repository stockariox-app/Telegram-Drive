//! Internal, single-use, owner-only read. No Tauri command or network listener.
//! Only the trusted local host may supply a reviewed pin, never an MCP request.
use crate::{commands::TelegramState, workspace::AccountGuard};
use grammers_client::{types::Peer, Client};
use grammers_tl_types as tl;
use serde::Serialize;
use std::{
    sync::OnceLock,
    time::{Duration, Instant},
};

#[derive(Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Role {
    Sender,
    Reader,
}

#[derive(Clone, Copy, PartialEq, Eq, Serialize)]
pub(crate) struct Binding {
    pub role: Role,
    pub generation: u64,
    pub policy: [u8; 32],
}

#[derive(Clone, Copy, Serialize)]
pub(crate) struct Probe {
    pub binding: Binding,
    pub challenge: [u8; 32],
}

// Internal frame for the trusted adapter only. No account/channel data.
#[derive(Serialize)]
pub(crate) struct Evidence {
    probe: Probe,
    live_owner_matches: bool,
    exact_channel_matches: bool,
    private_channel: bool,
    full_audience_visible: bool,
    exact_audience_matches: bool,
}

pub(crate) struct Policy {
    account: AccountGuard,
    channel: i64,
    binding: Binding,
    expires: Instant,
    revoked: tokio::sync::watch::Sender<bool>,
    deadline: OnceLock<Instant>,
}

impl Policy {
    // These values must come from the trusted host's local approval, not from Probe.
    pub(crate) fn pin(
        account: &AccountGuard, approved_owner: i64, channel: i64, binding: Binding,
    ) -> Result<Self, ()> {
        account.validate().map_err(|_| ())?;
        if approved_owner <= 0 || approved_owner != account.owner || channel <= 0
            || binding.policy == [0; 32]
        {
            return Err(());
        }
        Ok(Self {
            account: account.clone(), channel, binding,
            expires: Instant::now() + Duration::from_secs(60),
            revoked: tokio::sync::watch::channel(false).0,
            deadline: OnceLock::new(),
        })
    }

    pub(crate) fn revoke(&self) {
        self.revoked.send_replace(true);
    }

    fn current(&self) -> Result<(), ()> {
        self.check_window()?;
        self.account.validate().map_err(|_| ())?;
        self.check_window()
    }

    fn check_window(&self) -> Result<(), ()> {
        if *self.revoked.borrow() || Instant::now() >= *self.deadline.get().ok_or(())? {
            return Err(());
        }
        Ok(())
    }

    async fn check_channel(&self, client: &Client, access_hash: i64) -> Result<i32, ()> {
        self.current()?;
        let full = client.invoke(&tl::functions::channels::GetFullChannel {
            channel: input(self.channel, access_hash),
        }).await.map_err(|_| ())?;
        let tl::enums::messages::ChatFull::Full(full) = full;
        let tl::enums::ChatFull::ChannelFull(info) = full.full_chat else { return Err(()) };
        if info.id != self.channel || !info.can_view_participants || info.participants_hidden
            || info.participants_count != Some(1) || info.admins_count != Some(1)
            || info.exported_invite.is_some() || info.linked_chat_id.is_some()
            || !info.bot_info.is_empty() || info.location.is_some()
            || info.requests_pending.unwrap_or(0) != 0 || info.ttl_period.unwrap_or(0) != 0
            || info.migrated_from_chat_id.is_some()
        {
            return Err(());
        }
        let [tl::enums::Chat::Channel(c)] = full.chats.as_slice() else { return Err(()) };
        if c.id != self.channel || c.access_hash != Some(access_hash) || !c.creator
            || !c.broadcast || c.left || c.min || c.megagroup || c.gigagroup || c.has_link
            || c.has_geo || c.forum || c.monoforum || c.linked_monoforum_id.is_some()
            || c.username.is_some() || c.usernames.as_ref().is_some_and(|v| !v.is_empty())
            || c.participants_count.is_some_and(|n| n != 1)
        {
            return Err(());
        }
        Ok(info.pts)
    }

    async fn check_audience(&self, client: &Client, access_hash: i64) -> Result<(), ()> {
        self.current()?;
        let result = client.invoke(&tl::functions::channels::GetParticipants {
            channel: input(self.channel, access_hash),
            filter: tl::enums::ChannelParticipantsFilter::ChannelParticipantsRecent,
            offset: 0, limit: 2, hash: 0,
        }).await.map_err(|_| ())?;
        let tl::enums::channels::ChannelParticipants::Participants(page) = result
            else { return Err(()) };
        let [tl::enums::ChannelParticipant::Creator(owner)] = page.participants.as_slice()
            else { return Err(()) };
        let [tl::enums::User::User(user)] = page.users.as_slice() else { return Err(()) };
        if page.count != 1 || owner.user_id != self.account.owner || user.id != owner.user_id
            || user.bot || user.deleted || user.min
        {
            return Err(());
        }
        let peer = tl::enums::InputPeer::Channel(tl::types::InputPeerChannel {
            channel_id: self.channel, access_hash,
        });
        self.current()?;
        let admins = client.invoke(&tl::functions::messages::GetAdminsWithInvites {
            peer: peer.clone(),
        }).await.map_err(|_| ())?;
        let tl::enums::messages::ChatAdminsWithInvites::Invites(list) = admins;
        for admin in list.admins {
            let tl::enums::ChatAdminWithInvites::Invites(a) = admin;
            if a.invites_count != 0 { return Err(()); }
        }
        self.current()?;
        let invites = client.invoke(&tl::functions::messages::GetExportedChatInvites {
            peer, admin_id: tl::enums::InputUser::UserSelf, revoked: false,
            offset_date: None, offset_link: None, limit: 1,
        }).await.map_err(|_| ())?;
        let tl::enums::messages::ExportedChatInvites::Invites(active) = invites;
        if active.count != 0 || !active.invites.is_empty() { return Err(()); }
        Ok(())
    }
}

fn input(channel_id: i64, access_hash: i64) -> tl::enums::InputChannel {
    tl::enums::InputChannel::Channel(tl::types::InputChannel { channel_id, access_hash })
}

impl TelegramState {
    pub(crate) async fn inspect_native_scope(
        &self, policy: &Policy, probe: Probe,
    ) -> Result<Evidence, ()> {
        let deadline = policy.expires.min(Instant::now() + Duration::from_secs(4));
        policy.deadline.set(deadline).map_err(|_| ())?;
        if probe.binding != policy.binding
            || probe.challenge == [0; 32]
        {
            return Err(());
        }
        let mut revoked = policy.revoked.subscribe();
        policy.current()?;
        let read = async {
            policy.current()?;
            let client = self.client.lock().await.as_ref().cloned().ok_or(())?;
            policy.current()?;
            policy.account.validate_client(&client).await.map_err(|_| ())?;
            let hash = match self.peer_cache.read().await.get(&policy.channel) {
                Some(Peer::Channel(c)) if c.raw.id == policy.channel =>
                    c.raw.access_hash.filter(|h| *h != 0).ok_or(())?,
                _ => return Err(()),
            };
            let before = policy.check_channel(&client, hash).await?;
            policy.check_audience(&client, hash).await?;
            if policy.check_channel(&client, hash).await? != before { return Err(()); }
            policy.current()?;
            Ok(Evidence {
                probe, live_owner_matches: true, exact_channel_matches: true,
                private_channel: true, full_audience_visible: true, exact_audience_matches: true,
            })
        };
        // Drop the pending read when revoked. Do not spawn detached RPC tasks.
        let evidence = tokio::select! {
            biased;
            _ = revoked.changed() => return Err(()),
            _ = tokio::time::sleep_until(deadline.into()) => return Err(()),
            result = read => result?,
        };
        policy.current()?;
        Ok(evidence)
    }
}
