"""Editorial-print verdict cards for Sach Ya Jhooth (Pillow).

Formats: "square" 1080x1080 (WhatsApp / Instagram feed) and "story" 1080x1920
(Instagram / WhatsApp Status; content kept inside the ~250 px top/bottom safe zones).

Layout (calm newspaper hierarchy, one verdict mark):
  masthead: tracked kicker, Playfair Display title, outlined TY pill, verified date
  verdict block: what was checked + pocket-impact label on the left, ONE rotated ink stamp
  hero figure: small "PKR" prefix + large tabular Inter digits (same baseline)
  comparison bars (when the card has something to compare)
  bounded sections: WHY IT BREAKS (WHY IT HOLDS on TRUE cards), NEXT SAFE STEP,
  NOT MODELLED (one quiet muted line), optional warning flags in TRAP ink,
  one fine-print disclosure line, footer.
build_card draws once, measures the slack above the footer, then redraws with that slack
spread across the four section gaps so short and long cards both land with a balanced margin.

Fonts (vendored in assets/fonts/, SIL OFL 1.1):
  display   PlayfairDisplay-ExtraBold.ttf   masthead
  label     Inter-SemiBold.ttf              kicker, section labels, stamp, footer
  bold      Inter-Bold-Tabular.ttf          values (digits remapped to Inter's tnum alternates)
  hero      Inter-ExtraBold-Tabular.ttf     hero PKR digits (tabular: every digit has equal width)
  regular   Inter-Regular.ttf               body, fine print
DejaVu fonts stay bundled as offline fallbacks. Discovery order: $SACH_FONT_DIR,
./assets/fonts, system folders, then Pillow's scalable default. A missing display/label
face falls back to the bold sans.

Public API kept from earlier steps: render_card, render_card_image, render_card_bytes,
draw_badges, fit_text, wrap_text, load_font, find_font_path, font_status, caveat_text, SIZE, MARGIN.
New: render_verdict_card, render_verdict_card_bytes, build_card.
"""
from __future__ import annotations

import io
import os
import random
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .verifier import VerdictCard, VERIFY_BADGE, plain_status

SIZE = 1080          # width of every format (kept for backwards compatibility)
MARGIN = 64
FORMATS = {"square": (1080, 1080), "story": (1080, 1920)}
DEFAULT_BRAND_TAG = "Sach Ya Jhooth \u2022 open-source fact-check"
FOOTER_TEXT = "Verify SRO/IRIS \u2022 Not tax/legal advice"

PAPER = (246, 243, 236)   # #F6F3EC
INK = (28, 27, 24)        # #1C1B18
MUTED = (107, 103, 95)    # #6B675F
COLORS = {
    "TRUE": {"bg": (20, 83, 45), "fg": PAPER, "tint": (226, 236, 228)},       # #14532D
    "HALF-TRUE": {"bg": (146, 64, 14), "fg": PAPER, "tint": (241, 229, 214)},  # #92400E
    "TRAP": {"bg": (153, 27, 27), "fg": PAPER, "tint": (240, 220, 216)},      # #991B1B
}
URDU_WORD = {"TRUE": "SACH", "HALF-TRUE": "ADHA SACH", "TRAP": "PHANDA"}  # needs native review

# Masthead kicker (small tracked line above the title): place + provenance in one glance.
KICKER = {
    "en": "ISLAMABAD \u00b7 PAKISTAN \u00b7 MONEY FACT-CHECK",
    "ur": "ISLAMABAD \u00b7 PAKISTAN \u00b7 PAISE KI JAANCH",
    "both": "ISLAMABAD \u00b7 PAKISTAN \u00b7 MONEY FACT-CHECK / PAISE KI JAANCH",
}

# (English, Roman Urdu)
CHECK_LABELS = {
    "salary": ("Salary & Tax Check", "Tankhwah aur Tax ki Jaanch"),
    "property": ("Plot / Property Trap Check", "Plot / Jaidad Trap ki Jaanch"),
    "viral_deal": ("Viral Deal Check", "Viral Deal ki Jaanch"),
    "inflation": ("Inflation Check", "Mehngai ki Jaanch"),
}
SECTION_LABELS = {
    "verdict": ("Verdict", "Faisla"),
    "impact": ("Pocket Impact", "Jeb par asar"),
    "why": ("Why It Breaks", "Kahan ghalat hai"),
    "why_holds": ("Why It Holds", "Kyun sahi hai"),
    "next": ("Next Safe Step", "Agla mehfooz qadam"),
    "verified": ("Last verified", "Aakhri tasdeeq"),
    "not_modelled": ("Not modelled", "Shamil nahin"),
}

# ------------------------------------------------------------- font handling
_BOLD = ["Inter-Bold-Tabular.ttf", "Inter-Bold.ttf", "DejaVuSans-Bold.ttf",
         "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
         "Helvetica-Bold.ttf"]
_REG = ["Inter-Regular.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf",
        "NotoSans-Regular.ttf", "Arial.ttf", "arial.ttf", "Helvetica.ttf"]
