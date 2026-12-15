//! App-internal trust boundary. Never a Tauri command, public key loader or key issuer.
use super::{Approval, Job, Role};
use ed25519_dalek::{Signature, VerifyingKey};
use sha2::{Digest, Sha256};
use std::time::{Instant, SystemTime, UNIX_EPOCH};
use tauri::Manager;

#[derive(Clone, Copy)]
pub(crate) struct Endpoint {
    pub device: [u8;32],
    pub agent: [u8;32],
    pub process: u32,
    pub image: [u8;32],
    pub key: [u8;32],
}

// Only issuer::Session may install a reviewed, one-operation trust binding.
pub(crate) struct Trust {
    pub sender: Endpoint,
    pub reader: Endpoint,
    pub paired_hosts: [u8;32],
    pub private_transport: [u8;32],
    pub policy: [u8;32],
    pub owner: i64,
    pub channel: i64,
    pub local: Role,
    pub generation: u64,
    pub revoked: std::sync::atomic::AtomicBool,
    pub(super) grant: super::issuer::Grant,
}

#[derive(Clone)]
pub(crate) struct Attestation {
    pub issued_ms: u64,
    pub until_ms: u64,
    pub sender: [u8;64],
    pub reader: [u8;64],
    // On B, A must attest its exact publication before a download is admitted.
    pub publication: Option<[u8;64]>,
}

pub(super) fn check(who: &Endpoint, bytes: &[u8], sig: &[u8;64]) -> Result<(), ()> {
    let key = VerifyingKey::from_bytes(&who.key).map_err(|_| ())?;
    key.verify_strict(bytes, &Signature::from_bytes(sig)).map_err(|_| ())
}

pub(super) fn now() -> Result<u64, ()> {
    SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_| ())?
        .as_millis().try_into().map_err(|_| ())
}

// Only this module constructs a typed signing payload, after checking the
// observed publication or the measured restore. Never sign IPC bytes.
pub(super) struct CheckedResult(Vec<u8>);

impl CheckedResult {
    pub(super) fn bytes(&self) -> &[u8] { &self.0 }
}

pub(crate) enum Receipt {
    Published(super::issuer::Publication),
    Restored([u8; 64]),
}

impl Trust {
    pub(super) fn bind(&self, a: &Approval) -> Result<[u8;32], ()> {
        let (local, other) = match self.local {
            Role::Sender => (&self.sender,&self.reader),
            Role::Reader => (&self.reader,&self.sender),
        };
        if self.revoked.load(std::sync::atomic::Ordering::Acquire)
            || self.paired_hosts == [0;32] || self.private_transport == [0;32] || self.policy != a.binding.policy
            || self.owner != a.owner || self.channel != a.channel
            || self.generation != a.binding.generation || self.local != a.binding.role
            || local.device != a.local_device || other.device != a.other_device
            || local.device == other.device || local.key == other.key
            || local.agent != a.agent || local.process != std::process::id()
            || local.process != a.process_id || a.source_version == [0;32]
        { return Err(()); }
        let mut hash = Sha256::new();
        hash.update(b"TD460/V01/production/ordinary/v2");
        for e in [self.sender, self.reader] {
            if e.process == 0 || [e.device,e.agent,e.image,e.key].contains(&[0;32]) {
                return Err(());
            }
            hash.update(e.device);
            hash.update(e.agent);
            hash.update(e.process.to_be_bytes());
            hash.update(e.image);
            hash.update(e.key);
        }
        hash.update(self.paired_hosts);
        hash.update(self.private_transport);
        hash.update(self.policy);
        hash.update(self.generation.to_be_bytes());
        hash.update(self.owner.to_be_bytes());
        hash.update(self.channel.to_be_bytes());
        hash.update(a.operation.as_bytes());
        hash.update(a.challenge);
        hash.update(a.source_version);
        hash.update(a.valid_until_ms.to_be_bytes());
        hash.update(a.size.to_be_bytes());
        hash.update(a.digest);
        hash.update(a.publication_id.get().to_be_bytes());
        Ok(hash.finalize().into())
    }

