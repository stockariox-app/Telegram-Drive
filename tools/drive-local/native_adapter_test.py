"""Pure codec checks only. No engine, account, filesystem inventory or sockets."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from native_read import Binding, Probe, Role
from native_adapter import decode_native


class Codec(unittest.TestCase):
    def setUp(self):
        self.req = Probe(Binding(Role.READER, 8, bytes([1]*32)), bytes([2]*32))
        self.frame = dict(probe=dict(binding=dict(role="reader", generation=8, policy=[1]*32),
                                    challenge=[2]*32),
                          live_owner_matches=True, exact_channel_matches=True,
                          private_channel=True, full_audience_visible=True,
                          exact_audience_matches=True)

    def test_exact(self):
        self.assertEqual(decode_native(self.frame, self.req).probe, self.req)

    def test_reject(self):
        for path, value in [
            ("extra", 1), ("probe.extra", 3), ("probe.binding.extra", 2),
            ("probe.binding.role", "sender"), ("probe.binding.generation", 9),
            ("probe.binding.policy", [True]*32), ("probe.challenge", [1]*32),
            ("probe.challenge", [2]*31), ("private_channel", 1),
            ("full_audience_visible", False), ("live_owner_matches", None),
        ]:
            frame = deepcopy(self.frame)
            obj = frame
            *parents, key = path.split(".")
            for parent in parents:
                obj = obj[parent]
            obj[key] = value
            self.assertRaises(PermissionError, decode_native, frame, self.req)
        for key in self.frame:
            self.assertRaises(PermissionError, decode_native,
                              {k:v for k,v in self.frame.items() if k != key}, self.req)


if __name__ == "__main__":
    unittest.main()
