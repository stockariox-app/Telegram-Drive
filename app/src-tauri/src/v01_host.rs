//! Windows only. No public command, argument-based activation or session import.
#[path = "v01_control_scope.rs"]
pub(crate) mod control_scope;
#[path = "v01_pair.rs"]
pub(crate) mod pair;
#[path = "v01_issuer.rs"]
pub(crate) mod issuer;
use crate::{
    commands::{download_destination::{DownloadCollisionPolicy, DownloadOutcome},
               fs as engine, TelegramState},
    native_scope::{Binding, Policy, Probe, Role},
    workspace::AccountGuard,
};
use grammers_client::types::{Media, Peer};
use sha2::{Digest, Sha256};
use std::{
    fs::{File, OpenOptions}, io::{Read, Write}, os::windows::{fs::{MetadataExt, OpenOptionsExt}, io::AsRawHandle},
    path::{Component, Path, PathBuf}, process::Stdio, sync::{Arc, atomic::{AtomicBool, Ordering}},
    time::{Duration, Instant},
};
use tauri::Manager;
use tokio::io::AsyncWriteExt;
use windows_sys::Win32::Storage::FileSystem::{BY_HANDLE_FILE_INFORMATION, GetFileInformationByHandle};

// Private host objects only. Never deserialize these from the child or Tauri.
pub(crate) enum Job {
    Copy { downloads: PathBuf, source: PathBuf, ntfs: (u32, u64) },
    Restore { root: PathBuf, message: i32, document: i64 },
}

pub(crate) struct Approval {
    pub account: AccountGuard,
    pub owner: i64,
    pub channel: i64,
    pub binding: Binding,
    pub job: Job,
    pub digest: [u8; 32],
    pub size: u64,
    pub local_device: [u8; 32],
    pub other_device: [u8; 32],
    pub python: PathBuf,
    pub python_sha256: [u8; 32],
    pub expires: Instant, // non-renewable hard stop
    pub operation: uuid::Uuid,
    pub publication_id: std::num::NonZeroI64,
    pub source_version: [u8; 32],
    pub valid_until_ms: u64,
    pub heartbeat: std::sync::Mutex<Option<Instant>>,
    pub trust: Option<Arc<pair::Trust>>,
    pub agent: [u8; 32],
    pub process_id: u32,
    pub challenge: [u8; 32],
}

impl Approval {
    fn current(&self) -> Result<(u64, u64, Instant), ()> {
        let role = match &self.job {
            Job::Copy { .. } => Role::Sender,
            Job::Restore { message, document, .. } if *message > 0 && *document > 0 => Role::Reader,
            _ => return Err(()),
        };
        if self.binding.role != role || self.account.owner != self.owner || self.owner <= 0
            || self.channel <= 0 || self.binding.policy == [0; 32] || self.digest == [0; 32]
            || self.local_device == self.other_device || self.local_device == [0; 32]
            || self.other_device == [0; 32] || !(1..=2_000_000_000).contains(&self.size)
            || self.process_id != std::process::id() || self.agent == [0; 32]
            || self.operation.is_nil() || self.challenge == [0; 32]
            || self.expires <= Instant::now()
            || self.expires.saturating_duration_since(Instant::now()) > Duration::from_secs(1800)
        { return Err(()); }
        self.account.validate().map_err(|_| ())?;
        let (budget, free, fresh) = self.trust.as_ref().ok_or(())?.grant.lease(self)?;
        let signed = self.trust.as_ref().ok_or(())?.authorize(self)?;
        let now = Instant::now();
        if fresh <= now || fresh.saturating_duration_since(now) > Duration::from_secs(60) {
            return Err(());
        }
        let reserve = 10_u64 * 1024 * 1024 * 1024;
        if self.expires <= Instant::now() || budget < self.size
            || free < reserve + self.size * if role == Role::Sender { 2 } else { 1 }
        { return Err(()); }
        let mut previous = self.heartbeat.lock().map_err(|_| ())?;
        let limit = fresh.min(self.expires).min(signed);
        if previous.is_some_and(|old| old <= Instant::now()) || limit <= Instant::now() {
            return Err(());
        }
        *previous = Some(limit);
        Ok((budget, free, limit))
    }

