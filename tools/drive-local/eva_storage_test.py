"""Windows stdio smoke test. Use --snapshot only on the authorized sender."""
import json
from pathlib import Path
import subprocess
import sys


def run(role, calls):
    messages = [dict(id=1, method="initialize", params=dict(protocolVersion="2025-06-18")),
                dict(method="notifications/initialized"), dict(id=2, method="tools/list")]
    messages.extend(dict(id=i, method="tools/call", params=dict(name=n, arguments=a))
                    for i, (n, a) in enumerate(calls, 3))
    stream = "".join(json.dumps(dict(jsonrpc="2.0", **m))+"\n" for m in messages)
    server = str(Path(__file__).with_name("eva_storage.py"))
    result = subprocess.run([sys.executable, "-I", "-B", server, role], input=stream,
                            capture_output=True, text=True, check=True, timeout=10)
    hello, listing, *answers = map(json.loads, result.stdout.splitlines())
    assert hello["result"]["serverInfo"]["name"] == "td-eva-local"
    assert len(listing["result"]["tools"]) == (3 if role == "sender" else 2)
    assert len(answers) == len(calls)
    return answers


def data(answer):
    value = json.loads(answer["result"]["content"][0]["text"])
    assert not any(value[k] for k in ("can_execute", "backup_verified", "removal_authorized"))
    return value


for role in ("sender", "reader"):
    cases = [("td_local_status", {})]
    cases += [("td_large_plan", {"bytes": n}) for n in
              (2_000_000_000, 2_000_000_001, 10 * 1024**3, 243_200_000_000,
               243_200_000_001, True, -1, 1.5)]
    cases += [("td_video_inventory", {"ref": "V06"}), ("td_upload", {}),
              ("td_delete", {}), ("td_local_status", {"path": "invalid"})]
    if role == "reader":
        cases.append(("td_video_inventory", {"ref": "V01"}))
    results = run(role, cases)
    assert data(results[0])["free_bytes"] > 0
    assert [data(r)["standard_parts"] for r in results[1:5]] == [1, 2, 6, 128]
    assert all("error" in r for r in results[5:])
    print(role, "OK", len(cases))

if sys.argv[1:] == ["--snapshot"]:
    rows = [data(x) for x in run("sender", [("td_video_inventory", {"ref": f"V{i:02}"})
                                            for i in range(1, 6)])]
    assert all(x["snapshot_only"] and x["estimated_margin_bytes"] > 0 for x in rows)
    print("inventory", len(rows), sum(x["bytes"] for x in rows), "free", rows[-1]["free_bytes"])
