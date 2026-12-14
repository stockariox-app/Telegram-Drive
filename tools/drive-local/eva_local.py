"""Prueba local de cola EVA. Sin red, claves persistentes ni acceso de escritura a Telegram."""
import hashlib, hmac, json, secrets, sqlite3, subprocess, time
from pathlib import Path

ALLOWED = {'td_health', 'td_transfer_status', 'td_error_report'}
def run(db, key, body, signature):
    if not key or len(body)>512 or not hmac.compare_digest(hmac.digest(key,body,'sha256'),signature):
        raise PermissionError()
    job=json.loads(body)
    if set(job)!={'id','exp','name'} or job['name'] not in ALLOWED or not time.time()<job['exp']<=time.time()+60:
        raise PermissionError()
    if len(job['id'])!=32 or not all(c in '0123456789abcdef' for c in job['id']):
        raise PermissionError()
    with db:
        db.execute('insert into jobs values(?,?)',(job['id'],'pending'))
    payload=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=job['name']))
    output=subprocess.check_output(['node',str(Path(__file__).with_name('summary.mjs'))],
        input=json.dumps(payload)+'\n',text=True,timeout=12)
    result=json.loads(output)['result']
    if result.get('isError'):
        raise RuntimeError('Consulta rechazada')
    values=json.loads(result['content'][0]['text'])
    if not all(type(v) in (int,bool) for v in values.values()):
        raise ValueError('Sólo agregados')
    with db:
        db.execute('update jobs set state=? where id=?',('done',job['id']))
    return values

if __name__=='__main__':
    db=sqlite3.connect(':memory:')
    db.execute('create table jobs(id text primary key,state text)')
    key=secrets.token_bytes(32)
    for name,seconds,valid in [('td_health',45,True),('td_upload',45,False),('td_health',-1,False)]:
        body=json.dumps(dict(name=name,exp=time.time()+seconds,id=secrets.token_hex(16))).encode()
        sig=hmac.digest(key,body,'sha256')
        for signature,accept in [(bytes(32),False),(sig,valid),(sig,False)]:
            try:
                result=run(db,key,body,signature)
            except (PermissionError,sqlite3.IntegrityError):
                assert not accept
            else:
                assert accept and result['accessible']
    print('OK: estado local, firma, caducidad, duplicado y escritura denegada')
