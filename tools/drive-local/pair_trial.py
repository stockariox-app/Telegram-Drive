"""One-shot Windows role trial. No production imports, enrollment or network."""
import base64
import ctypes as c
import hashlib
import hmac
import os
import msvcrt
import queue
import sys
import threading
import time

DOMAIN = b"TD460/manual-fixture/v2\x00"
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


def fingerprint(transcript, role):
    value = hashlib.sha256(DOMAIN + b"fingerprint/" + role.encode() + transcript).hexdigest()[:16].upper()
    return "-".join(value[i:i+4] for i in range(0,16,4))


def answer(key, transcript, role):
    mac = hmac.digest(key, DOMAIN + b"confirmed/" + role.encode() + transcript, "sha256")
    return base64.b32encode(mac[:10]).decode()


def console_only():
    check_mode = c.WinDLL("kernel32.dll", winmode=0x800).GetConsoleMode
    for stream, fd in ((sys.stdin, 0), (sys.stdout, 1), (sys.stderr, 2)):
        require(stream.fileno() == fd and stream.isatty())
        require(check_mode(Ptr(msvcrt.get_osfhandle(fd)), c.byref(U())) != 0)


def read_line(label, ttl):
    print(label, flush=True)
    q = queue.Queue(1)

    def read():
        try:
            q.put(os.read(0, 256))
        except OSError:
            q.put(b"")

    threading.Thread(target=read, daemon=True).start()
    raw = q.get(timeout=max(0, ttl))
    require(raw.endswith(b"\n") and raw.count(b"\n") == 1)
    return raw.strip().decode("ascii")


def exchange(role, *, lab, scope=None):
    require(role in ("A", "B") and type(lab) is bool)
    other = "B" if role == "A" else "A"
    mode = "LABORATORIO" if lab else "COTEJO LOCAL"
    if scope is not None:
        require(not lab)
        mode = "COTEJO NATIVO"
    wire = str.lower if lab else str.upper
    start = int(time.time())
    end, deadline = start + TTL, time.monotonic() + TTL

    def alive():
        if not lab:
            console_only()
        require(start - 1 <= time.time() < end and time.monotonic() < deadline)

    def ask(label):
        alive()
        value = read_line(label, min(end-time.time(), deadline-time.monotonic()))
        alive()
        return value

    alive()
    with Ephemeral() as device:
        # Different role encodings and transcript domains prevent lab/console crossover.
        own = wire(role).encode()+start.to_bytes(4,"big")+device.point
        print(mode + " | " + ("A EMISOR" if role=="A" else "B LECTOR") +
              (" | 5 min | Sin Telegram." if scope is None else " | 5 min | Solo lectura nativa.") +
              " Ctrl+C cancela.")
        print("FICHA " + role + " " + encode(own))
        remote, until = decode(ask("Pega solo FICHA de "+other+" y pulsa Enter."),
                               wire(other), time.time())
        end = min(end, until)
        deadline = min(deadline, time.monotonic()+end-time.time())
        ordered = (own,remote) if role=="A" else (remote,own)
        transcript = mode.encode() + end.to_bytes(4,"big") + b"".join(ordered)
        key = device.derive(remote[5:])
        try:
            mine = fingerprint(transcript, role)
            expected = fingerprint(transcript, other)
            require(mine != expected)
            alive()
            print("CADUCA UTC " + time.strftime("%H:%M:%S", time.gmtime(end)))
            print("HUELLA " + role + " " + mine)
            print("Compara A emisor con A emisor y B lector con B lector. A y B deben diferir.")
            print("Mira la otra pantalla o usa una llamada independiente con alguien conocido.")
            print("No uses el canal de las fichas para obtener la huella.")
            # Do not display the calculated peer value before the independent entry.
            entered = ask("Escribe la huella de "+other+" vista en la otra pantalla, con guiones.")
            require(hmac.compare_digest(entered.upper(), expected))
            alive()
            print("COTEJO A " + fingerprint(transcript,"A") + " | B " + fingerprint(transcript,"B"))
            if scope is not None:
                # Derive one private challenge. Neither the scope nor the nonce goes to stdio.
                nonce = hmac.digest(key, b"TD460/native-scope/v1\0" + transcript, "sha256")
                commitment = scope(role, nonce)
                require(type(commitment) is bytes and len(commitment) == 32 and any(commitment))
                alive()
                transcript += b"/scope/" + commitment
            print("PRUEBA " + role + " " + answer(key,transcript,role))
            reply = ask("Introduce la prueba de "+other+".")
            require(hmac.compare_digest(reply, answer(key,transcript,other)))
            alive()
            session = hashlib.sha256(DOMAIN+b"session"+transcript).hexdigest()[:12].upper()
            print(mode + " " + role + " | SESION " + session, flush=True)
            print("Sin permisos. Este resultado no acredita presencia ni confirma el otro equipo.")
            if scope is not None:
                print("Coincidencia puntual de cuenta y canal en esta consola. Sin autorizacion de copia.")
            if not lab:
                print("Confirma aparte solo si viste ambas huellas y el mismo codigo de sesion en ambos equipos.")
        finally:
            key[:] = bytes(len(key))


if __name__ == "__main__":
    try:
        require(len(sys.argv)==2 and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
        console_only()
        exchange(sys.argv[1], lab=False)
    except (ValueError, OSError, queue.Empty, KeyboardInterrupt, EOFError):
        print("CERRADO | Sin confirmacion. Sin permisos.",flush=True)
        raise SystemExit(2)
