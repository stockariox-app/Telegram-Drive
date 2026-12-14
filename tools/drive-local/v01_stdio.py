"""Private stdio admission for a single app-launched operation. No account or path input."""
import json
import os
import sys
import time


def strict(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError
    return obj


def admit(role, value, now):
    if role not in ("copy-v01", "restore-v01"):
        raise ValueError
    if type(value) is not dict or set(value) != {
        "v", "operation", "nonce", "remaining_ms", "size", "budget", "free",
        "ready", "counterpart", "reference", "message", "document",
    }:
        raise ValueError
    for key in ("v", "size", "budget", "free", "remaining_ms", "message", "document"):
        if type(value[key]) is not int or not 0 <= value[key] < 2**63:
            raise ValueError
    nonce = value["nonce"]
    if (type(nonce) is not str or len(nonce) != 32 or not int(nonce, 16)
            or any(c not in "0123456789abcdef" for c in nonce)):
        raise ValueError
    size = value["size"]
    copy = role == "copy-v01"
    if (value["v"] != 1 or value["operation"] != role or value["reference"] != "V01"
            or not 0 < value["remaining_ms"] <= 60_000
            or now >= value["remaining_ms"] or value["ready"] is not True
            or value["counterpart"] is not True or not 0 < size <= 2_000_000_000
            or size > value["budget"] or value["free"] < 10*1024**3 + size*(2 if copy else 1)
            or (copy and (value["message"] or value["document"]))
            or (not copy and not (0 < value["message"] < 2**31 and value["document"] > 0))):
        raise ValueError
    return f"{role} {nonce}"


def main():
    start = time.monotonic()
    if (not sys.flags.isolated or not sys.flags.no_site or not sys.flags.dont_write_bytecode
            or len(sys.argv) != 2 or sys.stdin.isatty() or sys.stdout.isatty()):
        return 2
    try:
        raw = sys.stdin.buffer.read(2049)
        if len(raw) > 2048 or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
            return 2
        value = json.loads(raw.decode("ascii"), object_pairs_hook=strict)
        line = admit(sys.argv[1], value, int((time.monotonic()-start)*1000))
        print(line, flush=True)
        return 0
    except (ValueError, OSError, TypeError, RecursionError):
        return 2


if __name__ == "__main__":
    sys.exit(main())
