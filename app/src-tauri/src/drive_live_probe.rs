//! One read of the signed-in desktop account. Discovery never issues an approval.
//! The caller supplies a fresh private challenge shared by A and B and discards
//! the commitment after comparing it. Do not log either value.
use crate::{
    commands::TelegramState,
    native_scope::{Binding, Policy, Probe, Role},
    transfer_engine::TransferEngine,
    workspace::AccountGuard,
};
use grammers_client::types::Peer;
use grammers_tl_types as tl;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{io::ErrorKind, path::Path, sync::Arc, time::Duration};
use tauri::Manager;

const FOLDER: &str = "05 - Películas";
const TITLE: &str = "05 - Películas [TD]";

/// Called only after checking the live account and owner-only audience.
/// Grammers d07f96f preserves service events, but its iterator hides the
/// inexact flag. Check the raw response before treating a history as clean.
pub(crate) async fn pristine(
    client: &grammers_client::Client,
    peer: &Peer,
    owner: i64,
) -> Result<bool, ()> {
    let Peer::Channel(channel) = peer else {
        return Err(());
    };
    let raw = &channel.raw;
    if owner <= 0 || raw.id <= 0 || !raw.creator || !raw.broadcast || raw.title != TITLE {
        return Err(());
    }
    // At most creation and one explicit timer disable can be harmless. Ask
    // for both plus one sentinel. An exact count must prove this is the whole
    // history, never an offset page, cached response or truncated prefix.
    let request = tl::functions::messages::GetHistory {
        peer: tl::enums::InputPeer::Channel(tl::types::InputPeerChannel {
            channel_id: raw.id,
            access_hash: raw.access_hash.filter(|v| *v != 0).ok_or(())?,
        }),
        offset_id: 0,
        offset_date: 0,
        add_offset: 0,
        limit: 3,
        max_id: 0,
        min_id: 0,
        hash: 0,
    };
    let response = tokio::time::timeout(Duration::from_secs(5), client.invoke(&request))
        .await
        .map_err(|_| ())?
        .map_err(|_| ())?;
    let tl::enums::messages::Messages::ChannelMessages(page) = response else {
        return Err(());
    };
    if page.inexact
        || page.offset_id_offset.unwrap_or(0) != 0
        || !page.topics.is_empty()
        || page.chats.iter().any(|chat| {
            !matches!(chat, tl::enums::Chat::Channel(c)
                if c.id == raw.id && c.title == TITLE && c.creator && c.broadcast)
        })
        || usize::try_from(page.count).ok() != Some(page.messages.len())
    {
        return Err(());
    }
    if page.messages.len() > 2 {
        return Ok(false);
    }
    let mut last_date = 0;
    for (index, message) in page.messages.iter().rev().enumerate() {
        let tl::enums::Message::Service(event) = message else {
            return Ok(false);
        };
        // An unsigned channel post, even on an owner-only channel today,
        // cannot establish who authored a past event. Never infer the sender.
        if !matches!(&event.from_id, Some(tl::enums::Peer::User(u)) if u.user_id == owner)
            || !matches!(&event.peer_id, tl::enums::Peer::Channel(c) if c.channel_id == raw.id)
            || event.id != index as i32 + 1
            || event.date <= 0
            || event.date < last_date
            || event.legacy
            || event.saved_peer_id.is_some()
            || event.reply_to.is_some()
            || event.reactions.is_some()
            || event.ttl_period.is_some()
        {
            return Ok(false);
        }
        match (index, &event.action) {
            (0, tl::enums::MessageAction::ChannelCreate(created)) if created.title == TITLE => {}
            (1, tl::enums::MessageAction::SetMessagesTtl(timer))
                if timer.period == 0 && timer.auto_setting_from.is_none() => {}
            _ => return Ok(false),
        }
        last_date = event.date;
    }
    Ok(true)
}

// A pre-existing, partial or dangling journal slot is not an invitation to retry.
// Look for both roles so swapping role labels cannot erase a previous attempt.
pub(crate) fn slots_clear(root: &Path) -> Result<bool, ()> {
    for role in ["copy", "restore"] {
        for suffix in ["intent", "observed", "saved", "receipt"] {
            if !absent(&root.join(format!("v01-{role}.{suffix}")))? {
                return Ok(false);
            }
        }
    }
    Ok(absent(&root.join("v01-reader.consumed"))? && absent(&root.join("v01-control.intent"))?)
}

fn absent(path: &Path) -> Result<bool, ()> {
    match std::fs::symlink_metadata(path) {
        Ok(_) => Ok(false),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(true),
        Err(_) => Err(()),
    }
}

pub(crate) async fn inspect(
    app: &tauri::AppHandle,
    role: Role,
    challenge: [u8; 32],
) -> Result<Value, ()> {
    if challenge == [0; 32] || cfg!(feature = "native-e2e") {
        return Err(());
    }
    let expires = tokio::time::Instant::now() + Duration::from_secs(30);
    let snapshot = tokio::time::timeout_at(expires, read_scope(app, role, challenge))
        .await
        .map_err(|_| ())??;
    if tokio::time::Instant::now() >= expires {
        return Err(());
    }
    Ok(snapshot)
}

