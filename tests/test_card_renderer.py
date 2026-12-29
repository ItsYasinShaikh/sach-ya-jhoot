"""Renderer tests: both formats, language modes, safe zones, not-modelled survival, compatibility."""
import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from src import calculators as calc
from src import card_renderer as cr
from src.card_renderer import (FORMATS, build_card, font_status, load_font, make_stamp,
                               render_card, render_card_bytes, render_verdict_card,
                               render_verdict_card_bytes)
from src.verifier import (verify_inflation_claim, verify_property, verify_salary,
                          verify_viral_deal)

T = calc.load_tables()


def cards():
    return {
        "salary_true": verify_salary(100_000, 500, tables=T),
        "salary_trap": verify_salary(250_000, 400_000, tables=T),
        "property_trap": verify_property(8_000_000, 10_000_000, "seller", False, tables=T),
        "property_true": verify_property(10_000_000, 10_000_000, "buyer", True, tables=T),
        "viral": verify_viral_deal(20, 12, 100_000, tables=T),
        "inflation": verify_inflation_claim(12, 9, tables=T),
    }


CARDS = cards()


# ------------------------------------------------------------ formats / output
@pytest.mark.parametrize("fmt,size", [("square", (1080, 1080)), ("story", (1080, 1920))])
@pytest.mark.parametrize("lang", ["en", "ur", "both"])
@pytest.mark.parametrize("name", list(CARDS))
def test_png_size_nonblank_all_langs(tmp_path, fmt, size, lang, name):
    out = render_verdict_card(CARDS[name], tmp_path / "c.png", lang=lang, format=fmt)
    assert out.exists() and out.stat().st_size > 8_000
    with Image.open(out) as im:
        assert im.format == "PNG" and im.size == size
        lo, hi = im.convert("L").getextrema()
        assert hi - lo > 150


def test_formats_registry_and_bad_format():
    assert FORMATS == {"square": (1080, 1080), "story": (1080, 1920)}
    with pytest.raises(ValueError):
        render_verdict_card_bytes(CARDS["viral"], format="banner")


@pytest.mark.parametrize("fmt", ["square", "story"])
@pytest.mark.parametrize("lang", ["en", "ur", "both"])
@pytest.mark.parametrize("name", list(CARDS))
def test_content_stays_above_footer(fmt, lang, name):
    _, rep = build_card(CARDS[name], lang, fmt)
    assert rep["content_bottom"] <= rep["footer_top"], (name, rep["content_bottom"], rep["footer_top"])
    assert not any(rep["truncated"].values()), rep["truncated"]


def test_story_safe_zones_are_empty():
    """No content in the top/bottom ~250 px that Stories UI covers (page frame excluded)."""
    for name in ("property_trap", "salary_true"):
        img, _ = build_card(CARDS[name], "both", "story")
        for box in [(30, 30, 1050, 235), (30, 1680, 1050, 1890)]:
            assert img.crop(box).getcolors() == [((box[2] - box[0]) * (box[3] - box[1]), cr.PAPER)]


# ------------------------------------------------------------- language modes
def test_lang_modes_labels():
    c = CARDS["property_trap"]
    en = build_card(c, "en")[1]["labels"]
    ur = build_card(c, "ur")[1]["labels"]
    both = build_card(c, "both")[1]["labels"]
    assert "POCKET IMPACT" in en["impact"] and "JEB PAR ASAR" not in en["impact"]
    assert "JEB PAR ASAR" in ur["impact"] and "POCKET IMPACT" not in ur["impact"]
    assert "POCKET IMPACT" in both["impact"] and "JEB PAR ASAR" in both["impact"]
    assert "AGLA MEHFOOZ QADAM" in ur["next"] and "SHAMIL NAHIN" in ur["not_modelled"]


# -------------------------------------------------- not-modelled survival
@pytest.mark.parametrize("fmt", ["square", "story"])
@pytest.mark.parametrize("name", list(CARDS))
def test_not_modelled_shown_in_full_for_normal_cards(fmt, name):
    c = CARDS[name]
    _, rep = build_card(c, "both", fmt)
    nm = rep["not_modelled"]
    assert nm["mode"] == "line"
    joined = " ".join(nm["drawn"])
    for item in cr.not_modelled_short(c):
        assert item in joined, item
    assert not any("\u2026" in x for x in nm["drawn"])


def test_property_not_modelled_names_present():
    _, rep = build_card(CARDS["property_trap"], "en", "square")
    joined = " ".join(rep["not_modelled"]["drawn"]).lower()
    assert "stamp duty" in joined and "society transfer" in joined and "ndc" in joined
    assert "capital gains" in joined


