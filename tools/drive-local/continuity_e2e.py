"""MCP client journeys with synthetic Windows observations in a child process."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if sys.argv[1:2] == ["child"]:
    sys.path.insert(0, str(HERE))
    import continuity as app

    def observe():
        if sys.argv[2] == "unknown":
            raise OSError("private-observation")
        if sys.argv[2] in ("stopped", "no_service"):
            return dict(free_bytes=8 * 1024**3, uptime_seconds=80, t_present=True,
                        webclient_running=False if sys.argv[2] == "stopped" else None)
        return dict(free_bytes=14 * 1024**3, uptime_seconds=90,
                    t_present=sys.argv[2] != "missing", webclient_running=True)

    app.observe = observe
    raise SystemExit(app.main())


def journey(scenario):
    messages = []

    def send(method, **params):
        msg = dict(jsonrpc="2.0", method=method, params=params)
        if not method.startswith("notifications/"):
            msg["id"] = len(messages)
        messages.append(json.dumps(msg))
        return len(messages) - 1

    def call(name, **args):
        return send("tools/call", name=name, arguments=args, _meta={"x": "private-meta"})

    status, plan = "td_startup_status", "td_folder_plan"
    send("initialize", protocolVersion="2025-06-18")
    send("notifications/initialized")
    listing = send("tools/list", _meta={})
    probe = call(status)
    sample = [42, 2_000_000_000, 2_000_000_001, 10 * 1024**3, 42]
    batch = call(plan, sizes=sample)
    boundary = call(plan, sizes=[2 * 1024**3])
    reader = call(plan, sizes=[4 * 1024**3])
    denied = [call(plan, sizes=x) for x in ([], [False], [0], [-1], [1.0], ["1"],
                                             [1] * 6, [128 * 1_900_000_000 + 1])]
    denied += [call(status, path="private-path"), call("td_video_inventory", ref="V01"),
               call(plan, sizes=[1], delete=True), call("td_copy"), call(plan, sizes=[1], _meta={})]
    proc = subprocess.run([sys.executable, "-I", "-B", "-S", __file__, "child", scenario],
                          input="\n".join(messages) + "\n", capture_output=True,
                          text=True, timeout=10, check=False)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    assert not proc.stderr and "private-" not in proc.stdout
    out = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines())}
    assert len(out) == len(messages) - 1
    tools = out[listing]["result"]["tools"]
    assert {t["name"] for t in tools} == {status, plan}
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert all("error" in out[i] for i in denied)

    def read(i):
        data = json.loads(out[i]["result"]["content"][0]["text"])
        assert not any(data[k] for k in ("can_execute", "backup_verified", "removal_authorized"))
        return data

    if scenario == "unknown":
        assert all(out[i]["error"]["code"] == -32001 for i in (probe, batch, boundary, reader))
        return
    diag = read(probe)
    assert diag["mount_verified"] is False and diag["startup_verified"] is False
    if scenario in ("stopped", "no_service"):
        warning = "webclient_stopped" if scenario == "stopped" else "webclient_unknown"
        assert diag["warnings"] == [warning, "below_reserve"]
        assert read(batch)["items"][0]["sender_shortfall_bytes"] == 2 * 1024**3 + 84
        return
    assert diag["warnings"] == (["t_missing"] if scenario == "missing" else [])
    result = read(batch)
    assert result["total_bytes"] == sum(sample)
    assert result["ordinary_count"] == 3 and result["multipart_count"] == 2
    assert [i["data_parts"] for i in result["items"]] == [1, 1, 2, 6, 1]
    assert [i["over_folder_limit"] for i in result["items"]] == [False, False, True, True, False]
    assert result["items"][-2]["restore_shortfall_bytes"] == 6 * 1024**3
    assert read(boundary)["items"][0]["sender_shortfall_bytes"] == 0
    assert read(reader)["items"][0]["restore_shortfall_bytes"] == 0
    assert read(reader)["items"][0]["sender_shortfall_bytes"] == 4 * 1024**3


for case in ("present", "missing", "unknown", "stopped", "no_service"):
    journey(case)
    print("OK", case)