    async fn scope(&self, state: &TelegramState) -> Result<(), ()> {
        self.current()?;
        let policy = Policy::pin(&self.account, self.owner, self.channel, self.binding)?;
        state.inspect_native_scope(&policy, Probe {
            binding: self.binding, challenge: rand::random(),
        }).await?;
        self.current()?;
        Ok(())
    }
}

fn local(path: &Path) -> Result<&str, ()> {
    let s = path.to_str().ok_or(())?;
    if !s.starts_with("C:\\") || s[3..].contains([':', '/'])
        || s[3..].split('\\').any(|v| v.is_empty() || v.ends_with([' ', '.']))
        || path.components().skip(2).any(|c| !matches!(c, Component::Normal(_)))
    { return Err(()); }
    Ok(s)
}

// Hold every ancestor without delete sharing, and the leaf without write sharing.
pub(crate) fn freeze(path: &Path, directory: bool) -> Result<Vec<File>, ()> {
    local(path)?;
    let mut held = Vec::new();
    for p in path.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let dir = directory || p != path;
        let f = OpenOptions::new().read(true).share_mode(if dir { 3 } else { 1 })
            .custom_flags(0x00200000 | if dir { 0x02000000 } else { 0 })
            .open(p).map_err(|_| ())?;
        let m = f.metadata().map_err(|_| ())?;
        if m.is_dir() != dir || m.file_attributes() & 0x5c1400 != 0 { return Err(()); }
        held.push(f);
    }
    Ok(held)
}

pub(crate) fn fingerprint(f: &File) -> Result<((u32, u64), [u8; 32]), ()> {
    let (id, digest, _) = measure(f)?;
    Ok((id, digest))
}

