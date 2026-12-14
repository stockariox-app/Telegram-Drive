"""Windows-only discovery client. No start, restart, HTTP, session or file writes."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from live_catalog import _dll, _regular
from videos_stdio import unique

FIELDS = {"discovered", "owner_only", "queue_empty", "history_empty",
          "local_slots_clear", "approved", "can_send", "can_remove"}


def require(value):
    if not value:
        raise ValueError


def approved(k):
    # Provision separately after reviewing B's executable. Never learn a pin
    # from the running process, server, MCP request or an environment variable.
    pin = Path(__file__).with_name("reviewed-image.sha256")
    require(64 <= _regular(k, pin).st_size <= 66)
    value = pin.read_bytes().strip()
    require(re.fullmatch(rb"[0-9a-f]{64}", value))
    return value


def _process(k, pin):
    class Entry(c.Structure):
        _fields_ = [("size", w.DWORD), ("uses", w.DWORD), ("pid", w.DWORD),
                    ("heap", c.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                    ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                    ("exe", w.WCHAR * 260)]
    k.CreateToolhelp32Snapshot.restype = w.HANDLE
    snap = w.HANDLE(k.CreateToolhelp32Snapshot(2, 0))
    require(snap.value not in (None, w.HANDLE(-1).value))
    found = []
    try:
        e = Entry()
        e.size = c.sizeof(Entry)
        require(k.Process32FirstW(snap, c.byref(e)))
        while True:
            if e.exe.lower() == "app.exe":
                found.append(int(e.pid))
            if not k.Process32NextW(snap, c.byref(e)):
                require(c.get_last_error() == 18)
                break
    finally:
        k.CloseHandle(snap)
    pid, = found
    k.OpenProcess.restype = w.HANDLE
    proc = w.HANDLE(k.OpenProcess(0x101000, False, pid))
    require(proc.value)
    try:
        path = c.create_unicode_buffer(32768)
        length = w.DWORD(len(path))
        require(k.QueryFullProcessImageNameW(proc, 0, path, c.byref(length)))
        image = Path(path.value)
        require(image == Path.home() / "AppData" / "Local" / "Telegram Drive" / "app.exe")
        meta = _regular(k, image)
        require(meta.st_size < 512 * 1024**2)
        with image.open("rb") as binary:
            require(os.fstat(binary.fileno()).st_ino == meta.st_ino)
            require(hmac.compare_digest(hashlib.file_digest(binary, "sha256").hexdigest().encode(), pin))
        require(k.WaitForSingleObject(proc, 0) == 258)
        return proc, pid
    except BaseException:
        k.CloseHandle(proc)
        raise


def private_read(role, nonce):
    require(role in ("sender", "reader") and len(nonce) == 32 and any(nonce))
    k = _dll("kernel32")
    proc, pid = _process(k, approved(k))
    try:
        k.CreateFileW.restype = w.HANDLE
        name = rf"\\.\pipe\td460-discovery-{pid}"
        # SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, never impersonation.
        pipe = w.HANDLE(k.CreateFileW(name, 0xc0000000, 0, None, 3, 0x110000, None))
        require(pipe.value not in (None, w.HANDLE(-1).value))
        try:
            owner = w.DWORD()
            require(k.GetNamedPipeServerProcessId(pipe, c.byref(owner)) and owner.value == pid)
            require(k.WaitForSingleObject(proc, 0) == 258)
            frame = (b"TDQ1A" if role == "sender" else b"TDQ1B") + nonce
            size = w.DWORD()
            require(k.WriteFile(pipe, frame, len(frame), c.byref(size), None) and size.value == len(frame))
            buf = c.create_string_buffer(2048)
            raw = bytearray()
            while not raw.endswith(b"\n"):
                require(len(raw) < len(buf))
                require(k.ReadFile(pipe, buf, len(buf)-len(raw), c.byref(size), None) and size.value)
                raw.extend(buf.raw[:size.value])
            data = json.loads(raw, object_pairs_hook=unique)
            require(set(data) == FIELDS | {"role", "v", "scope_commitment"})
            require(data["role"] == role and type(data["v"]) is int and data["v"] == 1)
            require(re.fullmatch("[0-9a-f]{64}", data["scope_commitment"]))
            require(all(type(data[x]) is bool for x in FIELDS))
            require(data["owner_only"] and data["discovered"])
            require(not any(data[x] for x in ("approved", "can_send", "can_remove")))
            require(k.WaitForSingleObject(proc, 0) == 258)
            require(k.WriteFile(pipe, b"\x01", 1, c.byref(size), None) and size.value == 1)
            return data
        finally:
            k.CloseHandle(pipe)
    finally:
        k.CloseHandle(proc)


def probe(role):
    blocked = dict(native_connected=False, approved=False, hosts_matched=False)
    try:
        approved(_dll("kernel32"))
    except Exception:
        return dict(blocked, reason="verified_build_required")
    try:
        p = subprocess.run([sys.executable, "-I", "-B", "-S", str(Path(__file__)), role],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=39,
                           check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        result = json.loads(p.stdout)
        require(set(result) == FIELDS and all(type(x) is bool for x in result.values()))
        return dict(result, native_connected=True, hosts_matched=False)
    except Exception:
        return dict(blocked, reason="native_scope_unavailable")


if __name__ == "__main__":
    try:
        role, = sys.argv[1:]
        status = private_read(role, secrets.token_bytes(32))
        print(json.dumps({k: status[k] for k in FIELDS}))
    except Exception:
        raise SystemExit(2) from None
