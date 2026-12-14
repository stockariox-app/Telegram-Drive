"""Windows-only subprocess tests, synthetic roles. Never stores tokens."""
import contextlib
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent))
import pair_trial as trial


class PairTrial(unittest.TestCase):
    @contextlib.contextmanager
    def launch(self, *args):
        with subprocess.Popen([sys.executable, "-I", "-B", "-S", trial.__file__, *args],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, creationflags=0x08000000) as p:
            try:
                yield p
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=4)

    def line(self, p, prefix):
        line = p.stdout.readline().strip()
        self.assertTrue(line.startswith(prefix), "unexpected stage: "+prefix)
        return line.split(" ")[-1]

    def send(self, p, value):
        p.stdin.write(value+"\n")
        p.stdin.flush()

    def hello(self,p,role):
        self.line(p,"ENSAYO LOCAL")
        packet = self.line(p,"FICHA "+role+" ")
        fp = self.line(p,"HUELLA "+role+" ")
        self.line(p,"Pega")
        return packet,fp

    def test_two_processes(self):
        with self.launch("A") as a, self.launch("B") as b:
            self.assertNotEqual(a.pid,b.pid)
            pa,fa = self.hello(a,"A")
            pb,fb = self.hello(b,"B")
            self.assertNotEqual(fa,fb)
            self.send(a,pb)
            self.send(b,pa)
            for p in (a,b):
                self.line(p, "COTEJO A "+fa+" | B "+fb)
                self.line(p,"CADUCA")
                self.line(p,"Compara")
                self.send(p,"SI")
            left = self.line(a,"PRUEBA A ")
            right = self.line(b,"PRUEBA B ")
            self.assertNotEqual(left,right)
            for p in (a,b):
                self.line(p,"Introduce")
            self.send(a,right)
            self.send(b,left)
            for p,role in [(a,"A"),(b,"B")]:
                self.line(p,"OK "+role+" | Solo ensayo.")
                self.assertEqual(p.wait(timeout=4),0)
            print("PASS: two ephemeral fingerprints checked, both confirmations accepted")

    def test_closed(self):
        for args in [(), ("C",),("A","B")]:
            with self.launch(*args) as p:
                self.line(p,"CERRADO")
                self.assertEqual(p.wait(timeout=4),2)

    def test_role_reflection(self):
        with self.launch("A") as a:
            packet,_ = self.hello(a,"A")
            self.send(a,packet)
            self.line(a,"CERRADO")
            self.assertEqual(a.wait(timeout=4),2)

    def test_abort_or_wrong_proof(self):
        for decision in ["NO","SI"]:
            with self.launch("A") as a, self.launch("B") as b:
                self.hello(a,"A")
                packet,_ = self.hello(b,"B")
                self.send(a,packet)
                self.line(a,"COTEJO")
                self.line(a,"CADUCA")
                self.line(a,"Compara")
                self.send(a,decision)
                if decision=="SI":
                    own=self.line(a,"PRUEBA A")
                    self.line(a,"Introduce")
                    self.send(a,own)
                self.line(a,"CERRADO")
                self.assertEqual(a.wait(timeout=4),2)

    def test_expired_or_future(self):
        with trial.Ephemeral() as d:
            packet = trial.encode(b"B"+(101).to_bytes(4,"big")+d.point)
            self.assertRaises(ValueError, trial.decode,packet,"B",101+trial.TTL)
            self.assertRaises(ValueError, trial.decode,packet,"B",80)
            self.assertRaises(ValueError,trial.decode,packet+"x","B",110)


if __name__ == "__main__":
    unittest.main()
