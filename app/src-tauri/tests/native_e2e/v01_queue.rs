//! Read-only queue classification through the native process and its durable store.
use super::{Backend, Fixture};
use serde_json::{json, Value};
use std::os::windows::fs::MetadataExt;

fn status(driver: &mut Backend, expected: bool) {
    assert_eq!(driver.ok(json!({"command":"v01_queue_history"})), expected);
}

fn record(driver: &mut Backend, job: &Value) {
    driver.ok(json!({"command":"record_transfer_result","job":job}));
}

#[test]
fn terminal_history_must_match_the_durable_owner_snapshot() {
    let temp = std::env::temp_dir();
    assert!(temp.starts_with(r"C:\"));
    for dir in temp.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let info = dir.symlink_metadata().unwrap();
        assert!(info.is_dir() && info.file_attributes() & 0x5c1400 == 0);
    }
    let fixture = Fixture::new();
    let mut driver = Backend::start(&fixture.0);
    status(&mut driver, true);
    let saved = json!({
        "id":"old-reader", "ownerId":"101", "direction":"download", "kind":"download",
        "status":"completed", "downloadOutcome":"saved", "folderId":7, "messageId":8,
        "filename":"sample.bin", "savePath":"sample.bin", "progress":100,
        "transferredBytes":17, "totalBytes":17, "speedBytesPerSec":0,
        "queuePosition":1, "revision":2, "createdAt":1, "updatedAt":2
    });
    record(&mut driver, &saved);
    status(&mut driver, true);
    for (field, changed) in [
        ("ownerId", json!("102")),
        ("status", json!("pending")),
        ("status", json!("cancelled")),
        ("status", json!("failed")),
        ("origin", json!("v01")),
        ("downloadOutcome", json!("skipped")),
        ("transferredBytes", json!(16)),
        ("retryAt", json!(12)),
        ("error", json!("ambiguous")),
        ("messageId", Value::Null),
        ("savePath", json!(r"V01-once\content.bin")),
    ] {
        let mut bad = saved.clone();
        bad[field] = changed;
        record(&mut driver, &bad);
        status(&mut driver, false);
    }
    record(&mut driver, &saved);
    let mut upload = json!({
        "id":"old-sender", "ownerId":"101", "direction":"upload", "kind":"local_upload",
        "status":"completed", "folderId":9, "messageId":10, "publicationRandomId":41,
        "filename":"sample.bin", "path":"sample.bin", "progress":100,
        "transferredBytes":17, "totalBytes":17, "speedBytesPerSec":0,
        "queuePosition":2, "revision":2, "createdAt":1, "updatedAt":2
    });
    record(&mut driver, &upload);
    status(&mut driver, false);
    for (id, document, length) in [(11, 8, 17), (10, 0, 17), (10, -1, 17), (10, 8, 16)] {
        upload["publicationProof"] = json!({"messageId":id,"documentId":document,"storedSize":length});
        record(&mut driver, &upload);
        status(&mut driver, false);
    }
    upload["publicationProof"] = json!({"messageId":10,"documentId":8,"storedSize":17});
    record(&mut driver, &upload);
    status(&mut driver, true);
    upload["publicationRandomId"] = Value::Null;
    record(&mut driver, &upload);
    status(&mut driver, false);
    upload["publicationRandomId"] = json!(41);
    record(&mut driver, &upload);
    status(&mut driver, true);
    // No table reload between the independent edits and the guarded queries.
    // Both status/index disagreement and a conflicting tombstone must block.
    let db = sqlite::open(fixture.path("transfers.db")).unwrap();
    db.execute("UPDATE transfer_jobs SET status='pending' WHERE id='old-reader'").unwrap();
    status(&mut driver, false);
    db.execute("UPDATE transfer_jobs SET status='completed' WHERE id='old-reader'").unwrap();
    status(&mut driver, true);
    db.execute("INSERT INTO transfer_tombstones(id,removed_at) VALUES ('old-reader',1)").unwrap();
    status(&mut driver, false);
    drop(db);
    driver.stop();
}