    pub(super) fn seal(&self, a: &Approval, result: &serde_json::Value) -> Result<([u8; 64], Receipt), ()> {
        a.current()?;
        let message = i32::try_from(result["message"].as_i64().ok_or(())?).map_err(|_| ())?;
        let document = result["document"].as_i64().ok_or(())?;
        if message <= 0 || document <= 0 || result["operation"] != a.operation.to_string() { return Err(()); }
        let plan = self.bind(a)?;
        let (key, bytes) = match &a.job {
            Job::Copy { .. } => {
                if result["stage"] != "published_only" { return Err(()); }
                let mut bytes = b"TD460/published/v1".to_vec();
                bytes.extend(plan);
                bytes.extend(message.to_be_bytes());
                bytes.extend(document.to_be_bytes());
                (&self.sender, bytes)
            }
            Job::Restore { message: m, document: d, .. } => {
                if message != *m || document != *d || result["stage"] != "reader_digest"
                    || result["size"].as_u64() != Some(a.size)
                    || result["sha256"] != serde_json::json!(a.digest)
                    || result["challenge"] != serde_json::json!(a.challenge)
                { return Err(()); }
                let measured: [u8;32] = serde_json::from_value(result["sha256"].clone()).map_err(|_| ())?;
                let body = completion(plan, message, document, result["size"].as_u64().ok_or(())?, measured);
                (&self.reader, body)
            }
        };
        let checked = CheckedResult(bytes);
        let signature = self.grant.sign_result(a, &checked)?;
        check(key, checked.bytes(), &signature)?;
        a.current()?;
        let receipt = match &a.job {
            Job::Copy { .. } => Receipt::Published(super::issuer::Publication {
                message, document, signature,
            }),
            Job::Restore { .. } => Receipt::Restored(signature),
        };
        Ok((signature, receipt))
    }

    pub(super) fn authorize(&self, a: &Approval) -> Result<Instant, ()> {
        let plan = self.bind(a)?;
        let proof = self.grant.current(a)?;
        let current = now()?;
        if a.valid_until_ms <= current || a.valid_until_ms - current > 1_800_000
            || proof.until_ms > a.valid_until_ms
            || proof.issued_ms > current || current >= proof.until_ms
            || proof.until_ms - proof.issued_ms > 60_000
        { return Err(()); }
        let mut body = b"TD460/ready/v1".to_vec();
        body.extend(plan);
        body.extend(proof.issued_ms.to_be_bytes());
        body.extend(proof.until_ms.to_be_bytes());
        match (&a.job, proof.publication) {
            (Job::Copy { .. }, None) if self.grant.publication.get().is_none() => body.push(0),
            (Job::Copy { .. }, Some(signature)) => {
                let recorded = self.grant.publication.get().ok_or(())?;
                if recorded.signature != signature { return Err(()); }
                body.push(1);
                body.extend(signature);
            }
            (Job::Restore {message,document,..}, Some(signature)) => {
                let mut exact = b"TD460/published/v1".to_vec();
                exact.extend(plan);
                exact.extend(message.to_be_bytes());
                exact.extend(document.to_be_bytes());
                check(&self.sender, &exact, &signature)?;
                body.push(1);
                body.extend(signature);
            }
            _ => return Err(()),
        }
        check(&self.sender, &body, &proof.sender)?;
        check(&self.reader, &body, &proof.reader)?;
        let tick = Instant::now();
        let done = now()?;
        if done < current || done >= proof.until_ms || self.bind(a)? != plan || tick >= a.expires {
            return Err(());
        }
        Ok(tick + std::time::Duration::from_millis(proof.until_ms - done))
    }
}

// Only this entry may call the production host. No registration or fallback.
pub(super) async fn dispatch(app: tauri::AppHandle, a: std::sync::Arc<Approval>) -> Result<Receipt, ()> {
    let pair = app.try_state::<std::sync::Arc<Trust>>().ok_or(())?;
    let exe = std::env::current_exe().map_err(|_| ())?;
    let held = super::freeze(&exe, false)?;
    let image = super::fingerprint(held.last().ok_or(())?)?.1;
    let pinned = match pair.local { Role::Sender => pair.sender.image, Role::Reader => pair.reader.image };
    if image != pinned || !std::sync::Arc::ptr_eq(pair.inner(), a.trust.as_ref().ok_or(())?) {
        return Err(());
    }
    drop(pair);
    a.current()?;
    super::run(app, a).await
}

