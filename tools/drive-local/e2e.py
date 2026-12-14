"""Run with python e2e.py, pwsh 7 and Node 20+ in PATH. No Telegram account."""
import json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
if os.name != "posix": raise SystemExit("Run in isolated Linux only")
store = {}
puts = []
class Dav(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def reply(self, status, data=b''):
        self.send_response(status)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_PROPFIND(self):
        self.reply(207 if self.path.endswith('/') or self.path in store else 404)
    def do_GET(self):
        self.reply(200,store[self.path])
    def do_PUT(self):
        assert self.headers['If-None-Match']=='*'
        puts.append(self.path)
        if self.path.endswith('error.mp4'): return self.reply(503)
        if self.path in store: return self.reply(412)
        store[self.path]=self.rfile.read(int(self.headers['Content-Length']))
        self.reply(201)
server=ThreadingHTTPServer(('127.0.0.1',0),Dav)
threading.Thread(target=server.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as temp:
    env=dict(os.environ,HOME=temp,XDG_DATA_HOME=temp,LOCALAPPDATA=temp)
    root=Path(temp)/'DriveLocal'
    journal=root/'events.jsonl'
    key='d'*64
    link=f'http://127.0.0.1:{server.server_port}/dav/{key}/'
    src=Path(temp)/'personal 1.mp4'
    src.write_bytes(b'video demo')
    def run(action,ok=True,url=link,extra=(),folder="Media",account="pilot01"):
        proc=subprocess.run(['pwsh','-NoProfile','-File','Drive.ps1','-Action',action,
          '-Source',str(src if action!='Inventory' else src.parent),'-Folder',folder,'-Account',account,*extra],
          input=url+'\n',text=True,capture_output=True,env=env,timeout=20)
        assert key not in proc.stdout+proc.stderr
        assert (proc.returncode==0)==ok,(action,proc.stdout,proc.stderr)
        if action in ('Copy','Verify') and ok: assert 'SHA-256 coincide' in proc.stdout
    restore=Path(temp)/'restore.mp4'
    for content,ok in [(src.read_bytes(),True),(b'changed',False)]:
        restore.write_bytes(content)
        cmp=subprocess.run(['pwsh','-NoProfile','-File','Drive.ps1','-Action','Compare','-Source',str(src),'-Restored',str(restore)],env=env,capture_output=True)
        assert (cmp.returncode==0)==ok,cmp.stderr
    run('Check')
    print('Check created directory:', root.exists(),flush=True)
    check_created=root.exists()
    run('Check',False,extra=['-Letter','D'])
    assert not root.exists()
    linkdir=Path(temp)/'redirect'
    linkdir.symlink_to(temp,target_is_directory=True)
    root.symlink_to(temp,target_is_directory=True)
    run('Inventory',False)
    assert not (Path(temp)/'events.jsonl').exists()
    root.unlink()
    run('Inventory')
    original=src
    src=linkdir/original.name
    run('Copy',False)
    src=original
    run('Copy',False,extra=['-RemoteName','test.tdpart.json'])
    assert not puts
    run('Check')
    run('Check',False,link.replace('127.0.0.1','example.org'))
    run('Copy')
    run('Copy')
    run('Verify')
    assert len(puts)==1 and unquote(puts[0]).endswith('/Media/personal 1.mp4')
    store[puts[0]]=b'wrong data'
    run('Copy',False)
    assert len(puts)==1 and src.read_bytes()==b'video demo'
    src=Path(temp)/'error.mp4'
    src.write_bytes(b'test')
    run('Copy',False)
    run('Copy',False)
    assert len(puts)==2
    src.write_bytes(b'changed after 503')
    run('Copy',False)
    print('PUT count after changed bytes and 404:',len(puts)-1,flush=True)
    assert len(puts)==2, 'duplicate PUT after uncertain write'
    assert not check_created
    run('Copy',False,extra=['-RemoteName','ERROR.MP4'],folder='media')
    assert len(puts)==2
    run('Copy',False,account='pilot02')
    assert len(puts)==2 and b'changed' in src.read_bytes()
    store[puts[-1]]=b'test'
    run('Verify',False)
    src.write_bytes(b'test')
    run('Verify')
    assert len(puts)==2
    del store[puts[-1]]
    run('Copy',False)
    assert len(puts)==2
    run('Copy',False,extra=['-RemoteName','another.mp4'],url=link.replace('/dav/', '/bad/'))
    assert len(puts)==2
    journal=Path(temp)/'DriveLocal/events.jsonl'
    assert 'mp4' not in journal.read_text() and key not in journal.read_text()
    print('OK: inventory, loopback, copy, retry, verify, mismatch, uncertain PUT, redaction')
    calls=[("initialize",{}),("tools/list",{}),("tools/call",{"name":"drive_backup_summary"}),("tools/call",{"name":"delete"}),
           ("tools/call",{"name":"td_backup_status","arguments":{"path":"hidden"}}),
           ("tools/call",{"name":"td_pending_actions"})]
    lines=[json.dumps(dict(jsonrpc="2.0",id=i,method=m,params=p)) for i,(m,p) in enumerate(calls)]
    response=subprocess.check_output(["node","summary.mjs"],env=env,input="\n".join(lines)+"\n",text=True)
    results=list(map(json.loads,response.splitlines()))
    assert len(results[1]["result"]["tools"])==12 and "error" in results[3] and "error" in results[4]
    report=json.loads(results[2]["result"]["content"][0]["text"])
    assert report["webdavMatched"]==1 and report["matchedBytes"]==4
    assert report["mismatch"]==1 and report["uncertain"]==0
    assert report["lastInventoryLogicalBytes"]==17 and report["independentRecovery"]=="unknown"
    assert json.loads(results[5]["result"]["content"][0]["text"])["requiresIndependentRecovery"]==1
    assert "mp4" not in response and key not in response
    print("OK: MCP stdio aggregate tools only, no arbitrary paths")
    original_journal=journal.read_bytes()
    more=Path(temp)/'new.mp4'
    more.write_bytes(b'fixture')
    src=more
    for broken in [b'{"id":',json.dumps(dict(id='A'*64,status='UNCERTAIN',bytes=4)).encode()]:
        journal.write_bytes(original_journal+broken+b'\n')
        run('Copy',False)
        assert len(puts)==2
    journal.unlink()
    journal.symlink_to(more)
    run('Copy',False)
    assert len(puts)==2 and more.read_bytes()==b'fixture'
    assert subprocess.run(['node','summary.mjs','--summary'],env=env,capture_output=True).returncode!=0
    print('OK: legacy, corrupt and redirected journals block uploads')
    for size in [1,10,100]:
        fixture=['pwsh','-NoProfile','-File','New-Fixtures.ps1','-SizeMiB',str(size)]
        subprocess.run(fixture,env=env,check=True,capture_output=True)
        src=root/'Synthetic'/f'td-pilot-{size}-MiB.bin'
        assert src.stat().st_size==size*1024**2
        if size==1:
            assert subprocess.run(fixture,env=env,capture_output=True).returncode!=0
    journal.unlink()
    journal.write_bytes(original_journal)
    for size in [1,10,100]:
        src=root/'Synthetic'/f'td-pilot-{size}-MiB.bin'
        run('Copy')
        run('Verify')
    assert len(puts)==5
    assert b'pilot01' not in journal.read_bytes()
    full=journal.read_bytes()
    first=next(json.loads(l) for l in full.splitlines() if json.loads(l)['status']=='UNCERTAIN')
    first['bytes']=5*1024**3
    journal.write_bytes(full+json.dumps(first).encode()+b'\n')
    run('Copy',False,extra=['-RemoteName','budget.bin'])
    assert len(puts)==5
    journal.write_bytes(full)
    print('OK: refused PUT when budget exhausted')
    print('OK: 1, 10 and 100 MiB synthetic WebDAV round trips, no fixture overwrite')
server.shutdown()
