//! In-process issuance only. This is NOT a deserialization or MCP boundary.
//! Neither the discovery request nor possession of a channel name can construct
//! the independent, reviewed pins and local role required here.
#[path = "v01_hosts.rs"]
pub(crate) mod hosts;
use super::{
    pair::{self, Attestation, Endpoint, ReceiptState, Trust},
    Approval, Binding, Job, Role,
};
use crate::{bandwidth::BandwidthManager, commands::TelegramState, workspace::AccountGuard};
use ed25519_dalek::{Signer, SigningKey};
use std::{
    path::{Path, PathBuf},
    sync::{atomic::{AtomicBool, Ordering}, Arc, Mutex, OnceLock},
    time::{Duration, Instant},
};
use tauri::Manager;

const WEEK: u64 = 1024 * 1024 * 1024 * 1024;
const RESERVE: u64 = 10 * 1024 * 1024 * 1024;

// No secret serialization or signing of arbitrary challenges. Both public keys
// must be pinned by the independent host ceremony before admission.
pub(crate) struct Device(SigningKey);

impl Device {
    pub(crate) fn fresh() -> Self {
        let seed = zeroize::Zeroizing::new(rand::random::<[u8; 32]>());
        Self(SigningKey::from_bytes(&seed))
    }

    pub(crate) fn public(&self) -> [u8; 32] {
        self.0.verifying_key().to_bytes()
    }
}

pub(crate) struct Reviewed {
    pub sender: Endpoint,
    pub reader: Endpoint,
    pub binding: Binding,
    pub transport: [u8; 32],
    pub paired_hosts: [u8; 32],
    pub owner: i64,
    pub channel: i64,
    pub operation: uuid::Uuid,
    pub publication: std::num::NonZeroI64,
    pub challenge: [u8; 32],
    pub version: [u8; 32],
    pub size: u64,
    pub digest: [u8; 32],
    pub python: PathBuf,
    pub python_sha256: [u8; 32],
    pub expires_ms: u64,
    pub budget: u64,
    // Derived independently by the reviewing host over the exact operation.
    pub plan: [u8; 32],
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) struct Publication {
    pub message: i32,
    pub document: i64,
    pub signature: [u8; 64],
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) struct Window {
    pub start: u64,
    pub end: u64,
    pub published: Option<Publication>,
}

struct Live {
    proof: Attestation,
    deadline: Instant,
}

pub(super) struct Grant {
    key: Mutex<Option<Device>>,
    expected: [u8; 32],
    actual: Mutex<Option<Live>>,
    budget: u64,
    bandwidth: Arc<BandwidthManager>,
    closed: AtomicBool,
    sealed: AtomicBool,
    pub(super) publication: OnceLock<Publication>,
}

impl Grant {
    fn verify(&self, a: &Approval) -> Result<(), ()> {
        let t = a.trust.as_ref().ok_or(())?;
        if self.closed.load(Ordering::Acquire) || a.expires <= Instant::now()
            || !std::ptr::eq(self, &t.grant) || t.bind(a)? != self.expected
            || pair::now()? >= a.valid_until_ms
        {
            return Err(());
        }
        a.account.validate().map_err(|_| ())
    }

