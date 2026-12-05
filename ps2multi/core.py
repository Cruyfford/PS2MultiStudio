"""
Cruyfford PS2 Multi-Game Studio - core engine.

Reads PS2 game ISOs (or extracted folders) without extracting them, detects
root-level file/folder conflicts between games, renames conflicting entries
to SAME-LENGTH names, patches the path strings inside each game's ELF/IRX,
generates SYSTEM.CNF + MULTI.XML + menu images for a Multiload-style launcher
(e.g. DMCJ_666.88) and writes a single bootable compilation ISO.
"""
from __future__ import annotations

import hashlib
import itertools
import io
import json
import os
import re
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import pycdlib
from PIL import Image, ImageDraw, ImageFont, ImageOps

SECTOR = 2048
COVER_SIZE = (130, 155)
BG_SIZE = (512, 512)
DVD5 = 4_700_372_992
DVD9 = 8_547_991_552
SCAN_EXT = (".IRX", ".ELF")
SCAN_MAX = 16 * 1024 * 1024
RESERVED_FIXED = {"SYSTEM.CNF", "MULTI.XML", "IMAGES"}

ProgressFn = Optional[Callable[[int, int, str], None]]
LogFn = Optional[Callable[[str], None]]


def _noop(*_a, **_k):
    pass


# --------------------------------------------------------------------------
# File access
# --------------------------------------------------------------------------
class IsoHandle:
    """One shared OS file handle per source ISO."""

    def __init__(self, path: str):
        self.path = path
        self._fp = None

    @property
    def fp(self):
        if self._fp is None or self._fp.closed:
            self._fp = open(self.path, "rb")
        return self._fp

    def close(self):
        if self._fp is not None:
            self._fp.close()
            self._fp = None


class SliceFile(io.RawIOBase):
    """Read-only window [start, start+length) over a shared IsoHandle."""

    def __init__(self, handle: IsoHandle, start: int, length: int):
        super().__init__()
        self.h, self.start, self.length, self.pos = handle, start, length, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        if whence == 0:
            self.pos = off
        elif whence == 1:
            self.pos += off
        else:
            self.pos = self.length + off
        self.pos = max(0, min(self.pos, self.length))
        return self.pos

    def read(self, n=-1):
        left = self.length - self.pos
        if n is None or n < 0 or n > left:
            n = left
        if n <= 0:
            return b""
        fp = self.h.fp
        fp.seek(self.start + self.pos)
        data = fp.read(n)
        self.pos += len(data)
        return data

    def readinto(self, b):
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)


@dataclass
class FileEntry:
    rel: str                     # "DATA/FOO.AFS" (upper case, '/' separated)
    size: int
    kind: str                    # 'iso' | 'fs' | 'bytes'
    path: str = ""               # fs path
    offset: int = 0              # iso byte offset
    handle: Optional[IsoHandle] = None
    data: Optional[bytes] = None
    _hash: Optional[str] = None

    def open(self):
        if self.kind == "iso":
            return SliceFile(self.handle, self.offset, self.size)
        if self.kind == "fs":
            return open(self.path, "rb")
        return io.BytesIO(self.data or b"")

    def read_all(self) -> bytes:
        if self.kind == "bytes":
            return self.data or b""
        f = self.open()
        try:
            return f.read()
        finally:
            f.close()

    def digest(self) -> str:
        if self._hash is None:
            h = hashlib.blake2b(digest_size=20)
            f = self.open()
            try:
                while True:
                    chunk = f.read(4 * 1024 * 1024)
                    if not chunk:
                        break
                    h.update(chunk)
            finally:
                f.close()
            self._hash = h.hexdigest()
        return self._hash


def unique_size(games) -> int:
    """Total size counting files shared by several games (same source) once."""
    seen, total = set(), 0
    for g in games:
        for r, f in g.files.items():
            if r == "SYSTEM.CNF" or r in g.exclude:
                continue
            k = (id(f.handle), f.offset, f.path, r) if f.kind != "bytes" else (id(f), r)
            if k not in seen:
                seen.add(k)
                total += f.size
    return total


def same_content(a: FileEntry, b: FileEntry) -> bool:
    if a.size != b.size:
        return False
    if a.kind == "iso" and b.kind == "iso" and a.handle is b.handle and a.offset == b.offset:
        return True
    return a.digest() == b.digest()


# --------------------------------------------------------------------------
# Game model
# --------------------------------------------------------------------------
@dataclass
class PathRef:
    file: str
    offset: int
    text: str


