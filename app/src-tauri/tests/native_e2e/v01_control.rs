//! Two independent native driver processes exchange fixed synthetic envelopes.
//! This journey ends at the codec. It cannot admit a grant or send to Telegram.
use super::{Backend, Fixture};
use serde_json::{json, Value};
use std::os::windows::fs::MetadataExt;

fn isolated() -> Fixture {
    let root = std::env::temp_dir();
    assert!(root.starts_with(r"C:\"));
    for dir in root.ancestors().collect::<Vec<_>>().into_iter().rev() {
        let meta = dir.symlink_metadata().unwrap();
        assert!(meta.is_dir() && meta.file_attributes() & 0x5c1400 == 0);
    }
    Fixture::new()
}

fn envelope(driver: &mut Backend, case: &str) -> String {
    let reply = driver.ok(json!({"command": "v01_control_encode", "case": case}));
    assert_eq!(reply["fixture"], true);
    let text = reply["wire"].as_str().unwrap();
    assert!(text.is_ascii() && text.starts_with("TD4.") && text.len() == 375);
    text.to_owned()
}

fn opening(case: &str, text: &str) -> Value {
    json!({"command": "v01_control_open", "case": case, "wire": text})
}

fn receive(driver: &mut Backend, case: &str, text: &str) {
    assert_eq!(
        driver.ok(opening(case, text)),
        json!({"fixture": true, "matched": true})
    );
}

#[test]
fn paired_envelopes_bind_both_roles_round_and_operation_across_native_processes() {
    let a = isolated();
    let b = isolated();
    let mut sender = Backend::start(&a.0);
    let mut reader = Backend::start(&b.0);
    assert_ne!(sender.child.id(), reader.child.id());
    for case in ["sender_restore", "unpublished_restore", "out_of_rounds", "unknown"] {
        sender.failure(json!({"command": "v01_control_encode", "case": case}));
    }
    sender.failure(json!({"command": "v01_control_encode", "case": "offer", "key": 0}));
    let offer = envelope(&mut sender, "offer");
    let fresh = envelope(&mut sender, "offer");
    assert!(offer != fresh, "nonce reuse across two independently sealed offers");
    receive(&mut reader, "offer", &offer);
    let reply = envelope(&mut reader, "reply");
    receive(&mut sender, "reply", &reply);

    for wrong in ["reply", "other_plan", "other_key", "out_of_rounds"] {
        reader.failure(opening(wrong, &offer));
    }
    let mut extra = opening("offer", &offer);
    extra["operation"] = json!(1);
    reader.failure(extra);
    reader.failure(opening("offer", &offer[..374]));
    reader.failure(opening("offer", &format!("{offer}=")));
    // Corrupt prefix, nonce, ciphertext and tag while retaining valid ASCII.
    for pos in [4, 27, 84, 374] {
        let mut altered = offer.clone().into_bytes();
        altered[pos] = if altered[pos] == b'A' { b'B' } else { b'A' };
        reader.failure(opening("offer", std::str::from_utf8(&altered).unwrap()));
    }
    // Replacing a visible prefix must not transplant a valid encrypted body.
    for (case, label) in [
        ("reply", reply),
        ("next_offer", envelope(&mut sender, "next_offer")),
        ("other_plan", envelope(&mut sender, "other_plan")),
    ] {
        let swapped = format!("{}{}", &label[..27], &offer[27..]);
        reader.failure(opening(case, &swapped));
    }

    // The AEAD has no replay state. The caller supplies the next expected
    // round. A fresh driver can still open the first envelope at its OWN
    // original index with the fixed test key, never as a reply for round 1.
    reader.stop();
    let mut reopened = Backend::start(&b.0);
    receive(&mut reopened, "offer", &offer);
    reopened.failure(opening("next_offer", &offer));
    reopened.failure(opening("next_offer", &fresh));
    let publication = envelope(&mut sender, "publish");
    receive(&mut reopened, "publish", &publication);
    reopened.failure(opening("next_offer", &publication));
    let restored = envelope(&mut reopened, "restore");
    receive(&mut sender, "restore", &restored);
    sender.failure(opening("publish", &restored));
    sender.stop();
    reopened.stop();
    for root in [&a, &b] {
        assert!(!root.path("v01-control.intent").exists());
        assert!(!root.path("v01-reader.consumed").exists());
    }
}