    fn resources(&self, a: &Approval, admission: bool) -> Result<u64, ()> {
        self.verify(a)?;
        let stats = self.bandwidth.checked_stats().map_err(|_| ())?;
        let used = stats.up_bytes.checked_add(stats.down_bytes).ok_or(())?;
        // At admission require unreserved bytes. Later the manager includes
        // this transfer's own hold or debit. Do not count those bytes twice.
        if self.budget < a.size || stats.period != "weekly" || stats.limit_bytes != WEEK
            || used > WEEK || (admission && WEEK - used < a.size)
        {
            return Err(());
        }
        let free = crate::workspace::device_cache::available_bytes(Path::new(r"C:\"))
            .map_err(|_| ())?;
        let copies = if a.binding.role == Role::Sender { 2 } else { 1 };
        if free < RESERVE + a.size * copies { return Err(()); }
        Ok(free)
    }

    fn snapshot(&self, a: &Approval) -> Result<(Attestation, Instant), ()> {
        self.verify(a)?;
        let lock = self.actual.lock().map_err(|_| ())?;
        let live = lock.as_ref().ok_or(())?;
        if Instant::now() >= live.deadline { return Err(()); }
        Ok((live.proof.clone(), live.deadline))
    }

    pub(super) fn current(&self, a: &Approval) -> Result<Attestation, ()> {
        Ok(self.snapshot(a)?.0)
    }

    pub(super) fn lease(&self, a: &Approval) -> Result<(u64, u64, Instant), ()> {
        let free = self.resources(a, false)?;
        Ok((self.budget, free, self.snapshot(a)?.1))
    }

    pub(super) fn sign_result(&self, a: &Approval, checked: &pair::CheckedResult) -> Result<[u8; 64], ()> {
        a.current()?;
        let body = checked.bytes();
        let prefix: &[u8] = match a.job {
            Job::Copy { .. } => b"TD460/published/v1",
            Job::Restore { .. } => b"TD460/reader/v1:live-full:completed:persisted:saved:reconciled",
        };
        let tail = body.strip_prefix(prefix).ok_or(())?;
        let n = if matches!(&a.job, Job::Copy { .. }) { 44 } else { 84 };
        if tail.len() != n || !tail.starts_with(&self.expected) { return Err(()); }
        // Serialize the transition with signing the final pre-publication offer.
        let key = self.key.lock().map_err(|_| ())?;
        self.verify(a)?;
        if self.sealed.swap(true, Ordering::AcqRel) { return Err(()); }
        let sig = key.as_ref().ok_or(())?.0.sign(body).to_bytes();
        self.verify(a)?;
        Ok(sig)
    }
}

pub(crate) struct Session {
    app: tauri::AppHandle,
    control: super::control_scope::Control,
    trust: Arc<Trust>,
    draft: Mutex<Option<Approval>>,
    active: OnceLock<Arc<Approval>>,
    // Phase cannot revert from signed publication to initial upload.
    end: Instant,
    offered: Mutex<[Option<(Window, Instant)>; 2]>,
}

impl Session {
    // Caller supplies trusted host objects only, never a client-selected path.
    // On B require an unbound restore until A's publication is verified.
    pub(crate) async fn issue(
        app: tauri::AppHandle, hosts: hosts::Hosts, review: Reviewed, job: Job,
    ) -> Result<Self, ()> {
        let tick = Instant::now();
        let lifetime = review.expires_ms.checked_sub(pair::now()?).ok_or(())?;
        if cfg!(any(debug_assertions, feature = "native-e2e"))
            || !(1..=1_800_000).contains(&lifetime) || review.plan == [0; 32]
            || review.challenge == [0; 32] || review.digest == [0; 32]
            || review.binding.policy == [0; 32] || review.binding.generation == 0
            || review.operation.is_nil() || review.owner <= 0 || review.channel <= 0
            || !(1..=2_000_000_000).contains(&review.size)
            || review.python_sha256 == [0; 32]
        { return Err(()); }
        let end = tick + Duration::from_millis(lifetime);
        let (device, control) = hosts.consume(&review)?;
        control.recheck().await?;
        let root = app.path().app_data_dir().map_err(|_| ())?;
        let _guard = super::freeze(&root, true)?;
        let account = AccountGuard::open(&root, None).map_err(|_| ())?;
        let (local, other) = match (&job, review.binding.role) {
            (Job::Copy { downloads, source, .. }, Role::Sender) => {
                if downloads != &app.path().download_dir().map_err(|_| ())?
                    || !source.starts_with(downloads) || source == downloads { return Err(()); }
                super::local(source)?;
                (review.sender, review.reader)
            }
            (Job::Restore { root, message: 0, document: 0 }, Role::Reader) => {
                if root != &app.path().app_local_data_dir().map_err(|_| ())? { return Err(()); }
                let _dir = super::freeze(root, true)?;
                if root.join("V01-once").try_exists().map_err(|_| ())? { return Err(()); }
                (review.reader, review.sender)
            }
            _ => return Err(()),
        };
        if !account.same_session(&control.account) || account.owner != review.owner || local.key != device.public()
            || local.process != std::process::id() || review.transport == [0; 32]
        { return Err(()); }
        let exe = std::env::current_exe().map_err(|_| ())?;
        let held = super::freeze(&exe, false)?;
        if super::fingerprint(held.last().ok_or(())?)?.1 != local.image { return Err(()); }
        let trust = Arc::new(Trust {
            sender: review.sender, reader: review.reader, local: review.binding.role,
            paired_hosts: review.paired_hosts,
            private_transport: review.transport, policy: review.binding.policy,
            owner: review.owner, channel: review.channel, generation: review.binding.generation,
            revoked: AtomicBool::new(false),
            grant: Grant {
                key: Mutex::new(Some(device)), expected: review.plan, actual: Mutex::new(None),
                publication: OnceLock::new(),
                budget: review.budget, closed: AtomicBool::new(false), sealed: AtomicBool::new(false),
                bandwidth: app.try_state::<Arc<BandwidthManager>>().ok_or(())?.inner().clone(),
            },
        });
        let a = Approval {
            account, owner: review.owner, channel: review.channel, binding: review.binding,
            job, digest: review.digest, size: review.size, local_device: local.device,
            other_device: other.device, python: review.python, python_sha256: review.python_sha256,
            expires: end, operation: review.operation, publication_id: review.publication,
            source_version: review.version, valid_until_ms: review.expires_ms,
            heartbeat: Mutex::new(None), trust: Some(trust.clone()), agent: local.agent,
            process_id: local.process, challenge: review.challenge,
        };
        trust.grant.resources(&a, true)?;
        let policy = super::Policy::pin(&a.account, a.owner, a.channel, a.binding)?;
        let state = app.try_state::<TelegramState>().ok_or(())?;
        let result = state.inspect_native_scope(&policy, super::Probe {
            binding: a.binding, challenge: a.challenge,
        }).await;
        policy.revoke();
        result?;
        trust.grant.verify(&a)?;
        drop(state);
        // No replacement of a living or previously consumed process grant.
        if !app.manage(trust.clone()) { return Err(()); }
        Ok(Self {
            app, control, trust, draft: Mutex::new(Some(a)), active: OnceLock::new(),
            end, offered: Mutex::new([None, None]),
        })
    }

    fn with_approval<T>(&self, f: impl FnOnce(&Approval) -> Result<T, ()>) -> Result<T, ()> {
        let draft = self.draft.lock().map_err(|_| ())?;
        f(draft.as_ref().or_else(|| self.active.get().map(Arc::as_ref)).ok_or(())?)
    }

    fn body(&self, a: &Approval, w: Window) -> Result<Vec<u8>, ()> {
        self.trust.grant.verify(a)?;
        let now = pair::now()?;
        if w.start > now || w.end <= now || w.end > a.valid_until_ms
            || w.end - w.start > 60_000 || Instant::now() >= self.end
        { return Err(()); }
        let plan = self.trust.bind(a)?;
        let mut bytes = b"TD460/ready/v1".to_vec();
        bytes.extend(plan);
        bytes.extend(w.start.to_be_bytes());
        bytes.extend(w.end.to_be_bytes());
        if w.published.is_none() && (self.trust.grant.publication.get().is_some()
            || self.trust.grant.sealed.load(Ordering::Acquire)) { return Err(()); }
        if let Some(p) = w.published {
            if self.trust.local == Role::Sender && self.trust.grant.publication.get() != Some(&p) {
                return Err(());
            }
            if p.message <= 0 || p.document <= 0
                || self.trust.grant.publication.get().is_some_and(|v| v != &p) { return Err(()); }
            let mut proof = b"TD460/published/v1".to_vec();
            proof.extend(plan);
            proof.extend(p.message.to_be_bytes());
            proof.extend(p.document.to_be_bytes());
            pair::check(&self.trust.sender, &proof, &p.signature)?;
            bytes.push(1);
            bytes.extend(p.signature);
        } else {
            bytes.push(0);
        }
        Ok(bytes)
    }

    // Only fixed-format readiness statements, never caller-supplied signing bytes.
    pub(crate) fn offer(&self, w: Window) -> Result<[u8; 64], ()> {
        self.with_approval(|a| {
            self.trust.grant.resources(a, false)?;
            let body = self.body(a, w)?;
            let mut offered = self.offered.lock().map_err(|_| ())?;
            let phase = usize::from(w.published.is_some());
            if phase == 0 && (offered[1].is_some() || self.trust.grant.sealed.load(Ordering::Acquire)) {
                return Err(());
            }
            let tick = Instant::now();
            let now = pair::now()?;
            // The first restore window must overlap a real, unexpired offer
            // from each host. An expired sender phase cannot be revived.
            if phase == 1 && offered[1].is_none() {
                let (previous, deadline) = offered[0].ok_or(())?;
                if deadline <= tick || previous.end <= now || w.start <= previous.start
                    || w.end <= previous.end { return Err(()); }
            }
            if let Some((previous, deadline)) = offered[phase] {
                if deadline <= tick || previous.end <= now || (previous != w &&
                    (w.start <= previous.start || w.end <= previous.end
                     || previous.published != w.published))
                { return Err(()); }
            }
            // Reproducing a signature for the same window cannot extend it.
            if offered[phase].is_none_or(|(previous, _)| previous != w) {
                let left = w.end.checked_sub(now).filter(|v| *v > 0 && *v <= 60_000).ok_or(())?;
                offered[phase] = Some((w, self.end.min(tick + Duration::from_millis(left))));
            }
            let key = self.trust.grant.key.lock().map_err(|_| ())?;
            if phase == 0 && self.trust.grant.sealed.load(Ordering::Acquire) { return Err(()); }
            let sig = key.as_ref().ok_or(())?.0.sign(&body).to_bytes();
            self.trust.grant.verify(a)?;
            let done = pair::now()?;
            if done < now || done >= w.end || Instant::now() >= offered[phase].ok_or(())?.1 {
                return Err(());
            }
            Ok(sig)
        })
    }

    // A accepts upload windows; B accepts restore windows bound to A's exact
    // signed publication. A continues to need fresh windows for reconciliation.
    pub(crate) fn accept(&self, w: Window, remote: [u8; 64]) -> Result<(), ()> {
        let tick = Instant::now();
        // Reject an unauthenticated window before it can advance a signing slot.
        self.with_approval(|a| {
            let peer = match (self.trust.local, w.published) {
                (Role::Sender, _) => self.trust.reader,
                (Role::Reader, Some(_)) => self.trust.sender,
                _ => return Err(()),
            };
            pair::check(&peer, &self.body(a, w)?, &remote)
        })?;
        let own = self.offer(w)?;
        self.with_approval(|a| {
            let body = self.body(a, w)?;
            let (sender, reader, peer) = match (self.trust.local, w.published) {
                (Role::Sender, _) => (own, remote, self.trust.reader),
                (Role::Reader, Some(_)) => (remote, own, self.trust.sender),
                _ => return Err(()),
            };
            pair::check(&peer, &body, &remote)?;
            let mut slot = self.trust.grant.actual.lock().map_err(|_| ())?;
            if w.published.is_none() && (self.trust.grant.publication.get().is_some()
                || self.trust.grant.sealed.load(Ordering::Acquire)) { return Err(()); }
            let now = pair::now()?;
            let remaining = w.end.checked_sub(now).filter(|v| *v > 0).ok_or(())?;
            if now < w.start || remaining > 60_000 || slot.as_ref().is_some_and(|old|
                old.deadline <= Instant::now() || w.start <= old.proof.issued_ms
                || w.end <= old.proof.until_ms || now >= old.proof.until_ms)
            { return Err(()); }
            if let Some(p) = w.published {
                if self.trust.grant.publication.get_or_init(|| p) != &p { return Err(()); }
            }
            self.trust.grant.verify(a)?;
            *slot = Some(Live {
                deadline: self.end.min(tick + Duration::from_millis(remaining)),
                proof: Attestation { issued_ms: w.start, until_ms: w.end, sender, reader,
                                     publication: w.published.map(|p| p.signature) },
            });
            Ok(())
        })
    }

    pub(crate) async fn execute(&self) -> Result<pair::Receipt, ()> {
        let a = {
            let mut slot = self.draft.lock().map_err(|_| ())?;
            let mut a = slot.take().ok_or(())?;
            if let Job::Restore { message, document, .. } = &mut a.job {
                let p = self.trust.grant.publication.get().ok_or(())?;
                *message = p.message;
                *document = p.document;
            }
            a.current()?;
            let a = Arc::new(a);
            self.active.set(a.clone()).map_err(|_| ())?;
            a
        };
        let receipt = pair::dispatch(self.app.clone(), a.clone()).await?;
        a.current()?;
        if let pair::Receipt::Published(p) = &receipt {
            let _guard = self.offered.lock().map_err(|_| ())?;
            self.trust.grant.publication.set(*p).map_err(|_| ())?;
        }
        self.trust.grant.verify(&a)?;
        Ok(receipt)
    }

    // A local trusted archive may pin the pre-existing commitments before
    // dispatch. This has no key material and cannot reconstruct a grant.
    pub(crate) fn archive_pin(&self) -> Result<pair::ArchivePin, ()> {
        self.with_approval(|a| {
            self.trust.grant.verify(a)?;
            if self.trust.local != Role::Sender { return Err(()); }
            Ok(pair::ArchivePin {
                sender: self.trust.sender, reader: self.trust.reader, plan: self.trust.bind(a)?,
                operation: a.operation, publication: a.publication_id, size: a.size, digest: a.digest,
            })
        })
    }

    pub(crate) async fn reconcile(&self, signature: Option<[u8; 64]>) -> Result<ReceiptState, ()> {
        pair::reconcile(&self.app, self.active.get().ok_or(())?, signature).await
    }

    pub(crate) fn revoke(&self) {
        self.trust.revoked.store(true, Ordering::Release);
        self.trust.grant.closed.store(true, Ordering::Release);
        if let Ok(mut key) = self.trust.grant.key.lock() { key.take(); }
        if let Ok(mut slot) = self.trust.grant.actual.lock() { slot.take(); }
    }
}

impl Drop for Session {
    fn drop(&mut self) { self.revoke(); }
}