@pytest.mark.parametrize("fmt", ["square", "story"])
def test_not_modelled_survives_extreme_inputs(fmt):
    c = verify_property(8_000_000, 10_000_000, "seller", False, tables=T)
    c.not_modelled = [f"item{i} " + "x" * 200 for i in range(5)]
    c.why_short = None
    c.why_it_breaks = "word " * 500
    c.next_step_short = None
    c.next_safe_step = "step " * 400
    c.effective_label = "eff " * 200
    c.verification_status = "status " * 200
    img, rep = build_card(c, "both", fmt)
    assert img.size == FORMATS[fmt]
    nm = rep["not_modelled"]
    assert nm["mode"] == "line" and len(nm["items"]) == 5
    shown = " ".join(nm["drawn"])
    for i, item in enumerate(nm["items"]):
        assert len(item) <= 60 and item.startswith(f"item{i}")
        assert item in shown, f"item{i} lost"
    assert rep["content_bottom"] <= rep["footer_top"]


def test_long_reason_and_next_step_use_ellipsis_not_clipping():
    c = verify_salary(100_000, 500, tables=T)
    c.why_short, c.next_step_short = None, None
    c.why_it_breaks, c.next_safe_step = "word " * 500, "step " * 400
    _, rep = build_card(c, "en", "square")
    assert rep["truncated"] == {"why": True, "next": True}
    assert rep["why_lines"][-1].endswith("\u2026") and rep["next_lines"][-1].endswith("\u2026")
    assert len(rep["why_lines"]) <= 3 and len(rep["next_lines"]) <= 2
    assert rep["content_bottom"] <= rep["footer_top"]


def test_compact_items_only_touches_long_ones():
    assert cr.compact_items(["Stamp duty", "y" * 80]) == ["Stamp duty", "y" * 59 + "\u2026"]


# ----------------------------------------------------- masthead / footer / hero
def test_masthead_tags():
    assert build_card(CARDS["salary_true"])[1]["masthead"]["ty_tag"] == "TY 2026-27"
    assert build_card(CARDS["property_trap"])[1]["masthead"]["ty_tag"] == "TY 2026-27"
    assert build_card(CARDS["inflation"])[1]["masthead"]["ty_tag"] == "PBS BASE 2015-16"
    assert build_card(CARDS["viral"])[1]["masthead"]["ty_tag"] == "ARITHMETIC CHECK"
    m = build_card(CARDS["salary_true"])[1]["masthead"]
    assert m["title"] == "SACH YA JHOOTH" and m["date_tag"] == "VERIFIED 29 DEC 2026"


def test_footer_text_and_brand_tag(monkeypatch):
    monkeypatch.delenv("SACH_BRAND_TAG", raising=False)
    f = build_card(CARDS["viral"])[1]["footer"]
    assert f["text"] == "Verify SRO/IRIS \u2022 Not tax/legal advice"
    assert f["brand_tag"] == cr.DEFAULT_BRAND_TAG
    monkeypatch.setenv("SACH_BRAND_TAG", "@mytag")
    assert build_card(CARDS["viral"])[1]["footer"]["brand_tag"] == "@mytag"
    assert build_card(CARDS["viral"], brand_tag="github.com/x/y")[1]["footer"]["brand_tag"] == "github.com/x/y"


def test_hero_figure_and_comparison_recorded():
    _, rep = build_card(CARDS["property_trap"])
    assert rep["hero"] == "PKR 700,000"
    assert rep["comparison"] == [("Non-filer 236C", 920_000), ("Filer 236C", 220_000)]
    _, rep2 = build_card(CARDS["property_true"])
    assert "comparison" not in rep2          # nothing to compare: bars omitted, not faked


def test_digits_are_tabular_in_bundled_bold_font():
    im = Image.new("RGB", (10, 10))
    d = ImageDraw.Draw(im)
    f = load_font(100, bold=True)
    widths = {cr.text_width(d, str(n), f) for n in range(10)}
    assert len(widths) == 1


# ------------------------------------------------------------ stamp / fonts
@pytest.mark.parametrize("verdict", ["TRUE", "HALF-TRUE", "TRAP"])
def test_stamp_is_rotated_rgba_with_verdict_ink(verdict):
    st = make_stamp(verdict, "both", (300, 100), 54, "TAG")
    assert st.mode == "RGBA" and st.width > 300 and st.height > 100   # rotation grows the bbox
    ink = cr.COLORS[verdict]["bg"]
    colours = st.getcolors(maxcolors=500_000)
    opaque = [(n, px) for n, px in colours if px[3] > 200]
    assert sum(n for n, _ in opaque) > 500
    top = max(opaque)[1]                      # most common opaque colour = the ink
    assert all(abs(top[i] - ink[i]) <= 3 for i in range(3))     # resampling may shift by 1-2


