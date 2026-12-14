"""Inventario de metadatos. No abre archivos para leer su contenido."""
import ctypes
import os, json, csv, time, re, hashlib, collections
from pathlib import Path

home = Path.home()
out = Path(os.environ['LOCALAPPDATA']) / 'DriveLocal'
if home.drive.upper()!='C:' or out.parent!=home/'AppData'/'Local':
    raise RuntimeError('Perfil no local')
for parent in (home,home/'AppData',out.parent):
    if parent.lstat().st_file_attributes & 0x441400:
        raise RuntimeError('Perfil redirigido')
out.mkdir(exist_ok=True)
if out.lstat().st_file_attributes & 0x441400:
    raise RuntimeError('Registro redirigido')
for target in ('items.json','inventory.json','candidatos.csv'):
    try:
        info=(out/target).lstat()
        if info.st_nlink!=1 or info.st_file_attributes & 0x441400:
            raise RuntimeError('Informe redirigido')
    except FileNotFoundError:
        pass
skip = re.compile(r'password|contrase|credential|token|wallet|bitwarden|secret|private.key|claves|appdata|node_modules|windows|system volume|papelera', re.I)
totals = collections.defaultdict(lambda: dict(files=0, logical=0, large=0, offline=0))
candidates, sizes = [], collections.Counter()
errors = 0
start = time.time()
roots = [home / n for n in ('Downloads','Videos','Pictures','Music','Desktop','Documents')]
roots += [Path(d + ':/' + n) for d in 'GH' for n in ('Mi unidad','My Drive')]

allocated = ctypes.WinDLL('kernel32', use_last_error=True).GetCompressedFileSizeW
allocated.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
allocated.restype = ctypes.c_ulong

def physical(path, mode):
    if mode != 'local':
        return 'ND'
    high = ctypes.c_ulong()
    ctypes.set_last_error(0)
    low = allocated(path, ctypes.byref(high))
    if low == 0xffffffff and ctypes.get_last_error():
        return 'ND'
    return (high.value << 32) | low

def scan(folder):
    global errors
    try:
        if folder.lstat().st_file_attributes & 0x441406:
            return
        with os.scandir(folder) as it:
            for entry in it:
                if entry.name.startswith(('.', '$','~')) or skip.search(entry.name):
                    continue
                p = Path(entry.path)
                try:
                    s = entry.stat(follow_symlinks=False)
                    a = s.st_file_attributes
                    if a & 6:
                        continue
                    if a & 16:
                        if not a & 1024:
                            scan(p)
                        continue
                    ext = p.suffix.lower()
                    if ext in ('.pem','.key','.kdbx','.lnk','.pfx','.session','.db','.env'):
                        continue
                    cat = next((k for k,v in {
                        'video':'.mp4 .mov .mkv .avi .webm .m4v',
                        'foto':'.jpg .jpeg .heic .png .raw',
                        'audio':'.wav .mp3 .flac',
                        'paquete':'.zip .rar .7z .iso .msi .exe',
                        'documento':'.pdf .docx .xlsx .pptx'
                    }.items() if ext in v.split()),'otros')
                    n = s.st_size
                    t = totals[p.drive[0]+'_'+cat]
                    t['files'] += 1
                    t['logical'] += n
                    remote = bool(a & 0x401000 or a & 0x40000)
                    t['offline'] += int(remote)
                    large = n >= 100*1024**2
                    t['large'] += int(large)
                    old = 'Downloads' in p.parts and start-s.st_mtime > 90*86400
                    if large or old or cat == 'video':
                        sizes[n,ext] += 1
                        uid = hashlib.sha256(os.fsencode(str(p))).hexdigest()
                        candidates.append([uid,str(p),n,ext,cat,s.st_mtime_ns,
                            'grande' if large else 'antiguo' if old else 'video',
                            'nube' if remote else 'indeterminado' if a&1024 or p.drive!='C:' else 'local'])
                except OSError:
                    errors += 1
    except OSError:
        errors += 1

for root in roots:
    try:
        root.lstat()
    except FileNotFoundError:
        continue
    scan(root)
with (out/'candidatos.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w = csv.writer(f,delimiter=';')
    w.writerow('id ruta logico extension categoria modificado_ns motivo disponibilidad posible_duplicado destino estado riesgo fisico recuperable'.split())
    for row in sorted(candidates,key=lambda r:-r[2]):
        w.writerow(row+[sizes[row[2],row[3]]>1 and row[2]>0,'13 - Por clasificar','PENDIENTE','Revisión manual',physical(row[1],row[7]),'ND'])
public = [dict(id=r[0],drive=r[1][0],bytes=r[2],category=r[4]) for r in candidates]
(out/'items.json').write_text(json.dumps(public))
report = dict(possibleFiles=sum(n for (size, _), n in sizes.items() if size and n > 1), categories=totals,candidates=len(candidates),errors=errors,utc=int(start))
(out/'inventory.json').write_text(json.dumps(report))
print(len(candidates),errors)
