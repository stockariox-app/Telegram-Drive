"""Read-only Windows WebClient view. No HTTP client, Telegram session or file reads."""
import ctypes as ct
from ctypes import wintypes as wt
from collections import Counter
from hashlib import sha256
import hmac
import os
from pathlib import Path
import re
import secrets
import stat
import struct


_FOLDERS_HASH = "3529bb5a105674d47936f5d676509259066a15b655089acfeead44d66c026f63"
_SELECTORS = tuple(f"{n:02d}" for n in range(1, 14))
_ROOT = "T:\\"
_UNSAFE = 0x5c1400  # reparse, offline, recall, pinned cloud, unpinned cloud
_LIMIT = 1000
_META = {"metadata_only": True, "scope": "mounted_view", "native_completeness": "unknown"}
_TYPES = {
    "video": "mp4 m4v mov mkv mpg mpeg webm wmv avi m2ts mts flv 3gp",
    "audio": "mp3 flac wav aac m4a ogg opus",
    "image": "jpeg jpg png gif webp bmp heic avif tif tiff",
    "document": "pdf doc docx xls xlsx odt ods ppt pptx txt csv md",
    "archive": "zip rar 7z tar bz2 gz xz",
}
_BY_EXTENSION = {e: k for k, extensions in _TYPES.items() for e in extensions.split()}
CATEGORIES = (*_TYPES, "other")
# Extension alone cannot identify private or business ownership, or a video's genre.
_REVIEW_OPTIONS = {"video": ("05", "06", "07", "08"), "audio": ("09",), "image": ("11",)}
_PROTECTED = {"01", "02", "03", "04", "10"}


def _require(ok):
    if not ok:
        raise ValueError


def _dll(name):
    return ct.WinDLL(name + ".dll", winmode=0x800, use_last_error=True)


def _regular(k, path):
    _require(path.anchor == "C:\\" and k.GetDriveTypeW("C:\\") == 3)
    for component in (*reversed(path.parents), path):
        _require(not component.name.endswith((" ", ".")) and ":" not in component.name)
        info = component.lstat()
        _require(not info.st_file_attributes & _UNSAFE)
        if component == path:
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        else:
            _require(stat.S_ISDIR(info.st_mode))
    return info


def _names(k):
    source = Path(__file__).absolute().with_name("folders.txt")
    _require(0 < _regular(k, source).st_size <= 2048)
    with source.open("rb") as file:
        data = file.read(2049)
    _require(len(data) <= 2048)
    names = data.decode("utf-8-sig").splitlines()
    _require(len(names) == 13 and sha256("\n".join(names).encode()).hexdigest() == _FOLDERS_HASH)
    return dict(zip(_SELECTORS, names, strict=True))


def _listeners():
    # TCP_TABLE_OWNER_PID_LISTENER, both IP families. Require one loopback owner.
    query = _dll("iphlpapi").GetExtendedTcpTable
    candidates = []
    for family, stride, port_at in ((2, 24, 8), (23, 56, 20)):
        size = wt.DWORD()
        _require(query(None, ct.byref(size), False, family, 3, 0) == 122)
        _require(4 <= size.value <= 8 * 1024**2)
        data = ct.create_string_buffer(size.value)
        _require(query(data, ct.byref(size), False, family, 3, 0) == 0)
        count = struct.unpack_from("<I", data)[0]
        _require(4 + stride * count <= len(data))
        for offset in range(4, 4 + stride * count, stride):
            if struct.unpack_from(">H", data, offset + port_at)[0] != 8551:
                continue
            _require(family == 2 and data[offset+4:offset+8] == b"\x7f\0\0\1")
            candidates.append(struct.unpack_from("<I", data, offset + 20)[0])
    pid, = candidates
    return pid


def _version(path):
    dll = _dll("version")
    length = dll.GetFileVersionInfoSizeW(str(path), None)
    _require(0 < length <= 1024**2)
    data = ct.create_string_buffer(length)
    _require(dll.GetFileVersionInfoW(str(path), 0, length, data))

    def query(key):
        out, size = ct.c_void_p(), wt.UINT()
        _require(dll.VerQueryValueW(data, key, ct.byref(out), ct.byref(size)))
        _require(out.value and size.value)
        return out, size.value

    table, size = query(r"\VarFileInfo\Translation")
    _require(size >= 4)
    lang, page = struct.unpack("<HH", ct.string_at(table, 4))
    for key, expected in (("ProductName", "Telegram Drive"), ("ProductVersion", "4.6.0")):
        value, chars = query(f"\\StringFileInfo\\{lang:04x}{page:04x}\\{key}")
        _require(chars == len(expected) + 1 and ct.wstring_at(value, chars-1) == expected)


