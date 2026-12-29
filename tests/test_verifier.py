from pathlib import Path
import pytest
from PIL import Image, ImageDraw

from src import calculators as calc
from src.verifier import (verify_salary, verify_property, verify_viral_deal,
                          verify_inflation_claim, VerdictCard, RED_FLAG_MONTHLY_PCT)
from src.card_renderer import render_card, wrap_text, load_font, caveat_text, SIZE

T = calc.load_tables()
VALID = {"TRUE", "HALF-TRUE", "TRAP"}


# ---- salary boundaries (Rs 100,000/month -> computed Rs 500/month)
@pytest.mark.parametrize("claimed,expected", [
    (500, "TRUE"), (600, "TRUE"),          # tolerance edge: Rs 100
    (601, "HALF-TRUE"), (1_500, "HALF-TRUE"),  # edge: Rs 1,000
    (1_501, "TRAP"),
    (0, "HALF-TRUE"),                      # 500 under: outside TRUE tol, inside HALF tol
])
def test_salary_boundaries(claimed, expected):
    c = verify_salary(100_000, claimed, tables=T)
    assert c.verdict == expected
    assert c.pocket_impact_pkr == abs(claimed - 500) * 12


def test_salary_carries_caveats_and_provenance():
    c = verify_salary(100_000, 500, atl=False, tables=T)
    joined = " ".join(c.notes)
    assert "ATL" in joined and "surcharge" in joined.lower()
    assert c.last_verified == T["meta"]["last_verified"]
    assert "VERIFIED_PRIMARY" in c.verification_status
    assert c.effective_label.startswith("Effective 2026-07-01")
    assert c.not_modelled


def test_salary_old_surcharge_hint():
    monthly = 1_000_000  # Rs 12m a year
    computed = calc.salary_check(monthly, tables=T)["monthly_tax"]
    claimed = round(computed * 1.09)
    c = verify_salary(monthly, claimed, tables=T)
    assert c.verdict != "TRUE"
    assert any("OLD 9% surcharge" in n for n in c.notes)


# ---- property
def test_property_true_clean_filer():
    c = verify_property(10_000_000, 10_000_000, "seller", True, claimed_tax=275_000, tables=T)
    assert c.verdict == "TRUE" and c.pocket_impact_pkr == 0
    assert c.valuation_gap_warning is None and c.source_conflict_note is None


def test_property_claim_boundaries():
    # computed 275,000: TRUE tol = max(1000, 2750)=2750; HALF tol = max(10000, 27500)=27500
    f = lambda claim: verify_property(10_000_000, 10_000_000, "seller", True,
                                      claimed_tax=claim, tables=T).verdict
    assert f(277_750) == "TRUE"
    assert f(277_751) == "HALF-TRUE"
    assert f(302_500) == "HALF-TRUE"
    assert f(302_501) == "TRAP"


def test_valuation_gap_warning_forces_half_true():
    c = verify_property(8_000_000, 10_000_000, "buyer", True, tables=T)
    assert c.verdict == "HALF-TRUE"
    assert "valuation_gap_warning" in c.valuation_gap_warning
    assert c.pocket_impact_pkr == 25_000  # 125,000 - 100,000


def test_non_filer_is_trap_with_extra_cost_and_no_stale_conflict_flag():
    c = verify_property(10_000_000, 10_000_000, "seller", False, tables=T)
    assert c.verdict == "TRAP"
    assert c.pocket_impact_pkr == 1_150_000 - 275_000
    assert c.source_conflict_note is None


def test_overseas_non_filer_not_trap():
    c = verify_property(60_000_000, 60_000_000, "buyer", False, overseas_nicop_poc=True, tables=T)
    assert c.verdict == "TRUE" and c.source_conflict_note is None
    assert "overseas" in c.why_it_breaks


def test_property_not_modelled_always_propagated():
    for args in [(10_000_000, 10_000_000, "buyer", True),
                 (8_000_000, 10_000_000, "seller", False)]:
        c = verify_property(*args, tables=T)
        text = " ".join(c.not_modelled).lower()
        assert "stamp duty" in text
        assert "society transfer" in text and "ndc" in text
        assert "capital gains" in text
        assert c.verification_status.startswith("VERIFIED_PRIMARY")
        assert c.last_verified and c.effective_label


# ---- viral / inflation
def test_viral_trap_and_delta():
    c = verify_viral_deal(20, 12, 1_000, tables=T)
    assert c.verdict == "TRAP"
    assert c.pocket_impact_pkr == 8_916 - 3_400
    assert c.not_modelled


def test_viral_boundary_at_red_flag():
    assert verify_viral_deal(RED_FLAG_MONTHLY_PCT, 12, tables=T).verdict == "TRAP"
    assert verify_viral_deal(RED_FLAG_MONTHLY_PCT - 1, 12, tables=T).verdict == "TRUE"