def test_verdict_inks_appear_on_card():
    want = {"TRUE": (20, 83, 45), "HALF-TRUE": (146, 64, 14), "TRAP": (153, 27, 27)}
    for name, verdict in (("salary_true", "TRUE"), ("salary_trap", "TRAP")):
        img, _ = build_card(CARDS[name])
        assert CARDS[name].verdict == verdict
        assert img.convert("RGB").getcolors(maxcolors=2_000_000) is not None
        n = sum(c for c, px in img.getcolors(maxcolors=2_000_000) if px == want[verdict])
        assert n > 2_000
    half = verify_salary(100_000, 1_000, tables=T)
    assert half.verdict == "HALF-TRUE"
    n = sum(c for c, px in build_card(half)[0].getcolors(maxcolors=2_000_000) if px == want["HALF-TRUE"])
    assert n > 2_000


def test_bundled_fonts_cover_every_role():
    st = font_status()
    assert {"regular", "bold", "display", "condensed"} <= set(st)
    for role, info in st.items():
        assert info["source"] == "bundled", (role, info)
    root = Path(cr.__file__).resolve().parent.parent / "assets" / "fonts"
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSerif-Bold.ttf",
                 "DejaVuSansCondensed-Bold.ttf", "DEJAVU-LICENSE.txt",
                 "Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf",
                 "Inter-Bold-Tabular.ttf", "Inter-ExtraBold-Tabular.ttf",
                 "PlayfairDisplay-ExtraBold.ttf", "OFL-Inter.txt", "OFL-PlayfairDisplay.txt"):
        assert (root / name).is_file(), name
    assert Path(st["bold"]["path"]).name == "Inter-Bold-Tabular.ttf"
    assert Path(st["display"]["path"]).name == "PlayfairDisplay-ExtraBold.ttf"
    assert Path(st["condensed"]["path"]).name == "Inter-SemiBold.ttf"


def test_missing_role_font_falls_back_to_bold(monkeypatch, tmp_path):
    only_bold = tmp_path / "DejaVuSans-Bold.ttf"
    only_bold.write_bytes((cr._BUNDLED / "DejaVuSans-Bold.ttf").read_bytes())
    monkeypatch.setattr(cr, "_font_dirs", lambda: [tmp_path])
    assert cr.find_font_path(role="display") == str(only_bold)
    assert cr.find_font_path(role="condensed") == str(only_bold)


# --------------------------------------------------------- backwards compat
def test_step2_callers_still_work(tmp_path):
    c = CARDS["property_trap"]
    a = render_card(c, tmp_path / "a.png", "both")             # Step 2 positional signature
    b = render_verdict_card(c, tmp_path / "b.png", "both")
    assert a.read_bytes() == b.read_bytes()
    with Image.open(a) as im:
        assert im.size == (1080, 1080)                          # default format stays square
    data = render_card_bytes(c, "en")
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert render_card_bytes(c, "en") == render_verdict_card_bytes(c, "en")
    for name in ("SIZE", "MARGIN", "wrap_text", "fit_text", "caveat_text", "draw_badges",
                 "find_font_path", "load_font", "render_card_image"):
        assert hasattr(cr, name)
    assert cr.SIZE == 1080 and cr.MARGIN == 64


def test_render_is_deterministic():
    c = CARDS["property_trap"]
    assert render_verdict_card_bytes(c) == render_verdict_card_bytes(c)


# ------------------------------------------------------ polish: kicker / hero / rhythm
@pytest.mark.parametrize("fmt", ["square", "story"])
def test_masthead_kicker_present_in_all_langs(fmt):
    c = CARDS["property_trap"]
    cards_ = {lang: build_card(c, lang, fmt)[1] for lang in ("en", "ur", "both")}
    for m in cards_.values():
        assert m["masthead"]["kicker"].startswith("ISLAMABAD") and "PAKISTAN" in m["masthead"]["kicker"]
    assert "MONEY FACT-CHECK" in cards_["en"]["masthead"]["kicker"]
    assert "PAISE" not in cards_["en"]["masthead"]["kicker"]
    assert "PAISE KI JAANCH" in cards_["ur"]["masthead"]["kicker"]
    assert "MONEY FACT-CHECK" not in cards_["ur"]["masthead"]["kicker"]
    assert "MONEY FACT-CHECK" in cards_["both"]["masthead"]["kicker"]
    assert "PAISE KI JAANCH" in cards_["both"]["masthead"]["kicker"]


@pytest.mark.parametrize("fmt", ["square", "story"])
@pytest.mark.parametrize("name", list(CARDS))
def test_split_hero_fits_inside_margins(fmt, name):
    c = CARDS[name]
    _, rep = build_card(c, "en", fmt)
    parts = rep["hero_parts"]
    assert rep["hero"] == f"PKR {c.pocket_impact_pkr:,}"
    assert parts["currency"] == "PKR" and parts["amount"] == f"{c.pocket_impact_pkr:,}"
    assert parts["font_px"] > parts["currency_px"]           # digits dominate the currency prefix
    assert parts["right_edge"] <= cr.SIZE - cr.MARGIN         # never clipped at the right margin


