"""Process-level TDH2 checks. Synthetic local responder only, no real pipe or app."""
from contextlib import contextmanager, ExitStack
import base64
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import time


def check(value):
    if not value:
        raise SystemExit("Unexpected TDH2 result")


def child(role, fault):
    # No production switches for automation. The child has a fake transport
    # and explicit dummy image, device and signature values for this run only.
    sys.path.append(str(Path(__file__).parent))
    import host_pair as client

    class Fixture:
        pid = 31 if role == "A" else 32
        image = b"i" * 32
        step = 0

        def write(self, frame):
            if self.step == 0:
                check(len(frame) == 37 and frame[:5] == b"TDH2" + role.encode())
                self.nonce = frame[5:]
                check(any(self.nonce))
                now = time.time_ns() // 1_000_000
                issued = now + {"future": 30000, "expired": -181000}.get(fault, 0)
                host = b"h" if role == "A" or fault == "host" else b"j"
                pub = b"p" if role == "A" or fault == "key" else b"q"
                body = struct.pack(">cQI32s32s32s", role.encode(), issued,
                                   self.pid + (fault == "pid"), host * 32,
                                   b"x" * 32 if fault == "pin" else self.image, pub * 32)
                # A placeholder checks frame order and challenge agreement.
                # No real Rust signature verification is exercised here.
                self.own = body + hashlib.sha512(self.nonce + body).digest()
            elif self.step == 2:
                check(len(frame) == 173 and frame[:1] != role.encode())
                if hashlib.sha512(self.nonce + frame[:109]).digest() != frame[109:]:
                    raise ValueError
                ordered = self.own + frame if role == "A" else frame + self.own
                self.result = hashlib.sha256(b"TD460/hosts/v2\0" + self.nonce + ordered).digest()
            else:
                check(self.step == 4 and frame == b"\x01")
            self.step += 1

        def read(self, size):
            self.step += 1
            if self.step == 2:
                check(size == 173)
                if fault == "hang":
                    time.sleep(30)
                return self.own[:-1] if fault == "short" else self.own
            check(self.step == 4 and size == 32)
            return bytes(32) if fault == "commitment" else self.result

    @contextmanager
    def connection(window):
        fixture = Fixture()
        yield fixture
        check(fixture.step == 5)

    client._connection = connection
    client.console_only = lambda: None
    if fault == "hang":
        client._FIRST_WAIT = 0.2
    try:
        client.pair(role)
    except Exception:
        raise SystemExit(2) from None


def token(proc, label):
    for _ in range(6):
        raw = proc.stdout.readline()
        check(raw)
        if raw.startswith(label + " "):
            return raw.split()[-1]
    check(False)


def send(proc, line):
    proc.stdin.write(line + "\n")
    proc.stdin.flush()


def cycle(fault, prior=None):
    with ExitStack() as stack:
        def launch(role):
            cmd = [sys.executable, "-I", "-B", "-S", __file__, "--fixture", role, fault]
            p = stack.enter_context(subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                     stderr=subprocess.PIPE, text=True))

            def close():
                if p.poll() is None:
                    p.stdin.close()
                    p.wait(timeout=5)
            stack.callback(close)
            return p

        a, b = launch("A"), launch("B")
        left, right = token(a, "FICHA A"), token(b, "FICHA B")
        send(a, right)
        send(b, left)

        def rejected():
            check(a.wait(timeout=5) == 2 and not a.stderr.read())
            check("Cotejo local finalizado" not in a.stdout.read())
            return None

        if fault in {"pid", "pin", "future", "expired", "short", "hang"}:
            return rejected()
        one, two = token(a, "OFERTA A"), token(b, "OFERTA B")
        check(len(one) == len(two) == 231)
        if fault in {"role", "malformed", "reuse", "host", "key", "commitment"}:
            send(a, {"role": one, "malformed": two[:-1] + "=", "reuse": prior}.get(fault, two))
            return rejected()
        if fault in {"image", "signature", "old_peer"}:
            changed = bytearray(base64.urlsafe_b64decode(two + "="))
            if fault == "old_peer":
                changed[1:9] = bytes(8)
            else:
                changed[45 if fault == "image" else -1] ^= 1
            send(a, base64.urlsafe_b64encode(changed).decode().rstrip("="))
            return rejected()
        send(a, two)
        send(b, one)
        fp, peer = token(a, "HUELLA A"), token(b, "HUELLA B")
        check(fp != peer)
        if fault == "fingerprint":
            send(a, "SI")
            return rejected()
        send(a, peer)
        send(b, fp)
        proof, reply = token(a, "PRUEBA A"), token(b, "PRUEBA B")
        check(proof != reply)
        if fault == "proof":
            send(a, proof)
            return rejected()
        send(a, reply)
        send(b, proof)
        for p in (a, b):
            check(p.wait(timeout=5) == 0 and not p.stderr.read())
            check("Cotejo local finalizado" in p.stdout.read())
        return two


def run():
    for role in ("A", "B"):
        cmd = [sys.executable, "-I", "-B", "-S", str(Path(__file__).with_name("host_pair.py")), role]
        p = subprocess.run(cmd, input="SI\n", capture_output=True, text=True, timeout=5)
        check(p.returncode == 2 and not p.stderr and "CERRADO" in p.stdout and "FICHA" not in p.stdout)
    prior = cycle("valid")
    failures = ("pid", "pin", "future", "expired", "short", "hang", "role", "malformed",
                "reuse", "host", "key", "commitment", "image", "signature", "old_peer",
                "fingerprint", "proof")
    for failure in failures:
        cycle(failure, prior)
    print(f"TDH2 synthetic A+B OK | {len(failures)} refusals | redirected consoles rejected 2/2")


if len(sys.argv) == 4 and sys.argv[1] == "--fixture" and sys.argv[2] in ("A", "B"):
    child(sys.argv[2], sys.argv[3])
elif len(sys.argv) == 1:
    run()
else:
    raise SystemExit(2)
