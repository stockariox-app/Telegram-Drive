"""Run with python e2e.py, pwsh 7 and Node 20+ in PATH. No Telegram account."""
import json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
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
    key='d'*64
    link=f'http://127.0.0.1:{server.server_port}/dav/{key}/'
    src=Path(temp)/'personal 1.mp4'
    src.write_bytes(b'video demo')
    def run(action,ok=True,url=link):
        proc=subprocess.run(['pwsh','-NoProfile','-File','Drive.ps1','-Action',action,
          '-Source',str(src if action!='Inventory' else src.parent),'-Folder','Media'],
          input=url+'\n',text=True,capture_output=True,env=env,timeout=20)
        assert key not in proc.stdout+proc.stderr
        assert (proc.returncode==0)==ok,(action,proc.stdout,proc.stderr)
        if action in ('Copy','Verify') and ok: assert 'SHA-256 coincide' in proc.stdout
    restore=Path(temp)/'restore.mp4'
    for content,ok in [(src.read_bytes(),True),(b'changed',False)]:
        restore.write_bytes(content)
        cmp=subprocess.run(['pwsh','-NoProfile','-File','Drive.ps1','-Action','Compare','-Source',str(src),'-Restored',str(restore)],env=env,capture_output=True)
        assert (cmp.returncode==0)==ok
    run('Inventory')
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
    journal=Path(temp)/'DriveLocal/events.jsonl'
    assert 'mp4' not in journal.read_text() and key not in journal.read_text()
    print('OK: inventory, loopback, copy, retry, verify, mismatch, uncertain PUT, redaction')
    calls=[("initialize",{}),("tools/list",{}),("tools/call",{"name":"drive_backup_summary"}),("tools/call",{"name":"delete"}),("tools/call",{"name":"td_search","arguments":{"path":"C:/"}})]
    lines=[json.dumps(dict(jsonrpc="2.0",id=i,method=m,params=p)) for i,(m,p) in enumerate(calls)]
    response=subprocess.check_output(["node","summary.mjs"],env=env,input="\n".join(lines)+"\n",text=True)
    results=list(map(json.loads,response.splitlines()))
    assert len(results[1]["result"]["tools"])==12 and "error" in results[3]
    assert results[4]["result"]["isError"]
    report=json.loads(results[2]["result"]["content"][0]["text"])
    assert report==dict(verified=0,verifiedBytes=0,mismatch=1,uncertain=1,lastInventoryLogicalBytes=17)
    assert "mp4" not in response and key not in response
    print("OK: MCP stdio summary and denied unknown tool")
server.shutdown()
