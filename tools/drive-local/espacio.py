"""Vista previa de videos locales. Sólo lee el CSV, nunca recorre los archivos."""
import csv
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys
import time

GIB = 1024**3
RESERVA = 10 * GIB
LIMITES = [(50_000_000, 'hasta 50 MB'),
           (GIB, 'más de 50 MB y hasta 1 GiB'),
           (2_000_000_000, 'más de 1 GiB y hasta 2 GB'),
           (None, 'más de 2 GB, requiere multipartes')]


def origen():
    if os.name == 'nt' and len(sys.argv) == 1:
        perfil = Path(os.environ['USERPROFILE'])
        base = Path(os.environ['LOCALAPPDATA'])
        if (not perfil.is_absolute() or perfil.drive.upper() != 'C:' or
                '..' in perfil.parts or base != perfil/'AppData'/'Local'):
            raise ValueError()
        csv_path = base / 'DriveLocal' / 'candidatos.csv'
        for directory in reversed(csv_path.parents):
            info = directory.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & 0x441400:
                raise ValueError()
        return csv_path, shutil.disk_usage('C:\\').free, False
    if os.name == 'posix' and len(sys.argv) == 4 and sys.argv[1] == '--simular':
        return Path(sys.argv[2]), int(sys.argv[3]), True
    raise ValueError()


def informe():
    path, libre, simulado = origen()
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            getattr(info, 'st_file_attributes', 0) & 0x441400 or
            info.st_size > 32 * 1024**2 or libre < 0):
        raise ValueError()
    grupos = [dict(tramo=nombre, cantidad=0, logico=0, fisico=0) for _, nombre in LIMITES]
    ids, revision = set(), []
    videos = omitidos = 0
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = csv.DictReader(stream, delimiter=';')
        required = {'id','ruta','categoria','disponibilidad','logico','fisico','posible_duplicado'}
        if not required.issubset(rows.fieldnames or []):
            raise ValueError()
        for row in rows:
            local = PureWindowsPath(row['ruta'])
            if local.anchor.upper() != 'C:\\' or row['categoria'] != 'video':
                continue
            videos += 1
            uid = row['id']
            if (not re.fullmatch('[0-9a-f]{64}', uid) or uid in ids or
                    uid != hashlib.sha256(row['ruta'].encode('utf-8')).hexdigest() or
                    '..' in local.parts):
                raise ValueError()
            ids.add(uid)
            if row['disponibilidad'] != 'local' or row['fisico'] in ('ND', ''):
                omitidos += 1
                continue
            n, physical = int(row['logico']), int(row['fisico'])
            if min(n, physical) < 0 or row['posible_duplicado'] not in ('True','False'):
                raise ValueError()
            for grupo, (limite, _) in zip(grupos, LIMITES):
                if limite is None or n <= limite:
                    grupo['cantidad'] += 1
                    grupo['logico'] += n
                    grupo['fisico'] += physical
                    break
            # Filtro orientativo por archivo, sin autorizar operaciones.
            if 0 < n <= GIB and physical and libre >= RESERVA + 2*n:
                revision.append(dict(id=uid, logico=n, fisico=physical,
                                     coincidenciaPorRevisar=row['posible_duplicado']=='True'))
    if path.lstat().st_mtime_ns != info.st_mtime_ns:
        raise ValueError()
    revision.sort(key=lambda x:(-x['fisico'], x['id']))
    return dict(simulado=simulado, soloRevision=True, liberadoBytes=0,
                inventarioUtc=int(info.st_mtime), consultaUtc=int(time.time()),
                libreBytes=libre, reservaBytes=RESERVA, videosC=videos,
                sinMedicion=omitidos, grupos=grupos, primeraRevision=revision[:5])


if __name__ == '__main__':
    try:
        print(json.dumps(informe(), ensure_ascii=True, indent=2))
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        sys.exit('No se pudo validar el inventario local. Revise su origen y formato.')
