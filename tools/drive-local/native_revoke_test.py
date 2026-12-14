"""Contract tests. No host connection, credentials, Telegram or network."""
import sys
import unittest
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from native_read import NAME, Scope
from native_read_test import Fake, B


class Revocation(unittest.TestCase):
    def test_before_dispatch(self):
        for mode in ("expired", "revoked", "during_check", "late_check"):
            with patch("native_read.time.monotonic", return_value=0) as now:
                f = Fake()
                s = Scope(f, B, 30)
                calls = []
                def current(binding):
                    if mode == "during_check":
                        s.revoke()
                    if mode == "late_check":
                        now.return_value = 6
                    return True
                f.current = current
                f.inspect = lambda *args: calls.append(1)
                if mode == "expired":
                    now.return_value = 30
                if mode == "revoked":
                    s.revoke()
                self.assertRaises(PermissionError, s.query, NAME, {})
                self.assertEqual(calls, [])

    def test_cancel_pending(self):
        entered, stopped = Event(), Event()
        f = Fake()
        def read(req, window):
            window.before_io()
            entered.set()
            if window.cancelled.wait(2):
                stopped.set()
            return Fake().inspect(req)
        f.inspect = read
        s = Scope(f, B, 30)
        results = []
        def worker():
            try:
                results.append(s.query(NAME, {}))
            except PermissionError:
                results.append("denied")
        thread = Thread(target=worker)
        thread.start()
        self.assertTrue(entered.wait(2))
        self.assertRaises(PermissionError, s.query, NAME, {})
        s.revoke()
        thread.join(3)
        self.assertTrue(stopped.is_set())
        self.assertEqual(results, ["denied"])

    def test_late_reply(self):
        with patch("native_read.time.monotonic", return_value=0) as now:
            f = Fake()
            def late(req, window):
                now.return_value = window.deadline
                return Fake().inspect(req)
            f.inspect = late
            s = Scope(f, B, 30)
            self.assertRaises(PermissionError, s.query, NAME, {})
            with patch("builtins.print") as output:
                self.assertRaises(PermissionError, s.publish, "late")
                output.assert_not_called()

    def test_final_gate(self):
        for mode in ("expire", "revoke", "host", "during_check"):
            with patch("native_read.time.monotonic", return_value=0) as now:
                f = Fake()
                s = Scope(f, B, 30)
                s.query(NAME, {})
                if mode == "expire":
                    now.return_value = 5
                elif mode == "revoke":
                    s.revoke()
                elif mode == "during_check":
                    f.current = lambda b: s.revoke() or True
                else:
                    f.valid = False
                with patch("builtins.print") as output:
                    self.assertRaises(PermissionError, s.publish, "denied")
                    output.assert_not_called()


if __name__ == "__main__":
    unittest.main()