fn measure(f: &File) -> Result<((u32, u64), [u8; 32], u64), ()> {
    let mut info = std::mem::MaybeUninit::<BY_HANDLE_FILE_INFORMATION>::uninit();
    // SAFETY: live borrowed handle and writable output, read only on success.
    if unsafe { GetFileInformationByHandle(f.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return Err(());
    }
    let info = unsafe { info.assume_init() };
    if info.nNumberOfLinks != 1 { return Err(()); }
    let index = ((info.nFileIndexHigh as u64) << 32) | info.nFileIndexLow as u64;
    let mut hasher = Sha256::new();
    let mut count = 0_u64;
    let mut reader = f;
    let mut buf = vec![0_u8; 128 * 1024];
    loop {
        let n = reader.read(&mut buf).map_err(|_| ())?;
        if n == 0 { break; }
        count = count.checked_add(n as u64).ok_or(())?;
        hasher.update(&buf[..n]);
    }
    if count != f.metadata().map_err(|_| ())?.len() { return Err(()); }
    Ok(((info.dwVolumeSerialNumber, index), hasher.finalize().into(), count))
}

pub(crate) fn record(path: &Path, value: &[u8]) -> Result<(), ()> {
    let mut f = OpenOptions::new().create_new(true).write(true).share_mode(0)
        .custom_flags(0x80000000).open(path).map_err(|_| ())?;
    f.write_all(value).and_then(|_| f.sync_all()).map_err(|_| ())
}

async fn child(a: &Approval, profile: &Path) -> Result<(), ()> {
    let held = freeze(&a.python, false)?;
    if a.python.file_name().and_then(|v| v.to_str()) != Some("python.exe")
        || fingerprint(held.last().ok_or(())?)?.1 != a.python_sha256
    { return Err(()); }
    let (op, message, document) = match &a.job {
        Job::Copy { .. } => ("copy-v01", 0, 0),
        Job::Restore { message, document, .. } => ("restore-v01", *message, *document),
    };
    let (budget, free, fresh) = a.current()?;
    let nonce = format!("{:032x}", rand::random::<u128>());
    let frame = serde_json::json!({
        "v":1, "reference":"V01", "nonce":nonce, "operation":op,
        "size":a.size, "budget":budget, "free":free, "message":message, "document":document,
        "remaining_ms":fresh.saturating_duration_since(Instant::now()).as_millis() as u64,
        "ready":true, "counterpart":true
    });
    let mut proc = tokio::process::Command::new(&a.python)
        .args(["-I","-B","-S","-c",include_str!("../../../tools/drive-local/v01_stdio.py"),op])
        .creation_flags(0x08000000).current_dir(profile).env_clear().env("SystemRoot", r"C:\Windows")
        .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
        .kill_on_drop(true).spawn().map_err(|_| ())?;
    let mut input = proc.stdin.take().ok_or(())?;
    input.write_all(format!("{}\n", frame).as_bytes()).await.map_err(|_| ())?;
    drop(input);
    let out = proc.wait_with_output().await.map_err(|_| ())?;
    if !out.status.success() || String::from_utf8(out.stdout).map_err(|_| ())?
        .replace("\r\n", "\n") != format!("{op} {nonce}\n")
    { return Err(()); }
    a.current()?;
    Ok(())
}

struct Gate {
    plan: Arc<Approval>,
    stream: AtomicBool,
    publication: AtomicBool,
    remote_complete: AtomicBool,
    saved: PathBuf,
    trace: std::sync::Mutex<(u64, Sha256)>,
    plan_hash: [u8;32],
    observed: PathBuf,
    proved: std::sync::OnceLock<(i32, i64)>,
}

tokio::task_local! { static ACTIVE: Arc<Gate>; }

pub(crate) const ORIGIN: &str = "v01-supervised-reader";
static READER: std::sync::OnceLock<std::sync::Weak<Gate>> = std::sync::OnceLock::new();

// The queue worker runs in another task. Propagate the exact in-memory gate once.
// An orphan, changed target or second claim has no authority to access Telegram.
pub(crate) async fn supervised(
    job: &crate::transfer_engine::TransferJob,
    read: impl std::future::Future<Output = Result<String, String>>,
) -> Result<String, String> {
    let gate = READER.get().and_then(|weak| weak.upgrade()).ok_or("V01 detached")?;
    let a = &gate.plan;
    let Job::Restore { root, message, .. } = &a.job else { return Err("V01 role".into()) };
    let path = root.join("V01-once").join("content.bin");
    if job.id != a.operation.to_string() || job.owner_id != Some(a.owner.to_string())
        || job.message_id != Some(*message) || job.folder_id != Some(a.channel)
        || job.total_bytes != a.size || job.save_path.as_deref() != path.to_str()
        || job.collision_policy != DownloadCollisionPolicy::Skip
        || gate.stream.swap(true, Ordering::AcqRel) || a.current().is_err()
    { return Err("V01 blocked".into()); }
    let check = gate.clone();
    let monitor = async move {
        loop {
            tokio::time::sleep(Duration::from_millis(500)).await;
            if check.plan.current().is_err() { break; }
        }
    };
    tokio::select! {
        biased;
        _ = monitor => Err("V01 withdrawn".into()),
        value = ACTIVE.scope(gate, read) => value,
    }
}

pub(crate) fn reader_identity(file: &tokio::fs::File) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let Job::Copy { ntfs, .. } = &gate.plan.job else { return Err("V01 role".into()) };
    let mut info = std::mem::MaybeUninit::<BY_HANDLE_FILE_INFORMATION>::uninit();
    // SAFETY: file is borrowed across the call and the output is read only on success.
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return Err("V01 unknown source".into());
    }
    let info = unsafe { info.assume_init() };
    let index = ((info.nFileIndexHigh as u64) << 32) | info.nFileIndexLow as u64;
    if info.nNumberOfLinks != 1 || (info.dwVolumeSerialNumber, index) != *ntfs {
        return Err("V01 source changed".into());
    }
    Ok(())
}

