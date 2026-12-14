"""Local metadata only. Estimates never authorize transfer or release of originals."""
from collections import Counter
from itertools import combinations
import json
from math import comb
import os
from pathlib import Path
import re
import shutil
import sys
import winreg

from v01_preflight import checked, require


TARGET = 30_000_000_000
MARGIN = 200_000_000
CAPABILITIES = {"can_send": False, "can_remove": False}


def _identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink]


def _inventory():
    require(os.name == "nt" and sys.flags.isolated and sys.flags.dont_write_bytecode
            and sys.flags.no_site)
    home = Path.home()
    local = Path(os.environ["LOCALAPPDATA"])
    require(home.drive.upper() == "C:" and local == home / "AppData" / "Local")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
        value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
    downloads = Path(os.path.expandvars(value))
    require(downloads == home / "Downloads")
    checked(downloads, True)
    manifest = local / "DriveLocal" / "ESPACIO-01" / "descargas-1909-final-01.json"
    before = checked(manifest, False)
    require(0 < before.st_size < 131072)
    with manifest.open("rb") as stream:
        require(_identity(os.fstat(stream.fileno())) == _identity(before))
        raw = stream.read(131073)
    require(len(raw) == before.st_size and _identity(checked(manifest, False)) == _identity(before))
    records = json.loads(raw)
    require(type(records) is list and 0 < len(records) <= 100)
    return downloads, records


def _current(row, downloads):
    path = Path(row["path"])
    require(path.is_relative_to(downloads) and path != downloads)
    require(not any(part in (".", "..") or part.rstrip(" .") != part
                    for part in path.parts[1:]))
    # No traversal, opening of video files or fallback to a different directory.
    info = checked(path, False)
    require(_identity(info) == row["identity"] and info.st_ino != 0)
    size, physical = row["logical"], row["physical"]
    require(type(size) is int and size == info.st_size and size > 0)
    require(type(physical) is int and 0 <= physical <= size + 65536)
    method = "ordinary" if size <= 2_000_000_000 else "multipart"
    require(row["method"] == method)
    return (info.st_dev, info.st_ino)


def _totals(rows):
    return dict(count=len(rows), logical_bytes=sum(r["logical"] for r in rows),
                physical_bytes=sum(r["physical"] for r in rows))


def _plan(ready, free, multipart):
    need = TARGET + MARGIN - free
    if need <= 0:
        return dict(status="target_met", refs=[], **_totals([]), projected_free_bytes=free)
    first = ready.get("V01")
    if not first or first.get("old") != "V01" or first["method"] != "ordinary":
        return {"status": "first_unavailable"}
    pool = [r for ref, r in ready.items() if ref != "V01" and
            (multipart or r["method"] == "ordinary")]
    pool.sort(key=lambda r: (-r["physical"], r["local_ref"]))
    # A largest-first prefix determines minimum count. Minimize logical traffic
    # among ties if bounded. Multipart estimates require a representative.
    chosen = [first]
    missing = need - first["physical"]
    for row in pool:
        if missing <= 0:
            break
        chosen.append(row)
        missing -= row["physical"]
    if missing > 0:
        return {"status": "insufficient"}
    if multipart and not any(r["method"] == "multipart" for r in chosen):
        return {"status": "multipart_not_needed"}
    n = len(chosen) - 1
    if comb(len(pool), n) <= 100_000:
        choices = (combo for combo in combinations(pool, n)
                   if first["physical"] + sum(r["physical"] for r in combo) >= need
                   and (not multipart or any(r["method"] == "multipart" for r in combo)))
        chosen = [first, *min(choices, key=lambda combo: sum(r["logical"] for r in combo))]
    totals = _totals(chosen)
    return dict(status="estimate_only", refs=[r["local_ref"] for r in chosen],
                **totals, projected_free_bytes=free + totals["physical_bytes"])


def batch():
    """Read only the fixed local inventory and current NTFS metadata."""
    try:
        downloads, records = _inventory()
        refs = Counter(r["local_ref"] for r in records)
        unique, duplicates = {}, set()
        stale = 0
        for row in records:
            if row.get("video") is not True:
                continue
            try:
                identity = _current(row, downloads)
            except (OSError, ValueError, TypeError, KeyError):
                stale += 1
                continue
            if identity in unique:
                duplicates.add(identity)
            else:
                unique[identity] = row
        ready = {}
        for identity, row in unique.items():
            ref = row["local_ref"]
            if (identity not in duplicates and refs[ref] == 1 and isinstance(ref, str)
                    and re.fullmatch(r"V0[1-5]|DL[0-9]{2}", ref)
                    and row.get("status") == "ready_metadata"
                    and row.get("attempted") is False):
                ready[ref] = row
        free = shutil.disk_usage("C:\\").free
        groups = {}
        for method in ("ordinary", "multipart"):
            group = [r for r in unique.values() if r["method"] == method]
            eligible = sum(r["method"] == method for r in ready.values())
            groups[method] = dict(**_totals(group), ready_metadata=eligible,
                                  pending=len(group) - eligible)
        totals = _totals(unique.values())
        return dict(video_count=totals.pop("count"), **totals, by_method=groups,
                    ready_metadata=len(ready), pending=len(unique) - len(ready),
                    stale_or_unsafe=stale, duplicate_identities=len(duplicates),
                    free_bytes=free, target_bytes=TARGET, margin_bytes=MARGIN,
                    gap_bytes=max(0, TARGET - free), allocation_source="prior_inventory",
                    plans=dict(ordinary_only=_plan(ready, free, False),
                               with_multipart=_plan(ready, free, True)), **CAPABILITIES)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return dict(error="inventory_unavailable", **CAPABILITIES)
