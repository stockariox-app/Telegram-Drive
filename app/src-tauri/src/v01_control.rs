//! Internal only. No caller-provided message, filename, endpoint or retry.
//! One canary and its receipt. The host must supply the separate single-use
//! ECDH subkey from the physically authenticated session, not a challenge.
use super::{hosts::Hosts, pair, Job, Publication, Reviewed, Role, Session, Window};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use chacha20poly1305::{
    aead::{Aead, KeyInit, Payload}, XChaCha20Poly1305, XNonce,
};
use grammers_client::types::InputMessage;
use sha2::{Digest, Sha256};
use std::{fs::{File, OpenOptions}, io::Write, os::windows::fs::OpenOptionsExt, time::Duration};
use tauri::Manager;
use tokio::time::{sleep, timeout};
use zeroize::Zeroizing;

const ROUNDS: u8 = 90;
const SAFETY: Duration = Duration::from_secs(3);
const SIZE: usize = 221;
const PUBLISHED: u8 = 1;
const RESTORED: u8 = 2;

struct Frame {
    window: Window,
    signature: [u8; 64],
    restored: Option<[u8; 64]>,
}

impl Frame {
    // Constant length regardless of phase. No text, path, hash or file bytes.
    fn bytes(&self) -> [u8; SIZE] {
        let mut body = [0; SIZE];
        body[1..9].copy_from_slice(&self.window.start.to_be_bytes());
        body[9..17].copy_from_slice(&self.window.end.to_be_bytes());
        if let Some(p) = self.window.published {
            body[0] = PUBLISHED;
            body[17..21].copy_from_slice(&p.message.to_be_bytes());
            body[21..29].copy_from_slice(&p.document.to_be_bytes());
            body[29..93].copy_from_slice(&p.signature);
        }
        body[93..157].copy_from_slice(&self.signature);
        if let Some(proof) = self.restored {
            body[0] |= RESTORED;
            body[157..].copy_from_slice(&proof);
        }
        body
    }

    fn read(body: &[u8]) -> Result<Self, ()> {
        if body.len() != SIZE || !matches!(body[0], 0 | 1 | 3) { return Err(()); }
        let published = if body[0] & PUBLISHED != 0 {
            Some(Publication {
                message: i32::from_be_bytes(body[17..21].try_into().map_err(|_| ())?),
                document: i64::from_be_bytes(body[21..29].try_into().map_err(|_| ())?),
                signature: body[29..93].try_into().map_err(|_| ())?,
            })
        } else { None };
        let result = Self {
            window: Window {
                start: u64::from_be_bytes(body[1..9].try_into().map_err(|_| ())?),
                end: u64::from_be_bytes(body[9..17].try_into().map_err(|_| ())?), published,
            },
            signature: body[93..157].try_into().map_err(|_| ())?,
            restored: if body[0] & RESTORED != 0 {
                Some(body[157..].try_into().map_err(|_| ())?)
            } else { None },
        };
        if result.bytes().as_slice() != body { return Err(()); }
        Ok(result)
    }
}

fn tag(plan: [u8; 32], sender: bool, round: u8) -> String {
    let digest = Sha256::new().chain_update(b"TD460/04/frame/v1\0")
        .chain_update(plan).chain_update([if sender { b'A' } else { b'B' }, round]).finalize();
    format!("TD4.{}.", B64.encode(&digest[..16]))
}

fn encode(cipher: &XChaCha20Poly1305, plan: [u8;32], sender: bool, index: u8, frame: &Frame)
    -> Result<String, ()> {
    if index >= ROUNDS || plan == [0; 32] || (frame.restored.is_some()
        && (sender || frame.window.published.is_none())) { return Err(()); }
    let prefix = tag(plan, sender, index);
    let nonce = rand::random::<[u8;24]>();
    let ciphertext = cipher.encrypt(XNonce::from_slice(&nonce),
        Payload { msg: &frame.bytes(), aad: prefix.as_bytes() }).map_err(|_| ())?;
    Ok(prefix + &B64.encode([nonce.as_slice(), ciphertext.as_slice()].concat()))
}

