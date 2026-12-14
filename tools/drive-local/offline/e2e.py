"""Linux only. Exercise the simulator through independent CLI invocations."""
import json
from pathlib import Path
import subprocess
import sys

runner = Path(__file__).with_name("pilot.py")
cases = {
    "normal": "SIMULATED_MATCH",
    "manifest-restart": "SIMULATED_MATCH",
    "restart": "SIMULATED_MATCH",
    "uncertain": "UNCERTAIN",
    "changed": "CONFLICT",
    "manifest": "AUTH",
    "wrong-account": "AUTH",
    "duplicate-key": "FORMAT",
    "reordered": "FORMAT",
    "encrypted": "PROTECTED",
    "missing": "MISSING",
    "corrupt": "PART_SHA",
    "replaced": "IDENTITY",
    "bad-size": "FORMAT",
    "duplicate-id": "FORMAT",
    "wrong-final": "FINAL_SHA",
    "same-reader": "PROVENANCE",
    "replay": "RECEIPT",
    "low-space": "SPACE",
    "space-drop": "SPACE",
    "reader-drop": "SPACE",
    "unknown-cache": "SPACE",
}
for scenario, expected in cases.items():
    result = subprocess.run([sys.executable, "-B", str(runner), scenario],
                            capture_output=True, text=True, timeout=10)
    assert not result.stderr, (scenario, result.stderr)
    row = json.loads(result.stdout)
    assert row["status"] == expected, (scenario, row)
    assert (result.returncode == 0) == (expected == "SIMULATED_MATCH")
    assert not row["realRecovery"] and not row["cleanupAuthorized"]
    if expected == "SIMULATED_MATCH":
        assert row["parts"] == 3 and row["writes"] == 4 and row["bytes"] == 8209
        assert row["sha256Match"] and row["checks"] >= 8
    else:
        assert "sha256Match" not in row
    if scenario in ("uncertain", "changed", "space-drop"):
        assert row["writes"] == 1
    if scenario in ("low-space", "unknown-cache"):
        assert row["writes"] == 0
print(f"PASS multipart CLI: {len(cases)} scenarios")
diag = subprocess.check_output([sys.executable, "-B", str(runner), "eva"], text=True)
checks = json.loads(diag)
assert set(checks) == {"read", "revoked", "expired", "replayed", "tamper", "upload", "path", "unknown", "other-reader"}
assert all(checks.values())
print(f"PASS local diagnostic CLI: {len(checks)} controls")
for case in ("panel", "panel-unknown"):
    html = subprocess.check_output([sys.executable, "-B", str(runner), case], text=True)
    assert all(x in html for x in ("Simulación", "C:", "T:", "1024", "GiB", "transferencia"))
    assert ("Sin dato" in html) == (case == "panel-unknown")
    assert "<script" not in html and "http:" not in html and "https:" not in html and "default-src 'none'" in html
print("PASS panel CLI: matching C/T display and unavailable T")

limits = json.loads(subprocess.check_output([sys.executable, "-B", str(runner), "space"]))
assert limits["known"]["minimumBytes"] == 10*1024**3 + 11*1024**2 + 4096 + 8209
assert limits["known"]["permittedInModel"] and not limits["missingByte"]["permittedInModel"]
assert not limits["unknown"]["permittedInModel"] and not limits["large"]["permittedInModel"]
assert limits["resumed"]["minimumBytes"] == limits["known"]["minimumBytes"] - 4096
print("PASS capacity CLI: exact bound, one byte short, unknown, arithmetic only, resume")
