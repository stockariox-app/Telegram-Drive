"""One-shot Windows role trial. No production imports, enrollment or network."""
import base64
import ctypes as c
import hashlib
import hmac
import os
import queue
import sys
import threading
import time

DOMAIN = b"TD460/manual-fixture/v1\x00"
TTL = 300
P = 2**256 - 2**224 + 2**192 + 2**96 - 1
B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
U, Ptr = c.c_ulong, c.c_void_p
dll = c.WinDLL("bcrypt.dll", winmode=0x800)


def require(ok):
    if not ok:
        raise ValueError


def checked(rc):
    require(rc == 0)


class Buffer(c.Structure):
    _fields_ = [("length", U), ("kind", U), ("ptr", Ptr)]


class Desc(c.Structure):
    _fields_ = [("version", U), ("count", U), ("buffers", c.POINTER(Buffer))]


class Ephemeral:
    def __init__(self):
        self.alg, self.key = Ptr(), Ptr()

    def __enter__(self):
        try:
            checked(dll.BCryptOpenAlgorithmProvider(c.byref(self.alg), "ECDH_P256", None, 0))
            checked(dll.BCryptGenerateKeyPair(self.alg, c.byref(self.key), 256, 0))
            checked(dll.BCryptFinalizeKeyPair(self.key, 0))
            blob, n = c.create_string_buffer(72), U()
            checked(dll.BCryptExportKey(self.key, None, "ECCPUBLICBLOB", blob, 72, c.byref(n), 0))
            require(n.value == 72 and blob.raw[:8] == b"ECK1\x20\0\0\0")
            self.point = bytes([2 + (blob.raw[-1] & 1)]) + blob.raw[8:40]
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_):
        if self.key.value:
            dll.BCryptDestroyKey(self.key)
        if self.alg.value:
            dll.BCryptCloseAlgorithmProvider(self.alg, 0)

    def derive(self, point):
        require(point != self.point and len(point) == 33 and point[0] in (2, 3))
        x = int.from_bytes(point[1:], "big")
        require(x < P)
        square = (x**3 - 3*x + B) % P
        y = pow(square, (P+1)//4, P)
        require(y*y % P == square)
        if y % 2 != point[0] % 2:
            y = P-y
        blob = b"ECK1\x20\0\0\0" + point[1:] + y.to_bytes(32, "big")
        peer, shared = Ptr(), Ptr()
        key, size = c.create_string_buffer(32), U()
        try:
            checked(dll.BCryptImportKeyPair(self.alg, None, "ECCPUBLICBLOB",
                                            c.byref(peer), blob, len(blob), 0))
            checked(dll.BCryptSecretAgreement(self.key, peer, c.byref(shared), 0))
            name = c.create_unicode_buffer("SHA256")
            param = Buffer(c.sizeof(name), 0, c.cast(name, Ptr))
            params = Desc(0, 1, c.pointer(param))
            checked(dll.BCryptDeriveKey(shared, "HASH", c.byref(params), key, 32, c.byref(size), 0))
            require(size.value == 32)
            return bytearray(key.raw)
        finally:
            c.memset(key, 0, 32)
            if shared.value:
                dll.BCryptDestroySecret(shared)
            if peer.value:
                dll.BCryptDestroyKey(peer)


def encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def decode(text, other, now):
    require(len(text) == 51 and text.isascii())
    raw = base64.b64decode(text+"=", altchars=b"-_", validate=True)
    require(encode(raw) == text and len(raw) == 38 and raw[:1] == other.encode())
    issued = int.from_bytes(raw[1:5], "big")
    require(issued <= now + 15 and now < issued + TTL)
    return raw, issued + TTL


def fingerprint(packet):
    value = hashlib.sha256(DOMAIN + b"fingerprint" + packet).hexdigest()[:16].upper()
    return "-".join(value[i:i+4] for i in range(0,16,4))


def answer(key, transcript, role):
    mac = hmac.digest(key, DOMAIN + b"synthetic-only/" + role.encode() + transcript, "sha256")
    return base64.b32encode(mac[:10]).decode()


def run(role):
    require(role in ("A","B"))
    other = "B" if role == "A" else "A"
    start = int(time.time())
    end, deadline = start + TTL, time.monotonic() + TTL

    def alive():
        require(start - 1 <= time.time() < end and time.monotonic() < deadline)

    def ask(label):
        alive()
        print(label, flush=True)
        q = queue.Queue(1)
        def read():
            try:
                q.put(os.read(sys.stdin.fileno(), 256))
            except OSError:
                q.put(b"")
        threading.Thread(target=read, daemon=True).start()
        raw = q.get(timeout=max(0, min(end-time.time(), deadline-time.monotonic())))
        alive()
        require(raw.endswith(b"\n") and raw.count(b"\n") == 1)
        return raw.strip().decode("ascii")

    with Ephemeral() as device:
        own = role.encode()+start.to_bytes(4,"big")+device.point
        print("ENSAYO LOCAL | " + ("A EMISOR" if role=="A" else "B LECTOR") +
              " | 5 min | Sin Telegram. Ctrl+C cancela.")
        print("FICHA " + role + " " + encode(own))
        print("HUELLA " + role + " " + fingerprint(own))
        remote, until = decode(ask("Pega solo el codigo FICHA de "+other+" y pulsa Enter."), other, time.time())
        end = min(end, until)
        deadline = min(deadline, time.monotonic()+end-time.time())
        ordered = (own,remote) if role=="A" else (remote,own)
        key = device.derive(remote[5:])
        try:
            print("COTEJO A " + fingerprint(ordered[0]) + " | B " + fingerprint(ordered[1]))
            print("CADUCA UTC " + time.strftime("%H:%M:%S",time.gmtime(end)))
            check = ask("Compara las dos huellas en persona o por voz. Solo si coinciden escribe SI.")
            require(check == "SI")
            transcript = b"".join(ordered)
            print("PRUEBA " + role + " " + answer(key,transcript,role))
            reply = ask("Introduce la prueba de "+other+".")
            require(hmac.compare_digest(reply, answer(key,transcript,other)))
            alive()
            print("OK " + role + " | Solo ensayo. Sin acceso a Telegram. Sin permisos persistentes.",flush=True)
        finally:
            key[:] = bytes(len(key))


if __name__ == "__main__":
    try:
        require(len(sys.argv)==2 and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
        run(sys.argv[1])
    except (ValueError, OSError, queue.Empty, KeyboardInterrupt, EOFError):
        print("CERRADO | Sesion no confirmada. Sin permisos.",flush=True)
        raise SystemExit(2)
