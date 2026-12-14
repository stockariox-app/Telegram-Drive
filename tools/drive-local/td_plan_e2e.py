"""Process-level tests of the fixed CLI -> MCP bridge, using only invented metadata."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise SystemExit(2)
cli = [sys.executable, "-I", "-B", str(Path(__file__).with_name("td_plan.py"))]
for action in (["status"], ["plan", "V01"], ["plan", "V05"]):
    out = json.loads(subprocess.check_output(cli + ["--fixture"] + action, text=True, timeout=12))
    req, result, receipt = out["request"], out["result"], out["receipt"]
    assert req["request_id"] == receipt["operation_id"]
    assert receipt["kind"] == "simulation_only"
    assert not any(receipt[k] for k in ("remote_effect", "backup_verified", "removal_authorized"))
    assert result["fixture"] and result["dry_run"] and result["bytes_transferred"] == 0
    expected = hashlib.sha256(json.dumps([req, result], sort_keys=True,
                                         separators=(",", ":")).encode()).hexdigest()
    assert receipt["request_result_sha256"] == expected
    if action[0] == "status":
        assert result["count"] == 5
    else:
        assert result["item"] == action[1]
        assert (result["margin_bytes"] < 0) == (action[1] == "V05")
for args in ([], ["status"], ["--fixture","plan","V06"], ["--fixture","plan","V01","--exec"],
             ["--fixture","upload"], ["--fixture","remove"], ["--fixture","plan","../x"]):
    proc = subprocess.run(cli + args, capture_output=True, timeout=12)
    assert proc.returncode == 2 and not proc.stdout
print("OK CLI to original MCP: 3 synthetic receipts, 7 denied inputs, no real operation")
