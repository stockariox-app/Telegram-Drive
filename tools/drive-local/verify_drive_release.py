"""Check a Windows candidate against the independently reviewed release hash.
No binary execution. Edits are limited to --pin-installed after both checks.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import struct
import sys

if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and os.name == "nt"):
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from live_catalog import _dll, _regular, _version, _require
from videos_stdio import unique

BASELINE = "b662447f3af233867aef0c91476f3cc05899210bb031a1a9337e80e431ed8111"


# Known non-distributable debug build without embedded frontend (B).
DEV_6CAEA42 = "550ee573be970897c6b7abd37c7c79c4631ceeeb954f52ff1a28b8fe4a1c6f6a"


def check_file(path, digest):
    k = _dll("kernel32")
    before = _regular(k, path)
    _require(1024**2 < before.st_size < 512 * 1024**2)
    _version(path)
    with path.open("rb") as f:
        _require(os.path.samestat(before, os.fstat(f.fileno())))
        _require(f.read(2) == b"MZ")
        f.seek(60)
        offset, = struct.unpack("<I", f.read(4))
        _require(64 <= offset <= before.st_size - 256)
        f.seek(offset)
        _require(f.read(6) == b"PE\x00\x00\x64\x86")
        f.seek(0)
        _require(hmac.compare_digest(hashlib.file_digest(f, "sha256").hexdigest(), digest))
    after = _regular(k, path)
    _require(os.path.samestat(before, after) and before.st_mtime_ns == after.st_mtime_ns
             and before.st_size == after.st_size)


def quota(home):
    path = home / "AppData" / "Roaming" / "com.cameronamer.telegramdrive" / "bandwidth.json"
    k = _dll("kernel32")
    info = _regular(k, path)
    _require(0 < info.st_size <= 2**20)
    with path.open("rb") as f:
        raw = f.read(2**20 + 1)
    _require(len(raw) == info.st_size and os.path.samestat(info, _regular(k, path)))
    obj = json.loads(raw, object_pairs_hook=unique)
    _require(obj["period"] == "weekly")
    fields = ("limit_bytes", "up_bytes", "down_bytes")
    _require(all(type(obj[k]) is int and 0 <= obj[k] < 2**63 for k in fields))
    return {k: obj[k] for k in fields}


def run():
    home = Path.home()
    _require(home.drive.upper() == "C:" and home.is_absolute())
    exe = home / "AppData" / "Local" / "Telegram Drive" / "app.exe"
    status = quota(home)
    status["weekly_1024"] = status["limit_bytes"] == 1024**4
    if sys.argv[1:] == ["--baseline"]:
        check_file(exe, BASELINE)
        return dict(status, original_matches=True)
    action, expected = sys.argv[1:]
    _require(action in ("--candidate", "--pin-installed"))
    if expected.lower() == DEV_6CAEA42:
        print('{"verified":false,"status":"development_artifact_blocked"}')
        raise SystemExit(2)
    _require(re.fullmatch("[a-f0-9]{64}", expected) and expected != BASELINE)
    folder = home / "td-drive-release"
    check_file(folder / "app.exe", expected)
    if action == "--candidate":
        check_file(exe, BASELINE)
        return dict(status, original_matches=True, candidate_matches=True, deployment=False)
    # This command is separate from installation and cannot approve its input
    # from an untrusted manifest. Only run with an out-of-band reviewed hash.
    _require(status["weekly_1024"])
    check_file(folder / "previous" / "app.exe", BASELINE)
    check_file(exe, expected)
    package = home / "td-drive-live-6caea42"
    k = _dll("kernel32")
    _regular(k, package / "native_link.py")
    _regular(k, Path(__file__).with_name("pair_scope.py"))
    pins = {package / "reviewed-image.sha256", Path(__file__).with_name("reviewed-image.sha256")}
    for pin in pins:
        try:
            info = _regular(k, pin)
        except FileNotFoundError:
            continue
        _require(64 <= info.st_size <= 66 and pin.read_text("ascii").strip() == expected)
    for pin in pins:
        try:
            with pin.open("xb") as f:
                f.write(expected.encode("ascii"))
                f.flush()
                os.fsync(f.fileno())
        except FileExistsError:
            pass
        _require(64 <= _regular(k, pin).st_size <= 66 and pin.read_text("ascii").strip() == expected)
    return dict(status, installed_matches=True, rollback_matches=True, pin_matches=True)


if __name__ == "__main__":
    try:
        print(json.dumps(run()))
    except Exception:
        print('{"verified":false,"status":"review_required"}')
        raise SystemExit(2) from None
