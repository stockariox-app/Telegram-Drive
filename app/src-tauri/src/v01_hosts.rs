//! Fixed, ephemeral evidence. A matching conversation is NOT permission to
//! issue a grant. Both local processes must compare independently pinned peers.
use super::{pair, Device, Endpoint, Reviewed, Role};
use super::super::control_scope::{self, Control};
use ed25519_dalek::{Signature, Signer, VerifyingKey};
use sha2::{Digest, Sha256};
use std::time::{Duration, Instant};

#[link(name = "kernel32")]
extern "system" {
    fn GetComputerNameW(buffer: *mut u16, size: *mut u32) -> i32;
}

pub(crate) const WIDTH: usize = 173;
const BODY: usize = WIDTH - 64;
type Wire = [u8; WIDTH];

fn tag(role: Role) -> u8 {
    if role == Role::Sender { b'A' } else { b'B' }
}

// No stable Windows identifier on the wire. A different name only separates
// the two sessions. The operator still must authenticate the physical peers.
fn machine(nonce: &[u8; 32]) -> Result<[u8; 32], ()> {
    let mut raw = [0u16; 256];
    let mut n = raw.len() as u32;
    // SAFETY: n is the buffer length in UTF-16 code units. No borrowed pointers escape.
    if unsafe { GetComputerNameW(raw.as_mut_ptr(), &mut n) } == 0 || n == 0 || n >= 256 {
        return Err(());
    }
    let name = String::from_utf16(&raw[..n as usize]).map_err(|_| ())?;
    Ok(Sha256::new().chain_update(b"TD460/pc/v2\0").chain_update(nonce)
        .chain_update(name.to_uppercase().as_bytes()).finalize().into())
}

fn challenge(nonce: &[u8; 32], scope: &[u8; 32], data: &Wire) -> [u8; 32] {
    Sha256::new().chain_update(b"TD460/local-offer/v2\0").chain_update(nonce)
        .chain_update(scope).chain_update(&data[..BODY]).finalize().into()
}

fn verify(data: &Wire, role: Role, nonce: &[u8; 32], scope: &[u8; 32], now: u64) -> Result<u64, ()> {
    let issued = u64::from_be_bytes(data[1..9].try_into().map_err(|_| ())?);
    let end = issued.checked_add(180_000).ok_or(())?;
    if data[0] != tag(role) || issued > now.saturating_add(15_000) || end <= now
        || data[9..13] == [0; 4] || data[13..45] == [0; 32] || data[45..77] == [0; 32] {
        return Err(());
    }
    let key = VerifyingKey::from_bytes(data[77..BODY].try_into().map_err(|_| ())?).map_err(|_| ())?;
    let sig = Signature::from_bytes(data[BODY..].try_into().map_err(|_| ())?);
    key.verify_strict(&challenge(nonce, scope, data), &sig).map_err(|_| ())?;
    Ok(end)
}

pub(crate) struct Offer {
    control: Control,
    key: Device,
    nonce: [u8; 32],
    scope: [u8; 32],
    role: Role,
    wire: Wire,
    until: Instant,
}