@pytest.mark.parametrize("fmt", ["square", "story"])
def test_huge_hero_amount_still_fits(fmt):
    c = verify_salary(100_000, 500, tables=T)
    c.pocket_impact_pkr = 123_456_789_012_345                 # 15 digits, far beyond real inputs
    _, rep = build_card(c, "en", fmt)
    assert rep["hero_parts"]["right_edge"] <= cr.SIZE - cr.MARGIN
    assert rep["content_bottom"] <= rep["footer_top"]


@pytest.mark.parametrize("fmt", ["square", "story"])
@pytest.mark.parametrize("name", list(CARDS))
def test_slack_is_balanced_and_never_touches_footer(fmt, name):
    """Every normal card keeps real air above the footer rule, and short cards spread it."""
    _, rep = build_card(CARDS[name], "both", fmt)
    slack = rep["footer_top"] - rep["content_bottom"]
    assert 12 <= slack <= (80 if fmt == "square" else 130), (name, fmt, slack)
    base_img, base = cr._draw_card(CARDS[name], "both", fmt, None, 0)
    if base["slack_before_balance"] >= 36:
        assert rep["extra_gap"] > 0 and rep["content_bottom"] > base["content_bottom"]
        assert slack <= base["slack_before_balance"]


def test_fine_print_shows_effective_date_and_provenance():
    _, rep = build_card(CARDS["property_trap"], "en", "square")
    joined = " ".join(rep["fine_print"])
    assert "Effective 2026-07-01" in joined
    assert "Checked against FBR TY2027 rate card & Finance Act 2026" in joined
    assert "VERIFIED_PRIMARY" not in joined
    assert rep["raw_status"].startswith("VERIFIED_PRIMARY")
    assert not any(rep["fine_print_truncated"])


# ------------------------------------------------------------ layout bug fixes
def test_true_cards_say_why_it_holds_in_every_language():
    c = CARDS["salary_true"]
    assert c.verdict == "TRUE"
    en = build_card(c, "en")[1]["labels"]
    ur = build_card(c, "ur")[1]["labels"]
    both = build_card(c, "both")[1]["labels"]
    assert en["why"] == "WHY IT HOLDS" and "KAHAN GHALAT HAI" not in en["why"]
    assert ur["why"] == "KYUN SAHI HAI" and "KAHAN GHALAT HAI" not in ur["why"]
    assert "WHY IT HOLDS" in both["why"] and "KYUN SAHI HAI" in both["why"]
    assert "WHY IT BREAKS" not in both["why"] and "KAHAN GHALAT HAI" not in both["why"]


def test_non_true_cards_keep_why_it_breaks():
    trap = CARDS["salary_trap"]
    half = verify_salary(100_000, 1_000, tables=T)
    assert trap.verdict == "TRAP" and half.verdict == "HALF-TRUE"
    assert build_card(trap, "en")[1]["labels"]["why"] == "WHY IT BREAKS"
    assert build_card(half, "en")[1]["labels"]["why"] == "WHY IT BREAKS"
    assert build_card(trap, "ur")[1]["labels"]["why"] == "KAHAN GHALAT HAI"
    assert "KAHAN GHALAT HAI" in build_card(half, "both")[1]["labels"]["why"]


def test_wrapped_check_eyebrow_draws_coloured_square_only_on_first_line():
    c = CARDS["property_true"]
    img, rep = build_card(c, "both", "story")
    assert len(rep["check_lines"]) >= 2
    ink = cr.COLORS["TRUE"]["bg"]
    # The square sits at the left margin; count the pixel rows it occupies.
    rows = sum(1 for y in range(FORMATS["story"][1])
               if any(img.getpixel((x, y)) == ink for x in range(cr.MARGIN, cr.MARGIN + 10)))
    assert rows == 9, rows          # one 9 px-tall square, not one per wrapped line


def test_single_word_orphan_lines_are_avoided_where_easy():
    _, rep = build_card(CARDS["property_trap"], "en", "square")
    assert len(rep["why_lines"]) > 1 and len(rep["why_lines"][-1].split()) > 1
    im = Image.new("RGB", (10, 10))
    d = ImageDraw.Draw(im)
    text = CARDS["property_trap"].why_it_breaks
    lines = cr.wrap_text(d, text, load_font(25), cr.SIZE - 2 * cr.MARGIN)
    assert len(lines) == 2 and len(lines[-1].split()) > 1
    assert " ".join(lines).split() == text.split()
