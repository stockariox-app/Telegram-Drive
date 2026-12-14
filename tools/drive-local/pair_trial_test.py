"""Only this test launcher starts the redirected lab protocol. Never print material."""
import contextlib
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).parent))
import pair_trial as trial


class Trial(unittest.TestCase):
    @contextlib.contextmanager
    def lab(self, role, ttl=300):
        args = [sys.executable,"-I","-B","-S",__file__,"child",role,str(ttl)]
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, creationflags=0x08000000) as p:
            try:
                yield p
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=5)

    def line(self, p, prefix):
        q = queue.Queue(1)
        threading.Thread(target=lambda: q.put(p.stdout.readline()), daemon=True).start()
        value = q.get(timeout=6).strip()
        self.assertTrue(value.startswith(prefix), "Unexpected stage "+prefix.split(" ")[0])
        return value.split(" ")[-1]

    def send(self, p, value):
        p.stdin.write(value+"\n")
        p.stdin.flush()

    def closed(self,p):
        self.line(p,"CERRADO")
        self.assertEqual(p.wait(timeout=5),2)
        self.assertFalse(p.stdout.read())

    def hello(self,p,role):
        self.line(p,"LABORATORIO | "+role)
        packet = self.line(p,"FICHA "+role+" ")
        self.line(p,"Pega")
        return packet

    def prompt(self,p,role):
        self.line(p,"CADUCA")
        fp = self.line(p,"HUELLA "+role+" ")
        for prefix in ("Compara","Mira","No uses","Escribe"):
            self.line(p,prefix)
        return fp

    @contextlib.contextmanager
    def pair(self,ttl=300):
        with self.lab("A",ttl) as a, self.lab("B",ttl) as b:
            self.assertNotEqual(a.pid,b.pid)
            pa,pb=self.hello(a,"A"),self.hello(b,"B")
            self.send(a,pb)
            self.send(b,pa)
            fa,fb=self.prompt(a,"A"),self.prompt(b,"B")
            self.assertTrue(fa!=fb)
            yield a,b,fa,fb

    def proofs(self,a,b,fa,fb):
        self.send(a,fb)
        self.send(b,fa)
        for p in (a,b):
            self.line(p,"COTEJO A "+fa+" | B "+fb)
        left=self.line(a,"PRUEBA A ")
        right=self.line(b,"PRUEBA B ")
        self.assertTrue(left!=right)
        for p in (a,b):
            self.line(p,"Introduce")
        return left,right

    def complete(self):
        with self.pair() as (a,b,fa,fb):
            left,right=self.proofs(a,b,fa,fb)
            self.send(a,right)
            self.send(b,left)
            sa=self.line(a,"LABORATORIO A | SESION ")
            sb=self.line(b,"LABORATORIO B | SESION ")
            self.assertTrue(sa==sb and len(sa)==12)
            for p in (a,b):
                self.line(p,"Sin permisos.")
                self.assertEqual(p.wait(timeout=4),0)
            return fb,right

    def test_two_lab_processes_same_session(self):
        self.complete()

    def test_ceremony_refuses_redirection_before_key_generation(self):
        for arg in ("A","B","--lab","child"):
            r=subprocess.run([sys.executable,"-I","-B","-S",trial.__file__,arg],
                             input=b"SI\n",capture_output=True,timeout=5)
            self.assertTrue(r.returncode==2 and r.stdout.startswith(b"CERRADO"))
            self.assertNotIn(b"FICHA",r.stdout)

    def test_scope_console_refuses_redirection_before_any_query(self):
        entry = str(Path(__file__).with_name("pair_scope.py"))
        for arg in ("A","B","--lab"):
            r=subprocess.run([sys.executable,"-I","-B","-S",entry,arg],
                             input=b"SI\\n",capture_output=True,timeout=6)
            self.assertTrue(r.returncode==2 and r.stdout.startswith(b"CERRADO") and not r.stderr)

    def test_wrong_or_generic_entry(self):
        for wrong in ("SI","own","mismatch"):
            with self.pair() as (a,b,fa,fb):
                replacement=("1" if fb[0]=="0" else "0")+fb[1:]
                self.send(a,{"SI":"SI","own":fa,"mismatch":replacement}[wrong])
                self.closed(a)

    def test_cancel_one_end(self):
        with self.pair() as (a,b,fa,fb):
            a.stdin.close()
            self.closed(a)
            self.send(b,fa)
            self.line(b,"COTEJO")
            self.line(b,"PRUEBA")
            self.line(b,"Introduce")
            b.stdin.close()
            self.closed(b)

    def test_expiry_while_waiting(self):
        with self.pair(3) as (a,b,fa,fb):
            self.closed(a)
            self.closed(b)

    def test_stale_fingerprint_and_proof(self):
        old_fp,old_proof=self.complete()
        with self.pair() as (a,b,fa,fb):
            self.assertTrue(fb!=old_fp)
            self.send(a,old_fp)
            self.closed(a)
        with self.pair() as (a,b,fa,fb):
            self.proofs(a,b,fa,fb)
            self.send(a,old_proof)
            self.closed(a)

    def test_reflection_and_cross_mode(self):
        with self.lab("A") as a:
            packet=self.hello(a,"A")
            self.send(a,packet)
            self.closed(a)
        with trial.Ephemeral() as d:
            packet=trial.encode(b"b"+(101).to_bytes(4,"big")+d.point)
            self.assertRaises(ValueError,trial.decode,packet,"B",110)
            self.assertRaises(ValueError,trial.decode,packet,"b",101+trial.TTL)
            self.assertRaises(ValueError,trial.decode,packet,"b",80)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="child":
        try:
            trial.require(not sys.stdin.isatty() and not sys.stdout.isatty())
            trial.TTL=int(sys.argv[3])
            trial.require(trial.TTL in (3,300))
            trial.exchange(sys.argv[2], lab=True)
        except (ValueError,OSError,queue.Empty,KeyboardInterrupt,EOFError):
            print("CERRADO LABORATORIO",flush=True)
            raise SystemExit(2)
    else:
        unittest.main()