@dataclass
class Game:
    source: str
    title: str = ""
    description: str = ""
    cover: str = ""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    kind: str = "iso"
    elf: str = ""
    vmode: str = "NTSC"
    volume: str = ""
    files: Dict[str, FileEntry] = field(default_factory=dict)
    refs: List[PathRef] = field(default_factory=list)
    mentions_system_cnf: bool = False
    rename_overrides: Dict[str, str] = field(default_factory=dict)
    patch_toggles: Dict[str, bool] = field(default_factory=dict)
    custom_patches: List[Tuple[str, str]] = field(default_factory=list)
    extra_scan: List[str] = field(default_factory=list)
    handle: Optional[IsoHandle] = None
    serial: str = ""
    auto_title: str = ""
    padding: Dict[str, Tuple[int, int]] = field(default_factory=dict)  # rel -> (size, byte value)
    padding_scanned: bool = False
    shrink: List[str] = field(default_factory=list)
    exclude: set = field(default_factory=set)       # files not copied (e.g. old launcher)
    from_compilation: str = ""

    @property
    def total_size(self) -> int:
        return sum(f.size for r, f in self.files.items() if r != "SYSTEM.CNF" and r not in self.exclude)

    def tops(self) -> Dict[str, List[str]]:
        out: Dict[str, List[str]] = {}
        for rel in self.files:
            if rel == "SYSTEM.CNF" or rel in self.exclude or not is_ascii_path(rel):
                continue
            out.setdefault(rel.split("/")[0], []).append(rel)
        return out

    def scan_targets(self) -> List[str]:
        t = []
        for rel, f in self.files.items():
            if f.size > SCAN_MAX or rel in self.exclude:
                continue
            if rel == self.elf or rel.endswith(SCAN_EXT) or rel in self.extra_scan:
                t.append(rel)
        return sorted(set(t), key=lambda r: (r != self.elf, r))

    def to_json(self) -> dict:
        return {
            "source": self.source, "title": self.title, "description": self.description,
            "cover": self.cover, "uid": self.uid,
            "rename_overrides": self.rename_overrides, "patch_toggles": self.patch_toggles,
            "custom_patches": [list(p) for p in self.custom_patches], "extra_scan": self.extra_scan,
            "auto_title": self.auto_title, "elf": self.elf,
            "padding": {k: list(v) for k, v in self.padding.items()},
            "padding_scanned": self.padding_scanned, "shrink": self.shrink,
        }


_REF_RE = re.compile(rb"(?i)cdrom0?:[\\/]?[\x20-\x7e]{1,120}")
_BOOT_RE = re.compile(r"(?im)^\s*BOOT2\s*=\s*cdrom0?:\\?([^;\r\n]+)")
_VMODE_RE = re.compile(r"(?im)^\s*VMODE\s*=\s*(\w+)")


