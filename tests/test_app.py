"""Headless checks: helpers, bundled fonts, verify badge, and the Streamlit app itself."""
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from src import app_helpers as h
from src import calculators as calc
from src.card_renderer import (render_card_bytes, font_status, draw_badges, SIZE, MARGIN,
                               find_font_path)
from src.verifier import verify_salary, verify_property, VERIFY_BADGE

ROOT = Path(__file__).resolve().parent.parent
T = calc.load_tables()


# ---- metadata updates
def test_pbs_metadata_verified_counts():
    ref = T["inflation_reference"]
    assert ref["status"] == "VERIFIED_PBS_BASE_2015_16"
    assert ref["urban_cpi"] == {"items": 356, "cities": 35, "markets": 68}
    assert ref["spi"]["items"] == 51 and ref["spi"]["cities"] == 17 and ref["spi"]["markets"] == 50
    assert "different baskets" in ref["note"]


def test_inflation_card_keeps_basket_mismatch_and_counts():
    c = h.run_inflation(10, 9.5, 100_000)
    assert "different baskets" in c.why_it_breaks
    assert "51" in c.why_it_breaks and "356" in c.why_it_breaks
    assert any("68 markets" in n for n in c.notes)


def test_legacy_surcharge_is_framed_as_myth():
    monthly = 1_000_000
    computed = calc.salary_check(monthly, tables=T)["monthly_tax"]
    c = verify_salary(monthly, round(computed * 1.09), tables=T)
    assert c.details["legacy_surcharge_myth"] is True
    note = " ".join(c.notes)
    assert "Legacy-myth" in note and "removed" in note
    clean = verify_salary(100_000, 500, tables=T)
    assert clean.details["legacy_surcharge_myth"] is False


def test_every_card_has_verify_badge():
    cards = [h.run_salary(100_000, "monthly", True, 500)[0],
             h.run_property(10_000_000, 10_000_000, "buyer", True),
             h.run_viral(2, "per_month", 12, 100_000),
             h.run_inflation(10, 9, 100_000)]
    for c in cards:
        assert c.verify_badge == VERIFY_BADGE == "Verify current SRO / IRIS challan"


def test_verify_badge_fits_inside_margins_all_languages():
    im = Image.new("RGB", (SIZE, SIZE)); d = ImageDraw.Draw(im)
    for lang in ("both", "en", "ur"):
        c = verify_property(8_000_000, 10_000_000, "seller", False, tables=T)
        pill, box, text = draw_badges(d, c, lang, 800)
        assert text == VERIFY_BADGE
        assert box[0] > pill[2] and box[2] <= SIZE - MARGIN and pill[0] == MARGIN


# ---- helpers
def test_conversions():
    assert h.to_monthly(1_200_000, "annual") == Decimal(100_000)
    assert h.monthly_rate_from_input(60, "per_year") == Decimal("5.0000")
    assert h.monthly_rate_from_input(50, "per_year") == Decimal("4.1667")
    with pytest.raises(ValueError):
        h.to_monthly(1, "weekly")


def test_annual_salary_equals_monthly_salary():
    a, _ = h.run_salary(1_200_000, "annual", True, 6_000, "annual")
    m, _ = h.run_salary(100_000, "monthly", True, 500, "monthly")
    assert a.verdict == m.verdict == "TRUE"
    assert a.pocket_impact_pkr == m.pocket_impact_pkr == 0


def test_salary_without_claim_returns_no_verdict():
    card, computed = h.run_salary(100_000, "monthly", False, None)
    assert card is None and computed["monthly_tax"] == 500


# ---- fonts and PNG bytes
def test_bundled_fonts_present_and_preferred():
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        assert (ROOT / "assets" / "fonts" / name).is_file()
    st = font_status()
    assert st["regular"]["source"] == "bundled" and st["bold"]["source"] == "bundled"
    assert "assets" in find_font_path(False)


def test_png_bytes_no_disk_and_correct_size():
    import io
    c = h.run_property(10_000_000, 10_000_000, "buyer", True)
    data = render_card_bytes(c, "both")
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (SIZE, SIZE)


# ---- the Streamlit app, headless
st_testing = pytest.importorskip("streamlit.testing.v1")


def _app():
    return st_testing.AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60)


def test_app_loads_with_three_buttons():
    at = _app().run()
    assert not at.exception
    assert [b.key for b in at.button] == ["btn_salary", "btn_property", "btn_viral"]


def _receipt(at) -> str:
    return " ".join(m.value for m in at.markdown if "sj-rcpt" in m.value)


