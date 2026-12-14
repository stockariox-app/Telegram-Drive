//! Windows only. No public command, argument-based activation or session import.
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
    pub agent: [u8; 32],
    pub process_id: u32,
    pub challenge: [u8; 32],
    // Live host callback: authenticate the exact plan and other device, recheck
    // authorization, private audience agreement, budget and available space.
    // No issuer is installed in the production app.
    pub lease: fn(&Approval) -> Result<(u64, u64, Instant), ()>,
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
        let (budget, free, fresh) = (self.lease)(self)?;
        let now = Instant::now();
        if fresh <= now || fresh.saturating_duration_since(now) > Duration::from_secs(60) {
            return Err(());
        }
        let reserve = 10_u64 * 1024 * 1024 * 1024;
        if self.expires <= Instant::now() || budget < self.size
            || free < reserve + self.size * if role == Role::Sender { 2 } else { 1 }
        { return Err(()); }
        Ok((budget, free, fresh.min(self.expires)))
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
    let mut info = std::mem::MaybeUninit::<BY_HANDLE_FILE_INFORMATION>::uninit();
    // SAFETY: live borrowed handle and writable output, read only on success.
    if unsafe { GetFileInformationByHandle(f.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return Err(());
    }
    let info = unsafe { info.assume_init() };
    if info.nNumberOfLinks != 1 { return Err(()); }
    let index = ((info.nFileIndexHigh as u64) << 32) | info.nFileIndexLow as u64;
    let mut hasher = Sha256::new();
    let mut reader = f;
    let mut buf = vec![0_u8; 128 * 1024];
    loop {
        let n = reader.read(&mut buf).map_err(|_| ())?;
        if n == 0 { break; }
        hasher.update(&buf[..n]);
    }
    Ok(((info.dwVolumeSerialNumber, index), hasher.finalize().into()))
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
    let data = serde_json::json!({"operation":gate.plan.operation.to_string(),
        "message":proof.message_id,"document":proof.document_id,"size":proof.stored_size});
    if record(&gate.observed, data.to_string().as_bytes()).is_ok()
        && proof.stored_size == gate.plan.size && proof.message_id > 0 && proof.document_id > 0 {
        let _ = gate.proved.set((proof.message_id, proof.document_id));
    }
}

pub(crate) fn active() -> bool { ACTIVE.try_with(|_| ()).is_ok() }

async fn clean_destination(app: &tauri::AppHandle, a: &Approval) -> Result<(), ()> {
    let state = app.state::<TelegramState>();
    a.scope(&state).await?;
    let queue = app.state::<Arc<crate::transfer_engine::TransferEngine>>();
    if !queue.v01_idle().await.map_err(|_| ())? { return Err(()); }
    let client = state.client.lock().await.as_ref().cloned().ok_or(())?;
    let peer = state.peer_cache.read().await.get(&a.channel).cloned().ok_or(())?;
    if !matches!(&peer, Peer::Channel(c) if c.raw.id == a.channel) { return Err(()); }
    a.current()?;
    let mut history = client.iter_messages(&peer).limit(1);
    let latest = match &a.job {
        Job::Copy { .. } => history.next().await.map_err(|_| ())?,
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

// This hook runs only at the end of the ordinary iter_download stream after
// flush, sync and size validation. No local export or mock reaches this point.
pub(crate) fn remote_complete(tid: &str, bytes: u64) -> Result<(), String> {
    let Ok(gate) = ACTIVE.try_with(Arc::clone) else { return Ok(()) };
    if tid != gate.plan.operation.to_string() || bytes != gate.plan.size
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
pub(crate) async fn run(app: tauri::AppHandle, approval: Approval) -> Result<(), ()> {
    if cfg!(any(debug_assertions, feature = "native-e2e")) || active() { return Err(()); }
    let a = Arc::new(approval);
    a.current()?;
    let profile = app.path().app_local_data_dir().map_err(|_| ())?;
    let _profile_lock = freeze(&profile, true)?;
    // Slot occupancy is authoritative even after a process restart.
    let existing = match &a.job { Job::Copy { .. } => "copy", Job::Restore { .. } => "restore" };
    for suffix in ["intent", "receipt"] {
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
    let plan = serde_json::json!({"operation":tid, "binding":a.binding, "object":remote, "challenge":a.challenge, "agent":a.agent, "pid":a.process_id,
        "sha256":a.digest, "size":a.size, "owner":a.owner,"channel":a.channel,
        "device":a.local_device,"other":a.other_device});
    // Persistent singleton per app profile and role. A crash, timeout or partial
    // write permanently occupies the slot. No implicit reset, requeue or replay.
    a.current()?;
    record(&intent, plan.to_string().as_bytes())?;
    let gate = Arc::new(Gate { plan: a.clone(), stream: AtomicBool::new(false),
        observed: profile.join("v01-copy.observed"), proved: std::sync::OnceLock::new(),
        publication: AtomicBool::new(false), remote_complete: AtomicBool::new(false) });
    let target = local(&path)?.to_owned();
    let mut locked_output: Option<Vec<File>> = None;
    let transfer = ACTIVE.scope(gate.clone(), async {
        a.current()?;
        match &a.job {
            Job::Copy { .. } => {
                let id = Box::pin(engine::cmd_upload_file(
                    target, Some(a.channel), Some(tid.clone()), Some("standard".into()),
                    None, None, Some("file".into()), Some(false), app.clone(),
                    app.state(), app.state(), app.state(), app.state(), app.state(),
                    Some(a.owner.to_string()), Some("off".into()),
                )).await.map_err(|_| ())?.parse::<i32>().map_err(|_| ())?;
                if id <= 0 { return Err(()); }
                let &(sent, document) = gate.proved.get().ok_or(())?;
                if id != sent { return Err(()); }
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
                let job = queue.inner().run_supervised(req, stopped).await.map_err(|_| ())?;
                if job.status != TransferStatus::Completed || job.persistence_pending
                    || job.origin.as_deref() != Some(ORIGIN)
                    || job.owner_id != Some(a.owner.to_string())
                    || job.download_outcome != Some(DownloadOutcome::Saved)
                    || job.save_path.as_deref() != Some(target.as_str())
                    || !queue.v01_idle().await.map_err(|_| ())? { return Err(()); }
                a.current()?;
                let output = freeze(&path, false)?;
                let f = output.last().ok_or(())?;
                if f.metadata().map_err(|_| ())?.len() != a.size { return Err(()); }
                let size = f.metadata().map_err(|_| ())?.len();
                let actual = fingerprint(f)?.1;
                if !gate.remote_complete.load(Ordering::Acquire) { return Err(()); }
                if job.id != tid || job.download_outcome != Some(DownloadOutcome::Saved)
                    || job.message_id != Some(*message) || job.folder_id != Some(a.channel)
                    || job.save_path.as_deref() != Some(target.as_str())
                    || job.transferred_bytes != size || job.total_bytes != size
                { return Err(()); }
                if actual != a.digest { return Err(()); }
                clean_destination(&app, &a).await?;
                locked_output = Some(output);
                Ok(serde_json::json!({"operation":tid,"message":message,"document":document,
                    "stage":"reader_digest","sha256":actual,"size":size,"challenge":a.challenge}))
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
    record(&receipt, result.to_string().as_bytes())?;
    drop(locked_output);
    drop(held);
    Ok(())
}