def _is_raw_cd(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        return head[:12] == b"\x00" + b"\xff" * 10 + b"\x00"
    except OSError:
        return False


def _decode_name(raw: bytes) -> str:
    for enc in ("ascii", "utf-8", "gbk", "shift_jis"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _walk_iso(iso):
    """Walk ISO9660 records directly (no UTF-8 assumption — compilation discs often
    carry GBK/Shift-JIS file names)."""
    root = iso.get_record(iso_path="/")
    stack = [(root, "")]
    while stack:
        rec, prefix = stack.pop()
        for ch in rec.children:
            if ch.is_dot() or ch.is_dotdot():
                continue
            name = _decode_name(ch.file_identifier()).split(";")[0].rstrip(".")
            if not name:
                continue
            if ch.is_dir():
                stack.append((ch, prefix + name + "/"))
            else:
                yield prefix + name, ch


def is_ascii_path(rel: str) -> bool:
    return all(32 < ord(c) < 127 for c in rel.replace("/", ""))


def load_game(path: str, progress: ProgressFn = None) -> Game:
    progress = progress or _noop
    g = Game(source=os.path.abspath(path))
    if os.path.isdir(path):
        g.kind = "fs"
        all_files = []
        for root, _dirs, fnames in os.walk(path):
            for fn in fnames:
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, path).replace(os.sep, "/").upper()
                all_files.append((rel, full))
        for i, (rel, full) in enumerate(all_files):
            g.files[rel] = FileEntry(rel, os.path.getsize(full), "fs", path=full)
            if i % 200 == 0:
                progress(i, len(all_files), rel)
        g.volume = os.path.basename(os.path.normpath(path))
    else:
        if _is_raw_cd(path):
            raise ValueError("raw_cd")
        g.kind = "iso"
        g.handle = IsoHandle(path)
        iso = pycdlib.PyCdlib()
        try:
            iso.open(path)
        except Exception:
            raise ValueError("bad_iso")
        try:
            g.volume = iso.pvd.volume_identifier.decode("ascii", "ignore").strip()
            entries = list(_walk_iso(iso))
            for i, (rel, rec) in enumerate(entries):
                rel = rel.upper()
                if rel in g.files:           # multi-extent duplicate record
                    continue
                g.files[rel] = FileEntry(rel, rec.get_data_length(), "iso",
                                         offset=rec.extent_location() * SECTOR, handle=g.handle)
                if i % 200 == 0:
                    progress(i, len(entries), rel)
        finally:
            iso.close()

    cnf = g.files.get("SYSTEM.CNF")
    if not cnf:
        raise ValueError("no_system_cnf")
    txt = cnf.read_all().decode("latin-1", "ignore")
    m = _BOOT_RE.search(txt)
    if not m:
        raise ValueError("no_boot2")
    g.elf = m.group(1).strip().replace("\\", "/").upper()
    if g.elf not in g.files:
        raise ValueError("elf_missing:" + g.elf)
    vm = _VMODE_RE.search(txt)
    g.vmode = vm.group(1).upper() if vm else "NTSC"
    g.title = g.volume if g.volume and not g.volume.upper().startswith("CDROM") else g.elf
    g.auto_title = g.title
    g.serial = serial_from_elf(g.elf)
    rescan(g)
    return g


def _parse_compilation(base: Game):
    """Return (items, launcher_files) if base is a multi-game disc, else None.
    items: list of dicts {elf, title, desc, image}"""
    items, launcher = [], {"SYSTEM.CNF", base.elf}
    if "MULTI.XML" in base.files:
        xml = base.files["MULTI.XML"].read_all().decode("latin-1", "ignore")
        launcher.add("MULTI.XML")
        for blk in _ITEM_RE.findall(xml):
            items.append({"elf": _iso_rel(_tag(blk, "path")), "title": _tag(blk, "name"),
                          "desc": _tag(blk, "description"), "image": _iso_rel(_tag(blk, "image"))})
        launcher |= {r for r in base.files if r.startswith("IMAGES/")}
    elif "CRLN/MENU.CFG" in base.files:
        cfg = base.files["CRLN/MENU.CFG"].read_all().decode("latin-1", "ignore")
        for line in cfg.splitlines():
            if line.startswith("ITEM="):
                path = line[5:].split("|")[0]
                items.append({"elf": _iso_rel(path), "title": "", "desc": "", "image": ""})
        launcher |= {r for r in base.files if r.startswith("CRLN/")}
    else:
        return None
    return items, launcher


def expand_compilation(base: Game, cover_dir: str = "") -> List[Game]:
    """Split an existing multi-game disc (Multiload/DMCJ or Cruyfford Launcher)
    into its games. Small ELFs (< 1MB, e.g. LaunchELF/HDTV) are treated as tools."""
    parsed = _parse_compilation(base)
    if not parsed:
        return [base]
    items, launcher = parsed
    tools = {it["elf"] for it in items if it["elf"] in base.files and base.files[it["elf"]].size < 1024 * 1024}
    launcher |= tools
    out = []
    src_name = os.path.basename(base.source)
    for it in items:
        elf = it["elf"]
        if elf not in base.files or elf in tools:
            continue
        g = Game(source=base.source, kind=base.kind, handle=base.handle, files=base.files,
                 vmode=base.vmode, volume=base.volume)
        g.elf = elf
        g.title = ascii_clean(it["title"]) or it["title"] or elf
        g.description = it["desc"] if it["desc"] != it["title"] else ""
        g.auto_title = ""            # keep the compilation's own name
        g.serial = serial_from_elf(elf)
        g.exclude = set(launcher)
        g.from_compilation = src_name
        img = it["image"]
        if cover_dir and img in base.files:
            os.makedirs(cover_dir, exist_ok=True)
            cp = os.path.join(cover_dir, f"{g.uid}.jpg")
            with open(cp, "wb") as f:
                f.write(base.files[img].read_all())
            g.cover = cp
        rescan(g)
        out.append(g)
    return out or [base]


def load_games(path: str, progress: ProgressFn = None, cover_dir: str = "") -> List[Game]:
    return expand_compilation(load_game(path, progress), cover_dir)


def rescan(g: Game):
    g.refs = []
    g.mentions_system_cnf = False
    for rel in g.scan_targets():
        data = g.files[rel].read_all()
        for m in _REF_RE.finditer(data):
            raw = m.group(0).split(b"\x00")[0]
            g.refs.append(PathRef(rel, m.start(), raw.decode("ascii", "ignore")))
        if rel == g.elf and b"SYSTEM.CNF" in data.upper():
            g.mentions_system_cnf = True


# --------------------------------------------------------------------------
# Padding / dummy file detection (shrink)
# --------------------------------------------------------------------------
PAD_MIN = 512 * 1024          # ignore files smaller than this
PAD_STUB = SECTOR             # shrunk file keeps 1 sector of the same byte
_PAD_NAME = re.compile(r"(?i)(DUMMY|PADDING|PAD\b|ZERO|FILLER|NULL|BLANK|_DUMMY)")


def _uniform(chunk: bytes) -> Optional[int]:
    if not chunk:
        return None
    v = chunk[0]
    return v if chunk.count(v) == len(chunk) else None


def scan_padding(g: Game, progress: ProgressFn = None, stop=None) -> Dict[str, Tuple[int, int]]:
    """Find files made of one repeated byte (usually 0x00) — disc padding/dummy files."""
    progress = progress or _noop
    found: Dict[str, Tuple[int, int]] = {}
    targets = set(g.scan_targets())
    cands = [(r, f) for r, f in g.files.items()
             if f.size >= PAD_MIN and r not in targets and r != "SYSTEM.CNF" and r not in g.exclude]
    total = sum(f.size for _, f in cands) or 1
    done = 0
    for rel, fe in sorted(cands, key=lambda x: -x[1].size):
        fp = fe.open()
        try:
            # quick samples: start / middle / end
            samples = []
            for off in (0, fe.size // 2, max(0, fe.size - 65536)):
                fp.seek(off)
                samples.append(fp.read(65536))
            vals = {_uniform(x) for x in samples}
            if len(vals) != 1 or None in vals:
                done += fe.size
                progress(done // 1048576, total // 1048576, rel)
                continue
            v = vals.pop()
            # full verification
            fp.seek(0)
            ok, pos = True, 0
            pattern = bytes([v]) * (4 * 1024 * 1024)
            while True:
                chunk = fp.read(4 * 1024 * 1024)
                if not chunk:
                    break
                if chunk != pattern[:len(chunk)]:
                    ok = False
                    break
                pos += len(chunk)
                progress((done + pos) // 1048576, total // 1048576, rel)
            if ok:
                found[rel] = (fe.size, v)
        finally:
            fp.close()
        done += fe.size
        progress(done // 1048576, total // 1048576, rel)
    g.padding = found
    g.padding_scanned = True
    # default selection: everything found that the ELF doesn't name explicitly
    g.shrink = [r for r in found if not padding_referenced(g, r)]
    return found


def padding_referenced(g: Game, rel: str) -> bool:
    name = rel.split("/")[-1].upper()
    return any(name in r.text.upper() for r in g.refs)


def padding_name_hint(rel: str) -> bool:
    return bool(_PAD_NAME.search(rel.split("/")[-1]))


def shrink_savings(g: Game) -> int:
    return sum(max(0, g.padding[r][0] - PAD_STUB) for r in g.shrink if r in g.padding)


# --------------------------------------------------------------------------
# Online metadata: covers (xlenore/ps2-covers) + names (PCSX2 GameIndex)
# --------------------------------------------------------------------------
COVER_URLS = (
    "https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/{serial}.jpg",
)
GAMEINDEX_URL = "https://raw.githubusercontent.com/PCSX2/pcsx2/master/bin/resources/GameIndex.yaml"
_SERIAL_RE = re.compile(r"^([A-Z]{4})[_-](\d{3})\.?(\d{2})")


def serial_from_elf(elf: str) -> str:
    m = _SERIAL_RE.match(elf.split("/")[-1].upper())
    return f"{m.group(1)}-{m.group(2)}{m.group(3)}" if m else ""


def _http_get(url: str, timeout=20) -> Optional[bytes]:
    import urllib.request
    import urllib.error
    req = urllib.request.Request(url, headers={"User-Agent": "PS2MultiStudio/1.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None


class MetaDB:
    """Cached online lookups. cache_dir holds covers/ and GameIndex.yaml."""

    def __init__(self, cache_dir: str):
        self.dir = cache_dir
        os.makedirs(os.path.join(cache_dir, "covers"), exist_ok=True)
        self._names: Optional[Dict[str, str]] = None

    def names(self, log: LogFn = None) -> Dict[str, str]:
        if self._names is not None:
            return self._names
        import time
        path = os.path.join(self.dir, "GameIndex.yaml")
        fresh = os.path.isfile(path) and time.time() - os.path.getmtime(path) < 30 * 86400
        if not fresh:
            data = _http_get(GAMEINDEX_URL, timeout=40)
            if data and len(data) > 100000:
                with open(path, "wb") as f:
                    f.write(data)
            elif log:
                log("! GameIndex download failed")
        self._names = {}
        if os.path.isfile(path):
            cur, best = None, {}
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    m = re.match(r"^([A-Z]{4}-\d{5}):", line)
                    if m:
                        cur = m.group(1)
                        continue
                    if cur:
                        m = re.match(r'^\s+(name-en|name):\s*"(.*)"\s*$', line)
                        if m:
                            best.setdefault(cur, {})[m.group(1)] = m.group(2)
            for k, v in best.items():
                for key in ("name-en", "name"):
                    t = ascii_clean(v.get(key, ""))
                    if t and t == v.get(key, "").strip():
                        self._names[k] = t
                        break
        return self._names

    def cover(self, serial: str) -> str:
        if not serial:
            return ""
        path = os.path.join(self.dir, "covers", serial + ".jpg")
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
        miss = path + ".miss"
        if os.path.isfile(miss):
            return ""
        for u in COVER_URLS:
            data = _http_get(u.format(serial=serial))
            if data and data[:2] == b"\xff\xd8":
                with open(path, "wb") as f:
                    f.write(data)
                return path
        open(miss, "w").close()
        return ""

    def is_auto_cover(self, path: str) -> bool:
        return bool(path) and os.path.abspath(path).startswith(os.path.abspath(os.path.join(self.dir, "covers")))


def auto_meta(g: Game, db: MetaDB, log: LogFn = None, force=False) -> Tuple[bool, bool]:
    """Fill cover/title from the internet. Returns (cover_found, title_found)."""
    if not g.serial:
        return False, False
    got_c = got_t = False
    if force or not g.cover or db.is_auto_cover(g.cover):
        c = db.cover(g.serial)
        if c:
            g.cover = c
            got_c = True
    name = db.names(log).get(g.serial)
    if name and (force or g.title == g.auto_title or not g.title):
        g.title = name[:48].strip()
        g.auto_title = g.title
        got_t = True
    if log:
        log(f"  {g.serial}: cover={'✓' if got_c else '✗'} name={'✓ ' + name if got_t else '✗'}")
    return got_c, got_t


# --------------------------------------------------------------------------
# Extras (tools like LaunchELF / HDTV) and launcher settings
# --------------------------------------------------------------------------
@dataclass
class Extra:
    source: str
    title: str
    target: str
    description: str = ""
    cover: str = ""
    uid: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def to_json(self):
        return {"source": self.source, "title": self.title, "target": self.target,
                "description": self.description, "cover": self.cover, "uid": self.uid}


@dataclass
class Settings:
    loader: str = ""
    loader_name: str = "DMCJ_666.88"
    background: str = ""
    vmode: str = "NTSC"
    volume: str = "PS2_MULTI"
    output: str = ""
    # launcher: "crl" = Cruyfford Launcher (music/layouts/Arabic), "multiload" = DMCJ-style
    launcher_type: str = "crl"
    layout: str = "carousel"
    rtl: bool = True
    accent: str = "7C5CFF"
    header: str = ""
    music: str = ""
    music_volume: int = 80
    hint_lang: str = "ar"

    def to_json(self):
        return dict(self.__dict__)


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------
_D1 = re.compile(r"^[A-Z0-9_]+$")


def valid_83(name: str, is_dir=False) -> bool:
    if is_dir:
        return bool(_D1.match(name)) and len(name) <= 8
    stem, dot, ext = name.partition(".")
    return bool(_D1.match(stem)) and len(stem) <= 8 and (not dot or (bool(_D1.match(ext)) and len(ext) <= 3))


def valid_d1(name: str) -> bool:
    stem, dot, ext = name.partition(".")
    return bool(_D1.match(stem)) and (not dot or bool(_D1.match(ext))) and "." not in ext


_RENAME_CHARS = "123456789ABCDEFGHJKLMNPQRSTUVWXYZ0"


def gen_rename(name: str, used: set) -> str:
    stem, dot, ext = name.rpartition(".") if "." in name else (name, "", "")
    if not dot:
        stem = name
    for width in (1, 2, 3):
        if len(stem) < width:
            break
        base = stem[:-width]

        for combo in itertools.product(_RENAME_CHARS, repeat=width):
            cand_stem = base + "".join(combo)
            cand = cand_stem + (dot + ext if dot else "")
            if cand != name and cand.upper() not in used:
                return cand
    raise ValueError("cannot rename " + name)


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------
@dataclass
class Patch:
    file: str
    offset: int
    old: bytes
    new: bytes
    level: str          # high | med | low | custom
    context: str
    enabled: bool = True

    @property
    def key(self):
        return f"{self.file}@{self.offset:X}"


@dataclass
class Warn:
    uid: Optional[str]
    level: str          # info | warn | error
    code: str
    arg: str = ""


@dataclass
class Plan:
    renames: Dict[str, Dict[str, str]] = field(default_factory=dict)
    patches: Dict[str, List[Patch]] = field(default_factory=dict)
    warnings: List[Warn] = field(default_factory=list)
    shared: Dict[str, List[str]] = field(default_factory=dict)   # top -> uids sharing it
    layout: Dict[str, FileEntry] = field(default_factory=dict)
    total_size: int = 0


def reserved_names(settings: Settings, extras: List[Extra]) -> set:
    r = set(RESERVED_FIXED) | {"CRLN", "CRLAUNCH.ELF"}
    r.add(settings.loader_name.upper())
    for e in extras:
        r.add(e.target.upper())
    return r


def _ctx(data: bytes, start: int, end: int) -> str:
    s = data.rfind(b"\x00", max(0, start - 64), start) + 1
    if s <= 0:
        s = max(0, start - 64)
    e = data.find(b"\x00", end, end + 96)
    if e < 0:
        e = min(len(data), end + 96)
    return data[s:e].decode("ascii", "replace")


def _match_level(data: bytes, start: int) -> str:
    pre = data[max(0, start - 8):start].lower()
    if re.search(rb"cdrom0?:[\\/]?$", pre):
        return "high"
    if start >= 2 and data[start - 1:start] in (b"\\", b"/") and data[start - 2:start - 1] == b"\x00":
        return "med"
    return "low"


def find_patches(g: Game, renames: Dict[str, str]) -> List[Patch]:
    out: List[Patch] = []
    for rel in g.scan_targets():
        data = g.files[rel].read_all()
        for old, new in renames.items():
            ob = old.encode("ascii")
            pat = re.compile(rb"(?i)(?<=[\\/:\x00])" + re.escape(ob) + rb"(?=[\\/;\x00])")
            for m in pat.finditer(data):
                orig = m.group(0)
                nb = bytes((n | 0x20) if (o >= 0x61 and 0x41 <= n <= 0x5A) else n
                           for o, n in zip(orig, new.encode("ascii")))
                lvl = _match_level(data, m.start())
                p = Patch(rel, m.start(), orig, nb, lvl, _ctx(data, m.start(), m.end()),
                          enabled=lvl in ("high", "med"))
                if p.key in g.patch_toggles:
                    p.enabled = g.patch_toggles[p.key]
                out.append(p)
        for find, repl in g.custom_patches:
            fb, rb_ = find.encode("latin-1"), repl.encode("latin-1")
            if not fb or len(fb) != len(rb_):
                continue
            start = 0
            while True:
                i = data.find(fb, start)
                if i < 0:
                    break
                p = Patch(rel, i, fb, rb_, "custom", _ctx(data, i, i + len(fb)), True)
                if p.key + "#c" in g.patch_toggles:
                    p.enabled = g.patch_toggles[p.key + "#c"]
                out.append(p)
                start = i + 1
    return out


def analyze(games: List[Game], settings: Settings, extras: List[Extra],
            progress: ProgressFn = None) -> Plan:
    progress = progress or _noop
    plan = Plan()
    reserved = reserved_names(settings, extras)
    used = set(reserved)
    for g in games:
        used.update(t.upper() for t in g.tops())
    for g in games:
        plan.renames[g.uid] = {}

    all_tops = sorted({t for g in games for t in g.tops()})
    for ti, top in enumerate(all_tops):
        progress(ti, len(all_tops), top)
        owners = [g for g in games if top in g.tops()]
        buckets: List[dict] = []
        if top.upper() in reserved:
            buckets.append({"files": {}, "games": [], "reserved": True})
        for g in owners:
            ov = g.rename_overrides.get(top)
            if ov:
                plan.renames[g.uid][top] = ov
                used.add(ov.upper())
                continue
            subtree = {rel: g.files[rel] for rel in g.tops()[top]}
            placed = False
            for b in buckets:
                if b.get("reserved"):
                    continue
                if all(rel not in b["files"] or same_content(b["files"][rel], fe)
                       for rel, fe in subtree.items()):
                    b["files"].update({k: v for k, v in subtree.items() if k not in b["files"]})
                    b["games"].append(g)
                    placed = True
                    break
            if not placed:
                buckets.append({"files": dict(subtree), "games": [g]})
        for bi, b in enumerate(buckets):
            if b.get("reserved"):
                continue
            if len(b["games"]) > 1:
                plan.shared[top] = [x.uid for x in b["games"]]
            if bi == 0:
                continue
            new = gen_rename(top, used)
            used.add(new.upper())
            for g in b["games"]:
                plan.renames[g.uid][top] = new
    progress(len(all_tops), len(all_tops), "")

    for g in games:
        ren = plan.renames[g.uid]
        pats = find_patches(g, ren) if (ren or g.custom_patches) else []
        plan.patches[g.uid] = pats
        if not any(r.file == g.elf for r in g.refs):
            plan.warnings.append(Warn(g.uid, "warn", "no_refs"))
        if g.mentions_system_cnf:
            plan.warnings.append(Warn(g.uid, "warn", "sys_cnf"))
        for old, new in ren.items():
            if old == g.elf:
                continue
            hits = [p for p in pats if p.old.upper() == old.encode().upper() and p.enabled]
            if not hits:
                plan.warnings.append(Warn(g.uid, "error", "rename_no_hits", f"{old} → {new}"))
        for rel, fe in g.files.items():
            if fe.size >= 0xFFFFFFFF:
                plan.warnings.append(Warn(g.uid, "warn", "huge_file", rel))
        for old, new in ren.items():
            if len(old) != len(new):
                plan.warnings.append(Warn(g.uid, "error", "len_mismatch", f"{old} → {new}"))

    build_layout(plan, games)
    return plan


def apply_patches(data: bytes, patches: List[Patch]) -> bytes:
    buf = bytearray(data)
    for p in patches:
        if p.enabled and buf[p.offset:p.offset + len(p.old)] == p.old:
            buf[p.offset:p.offset + len(p.new)] = p.new
    return bytes(buf)


def build_layout(plan: Plan, games: List[Game]):
    layout: Dict[str, FileEntry] = {}
    skipped = set()
    for g in games:
        ren = plan.renames.get(g.uid, {})
        by_file: Dict[str, List[Patch]] = {}
        for p in plan.patches.get(g.uid, []):
            if p.enabled:
                by_file.setdefault(p.file, []).append(p)
        for rel, fe in g.files.items():
            if rel == "SYSTEM.CNF" or rel in g.exclude:
                continue
            if not is_ascii_path(rel):
                if rel not in skipped:
                    skipped.add(rel)
                    plan.warnings.append(Warn(g.uid, "info", "skip_nonascii", rel))
                continue
            parts = rel.split("/")
            parts[0] = ren.get(parts[0], parts[0])
            final = "/".join(parts)
            entry = fe
            if rel in g.shrink and rel in g.padding:
                size, v = g.padding[rel]
                stub = bytes([v]) * min(size, PAD_STUB)
                entry = FileEntry(final, len(stub), "bytes", data=stub)
            elif rel in by_file:
                data = apply_patches(fe.read_all(), by_file[rel])
                entry = FileEntry(final, len(data), "bytes", data=data)
            if final in layout:
                if not same_content(layout[final], entry):
                    plan.warnings.append(Warn(g.uid, "error", "layout_clash", final))
                continue
            layout[final] = entry
    plan.layout = layout
    plan.total_size = sum(f.size for f in layout.values())


def final_elf_name(plan: Plan, g: Game) -> str:
    parts = g.elf.split("/")
    parts[0] = plan.renames.get(g.uid, {}).get(parts[0], parts[0])
    return "/".join(parts)


# --------------------------------------------------------------------------
# Images / XML / CNF
# --------------------------------------------------------------------------
def _font(size):
    for name in ("arialbd.ttf", "DejaVuSans-Bold.ttf", "segoeuib.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_cover(src: str, title: str, size=COVER_SIZE) -> bytes:
    if src and os.path.isfile(src):
        im = Image.open(src).convert("RGB")
        im = ImageOps.fit(im, size, Image.LANCZOS)
    else:
        im = Image.new("RGB", size, (24, 22, 40))
        d = ImageDraw.Draw(im)
        for y in range(size[1]):
            c = int(40 + 60 * y / size[1])
            d.line([(0, y), (size[0], y)], fill=(c // 2, c // 3, c))
        d.rectangle([3, 3, size[0] - 4, size[1] - 4], outline=(124, 92, 255), width=2)
        f = _font(14)
        words, lines, cur = title.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) > size[0] - 16 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = t
        if cur:
            lines.append(cur)
        y = size[1] // 2 - len(lines) * 9
        for ln in lines[:6]:
            w = d.textlength(ln, font=f)
            d.text(((size[0] - w) / 2, y), ln, fill=(235, 235, 255), font=f)
            y += 18
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92, progressive=False, optimize=False)
    return out.getvalue()


def make_background(src: str) -> bytes:
    if src and os.path.isfile(src):
        im = ImageOps.fit(Image.open(src).convert("RGB"), BG_SIZE, Image.LANCZOS)
    else:
        im = Image.new("RGB", BG_SIZE)
        d = ImageDraw.Draw(im)
        for y in range(BG_SIZE[1]):
            t = y / BG_SIZE[1]
            d.line([(0, y), (BG_SIZE[0], y)], fill=(int(12 + 30 * t), int(10 + 8 * t), int(30 + 50 * t)))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92, progressive=False)
    return out.getvalue()


def ascii_clean(s: str) -> str:
    s = s.replace("<", "(").replace(">", ")").replace("&", "and")
    return "".join(ch for ch in s if 32 <= ord(ch) < 127).strip()


def make_multi_xml(items: List[Tuple[str, str, str, str]], background: str) -> bytes:
    """items: (name, elf_iso_name, description, image_iso_name)"""
    nl = "\r\n"
    out = ["", "<multiload>", ""]
    for name, elf, desc, img in items:
        p = "\\".join(elf.split("/"))
        out += [
            "\t<item> ", "\t\t<name> ", "\t\t\t" + ascii_clean(name), "\t\t</name>",
            "\t\t<path> ", f"\t\t\tcdrom0:\\{p};1", "\t\t</path>",
            "\t\t<description> ", "\t\t\t" + (ascii_clean(desc) or " "), "\t\t</description>",
            "\t\t<image> ", f"\t\t\tcdrom0:\\IMAGES\\{img};1", "\t\t</image>",
            "\t</item>", "",
        ]
    out += ["\t<background> ", f"\t\t\tcdrom0:\\IMAGES\\{background};1", "\t</background>",
            "</multiload>", ""]
    return nl.join(out).encode("ascii")


def make_system_cnf(loader_name: str, vmode: str) -> bytes:
    return (f"BOOT2 = cdrom0:\\{loader_name};1\r\nVER = 1.00\r\nVMODE = {vmode}\r\n").encode("ascii")


# --------------------------------------------------------------------------
# Import from an existing compilation (loader + background + tools)
# --------------------------------------------------------------------------
_ITEM_RE = re.compile(r"(?is)<item>(.*?)</item>")


def _tag(block, tag):
    m = re.search(rf"(?is)<{tag}>(.*?)</{tag}>", block)
    return m.group(1).strip() if m else ""


def import_compilation(path: str, workdir: str) -> dict:
    """Returns {'loader': path, 'loader_name': str, 'background': path,
    'items': [{'title','elf_name','elf_path','size','desc','cover'}]}"""
    os.makedirs(workdir, exist_ok=True)
    src = load_game(path)  # SYSTEM.CNF points at loader
    res = {"loader_name": src.elf.split("/")[-1], "items": [], "background": ""}

    def dump(rel, name=None):
        fe = src.files.get(rel)
        if not fe:
            return ""
        out = os.path.join(workdir, name or rel.replace("/", "_"))
        with open(out, "wb") as f:
            f.write(fe.read_all())
        return out

    res["loader"] = dump(src.elf)
    xml_fe = src.files.get("MULTI.XML")
    if xml_fe:
        xml = xml_fe.read_all().decode("latin-1", "ignore")
        bg = _tag(xml, "background")
        if bg:
            res["background"] = dump(_iso_rel(bg))
        for blk in _ITEM_RE.findall(xml):
            rel = _iso_rel(_tag(blk, "path"))
            if rel not in src.files:
                continue
            res["items"].append({
                "title": _tag(blk, "name"), "elf_name": rel.split("/")[-1],
                "size": src.files[rel].size, "desc": _tag(blk, "description"),
                "elf_rel": rel, "image_rel": _iso_rel(_tag(blk, "image")),
            })
        res["_src"] = src
        res["_dump"] = dump
    return res


def _iso_rel(p: str) -> str:
    p = re.sub(r"(?i)^cdrom0?:", "", p.strip()).lstrip("\\/").split(";")[0]
    return p.replace("\\", "/").upper()


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def build_iso(games: List[Game], extras: List[Extra], settings: Settings, plan: Plan,
              out_path: str, progress: ProgressFn = None, log: LogFn = None):
    progress = progress or _noop
    log = log or _noop
    layout: Dict[str, FileEntry] = dict(plan.layout)

    def put(rel, data: bytes):
        layout[rel] = FileEntry(rel, len(data), "bytes", data=data)

    if settings.launcher_type == "crl":
        from . import launcher as L
        elf = L.launcher_elf_path()
        if not os.path.isfile(elf):
            raise ValueError("no_crl")
        with open(elf, "rb") as f:
            put(L.LAUNCHER_NAME, f.read())
        put("SYSTEM.CNF", make_system_cnf(L.LAUNCHER_NAME, settings.vmode))
        theme = L.Theme(layout=settings.layout, rtl=settings.rtl, accent=settings.accent,
                        header=settings.header, music=settings.music, volume=settings.music_volume,
                        hint_lang=settings.hint_lang)
        items = [L.MenuItem(final_elf_name(plan, g), g.title, g.description, g.cover) for g in games]
        items += [L.MenuItem(e.target.upper(), e.title, e.description, e.cover) for e in extras]
        for e in extras:
            with open(e.source, "rb") as f:
                put(e.target.upper(), f.read())
        progress(0, 0, "menu")
        log("Generating launcher assets…")
        try:
            files = L.build_files(items, theme, settings.background, settings.vmode, make_cover, log)
        except L.MusicError as e:
            raise ValueError("music:" + str(e))
        for rel, data in files.items():
            put(rel, data)
    else:
        if not settings.loader or not os.path.isfile(settings.loader):
            raise ValueError("no_loader")
        with open(settings.loader, "rb") as f:
            put(settings.loader_name.upper(), f.read())
        put("SYSTEM.CNF", make_system_cnf(settings.loader_name.upper(), settings.vmode))

        items = []
        for i, g in enumerate(games, 1):
            img = f"G{i:02d}.JPG"
            put("IMAGES/" + img, make_cover(g.cover, g.title))
            items.append((g.title, final_elf_name(plan, g), g.description or g.title, img))
        for i, e in enumerate(extras, 1):
            with open(e.source, "rb") as f:
                put(e.target.upper(), f.read())
            img = f"T{i:02d}.JPG"
            put("IMAGES/" + img, make_cover(e.cover, e.title))
            items.append((e.title, e.target.upper(), e.description or e.title, img))
        put("IMAGES/BG.JPG", make_background(settings.background))
        put("MULTI.XML", make_multi_xml(items, "BG.JPG"))

    names = set()
    for rel in layout:
        names.update(rel.split("/"))
    depth = max(len(r.split("/")) for r in layout)
    if all(valid_83(n) for n in names) and depth <= 8:
        level = 1
    elif all(valid_d1(n) for n in names):
        level = 3
    else:
        level = 4
    log(f"ISO9660 interchange level: {level}")

    iso = pycdlib.PyCdlib()
    vol = re.sub(r"[^A-Z0-9_]", "_", settings.volume.upper())[:32] or "PS2_MULTI"
    iso.new(interchange_level=level, sys_ident="PLAYSTATION", vol_ident=vol,
            app_ident_str="PLAYSTATION")
    dirs = sorted({"/".join(r.split("/")[:i]) for r in layout for i in range(1, len(r.split("/")))},
                  key=lambda d: (d.count("/"), d))
    for d in dirs:
        iso.add_directory("/" + d)
    opened = []
    for rel in sorted(layout):
        fe = layout[rel]
        ip = "/" + rel + (";1" if level < 4 else "")
        if fe.kind == "fs":
            iso.add_file(fe.path, iso_path=ip)
        else:
            fp = fe.open()
            opened.append(fp)
            iso.add_fp(fp, fe.size, iso_path=ip)
    log(f"{len(layout)} files, {len(dirs)} folders")

    def cb(done, total):
        progress(done // (1024 * 1024), max(1, total // (1024 * 1024)), "write")

    try:
        iso.write(out_path, blocksize=1024 * 1024, progress_cb=cb)
    finally:
        iso.close()
        for fp in opened:
            try:
                fp.close()
            except Exception:
                pass
    log("OK: " + out_path)


# --------------------------------------------------------------------------
# Project
# --------------------------------------------------------------------------
def save_project(path, games, extras, settings):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "settings": settings.to_json(),
                   "games": [g.to_json() for g in games],
                   "extras": [e.to_json() for e in extras]}, f, ensure_ascii=False, indent=2)


def load_project_data(path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def restore_game(d: dict, progress: ProgressFn = None, cover_dir: str = "") -> Game:
    g = load_game(d["source"], progress)
    if d.get("elf") and d["elf"] != g.elf:
        for x in expand_compilation(g, cover_dir):
            if x.elf == d["elf"]:
                g = x
                break
    g.title = d.get("title", g.title)
    g.description = d.get("description", "")
    g.cover = d.get("cover", "")
    g.uid = d.get("uid", g.uid)
    g.rename_overrides = d.get("rename_overrides", {})
    g.patch_toggles = d.get("patch_toggles", {})
    g.custom_patches = [tuple(x) for x in d.get("custom_patches", [])]
    g.extra_scan = d.get("extra_scan", [])
    g.auto_title = d.get("auto_title", g.auto_title)
    g.padding = {k: tuple(v) for k, v in d.get("padding", {}).items() if k in g.files}
    g.padding_scanned = d.get("padding_scanned", False)
    g.shrink = [r for r in d.get("shrink", []) if r in g.padding]
    if g.extra_scan:
        rescan(g)
    return g
