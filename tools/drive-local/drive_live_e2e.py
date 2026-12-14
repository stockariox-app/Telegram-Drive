"""Windows E2E using actual stdio. --mounted reads only the public slots and 05 metadata."""
import json
import subprocess
import sys
from pathlib import Path


def check(ok):
    if not ok:
        raise SystemExit("Unexpected MCP response")


def run(role, mounted):
    requests = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/list", "params": {"_meta": {}}}]
    calls = [("td_live_files", {"folder": x}) for x in ("", "..", "14", "00", "05/", 5, None)]
    calls += [("td_live_analysis", {"folder": "05", "extra": 1}),
              ("td_live_scope", {"account": "x"}), ("td_move", {}), ("td_upload", {}),
              ("td_delete", {}), ("td_live_folders", {"path": "x"})]
    if role == "reader":
        calls += [("td_live_videos", {})]
    rejected = len(calls)
    if mounted:
        calls += [("td_live_folders", {}), ("td_live_files", {"folder": "05"}),
                  ("td_live_analysis", {"folder": "05"})]
        if role == "sender":
            calls += [("td_live_videos", {})]
    for i, (name, args) in enumerate(calls, 3):
        requests.append(dict(id=i, method="tools/call",
                             params=dict(name=name, arguments=args, _meta={"progressToken": i})))
    raw = "".join(json.dumps(dict(jsonrpc="2.0", **r))+"\n" for r in requests)
    server = Path(__file__).with_name("drive_live.py")
    proc = subprocess.run([sys.executable, "-I", "-B", "-S", str(server), role],
                          input=raw, capture_output=True, timeout=65, text=True)
    check(proc.returncode == 0 and not proc.stderr)
    frames = [json.loads(line) for line in proc.stdout.splitlines()]
    check([r["id"] for r in frames] == list(range(1, len(calls)+3)))
    check(frames[0]["result"]["serverInfo"]["name"] == "td-drive-live")
    tools = frames[1]["result"]["tools"]
    check(len(tools) == (5 if role == "sender" else 4))
    check(all(t["annotations"]["readOnlyHint"] for t in tools))
    check(all("error" in r for r in frames[2:rejected+2]))
    result = dict(role=role, tools=len(tools), denied=rejected)
    for (op, _), r in zip(calls[rejected:], frames[2+rejected:], strict=True):
        if "error" in r:
            raise SystemExit(f"Unavailable {op}")
        data = json.loads(r["result"]["content"][0]["text"])
        check(data["can_send"] is False and data["can_remove"] is False)
        if op == "td_live_folders":
            check(data["expected_count"] == 13)
            result["slots"] = data["present_count"]
        if op == "td_live_files":
            check(all(set(item) == {"ref", "category", "bytes"} for item in data["files"]))
            result["visible"] = data["count"]
        if op == "td_live_analysis":
            check(result["visible"] == data["count"] and data["same_size_is_proof"] is False)
            result["partial"] = data["partial"]
        if op == "td_live_videos":
            check("error" not in data and data["video_count"] == data["ready_metadata"] + data["pending"])
            result.update({k: data[k] for k in ("video_count", "ready_metadata", "pending", "free_bytes",
                                                 "physical_bytes", "stale_or_unsafe", "gap_bytes")})
            result["plans"] = [{k: v for k, v in p.items() if k != "refs"} for p in data["plans"].values()]
    print(json.dumps(result))


if sys.argv[1:] in (["--mounted", "sender"], ["--mounted", "reader"]):
    run(sys.argv[2], True)
elif len(sys.argv) == 1:
    for selected in ("sender", "reader"):
        run(selected, False)
else:
    raise SystemExit(2)