pub(crate) fn stream_digest(digest: Option<&str>) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let expected: String = gate.plan.digest.iter().map(|b| format!("{b:02x}")).collect();
    if digest != Some(expected.as_str()) { return Err("V01 digest changed".into()); }
    Ok(())
}

pub(crate) fn observed(proof: &crate::upload_publication::PublicationProof) {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return };
    // Evidence of a possible effect must survive revocation or a subsequent index error.
    let data = serde_json::json!({"plan":gate.plan_hash,"operation":gate.plan.operation.to_string(), "publication":gate.plan.publication_id.get(),
        "message":proof.message_id,"document":proof.document_id,"size":proof.stored_size});
    if record(&gate.observed, data.to_string().as_bytes()).is_ok()
        && proof.stored_size == gate.plan.size && proof.message_id > 0 && proof.document_id > 0 {
        let _ = gate.proved.set((proof.message_id, proof.document_id));
    }
}

pub(crate) fn active() -> bool { ACTIVE.try_with(|_| ()).is_ok() }

// Called on both sides of the synchronous durable debit. A lost task-local
// grant or a revocation during persistence never permits the first byte.
pub(crate) fn current_stream() -> Result<(), String> {
    let gate = ACTIVE.try_with(Arc::clone).map_err(|_| "V01 detached")?;
    if !gate.stream.load(Ordering::Acquire) || gate.plan.current().is_err() {
        return Err("V01 withdrawn".into());
    }
    Ok(())
}

async fn clean_destination(app: &tauri::AppHandle, a: &Approval) -> Result<(), ()> {
    check_destination(app, a, None).await
}

async fn check_destination(
    app: &tauri::AppHandle, a: &Approval, saved: Option<crate::transfer_engine::V01Read>,
) -> Result<(), ()> {
    let state = app.state::<TelegramState>();
    a.scope(&state).await?;
    let queue = app.state::<Arc<crate::transfer_engine::TransferEngine>>();
    if !queue.v01_queue_snapshot(a.owner, saved.clone()).await.map_err(|_| ())? { return Err(()); }
    let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
    let peer = state.peer_cache.read().await.get(&a.channel).cloned().ok_or(())?;
    if !matches!(&peer, Peer::Channel(c) if c.raw.id == a.channel) { return Err(()); }
    a.current()?;
    let latest = match &a.job {
        Job::Copy { .. } => {
            if !crate::drive_live_probe::pristine(&client, &peer, a.owner).await? {
                return Err(());
            }
            None
        }
        Job::Restore { message, .. } => {
            let mut found = client.get_messages_by_id(&peer, &[*message]).await.map_err(|_| ())?;
            if found.len() != 1 { return Err(()); }
            found.pop().flatten()
        }
    };
    match (&a.job, latest) {
        (Job::Copy { .. }, None) => (),
        (Job::Restore { message, document, .. }, Some(m)) if m.peer_ref().id == peer.id() && m.id() == *message
            && crate::multipart::kind(&m) == crate::multipart::Kind::Ordinary
            && matches!(m.media(), Some(Media::Document(d))
                if d.id() == *document && d.size() as u64 == a.size) => (),
        _ => return Err(()),
    }
    if saved.is_some() && !queue.v01_queue_snapshot(a.owner, saved).await.map_err(|_| ())? {
        return Err(());
    }
    a.current()?;
    Ok(())
}

pub(crate) async fn before_send(app: &tauri::AppHandle, folder: Option<i64>,
    size: u64, peer: &Peer, publish: bool) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let a = &gate.plan;
    let once = if publish { &gate.publication } else { &gate.stream };
    if !matches!(&a.job, Job::Copy { .. }) || folder != Some(a.channel)
        || size != a.size || !matches!(peer, Peer::Channel(c) if c.raw.id == a.channel)
        || (publish && !gate.stream.load(Ordering::Acquire))
        || once.swap(true, Ordering::AcqRel)
        || clean_destination(app, a).await.is_err()
    { return Err("V01 blocked".into()); }
    Ok(())
}

