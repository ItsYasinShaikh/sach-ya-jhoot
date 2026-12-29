#!/usr/bin/env python3
"""Render the 22-second 9:16 Sach Ya Jhooth promo reel.

CPU-only: Pillow draws frames, NumPy synthesises sparse procedural SFX, and
FFmpeg encodes H.264/yuv420p MP4s (with and without sound). All money figures
come from the real card PNGs in assets/ (never invented here).

This script only reads src/app_helpers.py indirectly through the pre-rendered
sample PNGs; it does not modify tax tables, calculators, or verifier code.

Usage:
    python scripts/render_promo_reel.py
    python scripts/render_promo_reel.py --skip-video   # previews + SFX only
"""
from __future__ import annotations

import argparse
import functools
import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"

W, H, FPS = 1080, 1920, 30
DURATION = 22.0
N_FRAMES = int(round(DURATION * FPS))

PAPER = (247, 244, 238)   # #F7F4EE
INK = (28, 27, 24)        # #1C1B18
CRIMSON = (153, 27, 27)   # #991B1B
FOREST = (20, 83, 45)     # #14532D
AMBER = (146, 64, 14)     # #92400E
WHITE = (255, 255, 255)

F_PLAY = "PlayfairDisplay-ExtraBold.ttf"
F_TAB_XB = "Inter-ExtraBold-Tabular.ttf"
F_TAB_B = "Inter-Bold-Tabular.ttf"
F_SEMI = "Inter-SemiBold.ttf"
F_MED = "Inter-Medium.ttf"
F_COND = "DejaVuSansCondensed-Bold.ttf"

MAX_TEXT_W = 820
SAFE_X = 80
SAFE_TOP = 220
SAFE_BOTTOM = 1640
CARD_WIN = (80, 560, 920, 920)  # x, y, w, h


# ------------------------------------------------------------------ utilities
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_quint(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 5


def ease_in_out_cubic(x: float) -> float:
    x = clamp(x)
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def smoothstep(a: float, b: float, x: float) -> float:
    if a == b:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def darken(c: tuple[int, int, int], factor: float = 0.82) -> tuple[int, int, int]:
    return tuple(max(0, int(v * factor)) for v in c)


@functools.lru_cache(maxsize=None)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), max(6, int(size)))


_MEASURE = ImageDraw.Draw(Image.new("RGB", (4, 4)))


@functools.lru_cache(maxsize=None)
def fit_size(text: str, fname: str, start: int, max_w: int, min_size: int = 14) -> int:
    size = int(start)
    while size > min_size:
        b = _MEASURE.textbbox((0, 0), text, font=font(fname, size))
        if b[2] - b[0] <= max_w:
            return size
        size -= 2
    return min_size


def common_fit_size(lines: tuple[str, ...], fname: str, start: int, max_w: int) -> int:
    return min(fit_size(line, fname, start, max_w) for line in lines)


def draw_text(draw: ImageDraw.ImageDraw, text: str, fname: str, size: int, fill,
              x: float, y: float, max_w: int, align: str = "center", scale: float = 1.0) -> dict:
    """Draw one line with its ink bbox top-left at (x, y), optionally scaled."""
    base = fit_size(text, fname, size, max_w)
    f = font(fname, max(6, round(base * scale)))
    b = draw.textbbox((0, 0), text, font=f)
    tw, th = b[2] - b[0], b[3] - b[1]
    if align == "center":
        x = x - tw / 2
    elif align == "right":
        x = x - tw
    draw.text((x - b[0], y - b[1]), text, font=f, fill=fill)
    return {"x": x, "y": y, "w": tw, "h": th, "text": text}


def draw_centered(draw: ImageDraw.ImageDraw, text: str, fname: str, size: int, fill,
                  cx: float, cy: float, max_w: int = MAX_TEXT_W, scale: float = 1.0) -> dict:
    base = fit_size(text, fname, size, max_w)
    f = font(fname, max(6, round(base * scale)))
    b = draw.textbbox((0, 0), text, font=f)
    tw, th = b[2] - b[0], b[3] - b[1]
    draw.text((cx - tw / 2 - b[0], cy - th / 2 - b[1]), text, font=f, fill=fill)
    return {"cx": cx, "cy": cy, "w": tw, "h": th, "x": cx - tw / 2, "y": cy - th / 2}


def prepare_block(items: list[tuple[str, str, int, tuple[int, int, int]]], cx: float, cy: float,
                  gap: int = -4, scale: float = 1.0, max_w: int = MAX_TEXT_W,
                  align: str = "center", x_left: float | None = None) -> list[dict]:
    rows: list[dict] = []
    for text, fname, start, color in items:
        base = fit_size(text, fname, start, max_w)
        size = max(6, round(base * scale))
        f = font(fname, size)
        b = _MEASURE.textbbox((0, 0), text, font=f)
        tw, th = b[2] - b[0], b[3] - b[1]
        rows.append({"text": text, "f": f, "color": color, "b": b,
                     "w": tw, "h": th, "base": base, "size": size})
    g = gap * scale
    total = sum(r["h"] for r in rows) + g * (len(rows) - 1)
    y = cy - total / 2
    for r in rows:
        if align == "center":
            r["x"] = cx - r["w"] / 2
        elif align == "right":
            r["x"] = (x_left if x_left is not None else cx) - r["w"]
        else:
            r["x"] = x_left if x_left is not None else cx
        r["y"] = y
        y += r["h"] + g
    return rows


def draw_prepared(draw: ImageDraw.ImageDraw, rows: list[dict], dx: float = 0.0, dy: float = 0.0) -> None:
    for r in rows:
        draw.text((r["x"] + dx - r["b"][0], r["y"] + dy - r["b"][1]), r["text"], font=r["f"], fill=r["color"])


