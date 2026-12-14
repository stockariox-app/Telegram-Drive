"""Offline tests only, no profile, session, filesystem inventory or network."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from native_read import Binding, Evidence, NAME, Role, Scope, serve_bound

B = Binding(Role.SENDER, 1, b"x"*32)


class Fake:
    valid = True
    def current(self, binding):
        return self.valid

    def inspect(self, request, window=None):
        return Evidence(request, True, True, True, True, True)


class Tests(unittest.TestCase):
    def test_roles(self):
        for role in Role:
            s = Scope(Fake(), replace(B, role=role), 30)
            self.assertEqual(s.query(NAME, {}), dict(role=role.value, policy_matches=True,
                source="candidate_provider", production_verified=False, can_execute=False,
                backup_verified=False, removal_authorized=False))

    def test_denied(self):
        for key in list(Evidence.__annotations__)[1:]:
            for val in (False, None, 1):
                with self.subTest(key=key, val=val):
                    f = Fake()
                    f.inspect = lambda req, window: replace(Fake().inspect(req), **{key:val})
                    s = Scope(f, B, 30)
                    self.assertRaises(PermissionError, s.query, NAME, {})
                    self.assertRaises(PermissionError, s.authorize)

    def test_binding(self):
        for b in (replace(B, generation=2), replace(B, role=Role.READER),
                  replace(B, policy=b"y"*32), replace(B, generation=True)):
            f = Fake()
            f.inspect = lambda req, window: Fake().inspect(replace(req, binding=b))
            self.assertRaises(PermissionError, Scope(f, B, 30).query, NAME, {})

    def test_replay(self):
        f = Fake()
        s = Scope(f, B, 30)
        cache = []
        def once(req, window):
            if not cache:
                cache.append(Fake().inspect(req))
            return cache[0]
        f.inspect = once
        s.query(NAME, {})
        self.assertRaises(PermissionError, s.query, NAME, {})
        self.assertRaises(PermissionError, Scope(f, B, 30).query, NAME, {})

    def test_revocation(self):
        for change in ("during", "before", "generation"):
            f = Fake()
            s = Scope(f, B, 30)
            if change == "before":
                s.revoke()
            def inspect(req, window):
                if change == "during":
                    s.revoke()
                f.valid = change != "generation"
                return Fake().inspect(req)
            f.inspect = inspect
            self.assertRaises(PermissionError, s.query, NAME, {})

    def test_time(self):
        with patch("native_read.time.monotonic", return_value=0) as clock:
            s = Scope(Fake(), B, 30)
            clock.return_value = 30
            self.assertRaises(PermissionError, s.query, NAME, {})

    def test_stdio(self):
        calls = [("initialize", {}), ("notifications/initialized", {}), ("tools/list", {})]
        calls += [("tools/call", dict(name=n, arguments=a)) for n,a in
                  ((NAME, {}), (NAME, {"role":"reader"}), ("upload", {}),
                   ("retry", {}), ("delete", {}), (NAME, {}))]
        stream = "".join(json.dumps(dict(jsonrpc="2.0", method=m, params=p,
                         **({} if i == 1 else {"id":i})))+"\n" for i,(m,p) in enumerate(calls))
        out = subprocess.run([sys.executable,"-I","-B",__file__,"--fake"], input=stream,
                             capture_output=True, text=True, timeout=5, check=True)
        self.assertNotIn("private-marker", out.stdout + out.stderr)
        responses = list(map(json.loads, out.stdout.splitlines()))
        self.assertEqual(len(responses), 8)
        self.assertEqual([t["name"] for t in responses[1]["result"]["tools"]], [NAME])
        self.assertFalse(json.loads(responses[2]["result"]["content"][0]["text"])["production_verified"])
        self.assertTrue(all("error" in r for r in responses[3:]))


if __name__ == "__main__":
    if sys.argv[1:] == ["--fake"]:
        class FailSecond(Fake):
            used = False
            def inspect(self, request, window=None):
                if self.used:
                    raise RuntimeError("private-marker")
                self.used = True
                return super().inspect(request)
        sys.exit(serve_bound(Scope(FailSecond(), B, 30)))
    unittest.main()
