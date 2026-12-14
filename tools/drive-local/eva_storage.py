"""Local MCP, metadata only. Start with python -I -B eva_storage.py sender|reader."""
import csv
import io
import os
from pathlib import Path
import shutil
import stat
import sys

if not sys.flags.isolated:
    raise SystemExit(2)
sys.path.append(str(Path(__file__).parent))
from videos_stdio import serve

REFS = tuple(f"V{i:02}" for i in range(1, 6))
MAX_SIZE = 128 * 1_900_000_000
RESERVE = 10 * 1024**3
STATUS, PLAN, VIDEO = "td_local_status", "td_large_plan", "td_video_inventory"


def inventory():
    base = Path(os.environ["LOCALAPPDATA"])
    if base.drive.upper() != "C:" or not base.is_absolute() or ".." in base.parts:
        raise PermissionError
    path = base / "DriveLocal" / "ESPACIO-01" / "VIDEOS-01.csv"
    for entry in [*reversed(path.parents), path]:
        meta = entry.lstat()
        if meta.st_file_attributes & 0x441400:
            raise PermissionError
    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > 32768:
        raise PermissionError
    with path.open("rb") as f:
        raw = f.read(32769)
    if len(raw) != meta.st_size:
        raise PermissionError
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";", strict=True)
    sizes = {}
    try:
        for row in rows:
            ref = row["referencia"]
            size = int(row["logico"])
            if ref not in REFS or ref in sizes or not 0 < size < 1024**3:
                raise PermissionError
            sizes[ref] = size
    except csv.Error:
        raise PermissionError from None
    if set(sizes) != set(REFS):
        raise PermissionError
    return sizes


def layout(size):
    if type(size) is not int or not 1 <= size <= MAX_SIZE:
        raise ValueError
    count = 1 if size <= 2_000_000_000 else (size + 1_899_999_999) // 1_900_000_000
    return dict(bytes=size, standard_parts=count, standard_format="TDMP1" if count > 1 else "single",
                encrypted_parts_upper_bound=(size + 1_899_905_403) // 1_899_905_404,
                encrypted_requires_native_check=True)


class Local:
    def __init__(self, role):
        if role not in ("sender", "reader"):
            raise ValueError
        self.role = role

    def authorize(self):
        if os.name != "nt":
            raise PermissionError

    def catalog(self):
        fields = [(STATUS, "Espacio real de C y capacidades locales", {}),
                  (PLAN, "Estimación por tamaño en bytes, modo estándar de 4.6.0",
                   {"bytes": dict(type="integer", minimum=1, maximum=MAX_SIZE)})]
        if self.role == "sender":
            fields.append((VIDEO, "Tamaño del inventario privado por referencia, sin abrir el video",
                           {"ref": dict(type="string", enum=REFS)}))
        return [dict(name=name, description=desc,
                     inputSchema=dict(type="object", properties=props, required=list(props),
                                      additionalProperties=False),
                     annotations=dict(readOnlyHint=True, destructiveHint=False,
                                      idempotentHint=True, openWorldHint=False))
                for name, desc, props in fields]

    def query(self, name, args):
        self.authorize()
        if type(args) is not dict:
            raise ValueError
        result = dict(role=self.role, can_execute=False, backup_verified=False,
                      removal_authorized=False, native_connected=False)
        if name == STATUS and not args:
            return dict(result, free_bytes=shutil.disk_usage("C:\\").free)
        if name == PLAN and set(args) == {"bytes"}:
            size = args["bytes"]
        elif (name == VIDEO and self.role == "sender" and set(args) == {"ref"}
              and args["ref"] in REFS):
            size = inventory()[args["ref"]]
            result.update(ref=args["ref"], snapshot_only=True)
        else:
            raise ValueError
        result.update(layout(size))
        free = shutil.disk_usage("C:\\").free
        estimate = RESERVE + size * (2 if self.role == "sender" else 1)
        return dict(result, free_bytes=free, estimated_minimum_bytes=estimate,
                    estimated_margin_bytes=free-estimate, quota_checked=False)


if __name__ == "__main__":
    if sys.argv[1:] not in (["sender"], ["reader"]):
        raise SystemExit(2)
    local = Local(sys.argv[1])
    raise SystemExit(serve(local, local.catalog, "td-eva-local"))
