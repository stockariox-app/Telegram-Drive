//! Exercise the real quota ledger at the I/O boundary. No Telegram or user profile.
use super::{Backend, Fixture};
use serde_json::{json, Value};
use std::os::windows::fs::MetadataExt;

const N: u64 = 17;
const STARTED: &str = "v01-first-byte.bin";

fn setup(upload: bool) -> (Fixture, Backend) {
    let temp = std::env::temp_dir();
    assert!(temp.starts_with(r"C:\"));
    for dir in temp.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let info = dir.symlink_metadata().unwrap();
        assert!(info.is_dir() && info.file_attributes() & 0x5c1400 == 0);
    }
    let fixture = Fixture::new();
    let mut backend = Backend::start(&fixture.0);
    backend.ok(json!({"command":"bandwidth_set_limit","bytes":N}));
    backend.ok(json!({"command":"bandwidth_hold","bytes":N,"upload":upload}));
    (fixture, backend)
}

fn start(upload: bool, lease: &str) -> Value {
    json!({"command":"v01_first_byte","upload":upload,"lease":lease})
}

fn check(fixture: &Fixture, upload: bool, amount: u64) {
    let disk: Value = serde_json::from_slice(&fixture.read("bandwidth.json")).unwrap();
    assert_eq!(disk["limit_bytes"], N);
    assert_eq!(disk["up_bytes"], if upload { amount } else { 0 });
    assert_eq!(disk["down_bytes"], if upload { 0 } else { amount });
}

#[test]
fn first_byte_keeps_one_full_charge_after_process_loss() {
    for upload in [true, false] {
        let (fixture, mut backend) = setup(upload);
        check(&fixture, upload, 0);
        backend.ok(start(upload, "current"));
        // Kill before the usual completion and drop path. The driver has
        // emitted just one local byte of the 17-byte declared payload.
        backend.child.kill().unwrap();
        backend.child.wait().unwrap();
        assert_eq!(fixture.read(STARTED), [1]);
        check(&fixture, upload, N);
        let mut restarted = Backend::start(&fixture.0);
        let snapshot = restarted.ok(json!({"command":"bandwidth_read"}));
        let key = if upload { "up_bytes" } else { "down_bytes" };
        assert_eq!(snapshot[key], N);
        restarted.failure(json!({"command":"bandwidth_hold","bytes":1,"upload":upload}));
        check(&fixture, upload, N);
        restarted.stop();
    }
}

#[test]
fn duplicate_entry_and_normal_finish_cannot_charge_twice() {
    for upload in [true, false] {
        let (fixture, mut backend) = setup(upload);
        backend.ok(start(upload, "current"));
        assert_eq!(backend.failure(start(upload, "current")), "Already accounted");
        backend.ok(json!({"command":"bandwidth_commit"}));
        backend.stop();
        check(&fixture, upload, N);
        assert_eq!(fixture.read(STARTED), [1]);
    }
}

#[test]
fn no_first_byte_without_lease_or_durable_quota() {
    for upload in [true, false] {
        for lease in ["missing", "revoked", "expired_after_debit", "disk_error"] {
            let (fixture, mut backend) = setup(upload);
            let persistence = lease == "disk_error";
            if persistence {
                let path = fixture.path("bandwidth.json");
                std::fs::remove_file(&path).unwrap();
                std::fs::create_dir(&path).unwrap();
            }
            backend.failure(start(upload, if persistence { "current" } else { lease }));
            backend.stop();
            assert!(!fixture.path(STARTED).exists());
            if !persistence {
                let charged = if lease == "expired_after_debit" { N } else { 0 };
                check(&fixture, upload, charged);
            }
        }
    }
}