impl Offer {
    pub(crate) async fn open(app: &tauri::AppHandle, role: Role, nonce: [u8; 32]) -> Result<Self, ()> {
        if cfg!(any(debug_assertions, feature = "native-e2e")) || nonce == [0; 32] { return Err(()); }
        let exe = std::env::current_exe().map_err(|_| ())?;
        let held = super::super::freeze(&exe, false)?;
        let image = super::super::fingerprint(held.last().ok_or(())?)?.1;
        let snapshot = crate::drive_live_probe::inspect(app, role, nonce).await?;
        if snapshot["owner_only"] != true || snapshot["discovered"] != true
            || snapshot["local_slots_clear"] != true || snapshot["history_empty"] != true
            || snapshot["can_send"] != false || snapshot["can_remove"] != false {
            return Err(());
        }
        let scope = snapshot["scope_commitment"].as_str().ok_or(())?;
        if scope.len() != 64 || !scope.is_ascii() { return Err(()); }
        let mut digest = [0u8; 32];
        for (i, v) in digest.iter_mut().enumerate() {
            *v = u8::from_str_radix(&scope[2*i..2*i+2], 16).map_err(|_| ())?;
        }
        let control = control_scope::inspect(app, role, nonce).await?;
        let target: [u8; 32] = Sha256::new().chain_update(b"TD460/discovery/05/v1\0")
            .chain_update(nonce).chain_update(control.owner.to_be_bytes())
            .chain_update(control.destination.to_be_bytes()).finalize().into();
        if digest != target || control.channel == control.destination { return Err(()); }
        let digest = combined(&control, nonce, target);
        let key = Device::fresh();
        let until = Instant::now() + Duration::from_secs(180);
        let mut wire = [0u8; WIDTH];
        wire[0] = tag(role);
        wire[1..9].copy_from_slice(&pair::now()?.to_be_bytes());
        wire[9..13].copy_from_slice(&std::process::id().to_be_bytes());
        wire[13..45].copy_from_slice(&machine(&nonce)?);
        wire[45..77].copy_from_slice(&image);
        wire[77..BODY].copy_from_slice(&key.public());
        let sig = key.0.sign(&challenge(&nonce, &digest, &wire));
        wire[BODY..].copy_from_slice(&sig.to_bytes());
        Ok(Self { control, key, role, wire, scope: digest, nonce, until })
    }

    pub(crate) fn public(&self) -> &Wire { &self.wire }

    pub(crate) fn finish(self, peer: Wire) -> Result<Hosts, ()> {
        let tick = Instant::now();
        let now = pair::now()?;
        let (a, b) = if self.role == Role::Sender { (self.wire, peer) } else { (peer, self.wire) };
        let first = verify(&a, Role::Sender, &self.nonce, &self.scope, now)?;
        let second = verify(&b, Role::Reader, &self.nonce, &self.scope, now)?;
        if self.until <= tick || a[13..45] == b[13..45] || a[45..77] != b[45..77]
            || a[77..BODY] == b[77..BODY] { return Err(()); }
        let end = first.min(second);
        let until = self.until.min(tick + Duration::from_millis(end - now));
        let digest = Sha256::new().chain_update(b"TD460/hosts/v2\0")
            .chain_update(self.nonce).chain_update(a).chain_update(b).finalize().into();
        if pair::now()? >= end || Instant::now() >= until { return Err(()); }
        Ok(Hosts { control: self.control, a, b, local: self.role, key: self.key, scope: self.scope,
                   nonce: self.nonce, end, until, digest })
    }
}

fn combined(control: &Control, nonce: [u8;32], scope: [u8;32]) -> [u8;32] {
    Sha256::new().chain_update(b"TD460/04+05/v1\0").chain_update(nonce)
        .chain_update(scope).chain_update(control.channel.to_be_bytes()).finalize().into()
}

pub(crate) struct Hosts {
    control: Control,
    key: Device,
    local: Role,
    a: Wire,
    b: Wire,
    scope: [u8; 32],
    nonce: [u8; 32],
    end: u64,
    until: Instant,
    digest: [u8; 32],
}

fn pinned(e: Endpoint, wire: &Wire) -> bool {
    e.process.to_be_bytes() == wire[9..13] && e.device == wire[13..45]
        && e.image == wire[45..77] && e.key == wire[77..BODY] && e.agent != [0; 32]
}

impl Hosts {
    pub(crate) fn digest(&self) -> &[u8; 32] { &self.digest }

    // A signed hello alone cannot set the application's reviewed policy or
    // authorize an agent. Consume both exact, externally reviewed pins once.
    pub(super) fn consume(self, review: &Reviewed) -> Result<(Device, Control), ()> {
        let scope: [u8; 32] = Sha256::new().chain_update(b"TD460/discovery/05/v1\0")
            .chain_update(self.nonce).chain_update(review.owner.to_be_bytes())
            .chain_update(review.channel.to_be_bytes()).finalize().into();
        if self.local != review.binding.role || self.scope != combined(&self.control, self.nonce, scope)
            || review.owner != self.control.owner || review.channel != self.control.destination
            || self.nonce != review.challenge || self.digest != review.paired_hosts
            || !pinned(review.sender, &self.a) || !pinned(review.reader, &self.b)
            || pair::now()? >= self.end || Instant::now() >= self.until {
            return Err(());
        }
        Ok((self.key, self.control))
    }
}
