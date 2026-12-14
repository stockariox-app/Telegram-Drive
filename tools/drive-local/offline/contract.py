"""Offline TDMP1 subset and conservative, per-action scratch budget."""
import hashlib
import hmac
import json
import re
import uuid

GIB = 1024**3
MIB = 1024**2
MAX_PART = 1_900_000_000
DIGEST = re.compile("[0-9a-f]{64}")


class Blocked(Exception):
    pass


def require(condition, code="FORMAT"):
    if not condition:
        raise Blocked(code)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mac(key, purpose, fields):
    # Typed arrays with fixed positions. No concatenated variable-length fields.
    return hmac.digest(key, encode([purpose, fields]), "sha256").hex()


def pairs(items):
    obj = dict(items)
    require(len(items) == len(obj))
    return obj


def reject(_):
    raise Blocked("FORMAT")


def digits(value):
    require(value.isascii() and value.isdecimal() and len(value) <= 12)
    return int(value)


def validate(raw, manifest_id):
    require(0 < len(raw) <= 65536 and 0 < manifest_id < 2**31)
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_int=digits,
                         parse_constant=reject, parse_float=reject)
        require(type(obj) is dict and set(obj) == {
            "schema", "file_uuid", "original_name", "mime_type", "total_plaintext_size",
            "full_sha256", "part_size", "encrypted", "parts"})
        require(obj["schema"] == "tdmp/v1")
        require(obj["encrypted"] is False, "PROTECTED")
        u = uuid.UUID(obj["file_uuid"])
        require(u.version == 4 and str(u) == obj["file_uuid"])
        name = obj["original_name"]
        require(0 < len(name.encode()) <= 255 and name not in (".", ".."))
        require(not re.search(r"[\x00-\x1f\x7f-\x9f/\\]", name))
        token = r"[a-z0-9!#$%&'*+.^_\x60|~-]+"
        require(len(obj["mime_type"]) <= 255 and re.fullmatch(token + "/" + token, obj["mime_type"]))
        n, size, parts = obj["total_plaintext_size"], obj["part_size"], obj["parts"]
        require(type(n) is int and type(size) is int and 0 < size <= MAX_PART)
        require(type(parts) is list and 2 <= len(parts) <= 128 and (n+size-1)//size == len(parts))
        require(DIGEST.fullmatch(obj["full_sha256"]))
        seen = {manifest_id}
        for i, p in enumerate(parts):
            require(type(p) is dict and set(p) == {
                "index", "message_id", "plaintext_size", "ciphertext_size", "sha256"})
            require(all(type(v) is int for k, v in p.items() if k != "sha256"))
            mid = p["message_id"]
            require(0 < mid < 2**31 and mid not in seen and p["index"] == i)
            require(p["plaintext_size"] == p["ciphertext_size"] == min(n-i*size, size))
            require(DIGEST.fullmatch(p["sha256"]))
            seen.add(mid)
        return obj
    except (TypeError, AttributeError, ValueError, UnicodeError, RecursionError):
        raise Blocked("FORMAT") from None


def object_info(uid, index):
    if index is None:
        return [uid+".tdpart.json", "TDMP1", "application/json"]
    return [f"{uid}.part{index:04}.tdpart", "TDMP1_PART", "application/octet-stream"]


def peak(action, length, total, cache, existing=0):
    """Bound additional bytes. Existing file allocation must already reduce free."""
    require(all(type(x) is int and 0 <= x <= 2**63-1
                for x in (length, total, cache, existing)), "SPACE")
    require(existing <= total and length <= MAX_PART and total <= MAX_PART*128, "SPACE")
    # One writer, one part in scratch, no parallelism. No second whole-file copy.
    # A separate restoration must reserve every byte still to be materialized.
    require(action in ("publish", "manifest", "verify", "restore", "commit"), "SPACE")
    stage = length if action != "commit" else 0
    pending = total-existing if action == "restore" else 0
    return 10*GIB + MIB + 8*MIB + cache + stage + pending


def check_space(free, action, length, total, cache, existing=0):
    minimum = peak(action, length, total, cache, existing)
    require(type(free) is int and minimum <= free <= 2**63-1, "SPACE")
    return minimum
