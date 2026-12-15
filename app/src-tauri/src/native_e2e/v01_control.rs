//! Native driver only. No app, account, transfer, session or transport access.
//! Only these synthetic frames can be generated or recognized. Never return
//! the decrypted payload, even when the envelope authenticates successfully.
use super::{decode, encode, Frame, Publication, Window};
use chacha20poly1305::{aead::KeyInit, XChaCha20Poly1305};
use serde_json::{json, Value};

const REJECTED: &str = "Invalid control fixture";

pub(crate) fn run(request: &Value) -> Result<Value, String> {
    let case = request["case"].as_str().ok_or(REJECTED)?;
    let (sender, index, published, restored) = match case {
        "offer" | "other_plan" | "other_key" => (true, 0, false, false),
        "reply" => (false, 0, false, false),
        "next_offer" => (true, 1, false, false),
        "publish" => (true, 1, true, false),
        "restore" => (false, 1, true, true),
        "sender_restore" => (true, 1, true, true),
        "unpublished_restore" => (false, 1, false, true),
        "out_of_rounds" => (true, 90, false, false),
        _ => return Err(REJECTED.into()),
    };
    let key = if case == "other_key" { [0x44; 32] } else { [0x33; 32] };
    let plan = if case == "other_plan" { [0x22; 32] } else { [0x11; 32] };
    let cipher = XChaCha20Poly1305::new_from_slice(&key).map_err(|_| REJECTED)?;
    let frame = Frame {
        window: Window {
            start: 1000,
            end: 60000,
            published: published.then_some(Publication {
                message: 17,
                document: 23,
                signature: [0x55; 64],
            }),
        },
        signature: [0x66; 64],
        restored: restored.then_some([0x77; 64]),
    };
    if request == &json!({"command": "v01_control_encode", "case": case}) {
        let wire = encode(&cipher, plan, sender, index, &frame).map_err(|_| REJECTED)?;
        return Ok(json!({"fixture": true, "wire": wire}));
    }
    let wire = request["wire"].as_str().ok_or(REJECTED)?;
    if wire.len() > 512 || !wire.is_ascii()
        || request != &json!({"command": "v01_control_open", "case": case, "wire": wire})
    {
        return Err(REJECTED.into());
    }
    let got = decode(&cipher, plan, sender, index, wire).map_err(|_| REJECTED)?;
    if got.window != frame.window || got.signature != frame.signature || got.restored != frame.restored {
        return Err(REJECTED.into());
    }
    Ok(json!({"fixture": true, "matched": true}))
}
