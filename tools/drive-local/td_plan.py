"""CLI client for the existing synthetic VIDEOS-02 MCP server. Never runs real actions."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import subprocess
import sys

SERVER = Path(__file__).with_name("videos_stdio.py")
STATUS, PLAN = "td_video_status", "td_video_plan"


def execute(argv):
    if argv == ["--fixture", "status"]:
        operation, ref = STATUS, None
    elif (len(argv) == 3 and argv[:2] == ["--fixture", "plan"]
          and argv[2] in ("V01", "V02", "V03", "V04", "V05")):
        operation, ref = PLAN, argv[2]
    else:
        raise ValueError
    args = dict(version=1, request_id=secrets.token_hex(16), operation=operation,
                batch="VIDEOS-01", scope="local-bound", dry_run=True)
    if ref:
        args["item"] = ref
    messages = [
        dict(jsonrpc="2.0", id=1, method="initialize", params=dict(
            protocolVersion="2025-06-18", capabilities={},
            clientInfo=dict(name="td-plan-fixture", version="1"))),
        dict(jsonrpc="2.0", method="notifications/initialized"),
        dict(jsonrpc="2.0", id=2, method="tools/call", params=dict(name=operation, arguments=args)),
    ]
    # No shell, configurable executable, pass-through arguments, profile or real data.
    data = "".join(json.dumps(m)+"\n" for m in messages)
    child = subprocess.run([sys.executable, "-I", "-B", str(SERVER), "--fixture"],
                           input=data, text=True, capture_output=True, timeout=8, check=True,
                           env={k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ})
    hello, answer = map(json.loads, child.stdout.splitlines())
    if (hello["id"] != 1 or hello["result"]["serverInfo"]["name"] != "videos-offline"
            or answer["id"] != 2 or answer["result"].get("isError")):
        raise ValueError
    result = json.loads(answer["result"]["content"][0]["text"])
    if (result["fixture"] is not True or result["dry_run"] is not True
            or result["can_execute"] is not False or result["cleanup_authorized"] is not False
            or result["bytes_transferred"] != 0 or result.get("item") != ref):
        raise ValueError
    digest = hashlib.sha256(json.dumps([args, result], sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    return dict(request=args, result=result, receipt=dict(
        kind="simulation_only", operation_id=args["request_id"], request_result_sha256=digest,
        remote_effect=False, backup_verified=False, removal_authorized=False))


if __name__ == "__main__":
    try:
        print(json.dumps(execute(sys.argv[1:])))
    except (ValueError, OSError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        print('{"error":"disabled_or_invalid_fixture"}', file=sys.stderr)
        sys.exit(2)