@functools.lru_cache(maxsize=None)
def background(color: tuple[int, int, int]) -> Image.Image:
    """Brand flat colour plus very subtle deterministic print grain."""
    rng = np.random.default_rng(sum(color) + 7)
    base = np.full((H, W, 3), color, dtype=np.int16)
    grain = rng.integers(-3, 4, size=(H, W, 1), dtype=np.int16)
    arr = np.clip(base + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


# ------------------------------------------------------------------ cards
CARD_FILES = {
    "salary": "sample_salary_true.png",
    "property": "sample_property_trap.png",
    "viral": "sample_viral.png",
}
_CARD_CACHE: dict[str, Image.Image] = {}


def card_image(key: str) -> Image.Image:
    if key not in _CARD_CACHE:
        path = ASSETS / CARD_FILES[key]
        if not path.exists():
            raise FileNotFoundError(
                f"Missing {path}. Re-create the tracked sample card from the app's real renderer."
            )
        im = Image.open(path).convert("RGB")
        if im.size != (1080, 1080):
            raise ValueError(f"Expected 1080x1080 card, got {im.size}: {path}")
        _CARD_CACHE[key] = im
    return _CARD_CACHE[key]


def paste_card(frame: Image.Image, key: str, zoom: float = 1.0, fx: float = 0.5,
               fy: float = 0.5, panel_scale: float = 1.0, offset_x: float = 0.0,
               offset_y: float = 0.0, border_color=PAPER, shadow_color=(5, 5, 5)) -> dict:
    """Paste a cropped/zoomed camera view of a square card into the safe panel."""
    im = card_image(key)
    zoom = max(1.0, zoom)
    cw = 1080.0 / zoom
    x0 = clamp(fx * 1080.0 - cw / 2, 0.0, 1080.0 - cw)
    y0 = clamp(fy * 1080.0 - cw / 2, 0.0, 1080.0 - cw)
    pw = max(2, int(round(CARD_WIN[2] * panel_scale)))
    ph = pw
    cx = CARD_WIN[0] + CARD_WIN[2] / 2
    cy = CARD_WIN[1] + CARD_WIN[3] / 2
    px = cx - pw / 2 + offset_x
    py = cy - ph / 2 + offset_y
    draw = ImageDraw.Draw(frame)
    try:
        draw.rounded_rectangle((px + 16, py + 18, px + pw + 16, py + ph + 18), radius=6,
                               fill=shadow_color)
    except Exception:
        pass
    crop = im.crop((x0, y0, x0 + cw, y0 + cw)).resize((pw, ph), Image.Resampling.LANCZOS)
    frame.paste(crop, (int(round(px)), int(round(py))))
    draw.rectangle((int(round(px)), int(round(py)), int(round(px + pw - 1)), int(round(py + ph - 1))),
                   outline=border_color, width=5)
    return {"x0": x0, "y0": y0, "cw": cw, "px": px, "py": py, "pw": pw, "ph": ph}


def card_point(state: dict, sx: float, sy: float) -> tuple[float, float]:
    k = state["pw"] / state["cw"]
    return ((sx - state["x0"]) * k, (sy - state["y0"]) * k)


def card_overlay(frame: Image.Image, state: dict, draw_fn) -> None:
    ov = Image.new("RGBA", (state["pw"], state["ph"]), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    def pt(sx: float, sy: float) -> tuple[float, float]:
        return card_point(state, sx, sy)

    draw_fn(d, pt)
    frame.paste(ov, (int(round(state["px"])), int(round(state["py"]))), ov)


def draw_offer_header(draw: ImageDraw.ImageDraw, title: str, subtitle: str,
                      fg=PAPER, accent=CRIMSON) -> None:
    # quiet top micro-line + section title + card-derived subline
    draw_text(draw, "SACH YA JHOOTH", F_SEMI, 27, fg, 90, 236, 500, align="left")
    draw_text(draw, "WHAT IT CHECKS", F_SEMI, 27, fg, 990, 236, 500, align="right")
    draw_text(draw, title, F_TAB_XB, 64, fg, 90, 294, 900, align="left")
    draw_text(draw, subtitle, F_SEMI, 38, fg, 90, 376, 900, align="left")
    draw.rectangle((90, 450, 990, 454), fill=accent)


def draw_bottom_pips(draw: ImageDraw.ImageDraw, active: int, active_color, inactive_color) -> None:
    for i in range(3):
        x = 90 + i * 108
        fill = active_color if i == active else inactive_color
        draw.rectangle((x, 1546, x + 86, 1560), fill=fill)


# ------------------------------------------------------------------ hook
@functools.lru_cache(maxsize=1)
def trap_stamp() -> Image.Image:
    w, h = 880, 500
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = CRIMSON + (255,)
    d.rounded_rectangle((10, 10, w - 10, h - 10), radius=34, outline=col, width=12)
    d.rounded_rectangle((28, 28, w - 28, h - 28), radius=22, outline=col, width=4)
    draw_centered(d, "SACH YA JHOOTH", F_SEMI, 30, col, w / 2, 66, 720)
    draw_centered(d, "TRAP.", F_PLAY, 268, col, w / 2, 252, 740)
    draw_centered(d, "PHANDA", F_TAB_XB, 32, col, w / 2, 432, 700)
    return layer.rotate(-4, resample=Image.Resampling.BICUBIC, expand=False)


def scene_hook_q(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(INK).copy()
    d = ImageDraw.Draw(frame)
    enter = ease_out_cubic(min(1.0, t / 0.13))
    scale = 0.05 + 0.95 * enter + 0.025 * (lf / max(1, n - 1))
    # keep scale centred: prepare at scale around centre with initial 1.06 punch
    scale = 1.0 + 0.06 * (1 - enter) + 0.022 * (lf / max(1, n - 1))
    items = [
        ("20%", F_PLAY, 260, PAPER),
        ("MONTHLY", F_PLAY, 205, PAPER),
        ("PROFIT?", F_PLAY, 230, PAPER),
    ]
    rows = prepare_block(items, 540, 900 + 22 * (1 - enter), gap=8, scale=scale,
                         max_w=800)
    draw_prepared(d, rows)
    # animated editorial underline
    rw = 500 * ease_out_cubic(min(1.0, t / 0.35))
    if rw > 4:
        d.rectangle((540 - rw / 2, 1290, 540 + rw / 2, 1297), fill=CRIMSON)
    return frame


def scene_trap(lf: int, n: int) -> Image.Image:
    if lf == 0:  # one-frame flash inversion into newsprint
        return Image.new("RGB", (W, H), PAPER)
    t = (lf - 1) / FPS
    frame = background(PAPER).copy()
    e = ease_out_cubic(min(1.0, t / 0.18))
    scale = 1.0 + 0.12 * (1 - e) + 0.018 * (t / 0.667)
    stamp = trap_stamp()
    sw, sh = int(round(stamp.width * scale)), int(round(stamp.height * scale))
    st = stamp.resize((sw, sh), Image.Resampling.LANCZOS)
    frame.paste(st, (int(round(540 - sw / 2)), int(round(920 - sh / 2))), st)
    return frame


def scene_hook_reel(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(INK).copy()
    d = ImageDraw.Draw(frame)
    enter = ease_out_cubic(min(1.0, t / 0.14))
    scale = 1.0 + 0.08 * (1 - enter) + 0.02 * (lf / max(1, n - 1))
    rows = prepare_block([
        ("ONE", F_PLAY, 190, PAPER),
        ("VIRAL", F_PLAY, 245, PAPER),
        ("REEL.", F_PLAY, 220, PAPER),
    ], 540, 900 + 24 * (1 - enter), gap=-4, scale=scale, max_w=800)
    viral = rows[1]
    d.rounded_rectangle((viral["x"] - 22, viral["y"] - 12,
                         viral["x"] + viral["w"] + 22, viral["y"] + viral["h"] + 12),
                        radius=4, fill=CRIMSON)
    draw_prepared(d, rows)
    return frame


def scene_pkr_gone(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(CRIMSON).copy()
    d = ImageDraw.Draw(frame)
    enter = ease_out_cubic(min(1.0, t / 0.13))
    scale = 1.0 + 0.07 * (1 - enter) + 0.015 * (lf / max(1, n - 1))
    rows = prepare_block([
        ("PKR", F_TAB_XB, 96, PAPER),
        ("700,000", F_TAB_XB, 235, WHITE),
        ("GONE.", F_TAB_XB, 182, PAPER),
    ], 540, 900 + 22 * (1 - enter), gap=-8, scale=scale, max_w=820)
    top = rows[0]["y"] - 36
    bot = rows[-1]["y"] + rows[-1]["h"] + 36
    rw = 820 * enter
    d.rectangle((540 - rw / 2, top, 540 + rw / 2, top + 5), fill=PAPER)
    d.rectangle((540 - rw / 2, bot, 540 + rw / 2, bot + 5), fill=PAPER)
    draw_prepared(d, rows)
    return frame


# ------------------------------------------------------------------ reality
def scene_forwards(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(PAPER).copy()
    d = ImageDraw.Draw(frame)
    # top rule + quiet kicker
    d.rectangle((90, 296, 990, 300), fill=INK)
    kick = prepare_block([
        ("WhatsApp forwards", F_SEMI, 88, INK),
        ("lie about", F_SEMI, 88, INK),
    ], 540, 425, gap=2, max_w=800)
    draw_prepared(d, kick)
    items = [
        ("SALARY TAX.", 0.00, INK),
        ("PLOT TAX.", 0.32, INK),
        ("INFLATION.", 0.62, CRIMSON),
    ]
    centers = [735, 935, 1135]
    for (text, start, color), cy in zip(items, centers):
        if t + 1e-6 < start:
            continue
        u = clamp((t - start) / 0.14)
        e = ease_out_cubic(u)
        scale = 1.0 + 0.11 * (1 - e)
        dx = 34 * (1 - e)
        base = fit_size(text, F_TAB_XB, 132, 750)
        f = font(F_TAB_XB, max(8, round(base * scale)))
        b = d.textbbox((0, 0), text, font=f)
        tw, th = b[2] - b[0], b[3] - b[1]
        tx = 150 + dx
        ty = cy - th / 2
        # bullet square slams in first
        bs = 34 * (0.35 + 0.65 * ease_out_cubic(min(1.0, u * 1.4)))
        d.rectangle((90, cy - bs / 2, 90 + bs, cy + bs / 2), fill=CRIMSON if color == CRIMSON else CRIMSON)
        d.text((tx - b[0], ty - b[1]), text, font=f, fill=color)
    d.rectangle((90, 1322, 990, 1325), fill=INK)
    return frame


def scene_pocket(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(INK).copy()
    d = ImageDraw.Draw(frame)
    e = ease_out_cubic(min(1.0, t / 0.16))
    scale = 1.0 + 0.05 * (1 - e) + 0.008 * (lf / max(1, n - 1))
    rows = prepare_block([
        ("Before it hits", F_PLAY, 120, PAPER),
        ("your pocket —", F_PLAY, 120, PAPER),
        ("check the", F_PLAY, 186, PAPER),
        ("math.", F_PLAY, 205, PAPER),
    ], 540, 900 + 20 * (1 - e), gap=4, scale=scale, max_w=780)
    # crimson highlighter block behind the final two lines
    x0 = min(rows[2]["x"], rows[3]["x"]) - 28
    x1 = max(rows[2]["x"] + rows[2]["w"], rows[3]["x"] + rows[3]["w"]) + 28
    y0 = rows[2]["y"] - 16
    y1 = rows[3]["y"] + rows[3]["h"] + 18
    d.rounded_rectangle((x0, y0, x1, y1), radius=6, fill=CRIMSON)
    draw_prepared(d, rows)
    return frame


def scene_reveal(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(PAPER).copy()
    d = ImageDraw.Draw(frame)
    draw_centered(d, "ISLAMABAD · PAKISTAN · MONEY FACT-CHECK", F_SEMI, 29, INK,
                  540, 520, 820)
    e = ease_out_cubic(min(1.0, t / 0.32))
    scale = 0.86 + 0.14 * e + 0.025 * (t / 1.3)
    rows = prepare_block([
        ("SACH YA", F_PLAY, 235, INK),
        ("JHOOTH", F_PLAY, 235, INK),
    ], 540, 825 + 26 * (1 - e), gap=10, scale=scale, max_w=800)
    draw_prepared(d, rows)
    bottom = rows[-1]["y"] + rows[-1]["h"]
    ry = bottom + 78
    rw = 800 * ease_out_cubic(min(1.0, t / 0.55))
    if rw > 6:
        d.rectangle((540 - rw / 2, ry, 540 + rw / 2, ry + 6), fill=INK)
    rw2 = 560 * ease_out_cubic(clamp((t - 0.12) / 0.55))
    if rw2 > 6:
        d.rectangle((540 - rw2 / 2, ry + 16, 540 + rw2 / 2, ry + 18), fill=INK)
    return frame


def scene_subline(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(PAPER).copy()
    d = ImageDraw.Draw(frame)
    draw_centered(d, "SACH YA JHOOTH", F_PLAY, 90, INK, 540, 330, 820)
    d.rectangle((240, 408, 840, 412), fill=INK)
    d.rectangle((300, 421, 780, 423), fill=INK)
    e = ease_out_cubic(min(1.0, t / 0.15))
    scale = 1.0 + 0.10 * (1 - e)
    rows = prepare_block([
        ("Pakistan's free", F_PLAY, 150, INK),
        ("money fact-checker.", F_PLAY, 150, INK),
    ], 540, 825 + 24 * (1 - e), gap=-2, scale=scale, max_w=800)
    draw_prepared(d, rows)
    # pill badge (wraps to two lines for phone legibility)
    if t >= 0.12:
        u = clamp((t - 0.12) / 0.28)
        pe = ease_out_cubic(u)
        dy = 34 * (1 - pe)
        x0, y0, x1, y1 = 135, 1142, 945, 1338
        d.rounded_rectangle((x0, y0 + dy, x1, y1 + dy), radius=98, fill=INK)
        draw_centered(d, "TY 2026–27 · FREE", F_TAB_XB, 50, PAPER, 540, 1200 + dy, 700)
        draw_centered(d, "ENGLISH / ROMAN URDU", F_TAB_XB, 50, PAPER, 540, 1280 + dy, 700)
    return frame


# ------------------------------------------------------------------ labels
def draw_offer_label(lf: int, n: int, number: str, title_lines: list[str],
                     bg, fg, number_color, enter_dx: float) -> Image.Image:
    t = lf / FPS
    frame = background(bg).copy()
    d = ImageDraw.Draw(frame)
    draw_text(d, "SACH YA JHOOTH", F_SEMI, 27, fg, 90, 236, 500, align="left")
    draw_text(d, "WHAT IT CHECKS", F_SEMI, 27, fg, 990, 236, 500, align="right")
    d.rectangle((90, 294, 990, 298), fill=fg)
    e = ease_out_cubic(min(1.0, t / 0.16))
    scale = 1.0 + 0.16 * (1 - e)
    dx = enter_dx * (1 - e)
    items = [(number, F_TAB_XB, 350, number_color)]
    items += [(line, F_PLAY, 210, fg) for line in title_lines]
    rows = prepare_block(items, 540 + dx, 900 + 22 * (1 - e), gap=-4, scale=scale, max_w=800)
    draw_prepared(d, rows)
    return frame


def scene_salary_label(lf: int, n: int) -> Image.Image:
    return draw_offer_label(lf, n, "01", ["SALARY", "& TAX"], FOREST, PAPER, PAPER, 50)


def scene_property_label(lf: int, n: int) -> Image.Image:
    return draw_offer_label(lf, n, "02", ["PLOT /", "236C & 236K"], CRIMSON, PAPER, PAPER, -50)


def scene_viral_label(lf: int, n: int) -> Image.Image:
    return draw_offer_label(lf, n, "03", ["VIRAL DEALS", "& INFLATION"], PAPER, INK, AMBER, 50)


# ------------------------------------------------------------------ card scenes
def scene_salary_card(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(PAPER).copy()
    d = ImageDraw.Draw(frame)
    draw_offer_header(d, "01 · SALARY & TAX", "Claim matches computed tax", fg=INK, accent=FOREST)
    enter = ease_out_cubic(min(1.0, t / 0.22))
    ps = 0.88 + 0.12 * enter
    zoom = 1.0 + 0.035 * smoothstep(0.22, 1.5, t)
    state = paste_card(frame, "salary", zoom=zoom, fx=0.5, fy=0.5, panel_scale=ps,
                       border_color=INK, shadow_color=(211, 204, 191))
    if t >= 0.24:
        a = 255 * clamp((t - 0.24) / 0.14)
        pulse = 10 + 4 * math.sin((t - 0.24) * 2 * math.pi * 1.8)

        def ring(od, pt):
            x0, y0 = pt(686, 206)
            x1, y1 = pt(1024, 384)
            od.rounded_rectangle((x0 - pulse, y0 - pulse, x1 + pulse, y1 + pulse), radius=18,
                                 outline=FOREST + (int(a),), width=6)

        card_overlay(frame, state, ring)
    draw_bottom_pips(d, 0, FOREST, (210, 203, 190))
    return frame


def scene_property_card(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(INK).copy()
    d = ImageDraw.Draw(frame)
    draw_offer_header(d, "02 · PLOT / 236C & 236K", "Extra 236C as a non-filer versus a filer",
                      fg=PAPER, accent=PAPER)
    slide = 1 - ease_out_quint(clamp(t / 0.28))
    offset_x = 1080 * slide
    punch = smoothstep(0.28, 0.48, t) * (1 - smoothstep(0.82, 1.12, t))
    zoom = 1.0 + 0.22 * punch
    ps = 1.0 + 0.015 * smoothstep(1.12, 1.8, t)
    state = paste_card(frame, "property", zoom=zoom, fx=0.31, fy=0.34,
                       panel_scale=ps, offset_x=offset_x, border_color=PAPER,
                       shadow_color=(5, 5, 5))
    if t >= 0.44:
        a = 255 * clamp((t - 0.44) / 0.12)
        pulse = 5 + 3 * math.sin((t - 0.44) * 2 * math.pi * 1.7)
        sweep = ease_out_cubic(clamp((t - 0.44) / 0.34))

        def marks(od, pt):
            x0, y0 = pt(686, 204)
            x1, y1 = pt(1024, 382)
            od.rounded_rectangle((x0 - pulse, y0 - pulse, x1 + pulse, y1 + pulse), radius=18,
                                 outline=CRIMSON + (int(a),), width=6)
            ax, ay = pt(64, 438)
            bx, by = pt(560, 438)
            od.line((ax, ay, ax + (bx - ax) * sweep, ay + (by - ay) * sweep),
                    fill=CRIMSON + (int(a),), width=8)

        card_overlay(frame, state, marks)
    draw_bottom_pips(d, 1, PAPER, (78, 74, 69))
    return frame


def scene_viral_card(lf: int, n: int) -> Image.Image:
    t = lf / FPS
    frame = background(CRIMSON).copy()
    d = ImageDraw.Draw(frame)
    draw_offer_header(d, "03 · VIRAL DEALS & INFLATION",
                      "Compounded minus simple return on PKR 100,000",
                      fg=PAPER, accent=PAPER)
    ps = 1.0 + 0.03 * (1 - ease_out_cubic(min(1.0, t / 0.12)))
    fx, fy = 0.27, 0.36
    if t <= 0.16:
        zoom = 1.0 + 0.34 * ease_out_cubic(t / 0.16)
    elif t <= 0.82:
        zoom = 1.34
    else:
        r = smoothstep(0.82, 1.28, t)
        zoom = 1.34 - 0.31 * r + 0.01 * clamp((t - 1.28) / 0.42)
        fx = 0.27 + 0.23 * r
        fy = 0.36 + 0.11 * r
    state = paste_card(frame, "viral", zoom=zoom, fx=fx, fy=fy, panel_scale=ps,
                       border_color=PAPER, shadow_color=(92, 14, 14))
    if t >= 0.08:
        a = 255 * clamp((t - 0.08) / 0.10)
        pulse = 8 + 4 * math.sin(t * 2 * math.pi * 1.9)

        def mark(od, pt):
            x0, y0 = pt(52, 318)
            x1, y1 = pt(586, 442)
            od.rounded_rectangle((x0 - pulse, y0 - pulse, x1 + pulse, y1 + pulse), radius=18,
                                 outline=AMBER + (int(a),), width=6)

        card_overlay(frame, state, mark)
    draw_bottom_pips(d, 2, PAPER, (105, 18, 18))
    return frame


# ------------------------------------------------------------------ 3 safety rules
def draw_rule(lf: int, n: int, num: str, lines: list[str], bg, fg, accent,
              bullet_color, number_block: bool = False) -> Image.Image:
    t = lf / FPS
    frame = background(bg).copy()
    d = ImageDraw.Draw(frame)
    draw_text(d, "SACH YA JHOOTH", F_SEMI, 27, fg, 90, 236, 500, align="left")
    draw_text(d, f"RULE {num} / 03", F_SEMI, 27, fg, 990, 236, 500, align="right")
    d.rectangle((90, 294, 990, 298), fill=fg)
    # giant number slam
    ne = ease_out_cubic(min(1.0, t / 0.14))
    nf = font(F_TAB_XB, max(8, round(320 * (1.0 + 0.16 * (1 - ne)))))
    nb = d.textbbox((0, 0), num, font=nf)
    ntw, nth = nb[2] - nb[0], nb[3] - nb[1]
    nx, ny = 110, 330
    if number_block:
        pad = 26
        d.rounded_rectangle((nx - pad, ny - pad, nx + ntw + pad, ny + nth + pad),
                            radius=10, fill=AMBER)
        ncolor = PAPER
    else:
        ncolor = accent
    d.text((nx - nb[0], ny - nb[1]), num, font=nf, fill=ncolor)
    # body lines, common size, staggered punch-in
    cs = common_fit_size(tuple(lines), F_TAB_XB, 142, 775)
    f_base = font(F_TAB_XB, cs)
    metrics = []
    for line in lines:
        b = d.textbbox((0, 0), line, font=f_base)
        metrics.append((b[2] - b[0], b[3] - b[1], b))
    gap = 20
    total_h = sum(m[1] for m in metrics) + gap * (len(lines) - 1)
    body_x = 140
    body_center_y = 1060
    y = body_center_y - total_h / 2
    first_top = y
    for i, (line, (bw, bh, _)) in enumerate(zip(lines, metrics)):
        start = 0.035 + i * 0.06
        if t + 1e-6 >= start:
            u = clamp((t - start) / 0.13)
            e = ease_out_cubic(u)
            sc = 1.0 + 0.09 * (1 - e)
            dx = 24 * (1 - e)
            f = font(F_TAB_XB, max(8, round(cs * sc)))
            b = d.textbbox((0, 0), line, font=f)
            tw, th = b[2] - b[0], b[3] - b[1]
            tx = body_x + dx
            ty = y - (th - bh) / 2
            if i == 0:
                bu = ease_out_cubic(clamp((t - 0.0) / 0.12))
                bs = 34 * (0.30 + 0.70 * bu)
                by = first_top + bh / 2 - bs / 2
                d.rectangle((90, by, 90 + bs, by + bs), fill=bullet_color)
            d.text((tx - b[0], ty - b[1]), line, font=f, fill=fg)
        y += bh + gap
    return frame


def scene_rule1(lf: int, n: int) -> Image.Image:
    return draw_rule(lf, n, "01", ["Check ATL &", "FBR status", "first."],
                     PAPER, INK, CRIMSON, CRIMSON)


def scene_rule2(lf: int, n: int) -> Image.Image:
    return draw_rule(lf, n, "02", ["Pay ONLY via", "official IRIS", "e-challan."],
                     INK, PAPER, AMBER, PAPER, number_block=True)


def scene_rule3(lf: int, n: int) -> Image.Image:
    return draw_rule(lf, n, "03", ["NEVER share", "CNIC, NTN, OTPs", "or passwords."],
                     CRIMSON, PAPER, PAPER, PAPER)


# ------------------------------------------------------------------ CTA
@functools.lru_cache(maxsize=1)
def cta_base() -> Image.Image:
    img = background(PAPER).copy()
    d = ImageDraw.Draw(img)
    draw_centered(d, "SACH YA JHOOTH", F_PLAY, 112, INK, 540, 350, 840)
    d.rectangle((140, 438, 940, 444), fill=INK)
    d.rectangle((205, 456, 875, 459), fill=INK)
    rows = prepare_block([
        ("Check it before", F_PLAY, 176, INK),
        ("you send it.", F_PLAY, 176, INK),
    ], 540, 820, gap=-8, max_w=820)
    draw_prepared(d, rows)
    r = rows[1]
    d.rectangle((r["x"], r["y"] + r["h"] + 26, r["x"] + r["w"], r["y"] + r["h"] + 38),
                fill=CRIMSON)
    # crisp black URL pill
    url = "sach-ya-jhoot.streamlit.app"
    us = fit_size(url, F_TAB_XB, 62, 760)
    uf = font(F_TAB_XB, us)
    ub = d.textbbox((0, 0), url, font=uf)
    uw = ub[2] - ub[0]
    ux = 540 - uw / 2
    pill_w = uw + 104
    y0, y1 = 1148, 1268
    d.rounded_rectangle((540 - pill_w / 2, y0, 540 + pill_w / 2, y1), radius=60, fill=INK)
    d.text((ux - ub[0], (y0 + y1) / 2 - (ub[1] + ub[3]) / 2), url, font=uf, fill=PAPER)
    draw_centered(d, "Free · Nothing saved · Not tax/legal advice", F_MED, 38, INK,
                  540, 1465, 840)
    return img


def scene_cta(lf: int, n: int) -> Image.Image:
    u = lf / max(1, n - 1)
    zoom = 1.0 + 0.025 * ease_in_out_cubic(u)
    base = cta_base()
    cw, ch = W / zoom, H / zoom
    x0 = clamp(540 - cw / 2, 0, W - cw)
    y0 = clamp(930 - ch / 2, 0, H - ch)
    return base.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.LANCZOS)


# ------------------------------------------------------------------ timeline
SCENES = [
    (0, 24, scene_hook_q),        # 0.00-0.80
    (24, 45, scene_trap),         # 0.80-1.50
    (45, 69, scene_hook_reel),    # 1.50-2.30
    (69, 96, scene_pkr_gone),     # 2.30-3.20
    (96, 129, scene_forwards),    # 3.20-4.30
    (129, 165, scene_pocket),     # 4.30-5.50
    (165, 204, scene_reveal),     # 5.50-6.80
    (204, 240, scene_subline),    # 6.80-8.00
    (240, 255, scene_salary_label),   # 8.00-8.50
    (255, 300, scene_salary_card),    # 8.50-10.00
    (300, 315, scene_property_label), # 10.00-10.50
    (315, 369, scene_property_card),  # 10.50-12.30
    (369, 384, scene_viral_label),    # 12.30-12.80
    (384, 435, scene_viral_card),     # 12.80-14.50
    (435, 477, scene_rule1),          # 14.50-15.90
    (477, 519, scene_rule2),          # 15.90-17.30
    (519, 564, scene_rule3),          # 17.30-18.80
    (564, 660, scene_cta),            # 18.80-22.00
]

# subtle 2-frame camera shakes on TRAP/stamp hits (frame: dx, dy, edge fill)
SHAKES = {
    25: (-10, 6, PAPER), 26: (8, -7, PAPER),
    330: (-7, 5, INK), 331: (6, -4, INK),
    389: (-8, 5, CRIMSON), 390: (6, -5, CRIMSON),
}


def render_frame(f: int) -> Image.Image:
    frame = None
    for a, b, fn in SCENES:
        if a <= f < b:
            frame = fn(f - a, b - a)
            break
    if frame is None:
        raise IndexError(f"frame {f} is outside the timeline")
    if f in SHAKES:
        dx, dy, fill = SHAKES[f]
        canvas = Image.new("RGB", (W, H), fill)
        canvas.paste(frame, (dx, dy))
        frame = canvas
    return frame


# ------------------------------------------------------------------ procedural SFX
SR = 48000


def _norm(x: np.ndarray, peak: float = 1.0) -> np.ndarray:
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return (x * (peak / m)) if m > 0 else x


def _thud(dur: float = 0.30, f0: float = 120.0, f1: float = 42.0,
          noise: float = 0.30, seed: int = 3) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = 2 * np.pi * (f1 * t + (f0 - f1) * (1 - np.exp(-t * 20)) / 20)
    body = np.sin(phase) * np.exp(-t * 13)
    rng = np.random.default_rng(seed)
    burst = rng.standard_normal(n) * np.exp(-t * 85)
    click = np.sin(2 * np.pi * 1650 * t) * np.exp(-t * 150)
    x = body + noise * 0.55 * burst + 0.22 * click
    x *= np.minimum(1.0, t / 0.002)
    return _norm(x, 0.95)


def _sub_drop(dur: float = 0.68, f0: float = 96.0, f1: float = 30.0, seed: int = 5) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = 2 * np.pi * (f1 * t + (f0 - f1) * (1 - np.exp(-t * 7)) / 7)
    body = np.sin(phase) * np.exp(-t * 6.5)
    rng = np.random.default_rng(seed)
    rumble = rng.standard_normal(n)
    k = np.hanning(41)
    rumble = np.convolve(rumble, k / k.sum(), mode="same") * np.exp(-t * 9)
    x = body + 0.35 * rumble
    x *= np.minimum(1.0, t / 0.004)
    return _norm(x, 0.95)


def _tick(dur: float = 0.045, freq: float = 2200.0, seed: int = 7) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    x = np.sin(2 * np.pi * freq * t) * np.exp(-t * 110)
    x += 0.35 * rng.standard_normal(n) * np.exp(-t * 160)
    return _norm(x, 0.8)


def _whoosh(dur: float = 0.16, seed: int = 11) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    k = np.hanning(25)
    noise = np.convolve(noise, k / k.sum(), mode="same")
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.6
    x = noise * env
    return _norm(x, 0.85)


def synthesize_sfx(path: Path) -> None:
    total = int(DURATION * SR)
    mix = np.zeros((total, 2), dtype=np.float64)

    def add(t0: float, mono: np.ndarray, gain: float = 1.0, pan: float = 0.0) -> None:
        i0 = max(0, int(round(t0 * SR)))
        seg = mono[: max(0, total - i0)]
        if len(seg) == 0:
            return
        pan = max(-1.0, min(1.0, pan))
        ang = (pan + 1.0) * math.pi / 4.0
        mix[i0:i0 + len(seg), 0] += seg * gain * math.cos(ang)
        mix[i0:i0 + len(seg), 1] += seg * gain * math.sin(ang)

    # hits & reveals
    add(0.00, _sub_drop(0.50, 110, 44), 0.80)
    add(0.00, _thud(0.24, 150, 55), 0.55)
    add(0.00, _tick(0.045, 2400), 0.35)
    add(0.80, _sub_drop(0.70, 96, 30), 1.05)
    add(0.80, _thud(0.34, 130, 38, 0.45, 4), 1.10)
    add(1.50, _tick(0.04, 1900), 0.34)
    add(1.50, _whoosh(0.14, 13), 0.22, 0.35)
    add(2.30, _thud(0.32, 110, 40, 0.35, 5), 0.95)
    add(2.30, _tick(0.04, 1700), 0.32)
    add(3.20, _tick(0.04, 2100), 0.30)
    add(3.20, _whoosh(0.13, 17), 0.18, -0.3)
    add(3.55, _tick(0.035, 1900), 0.26)
    add(3.90, _tick(0.035, 2300), 0.30)
    add(4.30, _tick(0.04, 1800), 0.28)
    add(4.30, _whoosh(0.17, 19), 0.26, 0.25)
    add(5.50, _thud(0.28, 105, 48, 0.25, 6), 0.60)
    add(5.50, _whoosh(0.20, 23), 0.24)
    add(5.50, _tick(0.045, 1600), 0.34)
    add(6.80, _tick(0.04, 2000), 0.30)
    add(6.80, _thud(0.20, 140, 65, 0.2, 8), 0.40)
    add(8.00, _tick(0.04, 2100), 0.32)
    add(8.00, _whoosh(0.14, 29), 0.25)
    add(8.50, _tick(0.04, 1900), 0.28)
    add(8.50, _whoosh(0.13, 31), 0.22, -0.25)
    add(8.73, _thud(0.18, 185, 72, 0.18, 9), 0.48)   # TRUE stamp lands
    add(10.00, _tick(0.04, 2200), 0.32)
    add(10.00, _whoosh(0.13, 37), 0.20)
    add(10.50, _whoosh(0.26, 41), 0.40, 0.45)        # whip-slide card in
    add(10.50, _tick(0.04, 1700), 0.34)
    add(10.98, _thud(0.32, 120, 40, 0.42, 12), 0.90) # TRAP crop-punch
    add(11.07, _tick(0.04, 1600), 0.30)
    add(12.30, _tick(0.04, 2100), 0.32)
    add(12.30, _whoosh(0.12, 43), 0.24)
    add(12.80, _thud(0.28, 125, 45, 0.35, 14), 0.72)
    add(12.80, _whoosh(0.14, 47), 0.22, -0.2)
    add(13.00, _tick(0.04, 2300), 0.30)              # viral number punch
    add(14.50, _thud(0.26, 120, 48, 0.25, 15), 0.68)
    add(14.50, _tick(0.04, 1900), 0.32)
    add(14.50, _whoosh(0.14, 53), 0.18)
    add(15.90, _thud(0.25, 130, 52, 0.25, 16), 0.66)
    add(15.90, _tick(0.04, 2000), 0.30)
    add(15.90, _whoosh(0.13, 59), 0.16, 0.25)
    add(17.30, _thud(0.30, 115, 42, 0.35, 17), 0.78)
    add(17.30, _tick(0.04, 1750), 0.34)
    add(17.30, _whoosh(0.15, 61), 0.20, -0.25)
    add(18.80, _sub_drop(0.55, 105, 38), 0.55)
    add(18.80, _thud(0.24, 145, 55, 0.2, 18), 0.55)
    add(18.80, _tick(0.045, 2000), 0.30)

    # headroom for music replacement: peak at -7 dBFS, clean fades
    peak = float(np.max(np.abs(mix))) or 1.0
    mix *= 0.45 / peak
    fi = int(0.006 * SR)
    mix[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(0.25 * SR)
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    pcm = np.clip(mix, -1, 1)
    pcm = (pcm * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ encode / verify
def encode_video(ffmpeg: str, out_dir: Path, tmp: Path, sfx_wav: Path) -> tuple[Path, Path]:
    tmp_video = tmp / "video_only.mp4"
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
        "-r", str(FPS), str(tmp_video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        assert proc.stdin is not None
        for f in range(N_FRAMES):
            proc.stdin.write(render_frame(f).tobytes())
            if f % 60 == 0:
                print(f"  frame {f:03d}/{N_FRAMES}", flush=True)
        proc.stdin.close()
        rc = proc.wait()
    except Exception:
        proc.kill()
        raise
    if rc != 0:
        raise RuntimeError(f"ffmpeg frame encode failed with exit code {rc}")

    silent = out_dir / "sach_ya_jhoot_reel_silent.mp4"
    with_audio = out_dir / "sach_ya_jhoot_reel.mp4"
    subprocess.run([
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(tmp_video),
        "-map", "0:v:0", "-c:v", "copy", "-an", "-movflags", "+faststart", str(silent),
    ], check=True)
    subprocess.run([
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(tmp_video),
        "-i", str(sfx_wav), "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(with_audio),
    ], check=True)
    return with_audio, silent


def ffprobe_summary(ffprobe: str, path: Path) -> dict:
    import json
    r = subprocess.run([
        ffprobe, "-v", "error", "-show_entries",
        "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,"
        "pix_fmt,r_frame_rate,avg_frame_rate,nb_frames,sample_rate,channels,profile",
        "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def main() -> None:
    ap = argparse.ArgumentParser(description="Render the Sach Ya Jhooth 22s 9:16 promo reel.")
    ap.add_argument("--out-dir", default=str(ROOT / "out"), help="Output folder (default: out/)")
    ap.add_argument("--skip-video", action="store_true", help="Write preview stills + SFX only")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for key in CARD_FILES:
        card_image(key)

    # 4 inspection stills: hook, reveal, zoomed card, CTA
    previews = [
        (13, "preview_01_hook.png"),
        (183, "preview_02_reveal.png"),
        (352, "preview_03_cards.png"),
        (615, "preview_04_cta.png"),
    ]
    for f, name in previews:
        render_frame(f).save(out_dir / name, "PNG", optimize=True)
        print(f"wrote {out_dir / name}", flush=True)

    with tempfile.TemporaryDirectory(prefix="sach_reel_") as td:
        tmp = Path(td)
        sfx_wav = tmp / "sfx.wav"
        synthesize_sfx(sfx_wav)
        print(f"wrote procedural SFX ({sfx_wav.stat().st_size} bytes)", flush=True)
        if args.skip_video:
            print("skip-video requested; done")
            return
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            raise RuntimeError("ffmpeg and ffprobe must be on PATH")
        print("encoding 22.0s / 660 frames at 1080x1920 / 30fps ...", flush=True)
        with_audio, silent = encode_video(ffmpeg, out_dir, tmp, sfx_wav)
        for p in (with_audio, silent):
            data = ffprobe_summary(ffprobe, p)
            v = next(s for s in data["streams"] if s["codec_type"] == "video")
            a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
            print(f"\n{p.name}: {int(data['format']['size']):,} bytes, "
                  f"{float(data['format']['duration']):.3f}s")
            print(f"  video: {v.get('codec_name')} {v.get('width')}x{v.get('height')} "
                  f"{v.get('pix_fmt')} {v.get('r_frame_rate')} fps frames={v.get('nb_frames')} "
                  f"profile={v.get('profile')}")
            if a:
                print(f"  audio: {a.get('codec_name')} {a.get('sample_rate')}Hz "
                      f"{a.get('channels')}ch")
            else:
                print("  audio: none (silent)")


if __name__ == "__main__":
    main()





