"""Separate interpreter. Read the simulated remote only, never the publisher journal."""
import hashlib
import hmac
import json
import sqlite3
import sys
from contract import Blocked, check_space, encode, mac, object_info, require, sha, validate


def read_receipt(request):
    scope, uid, manifest_id, docs, challenge, reader, writer = request["context"]
    require(reader == "fixture-B" and reader != writer, "PROVENANCE")
    key = bytes.fromhex(request["auth"])
    attest = bytes.fromhex(request["attest"])
    checks = 0
    highest = 0

    def gate(action, length, total=0):
        nonlocal checks, highest
        # Controlled fixture instrument. Never probes a physical Windows drive.
        checks += 1
        free = request["free"] if not (request["drop"] and checks == 3) else 0
        highest = max(highest, check_space(free, action, length, total, request["cache"]))

    db = sqlite3.connect("file:remote.db?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")

    def fetch(mid, index, limit):
        gate("manifest" if index is None else "verify", limit)
        row = db.execute("SELECT doc,meta,length(body) FROM objects WHERE scope=? AND id=?",
                         (scope, mid)).fetchone()
        require(row is not None, "MISSING")
        require(row[0] == docs.get(str(mid)) and
                row[1] == encode(object_info(uid, index)), "IDENTITY")
        require(0 < row[2] <= limit, "FORMAT")
        with db.blobopen("objects", "body", mid, readonly=True) as stream:
            while chunk := stream.read(1024):
                yield chunk

    raw = b"".join(fetch(manifest_id, None, 65536))
    expected = mac(key, "tdmp-receipt/v1", [scope, uid, manifest_id, sorted(docs.items()), sha(raw)])
    require(hmac.compare_digest(request["tag"], expected), "AUTH")
    manifest = validate(raw, manifest_id)
    require(manifest["file_uuid"] == uid and len(docs) == len(manifest["parts"])+1, "IDENTITY")
    digest, count = hashlib.sha256(), 0
    for part in manifest["parts"]:
        piece, length = hashlib.sha256(), 0
        for block in fetch(part["message_id"], part["index"], part["plaintext_size"]):
            piece.update(block)
            digest.update(block)
            length += len(block)
        require(length == part["plaintext_size"] and
                hmac.compare_digest(piece.hexdigest(), part["sha256"]), "PART_SHA")
        count += length
    require(count == manifest["total_plaintext_size"] and
            hmac.compare_digest(digest.hexdigest(), manifest["full_sha256"]), "FINAL_SHA")
    gate("commit", 0)
    db.close()
    body = [challenge, reader, scope, uid, manifest_id, sha(raw), digest.hexdigest(),
            count, len(manifest["parts"]), checks, highest]
    return {"body": body, "signature": mac(attest, "reader/v1", body)}


if __name__ == "__main__":
    try:
        print(json.dumps(read_receipt(json.load(sys.stdin))))
    except Blocked as err:
        print(json.dumps({"blocked": str(err)}))
    except Exception:
        print(json.dumps({"blocked": "INVALID"}))
