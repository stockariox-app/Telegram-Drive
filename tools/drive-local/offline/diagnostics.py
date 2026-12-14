"""Read-only, local fixture views. No live device probes, network or commands."""
import hmac
import json
import secrets
from contract import Blocked, GIB, MIB, check_space, mac, require


class LocalGrant:
    """One process, one key per reader, no persistent grants. Simulated clock."""
    def __init__(self, now):
        self.key = secrets.token_bytes(32)
        self.reader = "eva-local"
        self.expires = now + 60
        self.seen = set()

    def revoke(self):
        self.key = None

    def sign(self, body):
        return mac(self.key, "diagnostic/v1", [body.hex()])

    def query(self, body, signature, now):
        require(self.key and now < self.expires and len(body) <= 512, "DENY")
        require(hmac.compare_digest(self.sign(body), signature), "DENY")
        req = json.loads(body)
        require(type(req) is list and len(req) == 3, "DENY")
        reader, nonce, name = req
        require(reader == self.reader and type(nonce) is str and len(nonce) == 32 and
                nonce not in self.seen and len(self.seen) < 64, "DENY")
        views = aggregates()
        require(type(name) is str and name in views, "DENY")
        self.seen.add(nonce)
        return dict(views[name])


def aggregates():
    # Simulated measurements. There is deliberately no client-supplied path or query.
    return {
        "td_space_report": dict(simulated=True, freeC=12*GIB, reserve=10*GIB,
                                virtualTFree=12*GIB, virtualTTotal=475*GIB),
        "td_transfer_status": dict(simulated=True, weekly=1024*GIB, up=GIB, down=GIB),
        "td_error_report": dict(simulated=True, uncertain=0, mismatch=0),
    }


def demo():
    grant = LocalGrant(0)
    result = {}

    def attempt(test, name="td_space_report", *, reader="eva-local", extra=False,
                replay=False, tamper=False, allow=False, now=1):
        nonce = "a"*32 if replay else secrets.token_hex(16)
        body = json.dumps([reader, nonce, name] + (["arbitrary"] if extra else [])).encode()
        signature = grant.sign(body) if grant.key else "old"
        if tamper:
            body += b" "
        try:
            response = grant.query(body, signature, now)
            result[test] = allow and response == aggregates()[name]
        except Blocked:
            result[test] = not allow

    attempt("read", allow=True, replay=True)
    attempt("replayed", replay=True)
    attempt("other-reader", reader="other")
    attempt("upload", "td_upload")
    attempt("unknown", "shell")
    attempt("path", extra=True)
    attempt("tamper", tamper=True)
    attempt("expired", now=60)
    pending = json.dumps(["eva-local", secrets.token_hex(16), "td_space_report"]).encode()
    signature = grant.sign(pending)
    grant.revoke()
    try:
        grant.query(pending, signature, 2)
        result["revoked"] = False
    except Blocked:
        result["revoked"] = True
    return result


def panel(available):
    summary = aggregates()
    space = summary["td_space_report"]
    usage = summary["td_transfer_status"]
    t = (f'{space["virtualTFree"]/GIB:g} de {space["virtualTTotal"]/GIB:g} GiB'
         if available else "Sin dato")
    minimum = check_space(space["freeC"], "restore", 4096, 8209, 2*MIB)
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Espacio y transferencias</title><style>
body{{font:17px/1.5 system-ui;margin:6vw auto;max-width:960px;background:#f3f6fa;color:#162940;padding:20px}}
main{{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(235px,1fr))}}
article{{background:white;padding:22px;border-top:5px solid #006b60;border-radius:8px}}
article+article{{border-color:#66758f}}article:last-child{{border-color:#265ba4}}
h1{{line-height:1.15}}h2{{font-size:17px;margin-top:0}}b{{font-size:25px}}
small{{color:#774004;background:#ffefc9;padding:7px 12px;border-radius:4px}}
</style><small>Simulación local · Datos ficticios</small><h1>Espacio y transferencias</h1>
<main><article><h2>C: · Espacio físico libre</h2><b>{space["freeC"]/GIB:g} GiB</b>
<p>Reserva de {space["reserve"]/GIB:g} GiB. Para restaurar la muestra se requieren
{minimum/GIB:.3f} GiB libres, incluida la reserva.</p></article>
<article><h2>T: · Lectura virtual</h2><b>{t}</b><p>Valor del Explorador. No acredita la
capacidad de Telegram ni se suma al espacio físico.</p></article>
<article><h2>Cuota semanal de transferencia</h2>
<b>{(usage["up"]+usage["down"])/GIB:g} de {usage["weekly"]/GIB:g} GiB</b>
<p>Subida de {usage["up"]/GIB:g} GiB y descarga de {usage["down"]/GIB:g} GiB.
La cuota limita tráfico.</p></article></main>
<p>Diagnóstico de solo lectura. No se ha liberado espacio.</p></html>"""


def capacity():
    from contract import peak
    boundary = peak("restore", 4096, 8209, 2*MIB)

    def simulate(free, part=4096, total=8209, cache=2*MIB, existing=0):
        try:
            min_free = peak("restore", part, total, cache, existing)
        except Blocked:
            min_free = None
        return dict(minimumBytes=min_free, observedBytes=free,
                    permittedInModel=min_free is not None and free >= min_free)

    return dict(known=simulate(boundary), missingByte=simulate(boundary-1),
                resumed=simulate(boundary, existing=4096), unknown=simulate(boundary, cache=None),
                large=simulate(12*GIB, part=1_900_000_000, total=3_000_000_000))
