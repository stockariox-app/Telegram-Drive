// Candidate for an internal app module only. Not linked, not a Tauri command.
use crate::{commands::TelegramState, workspace::AccountGuard};
use grammers_client::Client;
use std::time::Duration;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Role { Sender, Reader }

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) struct Grant {
    pub(crate) role: Role,
    pub(crate) generation: u64,
    pub(crate) policy: [u8; 32],
}

pub(crate) struct Probe {
    pub(crate) grant: Grant,
    pub(crate) challenge: [u8; 32],
}

// A successful reply implies every check passed. Never serialize raw peers.
pub(crate) struct Match {
    pub(crate) probe: Probe,
}

pub(crate) trait Policy {
    // Check live ACL, expiry, revocation and binding to this exact account generation.
    fn current(&self, grant: Grant, account: &AccountGuard) -> bool;

    // Must resolve the pinned channel by ID and require complete fresh membership.
    // No default implementation: incomplete visibility must return Err.
    async fn private_exact_audience(
        &self, client: &Client, grant: Grant, account: &AccountGuard,
    ) -> Result<(), ()>;
}

pub(crate) async fn inspect(
    state: &TelegramState, account: &AccountGuard, policy: &impl Policy, probe: Probe,
) -> Result<Match, ()> {
    tokio::time::timeout(Duration::from_secs(4), async {
        let grant = probe.grant;
        if !policy.current(grant, account) { return Err(()); }
        account.validate().map_err(|_| ())?;
        let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
        account.validate_client(&client).await.map_err(|_| ())?;
        if !policy.current(grant, account) { return Err(()); }
        policy.private_exact_audience(&client, grant, account).await?;
        account.validate().map_err(|_| ())?;
        if !policy.current(grant, account) { return Err(()); }
        Ok(Match { probe })
    }).await.map_err(|_| ())?
}
