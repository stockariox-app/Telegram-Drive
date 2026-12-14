"""Fixture-only app driver. Code and working root are supplied by the trusted launcher."""
import subprocess
import sys
import tempfile

def read_frame():
    raw = sys.stdin.buffer.readline(16385)
    check(len(raw) <= 16384 and raw.endswith(b"\n"))
    return json.loads(raw, object_pairs_hook=strict)


def frame(out, obj):
    out.write(canonical(obj)+b"\n")
    out.flush()


def peer(role, key, pid):
    return dict(device=sha(key), process=pid, agent="local-fixture", agent_role=role)


class Grant:
    def __init__(self, plan, ref=None):
        self.plan, self.ref = plan, ref
        self.revoked = False
        self.deadline = time.monotonic() + 15

    def valid(self, role, plan):
        return (not self.revoked and time.monotonic() < self.deadline
                and plan[role]["process"] == os.getpid()
                and plan["account"] == 101 and plan["channel"] == 202
                and plan["owner_only"] is True and plan["class"] == "single"
                and plan["version"] == 1 and plan["reference"] == "V01"
                and plan["until"] <= time.time_ns() + 60_000_000_000)

    def empty(self):
        return self.ref is None

    def reconciled(self, role, plan, ref):
        return self.ref == ref and self.valid(role, plan)


def cli(plan, role, ref):
    operation = "copy-v01" if role == "A" else "restore-v01"
    data = dict(v=1, operation=operation, reference=plan["reference"], nonce=plan["challenge"],
                size=plan["size"], budget=1024, free=12*1024**3, ready=True,
                counterpart=True, remaining_ms=(plan["until"]-time.time_ns())//1_000_000,
                message=ref["message"] if ref else 0, document=ref["document"] if ref else 0)
    check(admit(operation, data, 0) == operation+" "+plan["challenge"])


def reject(fn):
    try:
        fn()
    except (PermissionError, FileExistsError, ValueError):
        return
    raise AssertionError("unexpected acceptance")


def reader():
    b = Device()
    try:
        frame(sys.stdout.buffer, dict(key=b.public.hex(), pid=os.getpid()))
        init = read_frame()
        plan, pinned = init["plan"], bytes.fromhex(init["key"])
        check(plan["B"] == peer("reader", b.public, os.getpid()))
        check(0 < plan["size"] <= 1024 and plan["A"]["process"] == os.getppid())
        check(plan["A"] == peer("sender", pinned, os.getppid()))
        authority = Grant(plan)
        receiver = Endpoint(b, pinned, "B", authority, Path.cwd())
        frame(sys.stdout.buffer, {"ready":b.sign("ready", plan)[1].hex()})
        packet = read_frame()
        offer = (packet["offer"], bytes.fromhex(packet["signature"]))
        # The isolated fixture service is represented by a separate packet.
        obj = read_frame()
        authority.ref = obj["ref"]
        cli(plan, "B", authority.ref)
        def fetch(ref, out):
            check(ref == obj["ref"])
            raw = bytes.fromhex(obj["data"])
            out.write(raw)
            return dict(ref=ref, operation=plan["operation"], source="fixture-stream",
                        size=len(raw), full=True, queue="Completed", outcome="Saved",
                        persisted=True, reconciled=True)
        receipt, signature = receiver.recover(offer, fetch)
        reject(lambda: receiver.recover(offer, fetch))
        frame(sys.stdout.buffer, dict(answer=receipt, signature=signature.hex()))
    finally:
        b.close()


def exercise(root):
    a = Device()
    try:
        work_a, work_b = root/"A", root/"B"
        work_a.mkdir()
        work_b.mkdir()
        args = [sys.executable, "-I", "-B", "-S", "-c", READER_SOURCE]
        with subprocess.Popen(args, cwd=work_b, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, creationflags=0x08000000) as child:
            try:
                def receive():
                    line = child.stdout.readline(16385)
                    check(0 < len(line) <= 16384)
                    return json.loads(line, object_pairs_hook=strict)
                hello = receive()
                check(hello["pid"] == child.pid)
                key = bytes.fromhex(hello["key"])
                payload = secrets.token_bytes(317)
                plan = dict(operation=secrets.token_hex(16), challenge=secrets.token_hex(16),
                            until=time.time_ns()+30_000_000_000, version=1, reference="V01",
                            account=101, channel=202, owner_only=True, size=len(payload),
                            digest=sha(payload), A=peer("sender", a.public, os.getpid()),
                            B=peer("reader", key, child.pid), **{"class":"single"})
                grant = Grant(plan)
                sender = Endpoint(a, key, "A", grant, work_a)
                frame(child.stdin, dict(plan=plan, key=a.public.hex()))
                a.verify(key, "ready", (plan, bytes.fromhex(receive()["ready"])))
                cli(plan, "A", None)
                def once():
                    grant.ref = dict(message=303, document=404)
                    return grant.ref
                offer, signature = sender.publish(once)
                frame(child.stdin, dict(offer=offer, signature=signature.hex()))
                frame(child.stdin, dict(ref=grant.ref, data=payload.hex()))
                answer = receive()
                receipt = answer["answer"], bytes.fromhex(answer["signature"])
                check(child.wait(timeout=4)==0)
                reject(lambda: sender.consume((receipt[0], bytes(64))))
                result = sender.consume(receipt)
                reject(lambda: sender.consume(receipt))
                reject(lambda: Endpoint(a,key,"A",Grant(plan),work_a).publish(once))
                return result
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
    finally:
        a.close()


def trial():
    with tempfile.TemporaryDirectory(dir=Path.cwd(), prefix="relay-fixture-") as d:
        print(json.dumps(exercise(Path(d)),sort_keys=True))
