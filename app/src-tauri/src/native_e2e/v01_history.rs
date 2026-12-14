//! Native E2E driver only. Read the isolated archive, without an app profile or a live grant.
use super::{entry, read_history, ArchivePin, Block, Endpoint, ReceiptState};
use serde_json::{json, Value};
use std::path::Path;

#[derive(serde::Deserialize)]
#[serde(deny_unknown_fields)]
struct Fixture {
    sender: [u8; 32],
    reader: [u8; 32],
    plan: [u8; 32],
    size: u64,
    digest: [u8; 32],
    expected: Vec<u8>,
}

pub(crate) fn run(root: &Path, request: &Value) -> Result<Value, String> {
    if request != &json!({"command":"v01_history"}) {
        return Err("Fixed V01 history fixture only".into());
    }
    // The driver verifies the synthetic fixture marker before accepting any requests.
    let raw = root.to_str().ok_or("Invalid fixture root")?;
    let root = Path::new(raw.strip_prefix(r"\\?\").unwrap_or(raw));
    let record = entry(&root.join(".v01-history.json")).map_err(|_| "Missing fixture pin")?;
    let input: Fixture = serde_json::from_value(record).map_err(|_| "Invalid fixture pin")?;
    let endpoint = |id: u8, key| Endpoint {
        device: [id; 32],
        agent: [id; 32],
        image: [id; 32],
        process: u32::from(id),
        key,
    };
    let pin = ArchivePin {
        sender: endpoint(1, input.sender),
        reader: endpoint(2, input.reader),
        plan: input.plan,
        operation: uuid::Uuid::from_bytes([1; 16]),
        publication: std::num::NonZeroI64::new(44).ok_or("Invalid fixture publication")?,
        size: input.size,
        digest: input.digest,
    };
    let expected: [u8; 64] = input.expected.try_into().map_err(|_| "Invalid fixture receipt")?;
    let state = match read_history(root, &pin, &expected) {
        Ok(ReceiptState::AlreadyConfirmed) => "already_confirmed",
        Ok(_) => return Err("Historical lookup unexpectedly changed state".into()),
        Err(Block::Missing) => "missing",
        Err(Block::Partial) => "partial",
        Err(Block::Conflict) => "conflict",
        Err(Block::Unreadable) => "unreadable",
    };
    Ok(json!({"state":state}))
}