fn completion(plan: [u8;32], message: i32, document: i64, size: u64, measured: [u8;32]) -> Vec<u8> {
    let mut bytes = b"TD460/reader/v1:live-full:completed:persisted:saved:reconciled".to_vec();
    bytes.extend(plan);
    bytes.extend(message.to_be_bytes());
    bytes.extend(document.to_be_bytes());
    bytes.extend(size.to_be_bytes());
    bytes.extend(measured);
    bytes
}

// Supplied only by the local trusted archive. Never derive either key or
// the original plan commitment from the incoming receipt or the new PID.
pub(crate) struct ArchivePin {
    pub sender: Endpoint,
    pub reader: Endpoint,
    pub plan: [u8;32],
    pub operation: uuid::Uuid,
    pub publication: std::num::NonZeroI64,
    pub size: u64,
    pub digest: [u8;32],
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum ReceiptState {
    RemoteOnly,
    FirstConsumption,
    AlreadyConfirmed,
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum Block {
    Missing,
    Partial,
    Conflict,
    Unreadable,
}

fn compare(stored: &[u8], expected: &[u8;64]) -> Result<ReceiptState, Block> {
    if stored.len() < 64 { return Err(Block::Partial); }
    if stored != expected.as_slice() { return Err(Block::Conflict); }
    Ok(ReceiptState::AlreadyConfirmed)
}

fn read_slot(path: &std::path::Path, maximum: usize) -> Result<Vec<u8>, Block> {
    use std::io::Read;
    // Reject junctions before testing for a missing leaf. Never follow a
    // dangling final link and confuse it with an empty slot.
    let _parents = super::freeze(path.parent().ok_or(Block::Unreadable)?, true)
        .map_err(|_| Block::Unreadable)?;
    match path.symlink_metadata() {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Err(Block::Missing),
        Err(_) => return Err(Block::Unreadable),
        Ok(_) => (),
    }
    let held = super::freeze(path, false).map_err(|_| Block::Unreadable)?;
    let mut buf = Vec::new();
    held.last().ok_or(Block::Unreadable)?.take(maximum as u64 + 1)
        .read_to_end(&mut buf).map_err(|_| Block::Unreadable)?;
    if buf.len() > maximum { return Err(Block::Conflict); }
    Ok(buf)
}

fn entry(path: &std::path::Path) -> Result<serde_json::Value, Block> {
    serde_json::from_slice(&read_slot(path, 4096)?).map_err(|e| {
        if e.is_eof() { Block::Partial } else { Block::Conflict }
    })
}

impl ArchivePin {
    fn observation(&self, root: &std::path::Path) -> Result<(i32,i64),Block> {
        let row = entry(&root.join("v01-copy.observed"))?;
        if self.sender.key == self.reader.key || self.sender.device == self.reader.device
            || self.plan == [0;32] || self.operation.is_nil() || self.size == 0
            || row["operation"] != self.operation.to_string()
            || row["plan"] != serde_json::json!(self.plan)
            || row["publication"].as_i64() != Some(self.publication.get())
            || row["size"].as_u64() != Some(self.size) { return Err(Block::Conflict); }
        let id = i32::try_from(row["message"].as_i64().ok_or(Block::Conflict)?)
            .map_err(|_| Block::Conflict)?;
        let doc = row["document"].as_i64().ok_or(Block::Conflict)?;
        if id <= 0 || doc <= 0 { return Err(Block::Conflict); }
        Ok((id,doc))
    }

    fn verify(&self, root: &std::path::Path, signature: &[u8;64]) -> Result<(i32,i64),Block> {
        let (id,doc) = self.observation(root)?;
        let sealed = entry(&root.join("v01-copy.receipt"))?;
        if sealed["plan"] != serde_json::json!(self.plan)
            || sealed["result"]["operation"] != self.operation.to_string()
            || sealed["result"]["stage"] != "published_only"
            || sealed["result"]["message"].as_i64() != Some(i64::from(id))
            || sealed["result"]["document"].as_i64() != Some(doc) { return Err(Block::Conflict); }
        let sig: Vec<u8> = serde_json::from_value(sealed["signature"].clone())
            .map_err(|_| Block::Conflict)?;
        let mut original = b"TD460/published/v1".to_vec();
        original.extend(self.plan);
        original.extend(id.to_be_bytes());
        original.extend(doc.to_be_bytes());
        check(&self.sender, &original, &sig.try_into().map_err(|_| Block::Conflict)?)
            .map_err(|_| Block::Conflict)?;
        check(&self.reader, &completion(self.plan, id, doc, self.size, self.digest), signature)
            .map_err(|_| Block::Conflict)?;
        Ok((id,doc))
    }
}

// Strictly local. No Approval, Trust, clock renewal, transfer, network or write.
// A missing consumption is not permission to create one, even with valid signatures.
pub(crate) fn history(
    app: &tauri::AppHandle, pin: &ArchivePin, expected: &[u8;64],
) -> Result<ReceiptState, Block> {
    let root = app.path().app_local_data_dir().map_err(|_| Block::Unreadable)?;
    read_history(&root, pin, expected)
}

fn read_history(
    root: &std::path::Path, pin: &ArchivePin, expected: &[u8;64],
) -> Result<ReceiptState, Block> {
    let stored = read_slot(&root.join("v01-reader.consumed"), 64)?;
    compare(&stored, expected)?;
    pin.verify(root, expected)?;
    Ok(ReceiptState::AlreadyConfirmed)
}

// The only first consumption path requires live trust, queue and remote checks.
pub(crate) async fn reconcile(
    app: &tauri::AppHandle, a: &Approval, reader: Option<[u8;64]>,
) -> Result<ReceiptState, ()> {
    use grammers_client::types::{Media, Peer};
    let _exclusive = super::ACCESS.try_write().map_err(|_| ())?;
    if reader.is_some() && a.trust.as_ref().ok_or(())?.grant.publication.get().is_none() {
        return Err(());
    }
    let trust = app.try_state::<std::sync::Arc<Trust>>().ok_or(())?;
    if trust.local != Role::Sender || !matches!(&a.job, Job::Copy { .. })
        || !std::sync::Arc::ptr_eq(trust.inner(), a.trust.as_ref().ok_or(())?) { return Err(()); }
    a.current()?;
    let pin = ArchivePin {
        sender: trust.sender, reader: trust.reader, plan: trust.bind(a)?,
        operation: a.operation, publication: a.publication_id, size: a.size, digest: a.digest,
    };
    let root = app.path().app_local_data_dir().map_err(|_| ())?;
    let slot = root.join("v01-reader.consumed");
    let (id, doc) = if let Some(ref signature) = reader {
        match read_slot(&slot, 64) {
            Ok(_) => return history(app, &pin, signature).map_err(|_| ()),
            Err(Block::Missing) => (),
            Err(_) => return Err(()),
        }
        pin.verify(&root, signature).map_err(|_| ())?
    } else {
        pin.observation(&root).map_err(|_| ())?
    };
    let state = app.state::<crate::commands::TelegramState>();
    a.scope(&state).await?;
    let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
    let peer = state.peer_cache.read().await.get(&a.channel).cloned().ok_or(())?;
    if !matches!(&peer, Peer::Channel(c) if c.raw.id == a.channel) { return Err(()); }
    a.current()?;
    let mut rows = client.get_messages_by_id(&peer, &[id]).await.map_err(|_| ())?;
    if rows.len() != 1 { return Err(()); }
    let m = rows.pop().flatten().ok_or(())?;
    if m.id() != id || m.peer_ref().id != peer.id()
        || !matches!(m.media(), Some(Media::Document(d)) if d.id() == doc && d.size() as u64 == a.size)
        || !app.state::<std::sync::Arc<crate::transfer_engine::TransferEngine>>()
            .v01_quiescent_history(a.owner).await.map_err(|_| ())?
    { return Err(()); }
    a.current()?;
    if let Some(signature) = reader {
        if pin.verify(&root, &signature).map_err(|_| ())? != (id,doc) { return Err(()); }
        a.current()?;
        super::record(&slot, &signature)?;
        history(app, &pin, &signature).map_err(|_| ())?;
        return Ok(ReceiptState::FirstConsumption);
    }
    Ok(ReceiptState::RemoteOnly)
}

#[cfg(feature = "native-e2e")]
#[path = "native_e2e/v01_history.rs"]
pub(crate) mod fixture;
