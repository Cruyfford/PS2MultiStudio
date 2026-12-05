"""
Asset generator for the Cruyfford PS2 Launcher (CRLAUNCH.ELF).

Produces everything under cdrom0:\\CRLN\\ :
  MENU.CFG, BG.TEX, HEADER.TEX, HINT.TEX, FRAME.TEX, LOADING.TEX,
  Cnnn.TEX (covers), Tnnn.TEX (titles), Dnnn.TEX (descriptions), MUSIC.PCM
All text (Arabic included) is pre-rendered here, so the PS2 side needs no font engine.
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

SCR = (640, 448)
COVER_TEX = (192, 228)
AUDSRV_RATES = (11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000)
LAUNCHER_NAME = "CRLAUNCH.ELF"
DIR = "CRLN"
LAYOUTS = ("carousel", "grid", "list")


def assets_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, "assets")
    if not os.path.isdir(p):
        p = os.path.join(base, "ps2multi", "assets")
    return p


def launcher_elf_path() -> str:
    return os.path.join(assets_dir(), "launcher", LAUNCHER_NAME)


def launcher_available() -> bool:
    return os.path.isfile(launcher_elf_path())


@dataclass
class Theme:
    layout: str = "carousel"
    rtl: bool = True
    accent: str = "7C5CFF"
    header: str = ""
    music: str = ""
    volume: int = 80
    hint_lang: str = "ar"     # ar | en

    def to_json(self):
        return dict(self.__dict__)


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------
_AR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


_FONT_CACHE = {}


def _font(size, bold=True):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p = os.path.join(assets_dir(), "fonts", "NotoSansArabic.ttf")
    try:
        f = ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.BASIC)
        try:
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                nm = a.get("name", b"")
                nm = nm.decode() if isinstance(nm, bytes) else str(nm)
                if "eight" in nm:
                    vals.append(700 if bold else 500)
                else:
                    vals.append(a.get("default", 100))
            f.set_variation_by_axes(vals)
        except (OSError, AttributeError):
            pass
        _FONT_CACHE[key] = f
        return f
    except OSError:
        for n in ("arialbd.ttf", "DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(n, size, layout_engine=ImageFont.Layout.BASIC)
            except OSError:
                pass
    return ImageFont.load_default()


def shape(text: str) -> str:
    """Arabic shaping + bidi so BASIC layout draws it correctly."""
    if not _AR.search(text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except ImportError:
        return text


def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = (h or "7C5CFF").lstrip("#")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return 124, 92, 255


def render_text(text: str, size: int, color=(255, 255, 255), max_w=600, bold=True,
                shadow=True) -> Optional[Image.Image]:
    text = (text or "").strip()
    if not text:
        return None
    f = _font(size, bold)
    s = shape(text)
    tmp = ImageDraw.Draw(Image.new("L", (1, 1)))
    while True:
        l, t, r, b = tmp.textbbox((0, 0), s, font=f)
        if r - l <= max_w or size <= 10:
            break
        size -= 1
        f = _font(size, bold)
    pad = 6
    w, h = r - l + pad * 2, b - t + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l + 2, pad - t + 2), s, font=f, fill=(0, 0, 0, 200))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(2)))
        d = ImageDraw.Draw(im)
    d.text((pad - l, pad - t), s, font=f, fill=color + (255,))
    return im


# --------------------------------------------------------------------------
# Texture encoding
# --------------------------------------------------------------------------
def to_tex(im: Image.Image) -> bytes:
    im = im.convert("RGBA")
    if im.width > 1024 or im.height > 1024:
        im.thumbnail((1024, 1024), Image.LANCZOS)
    r, g, b, a = im.split()
    a = a.point(lambda v: (v * 128 + 127) // 255)   # PS2 alpha: 0x80 = opaque
    raw = Image.merge("RGBA", (r, g, b, a)).tobytes()
    return b"CRTX" + struct.pack("<HHI", im.width, im.height, 0) + raw


def make_bg(src: str, accent: str) -> Image.Image:
    if src and os.path.isfile(src):
        im = ImageOps.fit(Image.open(src).convert("RGB"), SCR, Image.LANCZOS)
        # darken slightly so covers & text pop
        return Image.blend(im, Image.new("RGB", SCR, (0, 0, 0)), 0.35).convert("RGBA")
    ar, ag, ab = hex_rgb(accent)
    im = Image.new("RGB", SCR)
    d = ImageDraw.Draw(im)
    for y in range(SCR[1]):
        t = y / SCR[1]
        d.line([(0, y), (SCR[0], y)], fill=(int(10 + ar * 0.10 * t), int(10 + ag * 0.06 * t), int(22 + ab * 0.22 * t)))
    glow = Image.new("RGB", SCR, (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([120, 60, 520, 360], fill=(ar // 3, ag // 3, ab // 3))
    im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(90)), 0.55)
    return im.convert("RGBA")


def make_frame(accent: str) -> Image.Image:
    """Glow frame; drawn stretched around the selected cover (+14px each side)."""
    W, H, pad = 220, 256, 14
    ar, ag, ab = hex_rgb(accent)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([pad - 4, pad - 4, W - pad + 3, H - pad + 3], 12,
                                           outline=(ar, ag, ab, 255), width=8)
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(im).rounded_rectangle([pad - 3, pad - 3, W - pad + 2, H - pad + 2], 8,
                                         outline=(min(255, ar + 80), min(255, ag + 80), min(255, ab + 80), 255),
                                         width=3)
    return im


def make_hint(lang: str, accent: str) -> Image.Image:
    labels = [("X", (86, 156, 255), "تشغيل" if lang == "ar" else "Play"),
              ("<>", None, "تنقل" if lang == "ar" else "Move")]
    f = _font(18, True)
    parts = []
    for sym, col, txt in labels:
        ic = Image.new("RGBA", (26, 26), (0, 0, 0, 0))
        d = ImageDraw.Draw(ic)
        if sym == "X":
            d.ellipse([1, 1, 24, 24], fill=(30, 30, 40, 230), outline=(200, 200, 210, 255), width=2)
            d.line([8, 8, 17, 17], fill=col + (255,), width=3)
            d.line([17, 8, 8, 17], fill=col + (255,), width=3)
        else:
            d.rounded_rectangle([1, 4, 24, 21], 5, fill=(30, 30, 40, 230), outline=(200, 200, 210, 255), width=2)
            d.polygon([(6, 12), (11, 8), (11, 16)], fill=(230, 230, 240, 255))
            d.polygon([(19, 12), (14, 8), (14, 16)], fill=(230, 230, 240, 255))
        tx = render_text(txt, 18, (230, 230, 240), bold=True, shadow=False)
        parts.append((ic, tx))
    gap, inner = 26, 6
    w = sum(ic.width + inner + tx.width for ic, tx in parts) + gap * (len(parts) - 1) + 16
    h = 34
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w - 1, h - 1], 16, fill=(0, 0, 0, 120))
    x = 8
    seq = parts if lang != "ar" else parts[::-1]
    for ic, tx in seq:
        if lang == "ar":
            im.alpha_composite(tx, (x, (h - tx.height) // 2))
            x += tx.width + inner
            im.alpha_composite(ic, (x, (h - ic.height) // 2))
            x += ic.width + gap
        else:
            im.alpha_composite(ic, (x, (h - ic.height) // 2))
            x += ic.width + inner
            im.alpha_composite(tx, (x, (h - tx.height) // 2))
            x += tx.width + gap
    _ = f
    return im


def cover_image(src: str, title: str, make_cover_fn) -> Image.Image:
    if src and os.path.isfile(src):
        return ImageOps.fit(Image.open(src).convert("RGBA"), COVER_TEX, Image.LANCZOS)
    W, H = COVER_TEX
    im = Image.new("RGBA", COVER_TEX)
    d = ImageDraw.Draw(im)
    for y in range(H):
        c = int(40 + 60 * y / H)
        d.line([(0, y), (W, y)], fill=(c // 2, c // 3, c, 255))
    d.rounded_rectangle([3, 3, W - 4, H - 4], 6, outline=(124, 92, 255, 255), width=3)
    t = render_text(title, 22, (240, 240, 255), max_w=W - 20)
    if t is not None:
        im.alpha_composite(t, ((W - t.width) // 2, (H - t.height) // 2))
    return im


# --------------------------------------------------------------------------
# Music
# --------------------------------------------------------------------------
class MusicError(Exception):
    pass


def find_ffmpeg() -> Optional[str]:
    p = shutil.which("ffmpeg")
    if p:
        return p
    local = os.path.join(assets_dir(), "ffmpeg", "ffmpeg.exe")
    return local if os.path.isfile(local) else None


def convert_music(src: str, max_seconds: int = 600) -> Tuple[bytes, int, int]:
    """Returns (pcm s16le, rate, channels)."""
    if not src or not os.path.isfile(src):
        raise MusicError("missing")
    if src.lower().endswith(".wav"):
        try:
            with wave.open(src, "rb") as w:
                if w.getsampwidth() == 2 and w.getframerate() in AUDSRV_RATES and w.getnchannels() in (1, 2):
                    n = min(w.getnframes(), w.getframerate() * max_seconds)
                    return w.readframes(n), w.getframerate(), w.getnchannels()
        except wave.Error:
            pass
    ff = find_ffmpeg()
    if not ff:
        raise MusicError("need_ffmpeg")
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "m.pcm")
        cmd = [ff, "-v", "error", "-y", "-i", src, "-t", str(max_seconds), "-vn",
               "-ac", "2", "-ar", "22050", "-f", "s16le", out]
        flags = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW
        r = subprocess.run(cmd, capture_output=True, creationflags=flags)
        if r.returncode != 0 or not os.path.isfile(out):
            raise MusicError("ffmpeg: " + r.stderr.decode("utf-8", "ignore")[-300:])
        with open(out, "rb") as f:
            return f.read(), 22050, 2


# --------------------------------------------------------------------------
# Build all launcher files
# --------------------------------------------------------------------------
@dataclass
class MenuItem:
    elf: str          # final ISO path of ELF, e.g. "SLUS_209.46"
    title: str
    desc: str
    cover: str


def build_files(items: List[MenuItem], theme: Theme, background: str, vmode: str,
                make_cover_fn, log=None) -> Dict[str, bytes]:
    log = log or (lambda s: None)
    out: Dict[str, bytes] = {}
    put = lambda name, data: out.__setitem__(f"{DIR}/{name}", data)  # noqa: E731

    put("BG.TEX", to_tex(make_bg(background, theme.accent)))
    put("FRAME.TEX", to_tex(make_frame(theme.accent)))
    put("HINT.TEX", to_tex(make_hint(theme.hint_lang, theme.accent)))
    hdr = render_text(theme.header, 30, (255, 255, 255), max_w=560)
    if hdr:
        put("HEADER.TEX", to_tex(hdr))
    load = render_text("جاري التشغيل…" if theme.hint_lang == "ar" else "Loading…", 26, (255, 255, 255))
    put("LOADING.TEX", to_tex(load))

    lines = ["# Cruyfford PS2 Launcher config", f"LAYOUT={theme.layout}", f"RTL={1 if theme.rtl else 0}",
             f"VMODE={vmode}", f"ACCENT={theme.accent.lstrip('#').upper()}", f"VOLUME={int(theme.volume)}"]
    if theme.music:
        try:
            pcm, rate, ch = convert_music(theme.music)
            put("MUSIC.PCM", pcm)
            lines += ["MUSIC=MUSIC.PCM", f"RATE={rate}", f"CHANNELS={ch}"]
            log(f"music: {len(pcm) / 1048576:.1f} MB, {rate} Hz, {ch} ch")
        except MusicError as e:
            log(f"! music skipped: {e}")
            raise

    for i, it in enumerate(items, 1):
        c, t, d = f"C{i:03d}.TEX", f"T{i:03d}.TEX", f"D{i:03d}.TEX"
        put(c, to_tex(cover_image(it.cover, it.title, make_cover_fn)))
        ti = render_text(it.title, 26, (255, 255, 255), max_w=600)
        if ti:
            put(t, to_tex(ti))
        else:
            t = ""
        de = render_text(it.desc if it.desc and it.desc != it.title else "", 18, (200, 205, 220),
                         max_w=600, bold=False)
        if de:
            put(d, to_tex(de))
        else:
            d = ""
        p = "\\".join(it.elf.split("/"))
        lines.append(f"ITEM=cdrom0:\\{p};1|{c}|{t}|{d}")
    put("MENU.CFG", ("\r\n".join(lines) + "\r\n").encode("ascii"))
    return out


# --------------------------------------------------------------------------
# PC-side preview (same math as the PS2 code, static frame)
# --------------------------------------------------------------------------
def render_preview(items: List[MenuItem], theme: Theme, background: str, make_cover_fn,
                   sel: int = 0, cache: Optional[dict] = None) -> Image.Image:
    cache = cache if cache is not None else {}

    def cov(it):
        k = ("c", it.cover, it.title)
        if k not in cache:
            cache[k] = cover_image(it.cover, it.title, make_cover_fn)
        return cache[k]

    def txt(s, size, col, bold=True):
        k = ("t", s, size, col, bold)
        if k not in cache:
            cache[k] = render_text(s, size, col, max_w=600, bold=bold)
        return cache[k]

    kbg = ("bg", background, theme.accent)
    if kbg not in cache:
        cache[kbg] = make_bg(background, theme.accent)
    scr = cache[kbg].copy()
    kfr = ("fr", theme.accent)
    if kfr not in cache:
        cache[kfr] = make_frame(theme.accent)
    frame = cache[kfr]
    W, H = SCR
    rtl = theme.rtl

    def mx(x, w):
        return W - x - w if rtl else x

    def paste(im, x, y, w, h, alpha=1.0):
        if im is None:
            return
        im = im.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
        if alpha < 1.0:
            a = im.getchannel("A").point(lambda v: int(v * alpha))
            im.putalpha(a)
        scr.alpha_composite(im, (int(x), int(y)))

    def shadow(x, y, w, h, a=90):
        sh = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, a))
        scr.alpha_composite(sh, (int(x), int(y)))

    def framed(x, y, w, h):
        paste(frame, x - 14, y - 14, w + 28, h + 28)

    def center(im, cx, y, scale=1.0, alpha=1.0):
        if im is not None:
            paste(im, cx - im.width * scale / 2, y, im.width * scale, im.height * scale, alpha)

    hdr = txt(theme.header, 30, (255, 255, 255))
    center(hdr, W / 2, 26)
    n = len(items)
    sel = max(0, min(sel, n - 1)) if n else 0
    if n:
        if theme.layout == "grid":
            cols, cw, ch, gx, gy = 5, 86, 102, 104, 118
            x0, y0 = (W - (cols - 1) * gx - cw) / 2, 84
            top = max(0.0, sel / cols - 1.0)
            for i, it in enumerate(items):
                r, c = divmod(i, cols)
                y = y0 + (r - top) * gy
                if y < 40 or y > 215:
                    continue
                s = 1.12 if i == sel else 1.0
                w, h = cw * s, ch * s
                x = mx(x0 + c * gx, cw) - (w - cw) / 2
                y -= (h - ch) / 2
                shadow(x + 4, y + 6, w, h, 60)
                paste(cov(it), x, y, w, h, 1.0 if i == sel else 0.82)
                if i == sel:
                    framed(x, y, w, h)
            it = items[sel]
            tt = txt(it.title, 26, (255, 255, 255))
            center(tt, W / 2, 330)
            if it.desc and it.desc != it.title:
                center(txt(it.desc, 18, (200, 205, 220), False), W / 2, 330 + (tt.height if tt else 30) - 2, alpha=0.88)
        elif theme.layout == "list":
            row_h, list_w = 40, 330
            lx, ly = (W - 40 - list_w if rtl else 40), 96
            bw, bh = 190, 225
            bx, by = (50 if rtl else W - 50 - bw), 100
            first = max(0, min(sel - 3, n - 7))
            hl = Image.new("RGBA", (list_w + 16, row_h), hex_rgb(theme.accent) + (90,))
            scr.alpha_composite(hl, (int(lx - 8), int(ly + (sel - first) * row_h - 4)))
            for i in range(first, min(n, first + 7)):
                t = txt(items[i].title, 26, (255, 255, 255))
                if t is None:
                    continue
                sc = (row_h - 8) / t.height
                w = t.width * sc
                if w > list_w:
                    sc *= list_w / w
                    w = list_w
                paste(t, (lx + list_w - w) if rtl else lx, ly + (i - first) * row_h, w, t.height * sc,
                      1.0 if i == sel else 0.7)
            shadow(bx + 8, by + 10, bw, bh)
            paste(cov(items[sel]), bx, by, bw, bh)
            framed(bx, by, bw, bh)
            it = items[sel]
            if it.desc and it.desc != it.title:
                center(txt(it.desc, 18, (200, 205, 220), False), bx + bw / 2, by + bh + 22, 0.8, 0.88)
        else:
            cw, ch, gap, cx, cy = 120, 142, 148, W / 2, 188
            vis = sorted([i for i in range(n) if abs(i - sel) < 3.6], key=lambda i: -abs(i - sel))
            for i in vis:
                d = i - sel
                s = 1.0 + 0.42 * max(0.0, 1.0 - abs(d))
                w, h = cw * s, ch * s
                x = cx + d * gap * (-1 if rtl else 1) - w / 2
                y = cy - h / 2
                a = (0x80 - min(abs(d), 3.0) * 0x18) / 0x80
                shadow(x + 6, y + 8, w, h)
                paste(cov(items[i]), x, y, w, h, a)
                if i == sel:
                    framed(x, y, w, h)
            if 1 < n <= 40:
                dw, dg = 8, 6
                total = n * dw + (n - 1) * dg
                x0 = (W - total) / 2
                for i in range(n):
                    x = mx(x0 + i * (dw + dg), dw)
                    col = hex_rgb(theme.accent) + (255,) if i == sel else (128, 128, 144, 190)
                    scr.alpha_composite(Image.new("RGBA", (dw, 4), col), (int(x), 308))
            it = items[sel]
            tt = txt(it.title, 26, (255, 255, 255))
            center(tt, W / 2, 316)
            if it.desc and it.desc != it.title:
                center(txt(it.desc, 18, (200, 205, 220), False), W / 2, 316 + (tt.height if tt else 30) - 2, alpha=0.88)
    kh = ("hint", theme.hint_lang, theme.accent)
    if kh not in cache:
        cache[kh] = make_hint(theme.hint_lang, theme.accent)
    hint = cache[kh]
    center(hint, W / 2, H - hint.height - 18, alpha=0.88)
    return scr