def test_app_property_flow_non_filer_trap():
    at = _app().run()
    at.button(key="btn_property").click().run()
    at.number_input(key="prop_declared").set_value(10_000_000)
    at.number_input(key="prop_valuation").set_value(10_000_000)
    at.radio(key="prop_role").set_value("seller")
    at.radio(key="prop_atl").set_value("No")
    at.button(key="prop_submit").click().run()
    assert not at.exception
    r = _receipt(at)
    assert "sj-v-trap" in r and ">TRAP<" in r
    assert "Verify current SRO / IRIS challan" in r
    assert "Status: Checked against FBR TY2027 rate card &amp; Finance Act 2026" in r
    assert "VERIFIED_PRIMARY" not in r
    assert "Stamp duty" in r and "Capital gains" in r and "Society transfer" in r
    assert "Sources disagree" not in r or "sj-flag" in r


def test_app_salary_flow_and_language_toggle():
    at = _app().run()
    at.button(key="btn_salary").click().run()
    at.number_input(key="sal_amount").set_value(100_000)
    at.number_input(key="sal_claim").set_value(500)
    at.button(key="sal_submit").click().run()
    assert not at.exception
    assert "sj-v-true" in _receipt(at)
    at.radio(key="lang").set_value("ur").run()
    assert not at.exception
    assert "Jeb par asar" in _receipt(at)


def test_app_share_actions_present():
    at = _app().run()
    at.button(key="btn_property").click().run()
    at.number_input(key="prop_declared").set_value(10_000_000)
    at.number_input(key="prop_valuation").set_value(10_000_000)
    at.button(key="prop_submit").click().run()
    assert not at.exception
    codes = [c.value for c in at.get("code")]
    assert any("SACH YA JHOOTH" in c and "Not tax/legal advice" in c for c in codes)
    assert at.radio(key="share_fmt").value == "square"
    at.radio(key="share_fmt").set_value("story").run()
    assert not at.exception
    assert any(t.key == "share_beta" for t in at.toggle)


def test_app_viral_and_inflation_flows():
    at = _app().run()
    at.button(key="btn_viral").click().run()
    at.number_input(key="vir_rate").set_value(20.0)
    at.button(key="vir_submit").click().run()
    assert not at.exception and "sj-v-trap" in _receipt(at)
    at.radio(key="viral_sub").set_value("SPI vs CPI (inflation claim)").run()
    at.number_input(key="inf_spi").set_value(12.0)
    at.number_input(key="inf_cpi").set_value(9.0)
    at.button(key="inf_submit").click().run()
    assert not at.exception and "sj-rcpt" in _receipt(at)


def test_app_viral_sub_switch_clears_stale_receipt():
    at = _app().run()
    at.button(key="btn_viral").click().run()
    at.number_input(key="vir_rate").set_value(20.0)
    at.button(key="vir_submit").click().run()
    assert "sj-v-trap" in _receipt(at)
    at.radio(key="viral_sub").set_value("SPI vs CPI (inflation claim)").run()
    assert not at.exception
    # no viral verdict left sitting under the inflation form (the theme CSS also mentions .sj-rcpt)
    assert not any('class="sj-rcpt"' in m.value for m in at.markdown)


def test_app_clicking_active_mode_keeps_receipt():
    at = _app().run()
    at.button(key="btn_salary").click().run()
    at.number_input(key="sal_amount").set_value(100_000)
    at.number_input(key="sal_claim").set_value(500)
    at.button(key="sal_submit").click().run()
    assert "sj-v-true" in _receipt(at)
    at.button(key="btn_salary").click().run()      # clicking the already-active tab
    assert not at.exception and "sj-v-true" in _receipt(at)


def test_percent_text_has_no_trailing_decimal_zeros_in_app_flow():
    viral = h.run_viral(20, "per_month", 12, 100_000, tables=T)
    assert "20.0000" not in viral.why_it_breaks and "20% a month" in viral.why_it_breaks
    assert "20%/month" in viral.why_short and viral.headline == "20% monthly claim"
    infl = h.run_inflation(12.0, 9.0, 100_000, tables=T)
    assert "SPI (12%)" in infl.why_it_breaks and "Urban CPI (9%)" in infl.why_it_breaks
    assert "12.0" not in infl.why_short


def test_switch_label_both_mode_does_not_repeat_viral():
    assert h.switch_label("salary", "both") == "Salary \u00b7 Tankhwah"
    assert h.switch_label("property", "both") == "Property \u00b7 Jaidad"
    assert h.switch_label("viral", "both") == "Viral / Inflation \u00b7 Mehngai"
    assert h.switch_label("viral", "ur") == "Viral / Mehngai"
    assert h.switch_label("viral", "en") == "Viral / Inflation"


def test_receipt_hero_uses_split_currency_prefix():
    c = h.run_property(8_000_000, 10_000_000, "seller", False)
    from src.receipt_html import receipt_html
    out = receipt_html(c, "en")
    assert '<span class="sj-cur">PKR</span> 700,000' in out
