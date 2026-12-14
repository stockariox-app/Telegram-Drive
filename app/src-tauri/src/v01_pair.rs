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

// Installed by a separately approved, authenticated app host only. This build
// deliberately does not call manage() for this type.
pub(crate) struct Trust {
    pub sender: Endpoint,
    pub reader: Endpoint,
    pub private_transport: [u8;32],
    pub policy: [u8;32],
    pub owner: i64,
    pub channel: i64,
    pub local: Role,
    pub generation: u64,
    pub revoked: std::sync::atomic::AtomicBool,
    pub attestation: fn(&Approval) -> Result<Attestation, ()>,
    // Implemented only by the approved host. No key material in this module.
    pub seal_effect: fn(&Approval, &[u8]) -> Result<[u8;64], ()>,
}

pub(crate) struct Attestation {
    pub issued_ms: u64,
    pub until_ms: u64,
    pub sender: [u8;64],
    pub reader: [u8;64],
    // On B, A must attest its exact publication before a download is admitted.
    pub publication: Option<[u8;64]>,
}

fn check(who: &Endpoint, bytes: &[u8], sig: &[u8;64]) -> Result<(), ()> {
    let key = VerifyingKey::from_bytes(&who.key).map_err(|_| ())?;
    key.verify_strict(bytes, &Signature::from_bytes(sig)).map_err(|_| ())
}

fn now() -> Result<u64, ()> {
    SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_| ())?
        .as_millis().try_into().map_err(|_| ())
}