_MEDIUM = ["Inter-Medium.ttf", "Inter-Regular.ttf", "DejaVuSans.ttf",
           "LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf", "Helvetica.ttf"]
_LABEL = ["Inter-SemiBold.ttf", "Inter-Bold.ttf", "DejaVuSans-Bold.ttf",
          "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
          "Helvetica-Bold.ttf", "DejaVuSansCondensed-Bold.ttf"]
_HERO = ["Inter-ExtraBold-Tabular.ttf", "Inter-ExtraBold.ttf", "Inter-Bold-Tabular.ttf",
         "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"]
_DISPLAY = ["PlayfairDisplay-ExtraBold.ttf", "PlayfairDisplay-Bold.ttf", "DejaVuSerif-Bold.ttf",
            "LiberationSerif-Bold.ttf", "NotoSerif-Bold.ttf", "Georgia Bold.ttf", "georgiab.ttf"]
_CONDENSED = ["Inter-SemiBold.ttf", "Inter-Bold.ttf", "DejaVuSansCondensed-Bold.ttf",
              "LiberationSansNarrow-Bold.ttf", "NotoSansCondensed-Bold.ttf",
              "Arial Narrow Bold.ttf", "arialnarrowb.ttf"] + _BOLD
_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation",
         "/usr/share/fonts/truetype/noto", "/usr/share/fonts/opentype/noto",
         "/usr/share/fonts/dejavu", "/Library/Fonts", "/System/Library/Fonts/Supplemental",
         "C:/Windows/Fonts"]
_BUNDLED = Path(__file__).resolve().parent.parent / "assets" / "fonts"


class FontNotFoundError(RuntimeError):
    pass


def _font_dirs() -> list[Path]:
    dirs = []
    if os.environ.get("SACH_FONT_DIR"):
        dirs.append(Path(os.environ["SACH_FONT_DIR"]))
    dirs.append(_BUNDLED)
    dirs += [Path(d) for d in _DIRS]
    return dirs


def _search(names: list[str]) -> str | None:
    for d in _font_dirs():
        for name in names:
            p = d / name
            if p.is_file():
                return str(p)
    return None


def find_font_path(bold: bool = False, role: str | None = None) -> str | None:
    """role: None | 'display' | 'label'/'condensed' | 'hero' | 'medium'.
    Missing display/label/hero faces fall back to the bold sans."""
    if role == "display":
        return _search(_DISPLAY) or _search(_BOLD)
    if role in ("label", "condensed"):
        return _search(_LABEL) or _search(_BOLD)
    if role == "hero":
        return _search(_HERO) or _search(_BOLD)
    if role == "medium":
        return _search(_MEDIUM) or _search(_REG)
    return _search(_BOLD if bold else _REG)


def font_status() -> dict:
    """Where each font comes from: 'bundled', 'system' or 'pillow-default'."""
    out = {}
    for key, kw in (("regular", {}), ("bold", {"bold": True}),
                    ("display", {"role": "display"}), ("condensed", {"role": "label"})):
        path = find_font_path(**kw)
        out[key] = {"path": path,
                    "source": "pillow-default" if path is None
                    else "bundled" if Path(path).parent == _BUNDLED else "system"}
    return out


def load_font(size: int, bold: bool = False, role: str | None = None):
    path = find_font_path(bold, role)
    if path:
        return ImageFont.truetype(path, size)
    try:  # Pillow >= 10.1 ships a scalable fallback
        return ImageFont.load_default(size=size)
    except TypeError as e:
        raise FontNotFoundError(
            "No TrueType font found. Put the Inter, Playfair Display and DejaVu fonts in "
            "assets/fonts/ (see README) or upgrade Pillow to >= 10.1.") from e