pub(crate) fn remote_chunk(offset: u64, data: &[u8]) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let mut state = gate.trace.lock().map_err(|_| "V01 trace")?;
    if offset != state.0 || data.is_empty() || offset > gate.plan.size
        || data.len() as u64 > gate.plan.size - offset {
        return Err("V01 noncontiguous".into());
    }
    state.1.update(data);
    state.0 += data.len() as u64;
    Ok(())
}

pub(crate) fn saved(path: &str) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let Job::Restore { root, message, document } = &gate.plan.job else {
        return Err("V01 role".into());
    };
    if Path::new(path) != root.join("V01-once").join("content.bin")
        || !gate.remote_complete.load(Ordering::Acquire) { return Err("V01 path".into()); }
    let data = serde_json::json!({"stage":"saved_unverified","plan":gate.plan_hash,
        "message":message,"document":document});
    record(&gate.saved, data.to_string().as_bytes()).map_err(|_| "V01 uncertain".to_string())
}

// This hook runs only at the end of the ordinary iter_download stream after
// flush, sync and size validation. No local export or mock reaches this point.
pub(crate) fn remote_complete(tid: &str, bytes: u64) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let state = gate.trace.lock().map_err(|_| "V01 trace")?;
    let digest: [u8;32] = state.1.clone().finalize().into();
    if state.0 != bytes || digest != gate.plan.digest
        || tid != gate.plan.operation.to_string() || bytes != gate.plan.size
        || gate.plan.current().is_err() || gate.remote_complete.swap(true, Ordering::AcqRel)
    { return Err("V01 remote proof unavailable".into()); }
    Ok(())
}

pub(crate) fn exact_download(folder: Option<i64>, message: i32, document: i64, size: u64)
    -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    let a = &gate.plan;
    if folder != Some(a.channel) || size != a.size || a.current().is_err()
        || !matches!(&a.job, Job::Restore { message: m, document: d, .. }
            if *m == message && *d == document)
    { return Err("V01 blocked".into()); }
    Ok(())
}

// Only callable inside the application. The trusted issuer must bind the entire
// immutable approval to the live local profile and authenticated reader.
static ACCESS: tokio::sync::RwLock<()> = tokio::sync::RwLock::const_new(());
pub(crate) fn other_sender() -> Result<Option<tokio::sync::RwLockReadGuard<'static, ()>>, String> {
    if active() { return Ok(None); }
    ACCESS.try_read().map(Some).map_err(|_| "V01 reserved".into())
}