fn decode(cipher: &XChaCha20Poly1305, plan: [u8;32], sender: bool, index: u8, text: &str)
    -> Result<Frame, ()> {
    if index >= ROUNDS || plan == [0; 32] { return Err(()); }
    let prefix = tag(plan, sender, index);
    let payload = text.strip_prefix(&prefix).ok_or(())?;
    if payload.len() != 348 { return Err(()); }
    let data = B64.decode(payload).map_err(|_| ())?;
    if data.len() != 24 + SIZE + 16 || B64.encode(&data) != payload { return Err(()); }
    let body = cipher.decrypt(XNonce::from_slice(&data[..24]),
        Payload { msg: &data[24..], aad: prefix.as_bytes() }).map_err(|_| ())?;
    let frame = Frame::read(&body)?;
    if sender && frame.restored.is_some() { return Err(()); }
    Ok(frame)
}

struct Link<'a> {
    session: &'a Session,
    ledger: Option<File>,
    cipher: XChaCha20Poly1305,
    sent: u8,
    received: u8,
    last_peer: i32,
}

impl<'a> Link<'a> {
    fn open(session: &'a Session, key: Zeroizing<[u8; 32]>) -> Result<Self, ()> {
        let trust = &session.trust;
        let transport: [u8;32] = Sha256::new().chain_update(b"TD460/04/aead/v1\0")
            .chain_update(trust.paired_hosts).chain_update(&key[..]).finalize().into();
        if *key == [0;32] || trust.private_transport != transport { return Err(()); }
        session.with_approval(|a| {
            if *key == a.challenge || session.control.channel == a.channel
                || session.control.destination != a.channel || session.control.owner != a.owner
                || !session.control.account.same_session(&a.account) { return Err(()); }
            trust.grant.verify(a)
        })?;
        let cipher = XChaCha20Poly1305::new_from_slice(&key[..]).map_err(|_| ())?;
        Ok(Self { session, ledger: None, cipher, sent: 0, received: 0, last_peer: 0 })
    }

    async fn reserve(&mut self) -> Result<(), ()> {
        let s = self.session;
        let queue = s.app.try_state::<std::sync::Arc<crate::transfer_engine::TransferEngine>>().ok_or(())?;
        if !queue.v01_quiescent_history(s.trust.owner).await.map_err(|_| ())? {
            return Err(());
        }
        let root = s.app.path().app_local_data_dir().map_err(|_| ())?;
        let _held = super::super::freeze(&root, true)?;
        if !crate::drive_live_probe::slots_clear(&root)? { return Err(()); }
        self.live()?;
        let mut ledger = OpenOptions::new().write(true).create_new(true).share_mode(0)
            .custom_flags(0x80000000).open(root.join("v01-control.intent")).map_err(|_| ())?;
        ledger.write_all(&s.trust.grant.expected).and_then(|_| ledger.sync_all()).map_err(|_| ())?;
        self.ledger = Some(ledger);
        Ok(())
    }

    fn live(&self) -> Result<(), ()> {
        self.session.with_approval(|a| {
            let grant = &self.session.trust.grant;
            grant.verify(a)?;
            let slot = grant.actual.lock().map_err(|_| ())?;
            if let Some(live) = slot.as_ref() {
                if live.deadline <= std::time::Instant::now() || live.proof.until_ms <= pair::now()? {
                    return Err(());
                }
            }
            Ok(())
        })
    }

    fn remaining(&self, window: Option<Window>) -> Result<Duration, ()> {
        self.live()?;
        let now = pair::now()?;
        let tick = std::time::Instant::now();
        let mut left = self.session.end.saturating_duration_since(tick);
        let civil = |end: u64| Duration::from_millis(end.saturating_sub(now));
        if let Some(w) = window { left = left.min(civil(w.end)); }
        {
            let slot = self.session.trust.grant.actual.lock().map_err(|_| ())?;
            if let Some(live) = slot.as_ref() {
                left = left.min(live.deadline.saturating_duration_since(tick))
                    .min(civil(live.proof.until_ms));
            }
        }
        // Before publication B offers readiness but cannot accept an upload
        // grant. Respect the most recent outstanding local offer as well.
        let offers = self.session.offered.lock().map_err(|_| ())?;
        if let Some((w, d)) = offers[1].or(offers[0]) {
            left = left.min(d.saturating_duration_since(tick)).min(civil(w.end));
        }
        left.checked_sub(SAFETY).filter(|t| !t.is_zero()).ok_or(())
    }

