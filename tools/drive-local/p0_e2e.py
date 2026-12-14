"""Windows only. Run from an isolated folder on fixed C, never the installed copy."""
import hashlib, json, os, subprocess, uuid
from pathlib import Path
src=Path(__file__).resolve().parent
if os.name!='nt' or src.drive.upper()!='C:' or not __debug__:
    raise SystemExit('Requires Windows on C with assertions')
work=src/('fixture-'+uuid.uuid4().hex)
work.mkdir()
node=subprocess.check_output(['where.exe','node.exe'],text=True).splitlines()[0]
pwsh=subprocess.check_output(['where.exe','pwsh.exe'],text=True).splitlines()[0]
def profile(label):
    p=work/label
    local=p/'AppData/Local'
    roaming=p/'AppData/Roaming'
    base=local/'DriveLocal'
    for d in (base/'Synthetic', p/'Downloads',roaming/'com.cameronamer.telegramdrive',
              roaming/'Microsoft/Windows/Network Shortcuts/jumaDrive',local/'Telegram Drive'):
        d.mkdir(parents=True)
    env=dict(os.environ,USERPROFILE=str(p),APPDATA=str(roaming),LOCALAPPDATA=str(local),
             TEMP=str(work),TMP=str(work),POWERSHELL_TELEMETRY_OPTOUT='1')
    return env,base,roaming
env,base,roaming=profile('local')
name='td-pilot-1-MiB.bin'
for item in (base/'Synthetic'/name,work/'local/Downloads'/name):
    with item.open('xb') as f:
        f.truncate(1048576)
(base/'Synthetic'/(name+'.sha256')).write_text(hashlib.sha256(bytes(1048576)).hexdigest().upper())
(base/'events.jsonl').write_text(json.dumps(dict(id='A'*64,status='VERIFIED',bytes=1048576))+'\n')
(base/'inventory.json').write_text('{"categories":{},"candidates":1}')
calls=['td_verify_backup','td_pending_actions','td_backup_status']
payload=''.join(json.dumps(dict(jsonrpc='2.0',id=i,method='tools/call',params=dict(name=n)))+'\n' for i,n in enumerate(calls))
output=subprocess.check_output([node,str(src/'summary.mjs')],env=env,input=payload,text=True,cwd=work)
verified,pending,status=[json.loads(json.loads(line)['result']['content'][0]['text']) for line in output.splitlines()]
assert verified['localMatch'] and not verified['liveTelegramCheck']
assert pending['requiresIndependentRecovery']==1 and not pending['cleanupAuthorized'],pending
assert status['independentRecovery']=='unknown'
print('OK MCP: local match, one unresolved independent recovery')
def run_ps(folder,entry,env,reason):
    command="""$ErrorActionPreference='Stop'
function Get-NetTCPConnection {throw 'NETWORK_REACHED'}
function New-Object {throw 'COM_REACHED'}
function node {throw 'NODE_REACHED'}
try{
 if($env:P0_ENTRY -eq 'dav'){. ./LocalDav.ps1; Get-PilotDav | Out-Null}
 else{./Panel.ps1}
 exit 2
}catch{[Console]::WriteLine($_.Exception.Message);exit 3}
"""
    proc=subprocess.run([pwsh,'-NoProfile','-NonInteractive','-Command',command],
        env=dict(env,P0_ENTRY=entry),text=True,capture_output=True,cwd=folder,timeout=20)
    assert proc.returncode==3 and reason in proc.stdout,(entry,reason,proc.stdout[:110],proc.stderr[:110])
for entry in ('dav','panel'):
    run_ps(src,entry,dict(env,APPDATA='Z:\\fictitious'),'Perfil')
    run_ps(src,entry,dict(env,LOCALAPPDATA='\\\\invalid.invalid\\fake'),'Perfil')
print('OK profile mismatch rejected before external access')
# Simulate Known Folder lookups only in disposable script copies.
sandbox=work/'scripts'
sandbox.mkdir()
for script in ('LocalPaths.ps1','LocalDav.ps1','Panel.ps1'):
    (sandbox/script).write_bytes((src/script).read_bytes())
with (sandbox/'LocalPaths.ps1').open('a',encoding='utf8') as f:
    f.write("""
function Get-PilotKnownFolder($Name){
 if($Name -eq 'UserProfile'){return $env:USERPROFILE}
 if($Name -eq 'ApplicationData'){return $env:APPDATA}
 if($Name -eq 'LocalApplicationData'){return $env:LOCALAPPDATA}
 throw 'Unexpected folder'
}
""")
for case in ('ancestor','exe','shortcut','settings','output','inventory','usage','journal','valid'):
    e,b,r=profile(case)
    td=r/'com.cameronamer.telegramdrive'
    paths={'shortcut':r/'Microsoft/Windows/Network Shortcuts/jumaDrive/target.lnk',
           'settings':td/'webdav_settings.json','usage':td/'bandwidth.json',
           'inventory':b/'inventory.json','journal':b/'events.jsonl','output':b/'Panel.html',
           'exe':b.parent/'Telegram Drive/app.exe'}
    sentinel=b/'sentinel'
    sentinel.write_bytes(b'{}')
    if case=='ancestor':
        # Create a new junction only inside the synthetic profile.
        dest=work/'linked'
        subprocess.run([pwsh,'-NoProfile','-Command',"New-Item -ItemType Junction -Path $env:JUNCTION -Target $env:USERPROFILE | Out-Null"],
                       env=dict(e,JUNCTION=str(dest)),check=True,cwd=work)
        assert dest.lstat().st_file_attributes & 1024
        e.update(USERPROFILE=str(dest),LOCALAPPDATA=str(dest/'AppData/Local'),APPDATA=str(dest/'AppData/Roaming'))
        for entry in ('dav','panel'):
            run_ps(sandbox,entry,e,'redirigida')
        continue
    for label,path in paths.items():
        if label==case:os.link(sentinel,path)
        else:path.write_bytes(b'{}')
    if case=='valid':
        run_ps(sandbox,'dav',e,'COM_REACHED')
        run_ps(sandbox,'panel',e,'NODE_REACHED')
    else:
        run_ps(sandbox,'dav' if case in ('shortcut','settings','exe') else 'panel',e,'enlazado')
    assert sentinel.read_bytes()==b'{}'
print('OK guarded inputs, output and expected control boundaries')