async fn run(app: tauri::AppHandle, a: Arc<Approval>) -> Result<pair::Receipt, ()> {
    if cfg!(any(debug_assertions, feature = "native-e2e")) || active() { return Err(()); }
    let _exclusive = ACCESS.try_write().map_err(|_| ())?;
    a.current()?;
    let profile = app.path().app_local_data_dir().map_err(|_| ())?;
    let _profile_lock = freeze(&profile, true)?;
    // Slot occupancy is authoritative even after a process restart.
    let existing = match &a.job { Job::Copy { .. } => "copy", Job::Restore { .. } => "restore" };
    for suffix in ["intent", "receipt", "saved", "observed"] {
        if profile.join(format!("v01-{existing}.{suffix}")).try_exists().map_err(|_| ())? {
            return Err(());
        }
    }
    let (slot, held, path) = match &a.job {
        Job::Copy { downloads, source, ntfs } => {
            local(downloads)?;
            if !source.starts_with(downloads) || source == downloads { return Err(()); }
            let held = freeze(source, false)?;
            let f = held.last().ok_or(())?;
            if f.metadata().map_err(|_| ())?.len() != a.size
                || fingerprint(f)? != (*ntfs, a.digest) { return Err(()); }
            let mut version = Sha256::new();
            version.update(b"TD460/ntfs/v1");
            version.update(ntfs.0.to_be_bytes());
            version.update(ntfs.1.to_be_bytes());
            version.update(f.metadata().map_err(|_| ())?.last_write_time().to_be_bytes());
            version.update(a.size.to_be_bytes());
            version.update(a.digest);
            let actual: [u8;32] = version.finalize().into();
            if a.source_version != actual { return Err(()); }
            ("copy", held, source.clone())
        }
        Job::Restore { root, .. } => {
            let held = freeze(root, true)?;
            ("restore", held, root.join("V01-once").join("content.bin"))
        }
    };
    let intent = profile.join(format!("v01-{slot}.intent"));
    let receipt = profile.join(format!("v01-{slot}.receipt"));
    if intent.try_exists().map_err(|_| ())? || receipt.try_exists().map_err(|_| ())? {
        return Err(());
    }
    tokio::time::timeout(Duration::from_secs(5), child(&a, &profile)).await.map_err(|_| ())??;
    clean_destination(&app, &a).await?;
    let tid = a.operation.to_string();
    let remote = match &a.job {
        Job::Copy { ntfs, .. } => serde_json::json!({"ntfs":ntfs}),
        Job::Restore { message, document, .. } => serde_json::json!({"message":message, "document":document}),
    };
    let plan = serde_json::json!({"operation":tid, "publication":a.publication_id.get(), "version":a.source_version, "binding":a.binding, "object":remote, "challenge":a.challenge, "agent":a.agent, "pid":a.process_id,
        "sha256":a.digest, "size":a.size, "owner":a.owner,"channel":a.channel,
        "device":a.local_device,"other":a.other_device});
    // Persistent singleton per app profile and role. A crash, timeout or partial
    // write permanently occupies the slot. No implicit reset, requeue or replay.
    a.current()?;
    record(&intent, plan.to_string().as_bytes())?;
    let gate = Arc::new(Gate { plan: a.clone(), stream: AtomicBool::new(false),
        plan_hash: a.trust.as_ref().ok_or(())?.bind(&a)?,
        saved: profile.join("v01-restore.saved"),
        trace: std::sync::Mutex::new((0, Sha256::new())),
        observed: profile.join("v01-copy.observed"), proved: std::sync::OnceLock::new(),
        publication: AtomicBool::new(false), remote_complete: AtomicBool::new(false) });
    let target = local(&path)?.to_owned();
    let mut locked_output: Option<Vec<File>> = None;
    let transfer = ACTIVE.scope(gate.clone(), async {
        a.current()?;
        match &a.job {
            Job::Copy { .. } => {
                let send = Box::pin(engine::cmd_upload_file(
                    target, Some(a.channel), Some(tid.clone()), Some("standard".into()),
                    None, None, Some("file".into()), Some(false), app.clone(),
                    app.state(), app.state(), app.state(), app.state(), app.state(),
                    Some(a.owner.to_string()), Some("off".into()),
                ));
                let (result, proof) = crate::upload_publication::capture_proof(
                    crate::upload_publication::with_upload_id(a.owner, a.publication_id, false, send)
                ).await;
                let id = result.map_err(|_| ())?.parse::<i32>().map_err(|_| ())?;
                let proof = proof.ok_or(())?;
                if proof.message_id != id || proof.stored_size != a.size { return Err(()); }
                if id <= 0 { return Err(()); }
                let &(sent, document) = gate.proved.get().ok_or(())?;
                if id != sent || proof.document_id != document { return Err(()); }
                let state = app.state::<TelegramState>();
                let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
                a.current()?;
                let peer = state.peer_cache.read().await.get(&a.channel).cloned().ok_or(())?;
                if !matches!(&peer, Peer::Channel(c) if c.raw.id == a.channel) { return Err(()); }
                let mut messages = client.get_messages_by_id(&peer, &[id]).await.map_err(|_| ())?;
                if messages.len() != 1 { return Err(()); }
                let m = messages.pop().flatten().ok_or(())?;
                if m.peer_ref().id != peer.id() { return Err(()); }
                let Some(Media::Document(d)) = m.media() else { return Err(()) };
                if m.id() != id || d.size() as u64 != a.size || d.id() != document { return Err(()); }
                Ok(serde_json::json!({"operation":tid,"message":id,"document":d.id(),
                    "stage":"published_only","restored":false}))
            }
            Job::Restore { message, document, .. } => {
                std::fs::create_dir(path.parent().ok_or(())?).map_err(|_| ())?;
                let _dir = freeze(path.parent().ok_or(())?, true)?;
                use crate::transfer_engine::{TransferEngine, TransferDirection,
                    TransferEnqueueRequest, TransferKind, TransferStatus};
                let queue = app.state::<Arc<TransferEngine>>();
                let req = TransferEnqueueRequest {
                    id: tid.clone(), owner_id: Some(a.owner.to_string()),
                    direction: TransferDirection::Download, kind: TransferKind::Download,
                    path: None, url: None, folder_id: Some(a.channel), message_id: Some(*message),
                    filename: "content.bin".into(), save_path: Some(target.clone()),
                    collision_policy: DownloadCollisionPolicy::Skip,
                    protection_mode: None, prompt_token: None, protect_metadata: None,
                    video_upload_mode: None, video_filename_caption: None, dedup_mode: None,
                    temp_zip_path: None, total_bytes: Some(a.size), initial_status: None,
                    origin: Some(ORIGIN.into()), sync_path: None,
                };
                let (_stop, stopped) = tokio::sync::watch::channel(false);
                a.current()?;
                READER.set(Arc::downgrade(&gate)).map_err(|_| ())?;
                let expected = crate::transfer_engine::V01Read {
                    operation: a.operation, folder: a.channel, message: *message,
                    size: a.size, destination: target.clone(),
                };
                let job = queue.inner().run_v01_retained(req, stopped).await.map_err(|_| ())?;
                if job.status != TransferStatus::Completed || job.persistence_pending
                    || job.origin.as_deref() != Some(ORIGIN)
                    || job.owner_id != Some(a.owner.to_string())
                    || job.download_outcome != Some(DownloadOutcome::Saved)
                    || job.save_path.as_deref() != Some(target.as_str())
                    || !queue.v01_queue_snapshot(a.owner, Some(expected.clone())).await.map_err(|_| ())?
                { return Err(()); }
                a.current()?;
                let output = freeze(&path, false)?;
                let f = output.last().ok_or(())?;
                if f.metadata().map_err(|_| ())?.len() != a.size { return Err(()); }
                let (identity, actual, size) = measure(f)?;
                if !gate.remote_complete.load(Ordering::Acquire) { return Err(()); }
                if job.id != tid || job.download_outcome != Some(DownloadOutcome::Saved)
                    || job.message_id != Some(*message) || job.folder_id != Some(a.channel)
                    || job.save_path.as_deref() != Some(target.as_str())
                    || job.transferred_bytes != size || job.total_bytes != size
                { return Err(()); }
                if actual != a.digest || size != a.size { return Err(()); }
                check_destination(&app, &a, Some(expected)).await?;
                locked_output = Some(output);
                Ok(serde_json::json!({"operation":tid,"message":message,"document":document,
                    "stage":"reader_digest","identity":identity,"sha256":actual,"size":size,"challenge":a.challenge}))
            }
        }
    });
    // Expiry never releases the durable intent, including after publication.
    let monitor = async {
        loop {
            tokio::time::sleep(Duration::from_millis(500)).await;
            if a.current().is_err() { break; }
        }
    };
    let result = tokio::select! {
        biased;
        _ = monitor => return Err(()),
        value = transfer => value?,
    };
    a.current()?;
    let (signature, export) = a.trust.as_ref().ok_or(())?.seal(&a, &result)?;
    let sealed = serde_json::json!({"result":result,"signature":signature.as_slice(),"plan":gate.plan_hash});
    record(&receipt, sealed.to_string().as_bytes())?;
    drop(locked_output);
    drop(held);
    a.current()?;
    Ok(export)
}
