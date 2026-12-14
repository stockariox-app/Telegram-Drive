"""Bundle only the same checked-in sources included by native-e2e."""
import json
from pathlib import Path
import subprocess
import sys


def bundle():
    src = Path(__file__).parent
    cli = (src/"v01_stdio.py").read_text(encoding="utf8").split('if __name__ == "__main__":')[0]
    combined = cli + "\n" + (src/"v01_relay.py").read_text(encoding="utf8") + "\n" + (src/"v01_fixture.py").read_text(encoding="utf8")
    return combined + "\nREADER_SOURCE=" + json.dumps(combined+"\nreader()") + "\ntrial()\n"


if __name__ == "__main__":
    result = subprocess.run([sys.executable,"-I","-B","-S","-"],input=bundle(),
                            text=True, capture_output=True, timeout=15)
    if result.returncode:
        print(result.stderr[-650:])
        raise SystemExit(1)
    if not __debug__:
        raise SystemExit(2)
    assert json.loads(result.stdout) == dict(fixture=True, matched=True, production_verified=False, removal=False)
    print("OK fixture A -> B -> A, 317 B, two processes, one consumption")