def test_viral_half_true_when_claim_matches_neither():
    # 2%/month: simple 24%, compound ~26.82%
    assert verify_viral_deal(2, 12, claimed_total_return_pct=24, tables=T).verdict == "TRUE"
    assert verify_viral_deal(2, 12, claimed_total_return_pct=60, tables=T).verdict == "HALF-TRUE"


def test_inflation_boundaries_and_framing():
    c = verify_inflation_claim(10.0, 9.5, tables=T)
    assert c.verdict == "HALF-TRUE" and c.pocket_impact_pkr == 500
    assert verify_inflation_claim(10.1, 9.5, tables=T).verdict == "TRAP"
    assert "51" in c.why_it_breaks and "356" in c.why_it_breaks and "35 cities" in c.why_it_breaks
    assert "VERIFIED_PBS_BASE_2015_16" in c.verification_status
    assert "different baskets" in c.why_it_breaks


def test_card_structure():
    c = verify_salary(100_000, 500, tables=T)
    assert isinstance(c, VerdictCard) and c.verdict in VALID
    assert len(c.four_lines()) == 4


# ---- renderer
def _cards():
    return [
        verify_salary(100_000, 500, tables=T),
        verify_property(8_000_000, 10_000_000, "seller", False, tables=T),
        verify_viral_deal(20, 12, 1_000, tables=T),
        verify_inflation_claim(12, 9, tables=T),
    ]


@pytest.mark.parametrize("lang", ["both", "en", "ur"])
def test_png_created_1080(tmp_path, lang):
    for i, card in enumerate(_cards()):
        out = render_card(card, tmp_path / f"c{i}_{lang}.png", lang)
        assert out.exists() and out.stat().st_size > 5_000
        with Image.open(out) as im:
            assert im.size == (SIZE, SIZE) and im.format == "PNG"
            lo, hi = im.convert("L").getextrema()
            assert hi - lo > 100  # real content, not a blank canvas


def test_verdict_colours_differ(tmp_path):
    inks = {"TRUE": (20, 83, 45), "HALF-TRUE": (146, 64, 14), "TRAP": (153, 27, 27)}
    assert len(set(inks.values())) == 3
    for card in [verify_salary(100_000, 500, tables=T),
                 verify_salary(100_000, 1_000, tables=T),
                 verify_salary(100_000, 5_000, tables=T)]:
        out = render_card(card, tmp_path / f"{card.verdict}.png")
        with Image.open(out) as im:
            colours = im.convert("RGB").getcolors(maxcolors=2_000_000)
        assert colours is not None
        counts = {px: n for n, px in colours}
        assert counts.get(inks[card.verdict], 0) > 2_000       # stamp + verdict-coloured bar


def test_wrap_text_respects_width():
    im = Image.new("RGB", (10, 10)); d = ImageDraw.Draw(im)
    font = load_font(30)
    text = "Slab 6 math gives PKR 22,500 per month " * 6 + "Supercalifragilisticexpialidocious" * 3
    lines = wrap_text(d, text, font, 400)
    for ln in lines:
        l, _, r, _ = d.textbbox((0, 0), ln, font=font)
        assert r - l <= 400, ln


def test_extreme_text_still_renders_without_error(tmp_path):
    card = verify_salary(100_000, 500, tables=T)
    card.why_it_breaks = "word " * 400
    card.next_safe_step = "step " * 300
    card.not_modelled = ["item " * 40] * 5
    out = render_card(card, tmp_path / "long.png")
    with Image.open(out) as im:
        assert im.size == (SIZE, SIZE)


def test_caveat_text_contains_disclosures():
    c = verify_property(8_000_000, 10_000_000, "seller", False, tables=T)
    t = caveat_text(c)
    assert "Valuation gap" in t and "Stamp duty" in t and "Capital gains" in t
    assert "Society transfer" in t


def test_not_modelled_never_truncated_on_property_cards(tmp_path):
    """Every not-modelled item must survive the fit (no ellipsis) at normal lengths."""
    from src.card_renderer import fit_text, MARGIN
    for args in [(10_000_000, 10_000_000, "buyer", True),
                 (8_000_000, 10_000_000, "seller", False)]:
        c = verify_property(*args, tables=T)
        im = Image.new("RGB", (10, 10)); d = ImageDraw.Draw(im)
        _, lines, _ = fit_text(d, caveat_text(c), SIZE - 2 * MARGIN, 122, 20, 14)
        joined = " ".join(lines)
        assert "\u2026" not in joined
        for item in [x.split(" (")[0] for x in c.not_modelled]:
            assert item in joined
