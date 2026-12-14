"""Subprocess E2E. No real paths, files, accounts, sessions or network targets."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ADAPTER = HERE / "videos_stdio.py"
CMD = [sys.executable, "-I", "-B"]
NAME = "td_video_plan"
ARGS = dict(version=1, request_id="a"*32, operation=NAME, batch="VIDEOS-01",
            scope="local-bound", dry_run=True, item="V01")


def rpc(method, **params):
    return dict(jsonrpc="2.0", id=1, method=method, params=params)


def call(args, name=NAME):
    return rpc("tools/call", name=name, arguments=args)


def exchange(mode, calls):
    if mode in ("default", "fixture"):
        cmd = CMD + [str(ADAPTER)] + (["--fixture"] if mode == "fixture" else [])
    else:
        cmd = CMD + [__file__, mode]
    messages = [rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                    clientInfo={"name":"test","version":"1"}),
                {"jsonrpc":"2.0","method":"notifications/initialized"},
                rpc("tools/list"), *calls]
    lines = []
    for i, message in enumerate(messages):
        if isinstance(message, str):
            lines.append(message)
        else:
            if "id" in message:
                message["id"] = i
            lines.append(json.dumps(message))
    proc = subprocess.run(cmd, input="\n".join(lines)+"\n", text=True, capture_output=True,
                          cwd=HERE, timeout=8, check=True)
    assert not proc.stderr
    assert all(x not in proc.stdout for x in ("example-account","example-folder","forbidden-value"))
    answers = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(answers) == len(calls)+2
    assert answers[0]["result"]["protocolVersion"] == "2025-06-18"
    return answers[1:]


def unpack(answer):
    result = json.loads(answer["result"]["content"][0]["text"])
    assert result["fixture"] and result["dry_run"] and not result["can_execute"]
    assert not result["cleanup_authorized"] and result["bytes_transferred"] == 0
    return result


def run():
    listing, denied = exchange("default", [call(ARGS)])
    assert listing["result"]["tools"] == [] and denied["error"]["code"] == -32001
    for case in ("expired","revoked","account","batch","folder","client","user","process","revision"):
        assert all(a["error"]["code"] == -32001 for a in exchange(case,[call(ARGS)]))
    for mode in ("expire_after_plan","switch_after_plan"):
        listing, first, denied, again = exchange(mode,[call(ARGS),call(ARGS),call(ARGS)])
        assert unpack(first)["item"]=="V01"
        assert all(a["error"]["code"]==-32001 for a in (denied,again))
    print("OK disabled, expired, revoked, 7 binding changes and 2 post-plan replay denials")
    status = dict(ARGS, operation="td_video_status", request_id="b"*32)
    del status["item"]
    bad = [call(dict(ARGS, **change)) for change in (
        {"batch":"other"}, {"account":"forbidden-value"}, {"scope":"foreign"},
        {"dry_run":False}, {"dry_run":1}, {"item":"V06"}, {"version":True},
        {"path":"forbidden-value"}, {"request_id":"bad"}, {"item":"V02"},
        {"folder":"other"}, {"operation":"td_video_status"})]
    for action in ("td_upload","td_download","td_delete","td_move","td_copy","td_rename"):
        bad.append(call(dict(ARGS,operation=action),action))
    bad += [call(dict(status,item="V02"),"td_video_status"),
            call({k:v for k,v in ARGS.items() if k!="item"}),
            rpc("tools/call",name=NAME,arguments=ARGS,extra=1),
            json.dumps(call(ARGS)).replace('"dry_run": true','"dry_run": false, "dry_run": true')]
    listing, plan, replay, summary, blocked, *fail = exchange("fixture",[
        call(ARGS), call(ARGS), call(status,"td_video_status"),
        call(dict(ARGS,item="V05",request_id="c"*32)), *bad])
    assert {t["name"] for t in listing["result"]["tools"]} == {NAME,"td_video_status"}
    assert unpack(plan)==unpack(replay) and unpack(plan)["margin_bytes"]==438
    assert unpack(summary)["count"]==5
    assert "insufficient_space" in unpack(blocked)["blockers"]
    assert len(fail)==len(bad) and all(r["error"]["code"]==-32602 for r in fail)
    print("OK status, plan, replay, insufficient space and",len(fail),"rejections")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit(2)
    if len(sys.argv)==1:
        run()
    else:
        # Only the test process can inject a changed binding; no RPC mutates it.
        sys.path.insert(0,str(HERE))
        import videos_stdio as adapter
        case=sys.argv[1]
        session=adapter.FixtureSession()
        if case in ("expire_after_plan","switch_after_plan"):
            original=session.query
            def change_after_reply(name,args):
                result=original(name,args)
                if case=="expire_after_plan":
                    session.expires=session.started
                else:
                    session.current=replace(session.current,account="other")
                return result
            session.query=change_after_reply
        elif case=="expired":
            session.expires=session.started
        elif case=="revoked":
            session.revoked=True
        else:
            session.current=replace(session.current, **{case:"other"})
        raise SystemExit(adapter.serve(session))
