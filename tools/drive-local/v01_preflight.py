"""Read only the existing private inventory and NTFS attributes, never video bytes."""
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import winreg


def require(ok):
    if not ok:
        raise ValueError


def checked(path, directory):
    require(path.drive.upper() == "C:" and path.is_absolute())
    for part in path.parts[1:]:
        require(not any(c in part for c in ":/") and not part.endswith((" ", ".")))
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        require(not info.st_file_attributes & 0x5c1400)
        if component != path or directory:
            require(stat.S_ISDIR(info.st_mode))
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return info


def preflight():
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
    require(len(sys.argv) == 1 and os.name == "nt")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
        value, _ = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")
    downloads = Path(os.path.expandvars(value))
    home = Path.home()
    require(downloads == home / "Downloads")
    checked(downloads, True)
    local = Path(os.environ["LOCALAPPDATA"])
    require(local == home / "AppData" / "Local")
    manifest = local / "DriveLocal" / "ESPACIO-01" / "descargas-1909-final-01.json"
    meta = checked(manifest, False)
    require(0 < meta.st_size < 131072)
    with manifest.open("rb") as stream:
        raw = stream.read(131073)
    require(len(raw) == meta.st_size)
    row, = [r for r in json.loads(raw) if r.get("local_ref") == "V01"]
    require(row["old"] == "V01" and row["status"] == "ready_metadata"
            and row["method"] == "ordinary" and row["video"] is True)
    path = Path(row["path"])
    require(path.is_relative_to(downloads) and path != downloads)
    info = checked(path, False)
    same = [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink] == row["identity"]
    require(0 < info.st_size <= 2_000_000_000 and info.st_size == row["logical"])
    minimum = 10 * 1024**3 + 2 * info.st_size
    free = shutil.disk_usage("C:\\").free
    return dict(source_metadata_match=same, minimum_bytes=minimum, free_bytes=free,
                margin_bytes=free-minimum, prior_attempt_flag=row["attempted"],
                current_hash_checked=False, native_queue_checked=False,
                effective_audience_checked=False, paired_hosts_verified=False,
                can_send=False, can_remove=False)


if __name__ == "__main__":
    try:
        print(json.dumps(preflight()))
    except Exception:
        print('{"error":"preflight_unavailable","can_send":false,"can_remove":false}')
        raise SystemExit(2)
