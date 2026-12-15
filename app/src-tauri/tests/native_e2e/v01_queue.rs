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

fn local_fixture() -> Fixture {
    let temp = std::env::temp_dir();
    assert!(temp.starts_with(r"C:\"));
    for dir in temp.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let info = dir.symlink_metadata().unwrap();
        assert!(info.is_dir() && info.file_attributes() & 0x5c1400 == 0);
    }
    Fixture::new()
}

#[test]
fn terminal_history_must_match_the_durable_owner_snapshot() {
    let fixture = local_fixture();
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

fn retained() -> Value {
    json!({
        "id":"10000000-0000-4000-8000-000000000001", "ownerId":"101",
        "direction":"download", "kind":"download", "status":"completed",
        "downloadOutcome":"saved", "folderId":7, "messageId":8, "collisionPolicy":"skip",
        "filename":"content.bin", "savePath":r"C:\fixture\V01-once\content.bin",
        "progress":100, "transferredBytes":17, "totalBytes":17, "speedBytesPerSec":0,
        "origin":"v01-supervised-reader", "queuePosition":1, "revision":3,
        "createdAt":1, "updatedAt":2
    })
}

fn postflight(driver: &mut Backend, expected: bool) {
    assert_eq!(driver.ok(json!({"command":"v01_queue_saved"})), expected);
}

#[test]
fn retained_reader_must_be_exact_and_block_a_new_start() {
    let fixture = local_fixture();
    let mut driver = Backend::start(&fixture.0);
    postflight(&mut driver, false);
    for (field, mismatch) in [
        ("ownerId", json!("102")),
        ("origin", Value::Null),
        ("folderId", json!(6)),
        ("messageId", json!(9)),
        ("status", json!("failed")),
        ("downloadOutcome", json!("skipped")),
        ("savePath", json!(r"C:\elsewhere\V01-once\content.bin")),
        ("collisionPolicy", json!("replace")),
        ("transferredBytes", json!(16)),
        ("totalBytes", json!(16)),
    ] {
        let mut job = retained();
        job[field] = mismatch;
        record(&mut driver, &job);
        status(&mut driver, false);
        postflight(&mut driver, false);
    }
    record(&mut driver, &retained());
    status(&mut driver, false);
    postflight(&mut driver, true);
    driver.stop();
    let mut reopened = Backend::start(&fixture.0);
    status(&mut reopened, false);
    postflight(&mut reopened, true);
    let mut second = retained();
    second["id"] = json!("10000000-0000-4000-8000-000000000002");
    record(&mut reopened, &second);
    postflight(&mut reopened, false);
    reopened.stop();
    let mut final_read = Backend::start(&fixture.0);
    let rows = final_read.ok(json!({"command":"transfers"}));
    assert_eq!(rows.as_array().unwrap().len(), 2);
    postflight(&mut final_read, false);
    status(&mut final_read, false);
    final_read.stop();
}

#[test]
fn interrupted_reader_survives_restart_without_being_schedulable() {
    let fixture = local_fixture();
    let mut driver = Backend::start(&fixture.0);
    let mut job = retained();
    job["status"] = json!("pending");
    job["downloadOutcome"] = Value::Null;
    job["progress"] = json!(0);
    job["transferredBytes"] = json!(0);
    record(&mut driver, &job);
    driver.child.kill().unwrap();
    driver.child.wait().unwrap();
    let mut restarted = Backend::start(&fixture.0);
    let rows = restarted.ok(json!({"command":"transfers"}));
    assert_eq!(rows.as_array().unwrap().len(), 1);
    assert_eq!(rows[0]["id"], job["id"]);
    assert_eq!(rows[0]["origin"], job["origin"]);
    assert_eq!(rows[0]["status"], "paused");
    postflight(&mut restarted, false);
    status(&mut restarted, false);
    restarted.stop();
}
