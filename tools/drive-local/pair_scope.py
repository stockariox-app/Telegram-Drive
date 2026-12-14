"""Local Windows console only. A read requires the reviewed application and role."""
import queue
import sys
import threading
from pathlib import Path

if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from pair_trial import console_only, exchange, require
from native_link import private_read, approved, _dll


def scope(role, nonce):
    console_only()
    result = queue.Queue(1)

    def read():
        try:
            data = private_read("sender" if role == "A" else "reader", nonce)
            result.put(data)
        except Exception:
            result.put(None)

    threading.Thread(target=read, daemon=True).start()
    data = result.get(timeout=39)
    console_only()
    require(data is not None)
    print("Consulta local completada. Cola vacia, historial vacio, diario sin intentos:",
          data["queue_empty"], data["history_empty"], data["local_slots_clear"], flush=True)
    return bytes.fromhex(data["scope_commitment"])


if __name__ == "__main__":
    try:
        require(sys.argv[1:] in (["A"], ["B"]))
        console_only()
        approved(_dll("kernel32"))
        exchange(sys.argv[1], lab=False, scope=scope)
    except (Exception, KeyboardInterrupt):
        print("CERRADO | Se requiere consola, binario verificado y ambos roles. Sin permisos.")
        raise SystemExit(2) from None
