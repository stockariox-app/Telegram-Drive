"""Windows E2E using actual stdio. --mounted reads only the public slots and 05 metadata."""
import json
import runpy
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
    calls += [("td_live_search", {"folder": "05", "category": category})
              for category in ("stream", "../", 1, None)]
    calls += [("td_organize_preview", {"folder": "05", "move": True}),
              ("td_live_metadata", {"ref": "a" * 32}), ("td_live_metadata", {"ref": "../"}),
              ("td_live_metadata", {"ref": "b" * 32, "folder": "05"}),
              ("td_live_search", {"folder": "05", "category": "video", "path": "x"})]
    if role == "reader":
        calls += [("td_live_videos", {})]
    rejected = len(calls)
    if mounted:
        calls += [("td_live_folders", {}), ("td_live_files", {"folder": "05"}),
                  ("td_live_analysis", {"folder": "05"}),
                  ("td_live_search", {"folder": "05", "category": "video"}),
                  ("td_organize_preview", {"folder": "05"})]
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
    check(len(tools) == (8 if role == "sender" else 7))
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
        if op == "td_live_search":
            check(all(item["category"] == "video" for item in data["files"]))
            result["visible_video"] = data["count"]
        if op == "td_organize_preview":
            check(data["preview_only"] and data["approval_required"] and not data["can_move"])
            check("files" not in data and "ref" not in json.dumps(data))
            check(sum(g["count"] for g in data["categories"].values()) == data["count"])
            result["preview"] = data["count"]
        if op == "td_live_videos":
            check("error" not in data and data["video_count"] == data["ready_metadata"] + data["pending"])
            result.update({k: data[k] for k in ("video_count", "ready_metadata", "pending", "free_bytes",
                                                 "physical_bytes", "stale_or_unsafe", "gap_bytes")})
            result["plans"] = [{k: v for k, v in p.items() if k != "refs"} for p in data["plans"].values()]
    print(json.dumps(result))


def child(role):
    # Replace only the OS boundary in this child. No fixture switch on the server.
    sys.path.append(str(Path(__file__).parent))
    import live_catalog as win
    names = {f"{i:02}": f"mock-section-{i}" for i in range(1, 14)}
    scans = 0

    def listing(_, path):
        nonlocal scans
        if path == win._ROOT:
            return [(name, 16, 0, b"") for code, name in names.items() if code != "07"], False
        if path == win._ROOT + names["13"]:
            scans += 1
            # Simulate a changed file on the third visit to this section.
            return [("private-test.mov", 32, 42 if scans <= 2 else 44, b"date"),
                    ("private-test.mp3", 32, 8, b"date")], False
        if path == win._ROOT + names["05"]:
            return [("private-test.pdf", 32, 10, b"date")], True
        if path == win._ROOT + names["01"]:
            return [("private-test.jpg", 32, 21, b"date")], False
        raise ValueError

    win._dll = lambda _: None
    win._owner = lambda _: (9, b"fixture", 1, 2)
    win._mapping = lambda *args: b"fixture"
    win._names = lambda _: names
    win._directory = lambda *args: None
    win._list = listing
    sys.argv = [str(Path(__file__).with_name("drive_live.py")), role]
    runpy.run_path(sys.argv[0], run_name="__main__")


def journey(role, prior):
    cmd = [sys.executable, "-I", "-B", "-S", __file__, "--fixture-child", role]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as proc:
        def rpc(method, params, ident=1):
            req = dict(jsonrpc="2.0", method=method, params=params)
            if ident is not None:
                req["id"] = ident
            proc.stdin.write(json.dumps(req) + "\n")
            proc.stdin.flush()
            if ident is not None:
                return json.loads(proc.stdout.readline())

        serial = 1

        def call(name, args, denied=False):
            nonlocal serial
            serial += 1
            frame = rpc("tools/call", {"name": name, "arguments": args}, serial)
            check(frame["id"] == serial)
            check("private-test" not in str(frame) and "mock-section" not in str(frame))
            if denied:
                check("error" in frame)
                return
            data = json.loads(frame["result"]["content"][0]["text"])
            check(data["role"] == role and not data["can_send"] and not data["can_remove"])
            return data

        rpc("initialize", {"protocolVersion": "2025-06-18"})
        rpc("notifications/initialized", {}, None)
        lookup = call("td_live_search", {"folder": "13", "category": "video"})
        check(lookup["count"] == 1 and lookup["bytes"] == 42)
        ref = lookup["files"][0]["ref"]
        if prior:
            check(prior != ref)
            call("td_live_metadata", {"ref": prior}, denied=True)
        card = call("td_live_metadata", {"ref": ref})
        check(card["metadata_revalidated"] and not card["content_verified"])
        check(card["item"] == lookup["files"][0])
        call("td_live_metadata", {"ref": ref}, denied=True)
        preview = call("td_organize_preview", {"folder": "13"})
        check("ref" not in json.dumps(preview) and not preview["can_move"] and not preview["can_rename"])
        check(preview["categories"]["video"]["suggested_sections"] == ["05", "06", "08"])
        check(preview["categories"]["audio"]["suggested_sections"] == ["09"])
        for folder, category in (("01", "image"), ("05", "document")):
            preview = call("td_organize_preview", {"folder": folder})
            check(preview["categories"][category]["suggested_sections"] == [])
        proc.stdin.close()
        check(proc.wait(timeout=10) == 0 and not proc.stderr.read())
        print(json.dumps(dict(role=role, fixture="stdio", search=True, metadata=True,
                              preview=True, stale_rejected=True, cross_session_rejected=True if prior else None)))
        return ref


if sys.argv[1:] in (["--fixture-child", "sender"], ["--fixture-child", "reader"]):
    child(sys.argv[2])
elif sys.argv[1:] in (["--mounted", "sender"], ["--mounted", "reader"]):
    run(sys.argv[2], True)
elif len(sys.argv) == 1:
    previous = None
    for selected in ("sender", "reader"):
        run(selected, False)
        previous = journey(selected, previous)
else:
    raise SystemExit(2)
