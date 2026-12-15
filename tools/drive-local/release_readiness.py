"""Windows release checks, strictly read-only. No service or application calls.

Run offline in the reviewed checkout using python -I -B -S release_readiness.py
  --before SHA256
  --after  SHA256 YYYY-MM-DD UP_BYTES DOWN_BYTES
Use independently reviewed release bytes and the same host's before counters.
Exit zero means local checks passed, never authorization to install or transfer.
"""
import ctypes as ct
from ctypes import wintypes as wt
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import stat
import sys


HERE = Path(__file__).absolute().parent
PACKAGE = "td-drive-live-ba1600a"
FILES = ("drive_live.py", "drive_live_e2e.py", "live_catalog.py", "native_link.py",
         "videos_stdio.py", "video_batch.py", "v01_preflight.py", "VIDEOS-01.schema.json",
         "folders.txt")
PIN = "reviewed-image.sha256"


def require(ok):
    if not ok:
        raise ValueError


def bootstrap():
    require(os.name == "nt" and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode and HERE.anchor == "C:\\")
    k = ct.WinDLL("kernel32.dll", winmode=0x800, use_last_error=True)
    require(k.GetDriveTypeW("C:\\") == 3)
    for base in (*reversed(HERE.parents), HERE):
        info = base.lstat()
        require(stat.S_ISDIR(info.st_mode) and not info.st_file_attributes & 0x5c1400)
    # videos_stdio imports its colocated schema. Inspect these paths before import.
    for name in ("live_catalog.py", "videos_stdio.py", "native_link.py",
                 "verify_drive_release.py", "VIDEOS-01.schema.json"):
        info = (HERE / name).lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and not info.st_file_attributes & 0x5c1400 and 0 < info.st_size <= 2**20)
    sys.path.append(str(HERE))
    return k


def fingerprint(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def small(k, path, limit=2**20):
    from live_catalog import _regular
    before = _regular(k, path)
    require(0 < before.st_size <= limit)
    with path.open("rb") as stream:
        require(fingerprint(os.fstat(stream.fileno())) == fingerprint(before))
        data = stream.read(limit + 1)
        require(fingerprint(os.fstat(stream.fileno())) == fingerprint(before))
    require(len(data) == before.st_size and fingerprint(_regular(k, path)) == fingerprint(before))
    return data


def counters(obj, today, previous):
    period = obj["date"]
    require(obj["period"] == "weekly" and period == (today - timedelta(days=today.weekday())).isoformat())
    require(type(obj["limit_bytes"]) is int and obj["limit_bytes"] == 1024**4)
    up, down = obj["up_bytes"], obj["down_bytes"]
    require(all(type(n) is int and 0 <= n < 2**63 for n in (up, down)))
    if previous is not None:
        start, old_up, old_down = previous
        require(start == period and 0 <= old_up <= up and 0 <= old_down <= down)
    return period, up, down


def pin_state(k, package, baseline, expected):
    pair = []
    for directory in (HERE, package):
        path = directory / PIN
        try:
            path.lstat()
        except FileNotFoundError:
            pair.append(None)
            continue
        raw = small(k, path, 66)
        require(re.fullmatch(rb"[0-9a-f]{64}(?:\r?\n)?", raw))
        pair.append(raw[:64].decode("ascii"))
    if pair == [None, None]:
        return "absent"
    if None in pair:
        return "incomplete"
    if pair == [expected, expected]:
        return "candidate"
    if pair == [baseline, baseline]:
        return "previous"
    return "conflict"


def closed(k):
    # Check only the executable name. Never inspect other process paths or arguments.
    class Entry(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("uses", wt.DWORD), ("pid", wt.DWORD),
                    ("heap", ct.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
                    ("parent", wt.DWORD), ("priority", wt.LONG), ("flags", wt.DWORD),
                    ("exe", wt.WCHAR * 260)]
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    snap = wt.HANDLE(k.CreateToolhelp32Snapshot(2, 0))
    require(snap.value not in (None, wt.HANDLE(-1).value))
    try:
        item = Entry()
        item.size = ct.sizeof(item)
        require(k.Process32FirstW(snap, ct.byref(item)))
        while True:
            if item.exe.casefold() == "app.exe":
                return False
            if not k.Process32NextW(snap, ct.byref(item)):
                require(ct.get_last_error() == 18)
                return True
    finally:
        k.CloseHandle(snap)


def check(args, result):
    k = bootstrap()
    from live_catalog import _regular
    from native_link import _process
    from verify_drive_release import BASELINE, DEV_6CAEA42, check_file
    from videos_stdio import unique

    result["status"] = "invalid_request"
    phase, expected, *values = args
    require(re.fullmatch(r"[a-f0-9]{64}", expected) and expected not in (BASELINE, DEV_6CAEA42))
    after = phase == "--after"
    previous = None
    if after:
        start, up, down = values
        require(all(re.fullmatch(r"0|[1-9][0-9]{0,18}", x) for x in (up, down)))
        previous = start, int(up), int(down)
    else:
        require(phase == "--before" and not values)

    home = Path.home()
    require(home.anchor == "C:\\")
    installed = home / "AppData" / "Local" / "Telegram Drive" / "app.exe"
    root = home / "td-drive-release"
    package = home / PACKAGE
    ledger = home / "AppData" / "Roaming" / "com.cameronamer.telegramdrive" / "bandwidth.json"
    require(package != HERE)
    result["status"] = "instance_check_failed"
    was_closed = closed(k)
    result["app_closed"] = was_closed
    verified = {}
    for label, path, digest in (
        ("installed", installed, expected if after else BASELINE),
        ("backup", root / "previous" / "app.exe", BASELINE),
        ("candidate", root / "app.exe", expected),
    ):
        result["status"] = label + "_unverified"
        info = fingerprint(_regular(k, path))
        check_file(path, digest)
        require(info == fingerprint(_regular(k, path)))
        require(info[:2] not in {other[:2] for other in verified.values()})
        verified[path] = info

    result["status"] = "package_mismatch"
    for name in FILES:
        require(small(k, package / name) == small(k, HERE / name))
    _regular(k, HERE / "pair_scope.py")
    result["status"] = "pin_check_failed"
    pins = pin_state(k, package, BASELINE, expected)
    result["pins"] = pins
    result["status"] = "weekly_quota_or_period_changed"
    period, up, down = counters(json.loads(small(k, ledger), object_pairs_hook=unique),
                                date.today(), previous)
    result.update(week=period, up_bytes=up, down_bytes=down)
    result["status"] = "pins_require_review"
    # An old/mixed pin blocks staging. No pin is ever replaced by this script.
    require(pins == ("candidate" if after else "absent"))
    result["status"] = "verified_instance_required" if after else "app_must_be_closed"
    if after:
        require(not was_closed)
        process, _ = _process(k, expected.encode("ascii"))
        k.CloseHandle(process)
    else:
        require(was_closed and closed(k))
    result["status"] = "snapshot_changed"
    for path, info in verified.items():
        require(fingerprint(_regular(k, path)) == info)
    require(pins == pin_state(k, package, BASELINE, expected))
    result.update(local_checks=True, status="local_checks_only")


if __name__ == "__main__":
    result = dict(local_checks=False, status="preflight_unavailable", can_install=False,
                  independent_review_required=True, mount_checked=False)
    try:
        check(sys.argv[1:], result)
    except (Exception, SystemExit):
        pass
    print(json.dumps(result, separators=(",", ":")))
    raise SystemExit(0 if result["local_checks"] else 2)
