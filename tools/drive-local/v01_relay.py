"""Windows V01 one-use relay. No key export except ephemeral public points."""
import ctypes as c
import hashlib
import json
import os
import secrets
import time
from pathlib import Path

CNG = c.WinDLL("bcrypt.dll")
P = c.c_void_p
U = c.c_ulong
DOMAIN = b"TD/V01/fixture-only/v1\0"


def check(condition):
    if not condition:
        raise PermissionError("denied")


def ok(code):
    check(code == 0)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


class Device:
    def __init__(self):
        self.alg, self.key = P(), P()
        ok(CNG.BCryptOpenAlgorithmProvider(c.byref(self.alg), "ECDSA_P256", None, 0))
        ok(CNG.BCryptGenerateKeyPair(self.alg, c.byref(self.key), 256, 0))
        ok(CNG.BCryptFinalizeKeyPair(self.key, 0))
        point, count = c.create_string_buffer(72), U()
        ok(CNG.BCryptExportKey(self.key, None, "ECCPUBLICBLOB", point, 72, c.byref(count), 0))
        check(count.value == 72)
        self.public = point.raw

    def close(self):
        if self.key.value:
            CNG.BCryptDestroyKey(self.key)
            self.key = P()
        if self.alg.value:
            CNG.BCryptCloseAlgorithmProvider(self.alg, 0)
            self.alg = P()

    def sign(self, kind, body):
        digest = hashlib.sha256(DOMAIN + kind.encode() + b"\0" + canonical(body)).digest()
        sig, count = c.create_string_buffer(64), U()
        ok(CNG.BCryptSignHash(self.key, None, digest, 32, sig, 64, c.byref(count), 0))
        check(count.value == 64)
        return (body, sig.raw)

    def verify(self, pinned, kind, frame):
        body, sig = frame
        check(len(pinned) == 72 and len(sig) == 64 and pinned != self.public)
        peer = P()
        ok(CNG.BCryptImportKeyPair(self.alg, None, "ECCPUBLICBLOB", c.byref(peer), pinned, 72, 0))
        try:
            digest = hashlib.sha256(DOMAIN + kind.encode() + b"\0" + canonical(body)).digest()
            ok(CNG.BCryptVerifySignature(peer, None, digest, 32, sig, 64, 0))
        finally:
            CNG.BCryptDestroyKey(peer)
        return body


def reserve(path, body):
    with path.open("xb") as out:
        out.write(canonical(body))
        out.flush()
        os.fsync(out.fileno())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Endpoint:
    """The app pins both peers and the complete plan before accepting any frame."""
    def __init__(self, device, other, role, authority, root):
        self.device, self.peer, self.role = device, other, role
        self.authority, self.root = authority, root
        self.plan = json.loads(canonical(authority.plan))
        check(role in ("A", "B") and self.plan["class"] == "single")
        inverse = "B" if role == "A" else "A"
        check(sha(device.public) == self.plan[role]["device"])
        check(sha(other) == self.plan[inverse]["device"] and other != device.public)
        check(self.plan["A"]["process"] != self.plan["B"]["process"])
        check(self.plan["A"]["agent_role"] == "sender" and self.plan["B"]["agent_role"] == "reader")
        self.live()

    def live(self):
        check(self.authority.valid(self.role, self.plan) is True)
        check(time.time_ns() < self.plan["until"] and canonical(self.plan) == canonical(self.authority.plan))

    def exact(self, ref):
        check(type(ref) is dict and set(ref) == {"message", "document"})
        check(all(type(v) is int and v > 0 for v in ref.values()))
        check(self.authority.reconciled(self.role, self.plan, ref) is True)

    def publish(self, copy_once):
        check(self.role == "A")
        self.live()
        check(self.authority.empty() is True)
        reserve(self.root/"intent", self.plan)
        self.live()
        check(self.authority.empty() is True)
        ref = copy_once()
        # Persist the observed effect even when the lease expired during I/O.
        reserve(self.root/"observed", ref)
        self.live()
        self.exact(ref)
        offer = dict(plan=self.plan, ref=ref)
        reserve(self.root/"published", offer)
        self.live()
        return self.device.sign("A-to-B", offer)

    def recover(self, offer, fetch):
        check(self.role == "B")
        self.live()
        body = self.device.verify(self.peer, "A-to-B", offer)
        check(set(body) == {"plan", "ref"} and canonical(body["plan"]) == canonical(self.plan))
        self.exact(body["ref"])
        reserve(self.root/"intent", body)
        folder = self.root/"new"
        folder.mkdir()
        target = folder/"payload"
        self.live()
        # Caller owns the exclusive handle. No cached/previous destination accepted.
        with target.open("xb") as out:
            proof = fetch(body["ref"], out)
            out.flush()
            os.fsync(out.fileno())
            before = os.fstat(out.fileno())
        self.live()
        check(canonical(proof) == canonical(dict(ref=body["ref"], operation=self.plan["operation"],
              source="fixture-stream", full=True, queue="Completed", outcome="Saved",
              persisted=True, reconciled=True, size=self.plan["size"])))
        with target.open("rb") as restored:
            def stamp(s):
                return s.st_dev, s.st_ino, s.st_nlink, s.st_size, s.st_mtime_ns
            check(before.st_nlink == 1 and stamp(before) == stamp(os.fstat(restored.fileno())))
            actual = restored.read(self.plan["size"] + 1)
            check(stamp(before) == stamp(os.fstat(restored.fileno())) == stamp(target.lstat()))
        measured = dict(size=len(actual), digest=sha(actual))
        check(measured == dict(size=self.plan["size"], digest=self.plan["digest"]))
        self.exact(body["ref"])
        answer = dict(offer=body, measured=measured, proof=proof)
        reserve(self.root/"measured", answer)
        self.live()
        return self.device.sign("B-to-A", answer)

    def consume(self, receipt):
        check(self.role == "A")
        self.live()
        value = self.device.verify(self.peer, "B-to-A", receipt)
        expected = json.loads((self.root/"published").read_bytes())
        check(canonical(expected["plan"]) == canonical(self.plan))
        self.exact(expected["ref"])
        proof = dict(ref=expected["ref"], operation=self.plan["operation"],
                     source="fixture-stream", full=True, queue="Completed", outcome="Saved",
                     persisted=True, reconciled=True, size=self.plan["size"])
        check(canonical(value) == canonical(dict(offer=expected, proof=proof,
              measured=dict(size=self.plan["size"], digest=self.plan["digest"]))))
        self.live()
        reserve(self.root/"consumed", dict(commitment=sha(canonical(value))))
        self.live()
        return dict(fixture=True, matched=True, production_verified=False, removal=False)
