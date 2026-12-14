"""Small Linux simulation. No arbitrary inputs, network or real account."""
import contextlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import uuid

from contract import (Blocked, GIB, MIB, check_space, encode, mac, object_info,
                      require, sha, validate)
from diagnostics import demo, panel, capacity

HERE = Path(__file__).resolve().parent
SCOPE = "fixture-owner/fixture-peer/fixture-slot"
MANIFEST = 104
SLICE = 4096


class Simulation:
    def __init__(self, case):
        self.case = case
        self.calls = self.maximum = 0
        self.auth, self.attest = secrets.token_bytes(32), secrets.token_bytes(32)
        self.free = 10*GIB if case == "low-space" else 12*GIB
        self.cache = None if case == "unknown-cache" else 2*MIB
        Path("store").mkdir(mode=0o700)
        self.remote = sqlite3.connect("store/remote.db")
        self.remote.execute("""CREATE TABLE objects(
            id INTEGER PRIMARY KEY, scope TEXT, doc TEXT UNIQUE, meta BLOB, body BLOB)""")
        self.connect()
        self.journal.executescript("""
            CREATE TABLE seals(scope TEXT PRIMARY KEY, uid TEXT, tag TEXT);
            CREATE TABLE runs(scope TEXT PRIMARY KEY, digest TEXT, uid TEXT);
            CREATE TABLE intents(scope TEXT, mid INTEGER, digest TEXT, doc TEXT, state TEXT,
                PRIMARY KEY(scope,mid));
        """)

    def connect(self):
        self.journal = sqlite3.connect("ledger.db", isolation_level=None)
        self.journal.execute("PRAGMA synchronous=FULL")

    def gate(self, action, length=0):
        self.calls += 1
        free = 0 if self.case == "space-drop" and self.calls >= 4 else self.free
        self.maximum = max(self.maximum, check_space(free, action, length, 8209, self.cache))

    def send(self, uid, mid, index, data):
        self.gate("manifest" if index is None else "publish", len(data))
        meta = encode(object_info(uid, index))
        fingerprint = sha(meta + data)
        with self.journal:
            self.journal.execute("BEGIN IMMEDIATE")
            prior = self.journal.execute(
                "SELECT digest,doc,state FROM intents WHERE scope=? AND mid=?", (SCOPE, mid)).fetchone()
            if prior:
                require(prior[0] == fingerprint, "CONFLICT")
                doc = prior[1]
            else:
                doc = secrets.token_hex(16)
                self.journal.execute("INSERT INTO intents VALUES(?,?,?,?,?)",
                                     (SCOPE, mid, fingerprint, doc, "UNCERTAIN"))
        if not prior:
            # A unique, durable intent precedes the only possible publication.
            with self.remote:
                self.remote.execute("INSERT INTO objects VALUES(?,?,?,?,?)",
                                    (mid, SCOPE, doc, meta, data))
            if ((self.case in ("restart", "uncertain", "changed") and mid == 101)
                    or (self.case == "manifest-restart" and mid == MANIFEST)):
                raise InterruptedError()
        self.gate("verify", len(data))
        observed = self.remote.execute(
            "SELECT doc,meta,body FROM objects WHERE id=? AND scope=?", (mid, SCOPE)).fetchone()
        if self.case == "uncertain" and mid == 101:
            observed = None  # ambiguous reply followed by a temporary 404
        require(observed is not None, "UNCERTAIN")
        require(observed == (doc, meta, data), "CONFLICT")
        self.journal.execute("UPDATE intents SET state='OBSERVED' WHERE scope=? AND mid=?",
                             (SCOPE, mid))
        return doc

    def publish(self, source):
        self.gate("commit")
        root = sha(source)
        with self.journal:
            self.journal.execute("BEGIN IMMEDIATE")
            self.journal.execute("INSERT OR IGNORE INTO runs VALUES(?,?,?)",
                                 (SCOPE, root, str(uuid.uuid4())))
            original, uid = self.journal.execute("SELECT digest,uid FROM runs WHERE scope=?",
                                                 (SCOPE,)).fetchone()
            require(original == root, "CONFLICT")
        parts, docs = [], {}
        for i, offset in enumerate(range(0, len(source), SLICE)):
            piece = source[offset:offset+SLICE]
            mid = 101+i
            docs[str(mid)] = self.send(uid, mid, i, piece)
            parts.append(dict(index=i, message_id=mid, plaintext_size=len(piece),
                              ciphertext_size=len(piece), sha256=sha(piece)))
        manifest = dict(schema="tdmp/v1", file_uuid=uid, original_name="sample.bin",
                        mime_type="application/octet-stream", total_plaintext_size=len(source),
                        full_sha256=root, part_size=SLICE, encrypted=False, parts=parts)
        raw = encode(manifest)
        validate(raw, MANIFEST)
        docs[str(MANIFEST)] = self.send(uid, MANIFEST, None, raw)
        return uid, docs, raw

    def tag(self, uid, docs, raw):
        return mac(self.auth, "tdmp-receipt/v1", [SCOPE, uid, MANIFEST, sorted(docs.items()), sha(raw)])

    def recover(self):
        source = secrets.token_bytes(8209)
        root = sha(source)
        try:
            bundle = self.publish(source)
        except InterruptedError:
            self.journal.close()
            self.connect()
            if self.case == "changed":
                source = bytes([source[0] ^ 1]) + source[1:]
            bundle = self.publish(source)
        uid, docs, raw = bundle
        require(self.publish(source) == bundle, "CONFLICT")
        del source, bundle
        # Keep the trusted sidecar outside the object store, scoped to this run.
        tag = self.tag(uid, docs, raw)
        self.gate("commit")
        self.journal.execute("INSERT INTO seals VALUES(?,?,?)", (SCOPE, uid, tag))
        tag, = self.journal.execute("SELECT tag FROM seals WHERE scope=? AND uid=?",
                                    (SCOPE, uid)).fetchone()
        case = self.case
        # Faults in the synthetic remote. No real messages or files.
        if case in ("bad-size", "duplicate-id", "manifest", "duplicate-key", "reordered", "wrong-final", "encrypted"):
            obj = json.loads(raw)
            if case == "manifest":
                obj["original_name"] = "changed.bin"
            if case == "bad-size":
                obj["parts"][1]["plaintext_size"] += 1
            if case == "duplicate-id":
                obj["parts"][1]["message_id"] = obj["parts"][0]["message_id"]
            if case == "reordered":
                obj["parts"].reverse()
            if case == "wrong-final":
                obj["full_sha256"] = "0"*64
            if case == "encrypted":
                obj["encrypted"] = True
            raw = encode(obj)
            if case == "duplicate-key":
                raw = b'{"schema":"tdmp/v1",' + raw[1:]
            if case != "manifest":
                tag = self.tag(uid, docs, raw)  # malformed but authentic
            self.remote.execute("UPDATE objects SET body=? WHERE id=?", (raw, MANIFEST))
        if case == "corrupt":
            self.remote.execute("UPDATE objects SET body=zeroblob(4096) WHERE id=102")
        if case == "replaced":
            self.remote.execute("UPDATE objects SET doc='replacement' WHERE id=102")
        if case == "missing":
            self.remote.execute("UPDATE objects SET scope='elsewhere' WHERE id=102")
        scope = SCOPE
        if case == "wrong-account":
            scope = "other/fixture-peer/fixture-slot"
            self.remote.execute("UPDATE objects SET scope=?", (scope,))
        self.remote.commit()
        challenge = secrets.token_hex(32)
        reader = "fixture-A" if case == "same-reader" else "fixture-B"
        request = dict(context=[scope, uid, MANIFEST, docs, challenge, reader, "fixture-A"],
                       auth=self.auth.hex(), attest=self.attest.hex(), tag=tag,
                       free=self.free, cache=self.cache, drop=(case == "reader-drop"))
        receipt = json.loads(subprocess.check_output(
            [sys.executable, "-B", "-E", "-s", str(HERE/"reader.py")],
            cwd="store", env={"LC_ALL": "C.UTF-8"},
            input=encode(request), timeout=5, stderr=subprocess.DEVNULL))
        if "blocked" in receipt:
            raise Blocked(receipt["blocked"])
        self.gate("commit")
        body = receipt["body"]
        if case == "replay":
            challenge = secrets.token_hex(32)
        require(hmac.compare_digest(receipt["signature"], mac(self.attest, "reader/v1", body))
                and body[:9] == [challenge, "fixture-B", SCOPE, uid, MANIFEST, sha(raw),
                                 root, 8209, 3], "RECEIPT")
        self.calls += body[9]
        self.reader_peak = body[10]
        return dict(status="SIMULATED_MATCH", sha256Match=True, parts=3, bytes=8209,
                    readerPeakBytes=self.reader_peak)

    def run(self):
        try:
            result = self.recover()
        except Blocked as err:
            result = dict(status=str(err))
        result.update(realRecovery=False, cleanupAuthorized=False, checks=self.calls,
                      publisherPeakBytes=self.maximum,
                      writes=self.remote.execute("SELECT count(*) FROM objects").fetchone()[0])
        self.journal.close()
        self.remote.close()
        print(json.dumps(result))
        return int(result["status"] != "SIMULATED_MATCH")


if __name__ == "__main__":
    if sys.platform != "linux" or len(sys.argv) != 2:
        sys.exit("Sólo simulación local en Linux")
    case = sys.argv[1]
    if case == "space":
        print(json.dumps(capacity()))
    elif case == "eva":
        print(json.dumps(demo()))
    elif case in ("panel", "panel-unknown"):
        print(panel(case == "panel"))
    elif case not in {
        "normal", "manifest-restart", "restart", "uncertain", "changed", "manifest",
        "wrong-account", "duplicate-key", "reordered", "encrypted", "missing", "corrupt",
        "replaced", "bad-size", "duplicate-id", "wrong-final", "same-reader", "replay",
        "low-space", "space-drop", "reader-drop", "unknown-cache",
    }:
        sys.exit("Escenario no disponible")
    else:
        with tempfile.TemporaryDirectory() as root, contextlib.chdir(root):
            sys.exit(Simulation(case).run())