async fn read_scope(app: &tauri::AppHandle, role: Role, challenge: [u8; 32]) -> Result<Value, ()> {
    let root = app.path().app_data_dir().map_err(|_| ())?;
    let local = app.path().app_local_data_dir().map_err(|_| ())?;
    let _account_root = crate::v01_host::freeze(&root, true)?;
    let _journal_root = crate::v01_host::freeze(&local, true)?;
    let account = AccountGuard::open(&root, None).map_err(|_| ())?;
    let state = app.try_state::<TelegramState>().ok_or(())?;
    let queue = app.try_state::<Arc<TransferEngine>>().ok_or(())?;
    let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
    account.validate_client(&client).await.map_err(|_| ())?;
    let idle = queue.v01_idle().await.map_err(|_| ())?;
    if !queue.v01_quiescent_history(account.owner).await.map_err(|_| ())? {
        return Err(());
    }
    let clear = slots_clear(&local)?;

    // Bypass the four-minute folder cache. Never pick the first alias or use
    // an ID, owner, private flag or destination supplied by an MCP client.
    let folders = crate::api_catalog::discover_folders(&account, &client, &state)
        .await
        .map_err(|_| ())?;
    let mut matches = folders.iter().filter(|f| f.name == FOLDER);
    let folder = matches.next().ok_or(())?;
    if matches.next().is_some() || folder.is_public || folder.username.is_some() {
        return Err(());
    }
    let channel = folder.id;
    let peer = state
        .peer_cache
        .read()
        .await
        .get(&channel)
        .cloned()
        .ok_or(())?;
    let Peer::Channel(candidate) = &peer else {
        return Err(());
    };
    if candidate.raw.id != channel || candidate.raw.title != TITLE {
        return Err(());
    }
    let access_hash = candidate.raw.access_hash.filter(|v| *v != 0).ok_or(())?;

    // Fixed-width big-endian signed IDs. The role is intentionally excluded
    // from the comparison but bound to the independent, single-use local read.
    let scope = Sha256::new()
        .chain_update(b"TD460/discovery/05/v1\0")
        .chain_update(challenge)
        .chain_update(account.owner.to_be_bytes())
        .chain_update(channel.to_be_bytes())
        .finalize();
    let binding = Binding {
        role,
        generation: 1,
        policy: Sha256::new()
            .chain_update(b"TD460/discovery-only/v1\0")
            .chain_update([match role {
                Role::Sender => 1_u8,
                Role::Reader => 2_u8,
            }])
            .chain_update(scope)
            .finalize()
            .into(),
    };
    // Pin applies to this read alone. A copy must use a separately approved
    // identity, policy, lease and proof from both devices at execution time.
    let policy = Policy::pin(&account, account.owner, channel, binding)?;
    let evidence = state
        .inspect_native_scope(&policy, Probe { binding, challenge })
        .await;
    policy.revoke();
    evidence?;

    // No media bytes are downloaded. This snapshot cannot reserve an upload.
    account.validate().map_err(|_| ())?;
    let history_empty = pristine(&client, &peer, account.owner).await?;

    // Check the actual title once more, not just the display alias seen above.
    account.validate().map_err(|_| ())?;
    let full = client
        .invoke(&tl::functions::channels::GetFullChannel {
            channel: tl::enums::InputChannel::Channel(tl::types::InputChannel {
                channel_id: channel,
                access_hash,
            }),
        })
        .await
        .map_err(|_| ())?;
    let tl::enums::messages::ChatFull::Full(full) = full;
    let [tl::enums::Chat::Channel(current)] = full.chats.as_slice() else {
        return Err(());
    };
    let tl::enums::ChatFull::ChannelFull(details) = full.full_chat else {
        return Err(());
    };
    if current.id != channel
        || current.access_hash != Some(access_hash)
        || current.title != TITLE
        || !current.creator
        || !current.broadcast
        || current.left
        || current.username.is_some()
        || current.usernames.as_ref().is_some_and(|v| !v.is_empty())
        || details.id != channel
        || details.participants_count != Some(1)
        || details.admins_count != Some(1)
        || details.exported_invite.is_some()
        || details.linked_chat_id.is_some()
        || details.ttl_period.unwrap_or(0) != 0
        || details.available_min_id.is_some_and(|id| id > 1)
        || !details.can_view_participants
        || details.participants_hidden
    {
        return Err(());
    }
    account.validate_client(&client).await.map_err(|_| ())?;
    let queue_empty = queue.v01_idle().await.map_err(|_| ())? && idle;
    if !queue.v01_quiescent_history(account.owner).await.map_err(|_| ())? {
        return Err(());
    }
    let local_slots_clear = slots_clear(&local)? && clear;
    account.validate().map_err(|_| ())?;
    Ok(json!({
        "v": 1,
        "role": role,
        "scope_commitment": format!("{scope:x}"),
        "discovered": true,
        "owner_only": true,
        "queue_empty": queue_empty,
        "history_empty": history_empty,
        "local_slots_clear": local_slots_clear,
        "approved": false,
        "can_send": false,
        "can_remove": false,
    }))
}