impl Trust {
    pub(super) fn bind(&self, a: &Approval) -> Result<[u8;32], ()> {
        let (local, other) = match self.local {
            Role::Sender => (&self.sender,&self.reader),
            Role::Reader => (&self.reader,&self.sender),
        };
        if self.revoked.load(std::sync::atomic::Ordering::Acquire)
            || self.private_transport == [0;32] || self.policy != a.binding.policy
            || self.owner != a.owner || self.channel != a.channel
            || self.generation != a.binding.generation || self.local != a.binding.role
            || local.device != a.local_device || other.device != a.other_device
            || local.device == other.device || local.key == other.key
            || local.agent != a.agent || local.process != std::process::id()
            || local.process != a.process_id || a.source_version == [0;32]
        { return Err(()); }
        let mut hash = Sha256::new();
        hash.update(b"TD460/V01/production/ordinary/v1");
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

    pub(super) fn seal(&self, a: &Approval, result: &serde_json::Value) -> Result<Vec<u8>, ()> {
        a.current()?;
        let message = i32::try_from(result["message"].as_i64().ok_or(())?).map_err(|_| ())?;
        let document = result["document"].as_i64().ok_or(())?;
        if message <= 0 || document <= 0 { return Err(()); }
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
        let signature = (self.seal_effect)(a, &bytes)?;
        check(key, &bytes, &signature)?;
        a.current()?;
        Ok(signature.to_vec())
    }

    pub(super) fn authorize(&self, a: &Approval) -> Result<Instant, ()> {
        let plan = self.bind(a)?;
        let proof = (self.attestation)(a)?;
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
            (Job::Copy { .. }, None) => body.push(0),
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
pub(crate) async fn dispatch(app: tauri::AppHandle, mut a: Approval) -> Result<(), ()> {
    let pair = app.try_state::<std::sync::Arc<Trust>>().ok_or(())?;
    let exe = std::env::current_exe().map_err(|_| ())?;
    let held = super::freeze(&exe, false)?;
    let image = super::fingerprint(held.last().ok_or(())?)?.1;
    let pinned = match pair.local { Role::Sender => pair.sender.image, Role::Reader => pair.reader.image };
    if image != pinned || a.trust.is_some() { return Err(()); }
    a.trust = Some(pair.inner().clone());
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

// Inbound B evidence supplies no target selector. The A publication is read
// from the app's exclusive local journal, never inferred from the latest post.
pub(crate) async fn reconcile(
    app: &tauri::AppHandle, a: &Approval, reader: Option<[u8;64]>,
) -> Result<(), ()> {
    use grammers_client::types::{Media, Peer};
    use std::io::Read;
    let trust = app.try_state::<std::sync::Arc<Trust>>().ok_or(())?;
    if trust.local != Role::Sender || !matches!(&a.job, Job::Copy { .. })
        || !std::sync::Arc::ptr_eq(trust.inner(), a.trust.as_ref().ok_or(())?) { return Err(()); }
    a.current()?;
    let plan = trust.bind(a)?;
    let root = app.path().app_local_data_dir().map_err(|_| ())?;
    let held = super::freeze(&root.join("v01-copy.observed"), false)?;
    let mut bytes = Vec::new();
    held.last().ok_or(())?.take(4097).read_to_end(&mut bytes).map_err(|_| ())?;
    if bytes.len() > 4096 { return Err(()); }
    let row: serde_json::Value = serde_json::from_slice(&bytes).map_err(|_| ())?;
    if row["operation"] != a.operation.to_string() || row["plan"] != serde_json::json!(plan)
        || row["publication"].as_i64() != Some(a.publication_id.get())
        || row["size"].as_u64() != Some(a.size) { return Err(()); }
    let id = i32::try_from(row["message"].as_i64().ok_or(())?).map_err(|_| ())?;
    let doc = row["document"].as_i64().ok_or(())?;
    if id <= 0 || doc <= 0 { return Err(()); }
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
            .v01_idle().await.map_err(|_| ())?
    { return Err(()); }
    a.current()?;
    if let Some(signature) = reader {
        let published = super::freeze(&root.join("v01-copy.receipt"), false)?;
        let mut buf = Vec::new();
        published.last().ok_or(())?.take(4097).read_to_end(&mut buf).map_err(|_| ())?;
        if buf.len() > 4096 { return Err(()); }
        let sealed: serde_json::Value = serde_json::from_slice(&buf).map_err(|_| ())?;
        if sealed["plan"] != serde_json::json!(plan) || sealed["result"]["stage"] != "published_only"
            || sealed["result"]["message"].as_i64() != Some(i64::from(id))
            || sealed["result"]["document"].as_i64() != Some(doc) { return Err(()); }
        let sig: Vec<u8> = serde_json::from_value(sealed["signature"].clone()).map_err(|_| ())?;
        let mut original = b"TD460/published/v1".to_vec();
        original.extend(plan);
        original.extend(id.to_be_bytes());
        original.extend(doc.to_be_bytes());
        check(&trust.sender, &original, &sig.try_into().map_err(|_| ())?)?;
        check(&trust.reader, &completion(plan, id, doc, a.size, a.digest), &signature)?;
        a.current()?;
        super::record(&root.join("v01-reader.consumed"), &signature)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};

    #[test]
    fn completion_cannot_be_rebound() {
        let k = SigningKey::from_bytes(&rand::random::<[u8;32]>());
        let b = Endpoint {
            device: [2;32], agent: [3;32], process: 4, image: [5;32],
            key: k.verifying_key().to_bytes(),
        };
        let body = completion([7;32], 8, 9, 10, [11;32]);
        let sig = k.sign(&body).to_bytes();
        assert!(check(&b, &body, &sig).is_ok());
        for wrong in [
            completion([6;32], 8, 9, 10, [11;32]),
            completion([7;32], 7, 9, 10, [11;32]),
            completion([7;32], 8, 8, 10, [11;32]),
            completion([7;32], 8, 9, 11, [11;32]),
            completion([7;32], 8, 9, 10, [12;32]),
        ] { assert!(check(&b, &wrong, &sig).is_err()); }
        let other = SigningKey::from_bytes(&rand::random::<[u8;32]>());
        let a = Endpoint { key: other.verifying_key().to_bytes(), ..b };
        assert!(check(&a, &body, &sig).is_err());
    }
}
