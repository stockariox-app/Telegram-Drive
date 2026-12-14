"""Prueba del informe usando sólo un inventario ficticio sin archivos originales."""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as temp:
    root = Path(temp)
    inventory = root / 'candidatos.csv'
    command = [sys.executable, str(Path(__file__).with_name('espacio.py')),
               '--simular', str(inventory), str(12 * 1024**3)]
    columns = 'id ruta logico extension categoria modificado_ns motivo disponibilidad posible_duplicado destino estado riesgo fisico recuperable'.split()
    with inventory.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(columns)
        for i, size in enumerate([50_000_000, 50_000_001, 1024**3, 1024**3+1,
                                  2_000_000_000, 2_000_000_001, 811, 812, 813, 814, 815, 816]):
            drive = {6:'G', 7:'H', 8:'D'}.get(i,'C')
            path = drive + ':\\Videos\\confidencial-' + str(i) + '.mp4'
            uid = hashlib.sha256(path.encode()).hexdigest()
            w.writerow([uid, path, size, '.mp4', 'video' if i!=11 else 'otros',
                        0, 'video', 'nube' if i==9 else 'local', i==1, '13',
                        'PENDIENTE', '', 'ND' if i==10 else size-1, 'ND'])
    before = inventory.read_bytes()
    data = subprocess.check_output(command, text=True)
    report = json.loads(data)
    assert 'confidencial' not in data and 'mp4' not in data
    assert [x['cantidad'] for x in report['grupos']] == [1,2,2,1]
    assert report['sinMedicion'] == 2 and report['videosC'] == 8
    assert report['liberadoBytes'] == 0 and report['soloRevision']
    assert [r['logico'] for r in report['primeraRevision']] == [1024**3,50_000_001,50_000_000]
    assert report['primeraRevision'][1]['coincidenciaPorRevisar']
    assert report['primeraRevision'][0]['fisico'] == 1024**3-1
    assert inventory.read_bytes() == before and list(root.iterdir()) == [inventory]
    command[-1] = str(10 * 1024**3)
    assert json.loads(subprocess.check_output(command))['primeraRevision'] == []
    inventory.write_bytes(before + before.splitlines(keepends=True)[1])
    bad = subprocess.run(command, capture_output=True)
    assert bad.returncode and b'confidencial' not in bad.stderr
    print('OK: límites, reserva, exclusiones, orden físico, identidad y privacidad')