def _owner(k):
    pid = _listeners()
    k.OpenProcess.restype = wt.HANDLE
    process = wt.HANDLE(k.OpenProcess(0x1000, False, pid))  # QueryLimitedInformation
    _require(process.value)
    try:
        exe = ct.create_unicode_buffer(32768)
        n = wt.DWORD(len(exe))
        _require(k.QueryFullProcessImageNameW(process, 0, exe, ct.byref(n)))
        path = Path(exe.value)
        _require(path == Path.home() / "AppData" / "Local" / "Telegram Drive" / "app.exe")
        identity = _regular(k, path)
        _version(path)
        times = (wt.FILETIME * 4)()
        _require(k.GetProcessTimes(process, *(ct.byref(t) for t in times)))
        return pid, bytes(times[0]), identity.st_ino, identity.st_mtime_ns
    finally:
        k.CloseHandle(process)


def _mapping(k, secret):
    # Compare only ephemeral commitments. Do not retain, return or reuse a DAV URL.
    buf = ct.create_unicode_buffer(2048)
    size = wt.DWORD(len(buf))
    try:
        _require(_dll("mpr").WNetGetConnectionW("T:", buf, ct.byref(size)) == 0)
        _require(re.fullmatch(r"\\\\127\.0\.0\.1@8551\\DavWWWRoot\\dav\\[a-f0-9]{64}\\?", buf.value))
        target = hmac.digest(secret, buf.value[1:].encode("ascii"), "sha256")
        _require(k.QueryDosDeviceW("T:", buf, len(buf)))
        prefix = r"\Device\WebDavRedirector\;T:"
        _require(buf.value.startswith(prefix))
        suffix = buf.value[buf.value.index("\\", len(prefix)):]
        _require(hmac.compare_digest(target, hmac.digest(secret, suffix.encode("ascii"), "sha256")))
        _require(k.GetDriveTypeW(_ROOT) == 4)
        return target
    finally:
        ct.memset(ct.addressof(buf), 0, ct.sizeof(buf))


def _directory(k, path):
    attrs = k.GetFileAttributesW(path)
    _require(attrs != -1 and attrs & 0x10 and not attrs & _UNSAFE)


def _list(k, path):
    """Use only directory enumeration, with no opening or stat of child files."""
    _directory(k, path)
    record = wt.WIN32_FIND_DATAW()
    k.FindFirstFileW.restype = wt.HANDLE
    handle = wt.HANDLE(k.FindFirstFileW(path.rstrip("\\") + "\\*", ct.byref(record)))
    result = []
    if handle.value == wt.HANDLE(-1).value:
        _require(ct.get_last_error() == 2)
        return result, False
    try:
        while True:
            if record.cFileName not in {".", ".."}:
                if len(result) == _LIMIT:
                    return result, True
                result.append((record.cFileName, record.dwFileAttributes,
                               record.nFileSizeHigh << 32 | record.nFileSizeLow,
                               bytes(record.ftLastWriteTime)))
            if not k.FindNextFileW(handle, ct.byref(record)):
                _require(ct.get_last_error() == 18)
                return result, False
    finally:
        k.FindClose(handle)


def _safe(name):
    return (name == name.strip() and not name.endswith(".")
            and not re.search(r'[\x00-\x1f<>:"/\\|?*~]|\s\(-?\d+\)(?:\.|$)', name)
            and not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name))


