from decimal import Decimal
import pytest
from src.calculators import (salary_tax, salary_check, property_advance_tax,
                             compound_claim, real_return_pct, load_tables)

T = load_tables()


# ---- slab continuity: the table must be internally consistent
def test_slab_table_is_continuous():
    slabs = T["salaried"]["slabs"]
    for prev, nxt in zip(slabs, slabs[1:]):
        at_boundary = prev["fixed"] + Decimal(prev["rate"]) * (prev["upper"] - prev["lower"])
        assert Decimal(nxt["fixed"]) == at_boundary, (prev, nxt)


# ---- salary
@pytest.mark.parametrize("income,expected", [
    (0, 0),
    (600_000, 0),            # zero-tax band, upper edge
    (600_001, 0),            # 1% of Rs 1 rounds to 0
    (1_200_000, 6_000),
    (1_500_000, 39_000),     # 6,000 + 11% of 300,000
    (2_200_000, 116_000),
    (3_200_000, 316_000),
    (4_100_000, 541_000),
    (5_600_000, 976_000),
    (7_000_000, 1_424_000),
    (10_000_000, 2_474_000), # 1,424,000 + 35% of 3,000,000 (surcharge 0)
])
def test_salary_tax(income, expected):
    assert salary_tax(income, T)["annual_tax"] == expected


def test_salary_zero_band_effective_rate_and_takehome():
    r = salary_tax(600_000, T)
    assert r["annual_tax"] == 0 and r["monthly_tax"] == 0
    assert r["effective_rate_pct"] == Decimal("0.00")
    assert r["take_home_monthly"] == 50_000


def test_salary_negative_rejected():
    with pytest.raises(ValueError):
        salary_tax(-1, T)


def test_salary_check_flags_over_deduction():
    r = salary_check(100_000, claimed_monthly_tax=2_000, tables=T)
    assert r["monthly_tax"] == 500
    assert r["monthly_delta"] == 1_500 and r["annual_delta"] == 18_000


def test_salary_atl_does_not_change_salary_tax():
    a = salary_check(250_000, atl=True, tables=T)["annual_tax"]
    b = salary_check(250_000, atl=False, tables=T)["annual_tax"]
    assert a == b


# ---- property
def test_seller_filer_vs_nonfiler():
    f = property_advance_tax(10_000_000, 10_000_000, "seller", True, tables=T)
    n = property_advance_tax(10_000_000, 10_000_000, "seller", False, tables=T)
    assert f["advance_tax"] == 275_000 and f["section"] == "236C"
    assert n["advance_tax"] == 1_150_000
    assert any("non-filer" in w for w in n["warnings"])


def test_buyer_filer_flat_rate_any_value():
    assert property_advance_tax(10_000_000, 10_000_000, "buyer", True, tables=T)["advance_tax"] == 125_000
    assert property_advance_tax(200_000_000, 200_000_000, "buyer", True, tables=T)["advance_tax"] == 2_500_000


@pytest.mark.parametrize("fmv,rate_pct", [
    (50_000_000, "10.50"),   # 'up to' 5 crore
    (50_000_001, "14.50"),
    (100_000_000, "14.50"),
    (100_000_001, "18.50"),
])
def test_buyer_nonfiler_bands(fmv, rate_pct):
    r = property_advance_tax(fmv, fmv, "buyer", False, tables=T)
    assert r["rate_pct"] == Decimal(rate_pct)


def test_valuation_above_declared_buyer():
    r = property_advance_tax(8_000_000, 10_000_000, "buyer", True, tables=T)
    assert r["taxable_base"] == 10_000_000
    assert r["advance_tax"] == 125_000
    assert r["alt_tax_on_other_base"] == 100_000
    assert r["valuation_gap"] == 2_000_000
    assert any("valuation" in w for w in r["warnings"])


def test_valuation_above_declared_seller_warns_and_shows_exposure():
    r = property_advance_tax(8_000_000, 10_000_000, "seller", True, tables=T)
    assert r["advance_tax"] == 220_000
    assert r["alt_tax_on_other_base"] == 275_000
    assert r["warnings"]


def test_declared_above_valuation_no_gap_warning():
    r = property_advance_tax(12_000_000, 10_000_000, "seller", True, tables=T)
    assert r["valuation_gap"] == 0 and r["warnings"] == []


def test_overseas_nonfiler_gets_filer_rate():
    r = property_advance_tax(60_000_000, 60_000_000, "buyer", False,
                             overseas_nicop_poc=True, tables=T)
    assert r["advance_tax"] == 750_000 and r["overseas_treated_as_filer"]


def test_bad_role_and_negative():
    with pytest.raises(ValueError):
        property_advance_tax(1, 1, "agent", True, tables=T)
    with pytest.raises(ValueError):
        property_advance_tax(-1, 1, "buyer", True, tables=T)


# ---- viral deal math
def test_twenty_percent_monthly_compounds_to_about_792_percent():
    r = compound_claim(20, 12, 1000)
    assert r["simple_total"] == 3_400          # 1000 * (1 + 0.2*12)
    assert r["compound_total"] == 8_916
    assert r["compound_multiple"] == Decimal("8.9161")
    assert r["effective_annual_pct"] == Decimal("791.61")


def test_compound_zero_rate_and_bad_months():
    assert compound_claim(0, 12, 500)["compound_total"] == 500
    with pytest.raises(ValueError):
        compound_claim(5, 0)


def test_real_return():
    assert real_return_pct(10, 10) == Decimal("0.00")
    assert real_return_pct(21, 10) == Decimal("10.00")
