//! Native integration fixture only. Never available in the ordinary desktop build.
use serde_json::{json, Value};
use std::{path::Path, process::Stdio, time::Duration};
use tokio::io::AsyncWriteExt;

const CLI: &str = include_str!("../../../../tools/drive-local/v01_stdio.py");
const RELAY: &str = include_str!("../../../../tools/drive-local/v01_relay.py");
const FIXTURE: &str = include_str!("../../../../tools/drive-local/v01_fixture.py");

pub(super) async fn run(root: &Path, data: &Path, request: &Value) -> Result<Value, String> {
    if request != &json!({"command":"integration_v01_relay"}) {
        return Err("Fixed V01 fixture only".into());
    }
    let python = option_env!("TD_FIXTURE_PYTHON").ok_or("Fixture interpreter not pinned")?;
    let expected = option_env!("TD_FIXTURE_PYTHON_SHA256").ok_or("Missing fixture pin")?;
    let exe = Path::new(python);
    let denied = || "V01 fixture refused".to_owned();
    if exe.file_name().and_then(|n| n.to_str()) != Some("python.exe") || !data.starts_with(root) {
        return Err(denied());
    }
    let raw = root.to_str().ok_or_else(denied)?;
    let root = Path::new(raw.strip_prefix(r"\\?\").unwrap_or(raw));
    let _profile = crate::v01_host::freeze(root, true).map_err(|_| denied())?;
    let held = crate::v01_host::freeze(exe, false).map_err(|_| denied())?;
    let hash = crate::v01_host::fingerprint(held.last().ok_or_else(denied)?)
        .map_err(|_| denied())?.1;
    let hex: String = hash.iter().map(|b| format!("{b:02x}")).collect();
    if !hex.eq_ignore_ascii_case(expected) { return Err(denied()); }
    let cli = CLI.split_once("if __name__ == \"__main__\":").ok_or_else(denied)?.0;
    let combined = format!("{cli}\n{RELAY}\n{FIXTURE}");
    let reader = serde_json::to_string(&format!("{combined}\nreader()")).map_err(|_| denied())?;
    let script = format!("{combined}\nREADER_SOURCE={reader}\ntrial()\n");
    // No second attempt on this integration profile, even after interruption.
    crate::v01_host::record(&root.join(".v01-relay-intent"), b"fixture-only").map_err(|_| denied())?;
    let result = tokio::time::timeout(Duration::from_secs(20), async {
        let mut child = tokio::process::Command::new(exe)
            .args(["-I","-B","-S","-"]).creation_flags(0x08000000)
            .current_dir(root).env_clear().env("SystemRoot", r"C:\Windows")
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null())
            .kill_on_drop(true).spawn().map_err(|_| denied())?;
        let mut input = child.stdin.take().ok_or_else(denied)?;
        input.write_all(script.as_bytes()).await.map_err(|_| denied())?;
        drop(input);
        child.wait_with_output().await.map_err(|_| denied())
    }).await.map_err(|_| denied())??;
    let response: Value = serde_json::from_slice(&result.stdout).map_err(|_| denied())?;
    if !result.status.success() || response != json!({
        "fixture":true, "matched":true, "production_verified":false, "removal":false
    }) { return Err(denied()); }
    crate::v01_host::record(&root.join(".v01-relay-result"), b"fixture-only:matched")
        .map_err(|_| denied())?;
    Ok(response)
}