class Catalog:
    """Public selectors are the two-digit slots only. Refs do not grant any permissions."""

    def __init__(self):
        self._secret = secrets.token_bytes(32)
        self._issued = {}

    def folders(self):
        return self._request(None)

    def files(self, folder: str):
        return self._listing(folder, None)

    def search(self, folder: str, category: str):
        _require(type(category) is str and category in CATEGORIES)
        return self._listing(folder, category)

    def _listing(self, folder, category):
        if type(folder) is not str or folder not in _SELECTORS:
            raise ValueError("invalid_folder")
        view = self._request(folder)
        visible = view["files"]
        issued = self._issued.setdefault(folder, set())
        issued.intersection_update(item["ref"] for item in visible)
        if category is not None:
            matches = [item for item in visible if item["category"] == category]
            view.update(files=matches, count=len(matches), bytes=sum(r["bytes"] for r in matches),
                        category=category, basis="extension")
        if not view["truncated"]:
            issued.update(item["ref"] for item in view["files"])
        return view

    def metadata(self, ref: str):
        _require(type(ref) is str and re.fullmatch(r"[a-f0-9]{32}", ref))
        folder, = [key for key, issued in self._issued.items() if ref in issued]
        # Re-enumerate the validated view. No reference can be used as a path.
        try:
            view = self._request(folder)
            _require(not view["truncated"])
            item, = [r for r in view["files"] if hmac.compare_digest(ref, r["ref"])]
        except Exception:
            self._issued[folder].discard(ref)
            raise
        return dict(_META, folder=folder, item=item, basis="extension",
                    metadata_revalidated=True, content_verified=False, partial=view["partial"])

    def organize(self, folder: str):
        _require(type(folder) is str and folder in _SELECTORS)
        return self._request(folder, preview=True)

    @staticmethod
    def _preview(view, present):
        source = view["folder"]
        groups = {}
        for item in view.pop("files"):
            category = item["category"]
            entry = groups.setdefault(category, dict(count=0, bytes=0))
            entry["count"] += 1
            entry["bytes"] += item["bytes"]
        for category, entry in groups.items():
            options = _REVIEW_OPTIONS.get(category, ("13",))
            # Avoid routing material out of private, server or business scopes.
            blocked = source in _PROTECTED or view["partial"] or source in options
            entry["suggested_sections"] = [] if blocked else [s for s in options if s in present]
            entry["review"] = "consider_sections" if entry["suggested_sections"] else "keep_in_place"
        return dict(view, categories=groups, basis="extension", preview_only=True,
                    approval_required=True, can_move=False, can_rename=False)

    def analyze(self, folder: str):
        _require(type(folder) is str and folder in _SELECTORS)
        view = self._request(folder)
        categories = {}
        sizes = Counter()
        for item in view.pop("files"):
            row = categories.setdefault(item["category"], {"count": 0, "bytes": 0})
            row["count"] += 1
            row["bytes"] += item["bytes"]
            if item["bytes"]:
                sizes[item["bytes"]] += 1
        return dict(view, categories=categories, same_size_groups=sum(n > 1 for n in sizes.values()),
                    same_size_candidates=sum(n for n in sizes.values() if n > 1),
                    same_size_is_proof=False)

    def _request(self, folder, *, preview=False):
        try:
            _require(os.name == "nt")
            k = _dll("kernel32")
            names = _names(k)
            owner, mount = _owner(k), _mapping(k, self._secret)
            entries, limited = _list(k, _ROOT)
            counts = Counter(name.casefold() for name, *_ in entries)
            present = {name for name, attrs, *_ in entries
                       if attrs & 0x10 and not attrs & _UNSAFE and counts[name.casefold()] == 1
                       and name in names.values()}
            if folder is None:
                view = dict(_META, expected_count=len(names), present_count=len(present),
                            folders=[{"folder": code, "present": name in present}
                                     for code, name in names.items()],
                            partial=limited or len(present) != len(names), truncated=limited)
            else:
                _require(not limited and names[folder] in present)
                _require(mount == _mapping(k, self._secret))
                _directory(k, _ROOT)
                path = _ROOT + names[folder]
                files, truncated = _list(k, path)
                _directory(k, path)
                binding = hmac.digest(self._secret, mount + repr(owner).encode("ascii"), "sha256")
                view = self._project(folder, files, truncated, binding)
                if preview:
                    view = self._preview(view, {s for s, name in names.items() if name in present})
            _require(mount == _mapping(k, self._secret) and owner == _owner(k))
            return view
        except Exception:
            pass
        raise RuntimeError("catalog_unavailable")

    def _project(self, folder, rows, truncated, mount):
        counts = Counter(name.casefold() for name, *_ in rows)
        projected = []
        for name, attrs, size, modified in rows:
            if attrs & (_UNSAFE | 0x10 | 0x40) or counts[name.casefold()] != 1 or not _safe(name):
                continue
            _, dot, suffix = name.rpartition(".")
            category = _BY_EXTENSION.get(suffix.lower(), "other") if dot else "other"
            tag = (b"catalog-v2\0" + mount + folder.encode("ascii") + modified + attrs.to_bytes(4, "big")
                   + size.to_bytes(8, "big") + name.encode("utf-16-le"))
            ref = hmac.digest(self._secret, tag, "sha256")[:16].hex()
            projected.append({"ref": ref, "bytes": size, "category": category})
        skipped = len(rows) - len(projected)
        return dict(_META, folder=folder, files=projected, count=len(projected),
                    bytes=sum(item["bytes"] for item in projected), partial=truncated or bool(skipped),
                    truncated=truncated, skipped=skipped)
