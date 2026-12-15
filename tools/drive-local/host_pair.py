"""Single-use TDH2 console client. No registration, Telegram access or file actions."""
import base64
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import hashlib
import hmac
import os
from pathlib import Path
import re
import struct
import sys
import threading
import time

if not (os.name == "nt" and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from native_link import _dll, _process, approved, require
from pair_trial import Ephemeral, answer, console_only, decode, encode, fingerprint, read_line


_OFFER = struct.Struct(">cQI32s32s32s64s")
_DOMAIN = b"TD460/physical/TDH2\0"
_FIRST_WAIT = 50
_ACK_WAIT = 4


class _Window:
    def __init__(self):
        self.start = int(time.time())
        self.end = self.start + 300
        self.deadline = time.monotonic() + 300

    def restrict(self, expiry):
        self.end = min(self.end, expiry)
        self.deadline = min(self.deadline, time.monotonic() + self.end - time.time())
        self.remaining()

    def remaining(self):
        console_only()
        now = time.time()
        left = min(self.end - now, self.deadline - time.monotonic())
        require(now >= self.start - 1 and left > 0)
        return left

    def ask(self, label):
        value = read_line(label, self.remaining())
        self.remaining()
        return value

    @contextmanager
    def bounded(self, seconds):
        # A stalled synchronous Windows pipe must not leave this one-shot CLI
        # holding handles or a pending read. Never terminate the server process.
        limit = min(seconds, self.remaining())
        finish = time.monotonic() + limit
        watchdog = threading.Timer(limit, os._exit, args=(2,))
        watchdog.daemon = True
        watchdog.start()
        try:
            yield
            require(time.monotonic() < finish)
            self.remaining()
        finally:
            watchdog.cancel()


class _Pipe:
    def __init__(self, k, proc, pid, pipe, pin):
        self.k, self.proc, self.pid, self.pipe, self.pin = k, proc, pid, pipe, pin
        self.image = bytes.fromhex(pin.decode("ascii"))

    def check(self):
        owner, pending = w.DWORD(), w.DWORD()
        require(self.k.GetNamedPipeServerProcessId(self.pipe, c.byref(owner)) and owner.value == self.pid)
        require(self.k.WaitForSingleObject(self.proc, 0) == 258)
        require(hmac.compare_digest(approved(self.k), self.pin))
        require(self.k.PeekNamedPipe(self.pipe, None, 0, None, c.byref(pending), None)
                and pending.value == 0)

    def write(self, data):
        self.check()
        n = w.DWORD()
        require(self.k.WriteFile(self.pipe, data, len(data), c.byref(n), None) and n.value == len(data))

    def read(self, length):
        result = bytearray()
        buf, n = c.create_string_buffer(length), w.DWORD()
        while len(result) < length:
            require(self.k.ReadFile(self.pipe, buf, length - len(result), c.byref(n), None) and n.value)
            result.extend(buf.raw[:n.value])
        self.check()
        return bytes(result)


@contextmanager
def _connection(window):
    k = _dll("kernel32")
    proc = pipe = None
    try:
        with window.bounded(15):
            pin = approved(k)
            proc, pid = _process(k, pin)
            k.CreateFileW.restype = w.HANDLE
            name = rf"\\.\pipe\td460-discovery-{pid}"
            # SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, no impersonation.
            pipe = w.HANDLE(k.CreateFileW(name, 0xc0000000, 0, None, 3, 0x110000, None))
            require(pipe.value not in (None, w.HANDLE(-1).value))
        yield _Pipe(k, proc, pid, pipe, pin)
    finally:
        if pipe and pipe.value != w.HANDLE(-1).value:
            k.CloseHandle(pipe)
        if proc:
            k.CloseHandle(proc)


def _decode_offer(value):
    require(re.fullmatch(r"[A-Za-z0-9_-]{231}", value))
    raw = base64.b64decode(value + "=", altchars=b"-_", validate=True)
    require(len(raw) == _OFFER.size and encode(raw) == value)
    return raw


def _validate(raw, role, image, window, local_pid=None):
    label, issued, pid, host, digest, pub, signature = _OFFER.unpack(raw)
    require(label == role.encode("ascii") and pid > 0 and (local_pid is None or pid == local_pid))
    require(hmac.compare_digest(digest, image) and any(host) and any(pub) and any(signature))
    now = time.time_ns() // 1_000_000
    require(issued <= now + 15_000 and now < issued + 180_000)
    window.restrict((issued + 180_000) / 1000)
    return host, pub


def _exchange(role, other, key, hello, window):
    nonce = hmac.digest(key, _DOMAIN + b"nonce/" + hello, "sha256")
    require(any(nonce))
    with _connection(window) as pipe:
        with window.bounded(_FIRST_WAIT):
            pipe.write(b"TDH2" + role.encode("ascii") + nonce)
            own = pipe.read(_OFFER.size)
            host, pub = _validate(own, role, pipe.image, window, pipe.pid)
        print("OFERTA " + role + " " + encode(own))
        remote = _decode_offer(window.ask("Pega la OFERTA publica de " + other + " en una linea."))
        peer_host, peer_pub = _validate(remote, other, pipe.image, window)
        require(host != peer_host and pub != peer_pub)
        ordered = own + remote if role == "A" else remote + own
        expected = hashlib.sha256(b"TD460/hosts/v2\0" + nonce + ordered).digest()
        # The verified application checks the peer signature. Do not report a
        # result for an unsigned, mismatched, late or unacknowledged exchange.
        with window.bounded(_FIRST_WAIT):
            pipe.write(remote)
            confirmed = pipe.read(32)
            require(hmac.compare_digest(confirmed, expected))
        with window.bounded(_ACK_WAIT):
            pipe.write(b"\x01")
    return _DOMAIN + b"pair/" + hello + ordered + confirmed


def pair(role):
    require(role in ("A", "B"))
    console_only()
    other = "B" if role == "A" else "A"
    wire = {"A": "X", "B": "Y"}  # Distinct from the laboratory and older console trials.
    window = _Window()
    with Ephemeral() as device:
        own = wire[role].encode() + window.start.to_bytes(4, "big") + device.point
        print("TDH2 " + ("A EMISOR" if role == "A" else "B LECTOR") +
              " | Solo consulta. No guardar ni publicar codigos. Ctrl+C cancela.")
        print("FICHA " + role + " " + encode(own))
        entry = window.ask("Pega la FICHA publica de " + other + ".")
        remote, end = decode(entry, wire[other], time.time())
        window.restrict(end)
        hello = own + remote if role == "A" else remote + own
        key = device.derive(remote[5:])
        try:
            transcript = _exchange(role, other, key, hello, window)
            mine, expected = fingerprint(transcript, role), fingerprint(transcript, other)
            require(mine != expected)
            window.remaining()
            print("CADUCA UTC " + time.strftime("%H:%M:%S", time.gmtime(window.end)))
            print("HUELLA " + role + " " + mine)
            print("Usa la otra pantalla o una llamada conocida independiente del intercambio.")
            entered = window.ask("Escribe la HUELLA de " + other + " con guiones.")
            require(hmac.compare_digest(entered.upper(), expected))
            window.remaining()
            print("PRUEBA " + role + " " + answer(key, transcript, role))
            proof = window.ask("Introduce la PRUEBA de " + other + ".")
            require(hmac.compare_digest(proof, answer(key, transcript, other)))
            window.remaining()
            print("TDH2 " + role + " | Cotejo local finalizado. Sin permisos.")
            print("Comprobar aparte el resultado de ambos. Sin transferencia ni prueba de restauracion.")
        finally:
            key[:] = bytes(len(key))


if __name__ == "__main__":
    try:
        role, = sys.argv[1:]
        pair(role)
    except (Exception, KeyboardInterrupt):
        print("CERRADO | Sin confirmacion. Sin permisos.", flush=True)
        raise SystemExit(2) from None