# ----------------------------------------------------------- text measuring
def text_width(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    l, _, r, _ = draw.textbbox((0, 0), text, font=font)
    return r - l


def line_height(draw: ImageDraw.ImageDraw, font, spacing: float = 1.25) -> int:
    _, t, _, b = draw.textbbox((0, 0), "Hgj|", font=font)
    return int((b - t) * spacing)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    """Greedy word wrap using real glyph measurements. Over-long words are split."""
    lines: list[str] = []
    for para in str(text).split("\n"):
        para_lines: list[str] = []
        cur = ""
        for word in para.split():
            trial = f"{cur} {word}".strip()
            if text_width(draw, trial, font) <= max_width:
                cur = trial
                continue
            if cur:
                para_lines.append(cur)
                cur = ""
            while text_width(draw, word, font) > max_width:
                k = len(word)
                while k > 1 and text_width(draw, word[:k], font) > max_width:
                    k -= 1
                para_lines.append(word[:k])
                word = word[k:]
            cur = word
        para_lines.append(cur)
        # Orphan control: if the last line is a single word and the previous line has
        # more than one, pull that line's last word down (when it still fits the width).
        if len(para_lines) >= 2:
            last_words = para_lines[-1].split()
            prev_words = para_lines[-2].split()
            if len(last_words) == 1 and len(prev_words) >= 2:
                moved = f"{prev_words[-1]} {para_lines[-1]}"
                if text_width(draw, moved, font) <= max_width:
                    para_lines[-2] = " ".join(prev_words[:-1])
                    para_lines[-1] = moved
        lines.extend(para_lines)
    return lines or [""]


def _ellipsize(draw, line: str, font, max_width: int) -> str:
    s = line.rstrip()
    while s and text_width(draw, s + "\u2026", font) > max_width:
        s = s[:-1].rstrip()
    return s + "\u2026"


def fit_text(draw, text: str, max_w: int, max_h: int, start: int, min_size: int,
             bold: bool = False, max_lines: int | None = None, role: str | None = None):
    """Largest font size (start..min_size) whose wrapped text fits the box.
    At min_size, overflow is truncated with an ellipsis instead of clipped."""
    for size in range(start, min_size - 1, -1):
        font = load_font(size, bold, role)
        lines = wrap_text(draw, text, font, max_w)
        lh = line_height(draw, font)
        if len(lines) * lh <= max_h and (max_lines is None or len(lines) <= max_lines):
            return font, lines, lh
    font = load_font(min_size, bold, role)
    lines = wrap_text(draw, text, font, max_w)
    lh = line_height(draw, font)
    cap = max(1, max_h // lh)
    if max_lines:
        cap = min(cap, max_lines)
    if len(lines) > cap:
        lines = lines[:cap]
        lines[-1] = _ellipsize(draw, lines[-1], font, max_w)
    return font, lines, lh


def _was_truncated(lines: list[str], original: str) -> bool:
    return bool(lines) and lines[-1].endswith("\u2026") and not str(original).rstrip().endswith("\u2026")


def tracked_width(draw: ImageDraw.ImageDraw, text: str, font, tracking: float = 0.0) -> int:
    """Width of letter-spaced text (sum of glyph widths + tracking between glyphs)."""
    if not text:
        return 0
    return int(round(sum(text_width(draw, ch, font) for ch in text) + tracking * (len(text) - 1)))


def draw_tracked(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, font, fill, tracking: float = 0.0) -> int:
    """Draw letter-spaced text from (x, y) top-left. Returns the right edge."""
    cx = float(x)
    for ch in text:
        draw.text((cx, y), ch, font=font, fill=fill)
        cx += text_width(draw, ch, font) + tracking
    return int(round(cx - tracking))


def _wrap_tracked(draw: ImageDraw.ImageDraw, text: str, font, max_w: int, tracking: float) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in str(text).split():
        trial = f"{cur} {word}".strip()
        if tracked_width(draw, trial, font, tracking) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    lines.append(cur)
    return lines or [""]


def _fit_kicker(draw: ImageDraw.ImageDraw, text: str, max_w: int, start: int, tracking: float):
    """Largest size (start..11) at which the tracked kicker fits left of the TY pill."""
    for size in range(start, 10, -1):
        font = load_font(size, role="label")
        if tracked_width(draw, text, font, tracking) <= max_w:
            return font, tracking
    font = load_font(11, role="label")
    return font, 0.0


def _fit_hero(draw: ImageDraw.ImageDraw, amount: int, max_w: int, start: int, min_size: int,
              cur_ratio: float):
    """Fit '<small>PKR</small> <giant tabular digits>' into max_w.
    Returns (amount_text, big_font, currency_font, gap)."""
    num = f"{amount:,}"
    size = start
    while True:
        big = load_font(size, role="hero")
        cur_px = max(12, int(round(size * cur_ratio)))
        cur = load_font(cur_px, role="label")
        gap = max(6, int(round(size * 0.14)))
        fits = text_width(draw, "PKR", cur) + gap + text_width(draw, num, big) <= max_w
        if fits or size <= min_size:
            break
        size = max(min_size, size - 2)
    pw = text_width(draw, "PKR", cur)
    if pw + gap + text_width(draw, num, big) > max_w:      # absurdly large integers: ellipsize, never clip
        num = _ellipsize(draw, num, big, max(10, max_w - pw - gap))
    return num, big, cur, gap


def _label(key: str, lang: str) -> str:
    en, ur = SECTION_LABELS[key]
    return {"en": en, "ur": ur}.get(lang, f"{en} \u00b7 {ur}")


def _check_label(kind: str, lang: str) -> str:
    en, ur = CHECK_LABELS[kind]
    return {"en": en, "ur": ur}.get(lang, f"{en} \u00b7 {ur}")


# --------------------------------------------------------- card text helpers
def not_modelled_short(card: VerdictCard) -> list[str]:
    return [x.split(" (")[0] for x in card.not_modelled]


def compact_items(items: list[str], max_chars: int = 60) -> list[str]:
    """Normal items are untouched; absurdly long ones are cut to max_chars with an ellipsis."""
    out = []
    for it in items:
        it = " ".join(str(it).split())
        out.append(it if len(it) <= max_chars else it[: max_chars - 1].rstrip() + "\u2026")
    return out


def flag_texts(card: VerdictCard) -> list[str]:
    flags = []
    if card.valuation_gap_warning:
        gap = card.details.get("computed", {}).get("valuation_gap")
        flags.append(f"Valuation gap: PKR {gap:,}" if isinstance(gap, int) else "Valuation gap")
    if card.source_conflict_note:
        flags.append("Sources disagree on non-filer rates")
    return flags


def caveat_text(card: VerdictCard) -> str:
    """Plain-text disclosure line (kept from Step 2; used by tests and the caption)."""
    parts: list[str] = []
    if card.valuation_gap_warning:
        gap = card.details.get("computed", {}).get("valuation_gap")
        parts.append(f"Valuation gap: official valuation is PKR {gap:,} above the declared price."
                     if isinstance(gap, int) else
                     card.valuation_gap_warning.replace("valuation_gap_warning: ", "Valuation gap: "))
    if card.source_conflict_note:
        parts.append("Sources disagree on non-filer rates; confirm with the FBR card.")
    if card.not_modelled:
        parts.append("Not modelled: " + "; ".join(not_modelled_short(card)) + ".")
    return " ".join(parts)


_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def ty_tag(card: VerdictCard) -> str:
    if card.check_type == "inflation":
        return "PBS BASE 2015-16"
    if card.check_type == "viral_deal":
        return "ARITHMETIC CHECK"
    m = re.search(r"TY(\d{4})", card.effective_label or "")
    if m:
        y = int(m.group(1))
        return f"TY {y - 1}-{str(y)[2:]}"
    return "FACT-CHECK"


def date_tag(card: VerdictCard) -> str | None:
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", card.last_verified or "")
    if not m:
        return None
    y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"VERIFIED {dd} {_MONTHS[mo - 1]} {y}" if 1 <= mo <= 12 else None


# ------------------------------------------------------------------ layouts
def _params(fmt: str) -> dict:
    if fmt == "square":
        return dict(top=34, kicker=15, track=1.1, title=60, rule_gap=18,
                    tag=14, pill_font=16, pill_h=36,
                    stamp=(312, 104), stamp_font=56,
                    eyebrow=14, eyebrow_track=1.1, impact=13, impact_track=1.2,
                    sub=(25, 17, 3), impact_font=96, impact_min=54, cur_ratio=0.32,
                    bar_h=14, bar_font=15, bar_val=17, bar_gap=10,
                    sec_label=14, sec_track=1.2, why=(25, 17, 3), nxt=(24, 17, 2),
                    nm_font=19, nm_rows=3, flag_font=16, flag_rows=2,
                    gap=13, short=True, foot_h=56, bottom=1054, small=15, stamp_gap=8,
                    max_slack=64)
    if fmt == "story":
        return dict(top=250, kicker=18, track=1.5, title=74, rule_gap=22,
                    tag=17, pill_font=20, pill_h=46,
                    stamp=(400, 134), stamp_font=74,
                    eyebrow=17, eyebrow_track=1.4, impact=16, impact_track=1.4,
                    sub=(29, 19, 3), impact_font=124, impact_min=68, cur_ratio=0.32,
                    bar_h=20, bar_font=19, bar_val=21, bar_gap=14,
                    sec_label=17, sec_track=1.4, why=(27, 19, 4), nxt=(26, 19, 3),
                    nm_font=21, nm_rows=4, flag_font=19, flag_rows=2,
                    gap=18, short=False, foot_h=76, bottom=1670, small=17, stamp_gap=10,
                    max_slack=96)
    raise ValueError("format must be 'square' or 'story'")


def _brand_tag(brand_tag: str | None) -> str:
    return brand_tag or os.environ.get("SACH_BRAND_TAG") or DEFAULT_BRAND_TAG


def make_stamp(verdict: str, lang: str, size: tuple[int, int], font_px: int, tag: str,
               angle: float = 6.0, s: int = 3) -> Image.Image:
    """Rotated, double-bordered rubber stamp with worn ink. Returns RGBA at final scale."""
    w, h = size
    col = COLORS[verdict]["bg"]
    W2, H2 = w * s, h * s
    layer = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    dd = ImageDraw.Draw(layer)
    c = col + (255,)
    dd.rectangle([0, 0, W2 - 1, H2 - 1], outline=c, width=max(2, round(h * s * 0.055)))
    ins = round(h * s * 0.115)
    dd.rectangle([ins, ins, W2 - 1 - ins, H2 - 1 - ins], outline=c, width=max(1, round(h * s * 0.022)))
    inner_w = W2 - 2 * ins - 24 * s
    size_px = font_px * s
    f = load_font(size_px, role="hero")
    while size_px > 10 and text_width(dd, verdict, f) > inner_w:
        size_px -= 2
        f = load_font(size_px, role="hero")
    l, t, r, b = dd.textbbox((0, 0), verdict, font=f)
    cx, cy = W2 / 2, H2 / 2 + 1 * s
    dd.text((cx - (l + r) / 2, cy - (t + b) / 2), verdict, font=f, fill=c)
    small = load_font(max(9, round(h * s * 0.115)), role="label")
    top_txt = "SACH YA JHOOTH"
    bot_txt = (URDU_WORD[verdict] if lang in ("both", "ur") else tag)
    top_w = tracked_width(dd, top_txt, small, 1.5 * s)
    draw_tracked(dd, int((W2 - top_w) / 2), ins + 7 * s, top_txt, small, c, 1.5 * s)
    bot_bb = dd.textbbox((0, 0), bot_txt, font=small)
    dd.text(((W2 - (bot_bb[2] - bot_bb[0])) / 2, H2 - ins - 7 * s - (bot_bb[3] - bot_bb[1])), bot_txt,
            font=small, fill=c)
    # worn ink: deterministic speckle + scratches
    rng = random.Random(f"{verdict}-{w}")
    wear = Image.new("L", (W2, H2), 255)
    wd = ImageDraw.Draw(wear)
    for _ in range(int(w * h / 60)):
        x, y, rr = rng.randrange(W2), rng.randrange(H2), rng.randint(1, 2) * s * 0.6
        wd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=rng.choice((0, 60, 120)))
    for _ in range(5):
        x, y = rng.randrange(W2), rng.randrange(H2)
        wd.line([(x, y), (x + rng.randint(-60, 60) * s / 3, y + rng.randint(-4, 4) * s / 3)],
                fill=40, width=max(1, s // 2))
    wear = wear.filter(ImageFilter.GaussianBlur(0.6 * s / 2))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), wear))
    rot = layer.rotate(angle, resample=Image.BICUBIC, expand=True)
    return rot.resize((max(1, rot.width // s), max(1, rot.height // s)), Image.LANCZOS)


def draw_badges(d: ImageDraw.ImageDraw, card: VerdictCard, lang: str, y: int):
    """Legacy two-badge strip (kept as public API for earlier callers/tests; the card layout
    now shows the verified date once in the masthead and the verify line once in the footer).
    Returns (pill_box, verify_box, verify_text)."""
    inner = SIZE - 2 * MARGIN
    ptext = f"{_label('verified', lang)}: {card.last_verified}"
    pfont, plines, _ = fit_text(d, ptext, inner // 2 + 60, 40, 22, 14, True, max_lines=1,
                                role="condensed")
    pw = text_width(d, plines[0], pfont) + 32
    pill = (MARGIN, y, MARGIN + pw, y + 40)
    d.rounded_rectangle(pill, radius=4, fill=INK)
    d.text((MARGIN + 16, y + 20), plines[0], font=pfont, fill=PAPER, anchor="lm")

    vx0, vx1 = pill[2] + 12, SIZE - MARGIN
    vtext = card.verify_badge or VERIFY_BADGE
    size = 21
    vfont = load_font(size, role="condensed")
    while size > 12 and text_width(d, vtext, vfont) + 28 > vx1 - vx0:
        size -= 1
        vfont = load_font(size, role="condensed")
    vw = text_width(d, vtext, vfont) + 28
    box = (vx0, y, vx0 + vw, y + 40)
    d.rounded_rectangle(box, radius=4, fill=PAPER, outline=COLORS["HALF-TRUE"]["bg"], width=3)
    d.text((vx0 + 14, y + 20), vtext, font=vfont, fill=INK, anchor="lm")
    return pill, box, vtext


def _pack_items(draw: ImageDraw.ImageDraw, items: list[str], font, max_w: int,
                sep: str = "  \u00b7  ") -> list[str]:
    """Pack whole items onto as few lines as possible, separated by a middot."""
    lines: list[str] = []
    cur = ""
    for it in items:
        trial = f"{cur}{sep}{it}" if cur else it
        if not cur or text_width(draw, trial, font) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = it
    if cur:
        lines.append(cur)
    return lines


def _pack_flags(draw: ImageDraw.ImageDraw, flags: list[str], font, max_w: int, rows: int):
    """Warning flags on as few lines as possible: '▲ a   ▲ b'. Returns (lines, cut)."""
    sep = "    "
    lines: list[str] = []
    cur = ""
    cut = False
    for fl in flags:
        item = "\u25b2 " + fl
        if text_width(draw, item, font) > max_w:
            item = _ellipsize(draw, item, font, max_w)
            cut = True
        trial = f"{cur}{sep}{item}" if cur else item
        if not cur or text_width(draw, trial, font) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = item
    if cur:
        lines.append(cur)
    if len(lines) > rows:
        lines = lines[:rows]
        lines[-1] = _ellipsize(draw, lines[-1], font, max_w)
        cut = True
    return lines, cut


def _draw_card(card: VerdictCard, lang: str = "both", fmt: str = "square",
               brand_tag: str | None = None, extra_gap: int = 0) -> tuple[Image.Image, dict]:
    """Single drawing pass. extra_gap is added to each of the 4 section gaps (slack balancing)."""
    P = _params(fmt)
    W, H = FORMATS[fmt]
    inner = W - 2 * MARGIN
    col = COLORS[card.verdict]["bg"]
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    rep: dict = {"format": fmt, "size": (W, H), "labels": {}, "truncated": {}, "extra_gap": extra_gap,
                 "raw_status": card.verification_status}

    d.rectangle([20, 20, W - 21, H - 21], outline=INK, width=1)      # page frame

    # ---- masthead: tracked kicker + Playfair title on the left, TY pill + verified date right
    y = P["top"]
    ty = ty_tag(card)
    tf = load_font(P["pill_font"], role="label")
    tw = tracked_width(d, ty, tf, 0.5) + 30
    th = P["pill_h"]
    kick = KICKER.get(lang, KICKER["both"])
    kf, ktrack = _fit_kicker(d, kick, inner - tw - 28, P["kicker"], P["track"])
    draw_tracked(d, MARGIN, y, kick, kf, MUTED, ktrack)
    d.rectangle([W - MARGIN - tw, y - 4, W - MARGIN, y - 4 + th], outline=INK, width=2)
    ty_bb = d.textbbox((0, 0), ty, font=tf)
    draw_tracked(d, int(W - MARGIN - tw + 15), int(y - 4 + (th - (ty_bb[3] - ty_bb[1])) / 2 - ty_bb[1]),
                 ty, tf, INK, 0.5)
    dt = date_tag(card)
    date_bottom = y - 4 + th
    if dt:
        df = load_font(P["tag"], role="label")
        d.text((W - MARGIN, y - 4 + th + 7), dt, font=df, fill=MUTED, anchor="ra")
        date_bottom = y - 4 + th + 7 + P["tag"] + 4
    kick_h = int(P["kicker"] * 1.45)
    title_y = y + kick_h + 1
    title_font = load_font(P["title"], role="display")
    d.text((MARGIN, title_y), "SACH YA JHOOTH", font=title_font, fill=INK)
    title_bb = d.textbbox((MARGIN, title_y), "SACH YA JHOOTH", font=title_font)
    rep["masthead"] = {"title": "SACH YA JHOOTH", "ty_tag": ty, "date_tag": dt, "kicker": kick}
    y_rule = max(title_bb[3] + 11, date_bottom + 6)
    d.rectangle([MARGIN, y_rule, W - MARGIN, y_rule + 2], fill=INK)
    d.line([(MARGIN, y_rule + 7), (W - MARGIN, y_rule + 7)], fill=INK, width=1)
    y = y_rule + 8 + P["rule_gap"] + extra_gap

    # ---- verdict block: ONE rotated stamp on the right, calm left column (no second verdict pill)
    sw, sh = P["stamp"]
    stamp = make_stamp(card.verdict, lang, (sw, sh), P["stamp_font"], "VERIFY BEFORE YOU PAY")
    sx = W - MARGIN - stamp.width
    sy = y - 2
    img.paste(stamp, (sx, sy), stamp)
    left_w = sx - MARGIN - 34

    chk = _check_label(card.check_type, lang)
    chk_txt = chk.upper()
    ef = load_font(P["eyebrow"], role="label")
    for size in range(P["eyebrow"], 10, -1):
        ef = load_font(size, role="label")
        e_lines = _wrap_tracked(d, chk_txt, ef, left_w - 22, P["eyebrow_track"])
        if len(e_lines) <= 2:
            break
    else:
        e_lines = e_lines[:2]
        e_lines[-1] = _ellipsize(d, e_lines[-1], ef, left_w - 22)
    e_lh = int(size * 1.5)
    lab = _label("impact", lang).upper()
    lf = load_font(P["impact"], role="label")
    l_lh = int(P["impact"] * 1.55)
    sub_start, sub_min, sub_rows = P["sub"]
    sub_maxh = sub_rows * line_height(d, load_font(sub_start))
    sf, s_lines, s_lh = fit_text(d, card.pocket_impact_label, left_w, sub_maxh, sub_start, sub_min,
                                 False, max_lines=sub_rows)
    left_h = len(e_lines) * e_lh + 9 + l_lh + 4 + len(s_lines) * s_lh
    block_h = max(stamp.height, left_h)
    ly = y + max(0, (stamp.height - left_h) // 2)
    for i, ln in enumerate(e_lines):
        if i == 0:                                      # coloured square marks the first line only
            d.rectangle([MARGIN, ly + 5, MARGIN + 8, ly + 13], fill=col)
        draw_tracked(d, MARGIN + 17, ly, ln, ef, INK, P["eyebrow_track"])
        ly += e_lh
    ly += 9
    draw_tracked(d, MARGIN, ly, lab, lf, MUTED, P["impact_track"])
    ly += l_lh + 4
    for ln in s_lines:
        d.text((MARGIN, ly), ln, font=sf, fill=INK)
        ly += s_lh
    rep["labels"]["check"] = chk
    rep["labels"]["impact"] = lab
    rep["check_lines"] = e_lines
    y += block_h + P["stamp_gap"]

    # ---- hero metric: small tracked "PKR" prefix + giant tabular digits on a shared baseline
    num, hf, cf, hgap = _fit_hero(d, card.pocket_impact_pkr, inner, P["impact_font"], P["impact_min"],
                                  P["cur_ratio"])
    _, ht, _, hb = d.textbbox((0, 0), num, font=hf, anchor="ls")
    base_y = y - ht                                            # ink top of the digits sits at y
    d.text((MARGIN, base_y), "PKR", font=cf, fill=INK, anchor="ls")
    nx = MARGIN + text_width(d, "PKR", cf) + hgap
    d.text((nx, base_y), num, font=hf, fill=INK, anchor="ls")
    rep["hero"] = f"PKR {num}"
    rep["hero_parts"] = {"currency": "PKR", "amount": num, "font_px": hf.size, "currency_px": cf.size,
                         "right_edge": nx + text_width(d, num, hf)}
    y = base_y + hb + P["gap"] + 2

    # ---- comparison bars (dynamic label/value columns so nothing wraps)
    cmp_ = card.comparison
    if cmp_:
        rows = [(cmp_["left_label"], cmp_["left_value"], col), (cmp_["right_label"], cmp_["right_value"], INK)]
        mx = max(v for _, v, _ in rows) or 1
        blf = load_font(P["bar_font"], role="label")
        bvf = load_font(P["bar_val"], role="bold")
        lab_txts = [r[0].upper() for r in rows]
        val_txts = [f"PKR {int(r[1]):,}" for r in rows]
        lab_w = min(int(inner * 0.36), max(text_width(d, t, blf) for t in lab_txts))
        val_w = min(int(inner * 0.32), max(text_width(d, t, bvf) for t in val_txts))
        x0, x1 = MARGIN + lab_w + 18, W - MARGIN - val_w - 18
        bar_y = y
        for (label, val, c), lt, vt in zip(rows, lab_txts, val_txts):
            lfont, l_lines, _ = fit_text(d, lt, lab_w, 40, P["bar_font"], 10, False, max_lines=1, role="label")
            vfont, v_lines, _ = fit_text(d, vt, val_w, 40, P["bar_val"], 10, True, max_lines=1)
            d.text((MARGIN, bar_y + P["bar_h"] / 2), l_lines[0], font=lfont, fill=INK, anchor="lm")
            d.rectangle([x0, bar_y, x1, bar_y + P["bar_h"]], outline=INK, width=1)
            fw = int((x1 - x0 - 2) * val / mx)
            if fw > 0:
                d.rectangle([x0 + 1, bar_y + 1, x0 + 1 + max(fw, 3), bar_y + P["bar_h"] - 1], fill=c)
            d.text((W - MARGIN, bar_y + P["bar_h"] / 2), v_lines[0], font=vfont, fill=INK, anchor="rm")
            bar_y += P["bar_h"] + P["bar_gap"]
        y = bar_y - P["bar_gap"]
        rep["comparison"] = [(r[0], int(r[1])) for r in rows]
    y += P["gap"] + 2 + extra_gap

    # ---- bounded body sections
    def section(y0: int, key: str, text: str, spec: tuple[int, int, int], rep_key: str) -> int:
        d.line([(MARGIN, y0), (W - MARGIN, y0)], fill=INK, width=1)
        lab_txt = _label(key, lang).upper()
        draw_tracked(d, MARGIN, y0 + 9, lab_txt, load_font(P["sec_label"], role="label"), MUTED,
                     P["sec_track"])
        ty0 = y0 + 9 + int(P["sec_label"] * 1.5) + 3
        start, mn, ml = spec
        maxh = ml * line_height(d, load_font(start))           # exact same line height fit_text wraps with
        f, lines, lh = fit_text(d, text, inner, maxh, start, mn, False, max_lines=ml)
        yy = ty0
        for ln in lines:
            d.text((MARGIN, yy), ln, font=f, fill=INK)
            yy += lh
        rep["labels"][rep_key] = lab_txt
        rep[f"{rep_key}_lines"] = lines
        rep["truncated"][rep_key] = _was_truncated(lines, text)
        return yy + P["gap"] - 2 + extra_gap

    why_txt = (card.why_short if P["short"] and card.why_short else card.why_it_breaks)
    nxt_txt = (card.next_step_short if P["short"] and card.next_step_short else card.next_safe_step)
    why_key = "why_holds" if card.verdict == "TRUE" else "why"
    y = section(y, why_key, why_txt, P["why"], "why")
    y = section(y, "next", nxt_txt, P["nxt"], "next")

    # ---- NOT MODELLED: one quiet muted line (wrapped when needed), never dropped, never pills
    d.line([(MARGIN, y), (W - MARGIN, y)], fill=INK, width=1)
    nm_lab = _label("not_modelled", lang).upper()
    draw_tracked(d, MARGIN, y + 9, nm_lab, load_font(P["sec_label"], role="label"), MUTED,
                 P["sec_track"])
    y += 9 + int(P["sec_label"] * 1.5) + 3
    items = compact_items(not_modelled_short(card))
    nm_rep = {"mode": "none", "items": items, "drawn": []}
    if items:
        cut = False
        picked = None
        for size in range(P["nm_font"], 12, -1):
            font = load_font(size, role=None)
            fitted = []
            for it in items:
                if text_width(d, it, font) > inner:
                    it = _ellipsize(d, it, font, inner)
                    cut = True
                fitted.append(it)
            lines = _pack_items(d, fitted, font, inner)
            if len(lines) <= P["nm_rows"]:
                picked = (font, lines)
                break
        if picked is None:
            font = load_font(max(13, P["nm_font"] - 4), role=None)
            fitted = [_ellipsize(d, it, font, inner) if text_width(d, it, font) > inner else it
                      for it in items]
            lines = _pack_items(d, fitted, font, inner)
            if len(lines) > P["nm_rows"]:
                lines = lines[:P["nm_rows"]]
                lines[-1] = _ellipsize(d, lines[-1], font, inner)
            cut = True
            picked = (font, lines)
        font, lines = picked
        lh = line_height(d, font, 1.32)
        for ln in lines:
            d.text((MARGIN, y), ln, font=font, fill=MUTED)
            y += lh
        nm_rep.update(mode="line", drawn=lines)
        if cut:
            rep["truncated"]["not_modelled"] = True
    rep["not_modelled"] = nm_rep
    rep["labels"]["not_modelled"] = nm_lab

    # ---- warning flags: trap-ink line(s), not boxes
    flags = flag_texts(card)
    if flags:
        y += 3
        ff = load_font(P["flag_font"], role="label")
        f_lines, f_cut = _pack_flags(d, flags, ff, inner, P["flag_rows"])
        if f_cut and len(f_lines) < P["flag_rows"]:
            ff = load_font(max(11, P["flag_font"] - 3), role="label")
            f_lines, f_cut = _pack_flags(d, flags, ff, inner, P["flag_rows"])
        flh = line_height(d, ff, 1.32)
        for ln in f_lines:
            d.text((MARGIN, y), ln, font=ff, fill=COLORS["TRAP"]["bg"])
            y += flh
        if f_cut:
            rep["truncated"]["flags"] = True
    rep["flags"] = flags

    # ---- fine print: effective label + human-readable provenance (raw tags stay in the notes)
    y += 11
    fine_txt = f"{card.effective_label} \u00b7 {plain_status(card)}"
    f, lines, lh = fit_text(d, fine_txt, inner, 2 * line_height(d, load_font(P["small"])),
                            P["small"], 12, False, max_lines=2)
    rep["fine_print"] = lines
    rep["fine_print_truncated"] = [_was_truncated(lines, fine_txt)]
    for ln in lines:
        d.text((MARGIN, y), ln, font=f, fill=MUTED)
        y += lh
    rep["content_bottom"] = y

    # ---- footer (inside the story safe zone): verify line once, provenance tag below
    ftop = P["bottom"] - P["foot_h"]
    rep["footer_top"] = ftop
    d.rectangle([MARGIN, ftop, W - MARGIN, ftop + 2], fill=INK)
    ff_px = P["small"] + 3
    ff = load_font(ff_px, role="label")
    d.text((W / 2, ftop + 8 + ff_px / 2 + 4), FOOTER_TEXT, font=ff, fill=INK, anchor="mm")
    tag = _brand_tag(brand_tag)
    bf, bl, _ = fit_text(d, tag, inner, 28, P["small"], 11, False, max_lines=1)
    d.text((W / 2, ftop + 8 + ff_px + 16), bl[0], font=bf, fill=MUTED, anchor="mm")
    rep["footer"] = {"text": FOOTER_TEXT, "brand_tag": bl[0]}
    rep["slack_before_balance"] = rep["footer_top"] - rep["content_bottom"]
    return img, rep


def build_card(card: VerdictCard, lang: str = "both", fmt: str = "square",
               brand_tag: str | None = None) -> tuple[Image.Image, dict]:
    """Draw the card. Returns (image, report); the report records what was drawn.

    Pass 1 measures the spare room between the fine print and the footer. Pass 2 spends
    part of that room on the four section gaps (capped per format), so a short card and a
    flag-heavy card both land with a balanced bottom margin.
    """
    if fmt not in FORMATS:
        raise ValueError("format must be 'square' or 'story'")
    img, rep = _draw_card(card, lang, fmt, brand_tag, 0)
    P = _params(fmt)
    slack = rep["slack_before_balance"]
    extra = int(max(0, min(slack // 5, P["max_slack"])))      # 4 gaps (masthead, before WHY, after WHY, after NEXT)
    extra -= extra % 2
    if extra <= 0:
        return img, rep
    return _draw_card(card, lang, fmt, brand_tag, extra)


# ---------------------------------------------------------------- public API
def render_card_image(card: VerdictCard, lang: str = "both", format: str = "square",
                      brand_tag: str | None = None) -> Image.Image:
    return build_card(card, lang, format, brand_tag)[0]


def render_verdict_card(card: VerdictCard, out_path: str | Path, lang: str = "both",
                        format: str = "square", brand_tag: str | None = None) -> Path:
    """Draw the card and save a PNG file. format: 'square' (1080x1080) or 'story' (1080x1920)."""
    img = render_card_image(card, lang, format, brand_tag)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    return out


def render_verdict_card_bytes(card: VerdictCard, lang: str = "both", format: str = "square",
                              brand_tag: str | None = None) -> bytes:
    buf = io.BytesIO()
    render_card_image(card, lang, format, brand_tag).save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# Step 2 names, same behaviour (square by default)
render_card = render_verdict_card
render_card_bytes = render_verdict_card_bytes
