"""Adversarial synthetic cases for the exact offline relay."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from v01_fixture_test import bundle

ctx = {"__name__":"fixture"}
exec(bundle().rsplit("\ntrial()", 1)[0], ctx)


class FailClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.tmp.cleanup)
        self.a, self.b = ctx["Device"](), ctx["Device"]()
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.root = Path(self.tmp.name)
        self.left, self.right = self.root/"A", self.root/"B"
        self.left.mkdir()
        self.right.mkdir()
        self.data = b"opaque-test"
        self.plan = dict(operation="once", challenge="unique", version=1, reference="V01",
                         until=ctx["time"].time_ns()+15_000_000_000,
                         owner_only=True, account=101, channel=202, size=len(self.data),
                         digest=ctx["sha"](self.data), A=ctx["peer"]("sender", self.a.public, 7),
                         B=ctx["peer"]("reader", self.b.public, 8), **{"class":"single"})
        self.ref = dict(message=5, document=10)
        class Fixed(ctx["Grant"]):
            def valid(self, role, plan):
                return not self.revoked
        self.ga, self.gb = Fixed(self.plan), Fixed(self.plan, self.ref)
        self.sender = ctx["Endpoint"](self.a,self.b.public,"A",self.ga,self.left)
        self.reader = ctx["Endpoint"](self.b,self.a.public,"B",self.gb,self.right)
        self.effects = 0

    def copy(self):
        self.effects += 1
        self.ga.ref = self.ref
        return self.ref

    def read(self, reference, out, **changes):
        out.write(self.data)
        proof = dict(operation="once",ref=reference,source="fixture-stream",full=True,queue="Completed",
                     outcome="Saved",persisted=True,reconciled=True,size=len(self.data))
        proof.update(changes)
        return proof

    def test_lost_response(self):
        def lost():
            self.copy()
            raise TimeoutError
        self.assertRaises(TimeoutError, self.sender.publish, lost)
        self.ga.ref = None
        again = ctx["Endpoint"](self.a,self.b.public,"A",self.ga,self.left)
        self.assertRaises(FileExistsError, again.publish, self.copy)
        self.assertEqual(self.effects, 1)

    def test_revoked_after_effect(self):
        def expire():
            self.ga.revoked = True
            return self.copy()
        self.assertRaises(PermissionError, self.sender.publish, expire)
        self.assertTrue((self.left/"observed").exists())
        self.assertFalse((self.left/"published").exists())

    def test_no_issue_after_revoke(self):
        self.ga.revoked = True
        self.assertRaises(PermissionError, self.sender.publish, self.copy)
        self.assertEqual(self.effects, 0)

    def test_collision(self):
        (self.right/"new").mkdir()
        self.assertRaises(FileExistsError, self.reader.recover,self.sender.publish(self.copy),self.read)

    def test_wrong_ref(self):
        self.gb.ref = dict(message=5,document=11)
        self.assertRaises(PermissionError,self.reader.recover,self.sender.publish(self.copy),self.read)

    def test_wrong_digest(self):
        offer = self.sender.publish(self.copy)
        self.data = b"X"*len(self.data)
        self.assertRaises(PermissionError,self.reader.recover,offer,self.read)

    def test_partial_and_completed_only(self):
        offer = self.sender.publish(self.copy)
        for i, change in enumerate([dict(outcome="Skipped"), dict(source="cache"), dict(full=False),
                                   dict(persisted=False),dict(reconciled=False),dict(queue="Pending"),
                                   dict(operation="other"),dict(ref=dict(message=6,document=10))]):
            root = self.root/str(i)
            root.mkdir()
            b = ctx["Endpoint"](self.b,self.a.public,"B",self.gb,root)
            self.assertRaises(PermissionError,b.recover,offer,lambda r,out:self.read(r,out,**change))
            self.assertFalse((root/"measured").exists())

    def test_peer_substitution(self):
        self.assertRaises(PermissionError,ctx["Endpoint"],self.a,self.a.public,"A",self.ga,self.left)

    def test_revoked_before_consumption(self):
        receipt = self.reader.recover(self.sender.publish(self.copy),self.read)
        self.ga.revoked = True
        self.assertRaises(PermissionError,self.sender.consume,receipt)
        self.assertFalse((self.left/"consumed").exists())


if __name__ == "__main__":
    unittest.main()
