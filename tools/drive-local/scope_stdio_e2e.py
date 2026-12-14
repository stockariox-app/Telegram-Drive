"""Exercise the actual stdio loops in child processes. No credentials or network."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def child(role, scenario):
    from types import SimpleNamespace
    from unittest.mock import patch
    if scenario == "local":
        import eva_storage as storage
        from videos_stdio import serve
        local = storage.Local(role)
        with patch.object(storage, "os", SimpleNamespace(name="nt")), patch.object(
            storage.shutil, "disk_usage", return_value=SimpleNamespace(free=30 * 1024**3)
        ), patch.object(storage, "inventory", return_value={"V01": 37}):
            return serve(local, local.catalog, "td-eva-local")

    import native_read as native
    from native_adapter import NativeAdapter
    clock = [0]

    class Host:
        inspected = False

        def current(self, binding):
            if self.inspected and scenario == "revoked_after":
                scope.revoke()
            if scenario == "revoked":
                scope.revoke()
            if scenario in ("expired", "late"):
                clock[0] = 2 if scenario == "expired" else 6
            return True

        def inspect_native_scope(self, probe, window):
            window.before_io()
            assert not window.cancelled.is_set()
            self.inspected = True
            print("INSPECT", file=sys.stderr)
            if scenario == "late_reply":
                clock[0] = window.deadline
            b = probe.binding
            if scenario == "revoked_during":
                scope.revoke()
                assert window.cancelled.is_set()
            return dict(probe=dict(binding=dict(role=b.role.value, policy=list(b.policy),
                                                generation=b.generation),
                                   challenge=list(probe.challenge)),
                        private_channel=True, live_owner_matches=True, exact_channel_matches=True,
                        full_audience_visible=scenario != "partial", exact_audience_matches=True)

    with patch.object(native.time, "monotonic", side_effect=lambda: clock[0]):
        binding = native.Binding(native.Role(role), 1, bytes([1] * 32))
        scope = native.Scope(NativeAdapter(Host()), binding, 1 if scenario == "expired" else 30)
        return native.serve_bound(scope)


def exchange(role, scenario):
    meta = {"_meta": {"progressToken": "TEST-PRIVATE", "role": "invalid"}}
    name = "td_local_status" if scenario == "local" else "td_native_scope"
    calls = [("initialize", {"protocolVersion": "2025-06-18"}),
             ("notifications/initialized", {}), ("tools/list", meta),
             ("tools/list", {"_meta": False}), ("tools/list", {"cursor": "invalid"})]
    for tool, args in [(name, {"_meta": {}}), ("move", {}), ("rename", {}),
                       ("delete", {}), ("upload", {}), (name, {})]:
        calls.append(("tools/call", dict(meta, name=tool, arguments=args)))
    if scenario == "local":
        calls.append(("tools/call", dict(meta, name="td_video_inventory", arguments={"ref": "V01"})))
    stream = "".join(json.dumps(dict(jsonrpc="2.0", method=m, params=p,
                                     **({} if i == 1 else {"id": i}))) + "\n"
                     for i, (m, p) in enumerate(calls))
    process = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                              "child", role, scenario], text=True, input=stream, timeout=10,
                             capture_output=True, check=True)
    assert "TEST-PRIVATE" not in process.stdout + process.stderr
    lines = process.stdout.splitlines()
    assert len(lines) == len(calls) - 1
    replies = {x["id"]: x for x in map(json.loads, lines)}
    assert len(replies) == len(calls) - 1
    assert all("error" in replies[i] for i in range(3, 10))
    assert "result" in replies[2]
    if scenario in ("expired", "revoked", "late"):
        assert not process.stderr and "error" in replies[10], "inspection after invalidation"
    elif scenario in ("partial", "late_reply", "revoked_during", "revoked_after"):
        assert process.stderr.splitlines() == ["INSPECT"] and "error" in replies[10]
    else:
        assert "result" in replies[2], "tools/list metadata rejected"
        names = [item["name"] for item in replies[2]["result"]["tools"]]
        expected = [name]
        if scenario == "local":
            expected.append("td_large_plan")
            if role == "sender":
                expected.append("td_video_inventory")
            assert ("error" in replies[11]) == (role == "reader")
        assert names == expected
        answer = json.loads(replies[10]["result"]["content"][0]["text"])
        assert answer["role"] == role
        assert all(answer[k] is False for k in ("can_execute", "backup_verified", "removal_authorized"))
        if scenario == "native":
            assert process.stderr.splitlines() == ["INSPECT"]
            assert answer["production_verified"] is False


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit(2)
    if len(sys.argv) == 4 and sys.argv[1] == "child":
        raise SystemExit(child(*sys.argv[2:]))
    failures = []
    for role in ("sender", "reader"):
        for scenario in ("local", "native", "expired", "late", "revoked", "partial", "late_reply", "revoked_during", "revoked_after"):
            try:
                exchange(role, scenario)
            except (AssertionError, KeyError) as error:
                failures.append((role, scenario, str(error)))
    if failures:
        raise SystemExit(str(failures))
    print("OK 18 stdio journeys, simulated Windows and native provider")
