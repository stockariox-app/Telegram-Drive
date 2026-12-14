//! Real driver and disposable archive. The two signing devices are synthetic.
use super::{Backend, Fixture};
use ed25519_dalek::{Signer, SigningKey};
use serde_json::json;
use std::os::windows::fs::MetadataExt;

const SLOT: &str = "v01-reader.consumed";
const PIN: &str = ".v01-history.json";

fn lookup(driver: &mut Backend, expected: &str) {
    let result = driver.ok(json!({"command": "v01_history"}));
    assert_eq!(result, json!({"state":expected}));
}

#[test]
fn archived_receipt_is_exact_and_read_only_across_restarts() {
    let temp = std::env::temp_dir();
    assert!(temp.starts_with(r"C:\"));
    for parent in temp.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let info = parent.symlink_metadata().unwrap();
        assert!(info.is_dir() && info.file_attributes() & 0x5c1400 == 0);
    }
    let fixture = Fixture::new();
    let sender = SigningKey::from_bytes(&rand::random::<[u8; 32]>());
    let reader = SigningKey::from_bytes(&rand::random::<[u8; 32]>());
    let other = SigningKey::from_bytes(&rand::random::<[u8; 32]>());
    let operation = uuid::Uuid::from_bytes([1; 16]).to_string();
    let plan = [7u8; 32];
    let mut published = b"TD460/published/v1".to_vec();
    published.extend(plan);
    published.extend(8i32.to_be_bytes());
    published.extend(9i64.to_be_bytes());
    let publication = sender.sign(&published).to_bytes().to_vec();
    fixture.write("v01-copy.observed", json!({
        "operation":operation, "plan":plan, "publication":44, "size":10,
        "message":8, "document":9
    }).to_string());
    fixture.write("v01-copy.receipt", json!({
        "plan":plan, "signature":publication,
        "result":{"operation":operation, "stage":"published_only", "message":8, "document":9}
    }).to_string());
    // Build the wire bytes independently of the native verifier.
    let sign = |key: &SigningKey, p: u8, m: i32, d: i64, len: u64, digest: u8| {
        let mut bytes = b"TD460/reader/v1:live-full:completed:persisted:saved:reconciled".to_vec();
        bytes.extend([p; 32]);
        bytes.extend(m.to_be_bytes());
        bytes.extend(d.to_be_bytes());
        bytes.extend(len.to_be_bytes());
        bytes.extend([digest; 32]);
        key.sign(&bytes).to_bytes()
    };
    let exact = sign(&reader, 7, 8, 9, 10, 11);
    let pin = |expected: &[u8]| {
        fixture.write(PIN, json!({
            "sender":sender.verifying_key().to_bytes(), "reader":reader.verifying_key().to_bytes(),
            "plan":plan, "digest":vec![11u8; 32], "size":10, "expected":expected
        }).to_string());
    };
    pin(&exact);
    let mut driver = Backend::start(&fixture.0);
    driver.failure(json!({"command":"v01_history", "repair":true}));
    lookup(&mut driver, "missing");
    assert!(!fixture.path(SLOT).exists());
    let check = |driver: &mut Backend, bytes: &[u8], state: &str| {
        fixture.write(SLOT, bytes);
        lookup(driver, state);
        assert!(fixture.read(SLOT) == bytes, "archive slot was modified");
    };
    for n in 0..64 {
        check(&mut driver, &exact[..n], "partial");
        let mut altered = exact;
        altered[n] ^= 1;
        check(&mut driver, &altered, "conflict");
    }
    let mut oversized = exact.to_vec();
    oversized.push(0);
    check(&mut driver, &oversized, "conflict");
    // Keep the slot identical to the presented signature so validation must
    // reach both archive signatures, not just the byte comparison.
    for invalid in [
        sign(&reader, 6, 8, 9, 10, 11),
        sign(&reader, 7, 7, 9, 10, 11),
        sign(&reader, 7, 8, 8, 10, 11),
        sign(&reader, 7, 8, 9, 11, 11),
        sign(&reader, 7, 8, 9, 10, 12),
        sign(&other, 7, 8, 9, 10, 11),
    ] {
        pin(&invalid);
        check(&mut driver, &invalid, "conflict");
    }
    pin(&exact);
    check(&mut driver, &exact, "already_confirmed");
    driver.stop();
    let mut restarted = Backend::start(&fixture.0);
    lookup(&mut restarted, "already_confirmed");
    assert!(fixture.read(SLOT) == exact);
    assert!(!fixture.path("v01-copy.intent").exists());
    assert!(!fixture.path("v01-restore.intent").exists());
    restarted.stop();
}