    fn interval(&self, elapsed: Duration) -> Result<Duration, ()> {
        let left = self.remaining(None)?;
        let reserve = elapsed.saturating_add(elapsed / 2).saturating_add(SAFETY)
            .max(Duration::from_secs(20));
        // Begin the next round sooner on slow links. Never grow a lease.
        if left <= elapsed.saturating_add(SAFETY) { return Err(()); }
        Ok((left / 3).min(left.saturating_sub(reserve)).max(Duration::from_millis(200)))
    }

    async fn privacy(&self) -> Result<(), ()> {
        self.live()?;
        tokio::try_join!(self.session.control.recheck(), self.session.recheck_video())?;
        self.live()
    }

    async fn post(&mut self, frame: Frame) -> Result<(), ()> {
        let limit = self.remaining(Some(frame.window))?;
        timeout(limit, self.post_once(frame)).await.map_err(|_| ())?
    }

    async fn post_once(&mut self, frame: Frame) -> Result<(), ()> {
        let index = self.sent;
        if index >= ROUNDS { return Err(()); }
        let text = encode(&self.cipher, self.session.trust.grant.expected,
                          self.session.trust.local == Role::Sender, index, &frame)?;
        self.privacy().await?;
        // An uncertain post is a permanent hold, including cancellation and
        // loss of the process after a server acknowledgement. Never resend.
        if pair::now()? >= frame.window.end { return Err(()); }
        if index == 0 { self.reserve().await?; }
        self.sent += 1;
        let ledger = self.ledger.as_mut().ok_or(())?;
        ledger.write_all(&[index]).and_then(|_| ledger.write_all(&Sha256::digest(text.as_bytes())))
            .and_then(|_| ledger.sync_all()).map_err(|_| ())?;
        self.live()?;
        let control = &self.session.control;
        if pair::now()? >= frame.window.end { return Err(()); }
        let message = timeout(Duration::from_secs(8),
            control.client.send_message(&control.peer, InputMessage::new().text(text.clone())))
            .await.map_err(|_| ())?.map_err(|_| ())?;
        if message.id() <= 0 || message.peer_ref().id != control.peer.id()
            || message.text() != text || message.media().is_some() { return Err(()); }
        let ledger = self.ledger.as_mut().ok_or(())?;
        ledger.write_all(&message.id().to_be_bytes())
            .and_then(|_| ledger.sync_all()).map_err(|_| ())?;
        self.live()
    }

    async fn receive(&mut self) -> Result<Frame, ()> {
        if self.received >= ROUNDS { return Err(()); }
        let plan = self.session.trust.grant.expected;
        let sender = self.session.trust.local == Role::Reader;
        let prefix = tag(plan, sender, self.received);
        let control = &self.session.control;
        let limit = self.remaining(None)?.min(Duration::from_secs(46));
        let (id, frame) = timeout(limit, async {
            self.privacy().await?;
            loop {
                self.live()?;
                let mut found = None;
                let mut rows = control.client.iter_messages(&control.peer).limit(8);
                while let Some(msg) = rows.next().await.map_err(|_| ())? {
                    self.live()?;
                    if !msg.text().starts_with(&prefix) { continue; }
                    if found.is_some() || msg.id() <= self.last_peer || msg.peer_ref().id != control.peer.id()
                        || msg.media().is_some() { return Err(()); }
                    found = Some((msg.id(), decode(&self.cipher, plan, sender, self.received, msg.text())?));
                }
                if let Some((id, frame)) = found {
                    // The audience may have changed during polling. Check
                    // both destinations again just before accepting the proof.
                    self.privacy().await?;
                    self.remaining(Some(frame.window))?;
                    return Ok((id, frame));
                }
                sleep((self.remaining(None)? / 8).min(Duration::from_secs(2))).await;
            }
        }).await.map_err(|_| ())??;
        self.live()?;
        self.received += 1;
        self.last_peer = id;
        Ok(frame)
    }

