"""Exercise the exact embedded CLI over anonymous pipes with invented fields."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).with_name("v01_stdio.py").read_text(encoding="utf8")
COPY, RESTORE = "copy-v01", "restore-v01"


def frame(op):
    return dict(v=1, reference="V01", operation=op, nonce="a"*32, size=37, budget=50,
                free=12*1024**3, remaining_ms=4000, ready=True, counterpart=True,
                message=0 if op == COPY else 23, document=0 if op == COPY else 123)


def call(op, data):
    raw = data if isinstance(data, bytes) else (json.dumps(data)+"\n").encode()
    return subprocess.run([sys.executable, "-I", "-B", "-S", "-c", SCRIPT, op],
                          input=raw, capture_output=True, timeout=5)


class Contracts(unittest.TestCase):
    def deny(self, op, data):
        result = call(op, data)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b"", b""))

    def test_only_pinned_roles(self):
        for op in (COPY, RESTORE):
            answer = call(op, frame(op))
            self.assertEqual(answer.returncode, 0)
            self.assertEqual(answer.stdout.decode().splitlines(), [op + " " + "a"*32])
            self.assertFalse(answer.stderr)
        self.deny(COPY, frame(RESTORE))
        self.deny(RESTORE, frame(COPY))
        for op in ("upload", "retry", "delete", "move", "exec", "copy-v02"):
            self.deny(op, frame(op))

    def test_ambiguous_or_extra(self):
        raw = json.dumps(frame(COPY)).encode()+b"\n"
        for data in (raw*2, b'{"size":37,' + raw[1:], raw[:-1], b"x"*2049,
                     dict(frame(COPY), path="forbidden"), dict(frame(RESTORE), command="x")):
            self.deny(COPY, data)

    def test_limits(self):
        for op in (COPY, RESTORE):
            for field, bad in dict(size=2_000_000_001, ready=1, counterpart=False,
                                   free=10*1024**3, remaining_ms=0, reference="V02",
                                   nonce="0"*32, budget=36, v=True).items():
                self.deny(op, dict(frame(op), **{field:bad}))
        for key in ("message", "document"):
            self.deny(RESTORE, dict(frame(RESTORE), **{key:0}))
            self.deny(COPY, dict(frame(COPY), **{key:1}))


if __name__ == "__main__":
    unittest.main()