    async fn sender(&mut self) -> Result<Outcome, ()> {
        let s = self.session;
        let mut upload = Box::pin(s.execute());
        let mut publication = None;
        let mut started = false;
        loop {
            let sent_at = std::time::Instant::now();
            let start = pair::now()?.checked_sub(2_000).ok_or(())?;
            let left = s.with_approval(|a| a.valid_until_ms.checked_sub(start).ok_or(()))?;
            // Never request another grant with an identical hard stop. Leave
            // time for both machines to confirm the last round before expiry.
            if left < 24_000 { return Err(()); }
            let end = start + (left * 9 / 10).min(60_000);
            let window = Window { start, end, published: publication };
            let body = s.with_approval(|a| s.body(a, window))?;
            let signature = s.offer(window)?;
            let mut turn = Box::pin(async {
                self.post(Frame { window, signature, restored: None }).await?;
                self.receive().await
            });
            // Keep the original upload polled throughout both I/O paths. If
            // it wins during a renewal, drain and verify that exact response
            // but never revive the old grant. Immediately switch to phase 1.
            let reply = if started && publication.is_none() {
                tokio::select! {
                    biased;
                    response = &mut turn => response?,
                    result = upload.as_mut() => {
                        let pair::Receipt::Published(p) = result? else { return Err(()) };
                        publication = Some(p);
                        turn.as_mut().await?
                    }
                }
            } else { turn.as_mut().await? };
            drop(turn);
            if reply.window != window { return Err(()); }
            if window.published.is_none() && publication.is_some() {
                pair::check(&s.trust.reader, &body, &reply.signature)?;
                if reply.restored.is_some() { return Err(()); }
                continue;
            }
            s.accept(window, reply.signature)?;
            if let Some(signature) = reply.restored {
                if publication.is_none() { return Err(()); }
                return Ok(Outcome::Confirmed(s.reconcile(Some(signature)).await?));
            }
            let interval = self.interval(sent_at.elapsed())?;
            if publication.is_none() {
                started = true;
                if let Ok(done) = timeout(interval, upload.as_mut()).await {
                    let pair::Receipt::Published(p) = done? else { return Err(()) };
                    publication = Some(p);
                }
            } else {
                s.with_approval(|a| a.current().map(|_| ()))?;
                sleep(interval).await;
            }
        }
    }

    async fn reader(&mut self) -> Result<Outcome, ()> {
        let s = self.session;
        let mut restore = Box::pin(s.execute());
        let mut started = false;
        let mut proof = None;
        loop {
            let mut pending = Box::pin(self.receive());
            let frame = if started && proof.is_none() {
                tokio::select! {
                    msg = &mut pending => msg?,
                    output = restore.as_mut() => {
                        let pair::Receipt::Restored(signature) = output? else { return Err(()) };
                        proof = Some(signature);
                        pending.as_mut().await?
                    }
                }
            } else { pending.as_mut().await? };
            drop(pending);
            let already_running = started;
            let w = frame.window;
            if frame.restored.is_some() { return Err(()); }
            s.with_approval(|a| pair::check(&s.trust.sender, &s.body(a, w)?, &frame.signature))?;
            if w.published.is_some() {
                s.accept(w, frame.signature)?;
                started = true;
            } else if started { return Err(()); }
            let signature = s.offer(w)?;
            if started && proof.is_some() { s.with_approval(|a| a.current().map(|_| ()))?; }
            let sent_proof = proof;
            let mut post = Box::pin(self.post(Frame { window: w, signature, restored: sent_proof }));
            if already_running && proof.is_none() {
                tokio::select! {
                    biased;
                    sent = &mut post => sent?,
                    result = restore.as_mut() => {
                        let pair::Receipt::Restored(signature) = result? else { return Err(()) };
                        proof = Some(signature);
                        post.as_mut().await?;
                    }
                }
            } else { post.as_mut().await?; }
            if sent_proof.is_some() { return Ok(Outcome::ReaderReported); }
        }
    }
}

pub(crate) enum Outcome {
    ReaderReported,
    Confirmed(pair::ReceiptState),
}

impl Session {
    async fn recheck_video(&self) -> Result<(), ()> {
        let (account, binding, channel) = self.with_approval(|a| {
            self.trust.grant.verify(a)?;
            Ok((a.account.clone(), a.binding, a.channel))
        })?;
        let policy = super::super::Policy::pin(&account, account.owner, channel, binding)?;
        let state = self.app.try_state::<crate::commands::TelegramState>().ok_or(())?;
        let result = state.inspect_native_scope(&policy, super::super::Probe {
            binding, challenge: rand::random(),
        }).await;
        policy.revoke();
        result.map(|_| ())
    }

    // No Tauri command or MCP registration. No success on A without first
    // persisting the verified B signature. Drop revokes the one-use session.
    async fn run_linked(self, key: Zeroizing<[u8;32]>) -> Result<Outcome, ()> {
        let mut link = Link::open(&self, key)?;
        let exchange = async {
            match self.trust.local {
                Role::Sender => link.sender().await,
                Role::Reader => link.reader().await,
            }
        };
        let revoked = async {
            loop {
                if self.with_approval(|a| self.trust.grant.verify(a)).is_err() { break; }
                sleep(Duration::from_millis(250)).await;
            }
        };
        tokio::select! {
            biased;
            _ = revoked => Err(()),
            outcome = exchange => outcome,
        }
    }
}

// Internal entry exclusively for the reviewing host, never a pipe handler.
// The reviewed pair commitment, pins, scope and both ECDH public hellos
// must all belong to this operation. No use of a Telegram session as a key.
pub(crate) async fn run_reviewed(
    app: tauri::AppHandle, hosts: Hosts, review: Reviewed, job: Job,
    hello: [u8; 76], shared: Zeroizing<[u8; 32]>,
) -> Result<Outcome, ()> {
    use hmac::{Hmac, Mac};
    if cfg!(any(debug_assertions, feature = "native-e2e")) || *shared == [0;32]
        || hello[0] != b'X' || hello[38] != b'Y' || hello[5..38] == hello[43..76]
        || !matches!(hello[5], 2 | 3) || !matches!(hello[43], 2 | 3)
        || review.paired_hosts != *hosts.digest()
    { return Err(()); }
    let now = pair::now()? / 1000;
    for offer in hello.chunks_exact(38) {
        let t = u32::from_be_bytes(offer[1..5].try_into().map_err(|_| ())?) as u64;
        if now >= t + 300 || t > now + 15 { return Err(()); }
    }
    let mut nonce = <Hmac<Sha256> as Mac>::new_from_slice(&shared[..]).map_err(|_| ())?;
    nonce.update(b"TD460/physical/TDH2\0nonce/");
    nonce.update(&hello);
    nonce.verify_slice(&review.challenge).map_err(|_| ())?;
    let mut key = Zeroizing::new([0u8;32]);
    hkdf::Hkdf::<Sha256>::new(Some(hosts.digest()), &shared[..])
        .expand(b"TD460/04/key/v1\0", &mut key[..]).map_err(|_| ())?;
    drop(shared);
    let expected: [u8;32] = Sha256::new().chain_update(b"TD460/04/aead/v1\0")
        .chain_update(hosts.digest()).chain_update(&key[..]).finalize().into();
    if review.transport != expected { return Err(()); }
    let session = Session::issue(app, hosts, review, job).await?;
    session.run_linked(key).await
}

#[cfg(feature = "native-e2e")]
#[path = "native_e2e/v01_control.rs"]
pub(crate) mod fixture;
