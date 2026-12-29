"""Deterministic PKR tax / growth math. No LLM, no floats for money.

All rates are loaded from data/tax_tables.json. Every public function returns
a plain dict so the verifier and UI can consume it.
"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

_DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "tax_tables.json"


def load_tables(path: str | Path | None = None) -> dict:
    with open(path or _DEFAULT_PATH, encoding="utf-8") as f:
        return json.load(f)


def _d(x) -> Decimal:
    return Decimal(str(x))


def _rupee(x: Decimal) -> int:
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------- salary
def salary_tax(annual_taxable_income, tables: dict | None = None) -> dict:
    """Annual income tax on salaried slabs (TY2027). Surcharge from table."""
    t = (tables or load_tables())["salaried"]
    income = _d(annual_taxable_income)
    if income < 0:
        raise ValueError("income cannot be negative")
    chosen = None
    for i, s in enumerate(t["slabs"], start=1):
        upper = s["upper"]
        if upper is None or income <= _d(upper):
            chosen = (i, s)
            break
    idx, s = chosen
    raw = _d(s["fixed"]) + _d(s["rate"]) * max(income - _d(s["lower"]), Decimal(0))
    surcharge = raw * _d(t["surcharge_rate"])
    total = _rupee(raw + surcharge)
    return {
        "annual_income": _rupee(income),
        "annual_tax": total,
        "monthly_tax": _rupee(Decimal(total) / 12),
        "slab_number": idx,
        "marginal_rate": s["rate"],
        "effective_rate_pct": (
            Decimal(0) if income == 0
            else (Decimal(total) / income * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        ),
        "take_home_monthly": _rupee((income - Decimal(total)) / 12),
        "section_ref": t["section_ref"],
        "effective_from": t["effective_from"],
    }


def salary_check(monthly_salary, claimed_monthly_tax=None, atl: bool = True,
                 tables: dict | None = None) -> dict:
    """Monthly gross taxable salary -> tax. Optionally compare with a claimed figure.

    `atl` is accepted for the UI but does not change salary tax; salary slabs are
    the same for ATL and non-ATL individuals (see the table's `atl_effect` note).
    """
    tables = tables or load_tables()
    res = salary_tax(_d(monthly_salary) * 12, tables)
    res["atl"] = atl
    if claimed_monthly_tax is not None:
        claimed = _rupee(_d(claimed_monthly_tax))
        res["claimed_monthly_tax"] = claimed
        res["monthly_delta"] = claimed - res["monthly_tax"]  # +ve = over-deducted
        res["annual_delta"] = res["monthly_delta"] * 12
    return res


# -------------------------------------------------------------- property
def _non_filer_236k_rate(fmv: Decimal, tables: dict) -> Decimal:
    for band in tables["property"]["236K_buyer"]["non_filer_bands"]:
        if band["up_to"] is None or fmv <= _d(band["up_to"]):
            return _d(band["rate"])
    raise RuntimeError("no band matched")  # pragma: no cover


def property_advance_tax(declared_price, official_valuation, role: str,
                         atl: bool, overseas_nicop_poc: bool = False,
                         tables: dict | None = None) -> dict:
    """Advance tax under 236C (seller) or 236K (buyer).

    role: 'buyer' or 'seller'.
    overseas_nicop_poc: NICOP/POC holder staying <183 days; treated as filer
    for rate purposes (subject to FBR approval - see tables).
    See tables['property']['modelling_assumptions'] for the bases used.
    """
    if role not in ("buyer", "seller"):
        raise ValueError("role must be 'buyer' or 'seller'")
    tables = tables or load_tables()
    p = tables["property"]
    declared, valuation = _d(declared_price), _d(official_valuation)
    if declared < 0 or valuation < 0:
        raise ValueError("amounts cannot be negative")

    filer_rate_applies = atl or overseas_nicop_poc
    warnings = []

    if role == "seller":
        cfg = p["236C_seller"]
        rate = _d(cfg["filer_rate"] if filer_rate_applies else cfg["non_filer_rate"])
        base = declared
        tax = _rupee(base * rate)
        alt = _rupee(valuation * rate)
        section = "236C"
    else:
        cfg = p["236K_buyer"]
        base = max(declared, valuation)
        rate = _d(cfg["filer_rate"]) if filer_rate_applies else _non_filer_236k_rate(base, tables)
        tax = _rupee(base * rate)
        alt = _rupee(declared * rate)  # what it would be on the declared price alone
        section = "236K"

    gap = valuation - declared
    if gap > 0:
        warnings.append(
            f"Official valuation is PKR {_rupee(gap):,} above the declared price. "
            "Under-declaring does not reliably lower your tax and can trigger scrutiny."
        )
    if not filer_rate_applies:
        warnings.append("Not on the ATL: the much higher non-filer rate applies.")

    return {
        "section": section,
        "role": role,
        "rate_pct": (rate * 100).quantize(Decimal("0.01"), ROUND_HALF_UP),
        "taxable_base": _rupee(base),
        "advance_tax": tax,
        "alt_tax_on_other_base": alt,
        "valuation_gap": _rupee(max(gap, Decimal(0))),
        "filer_rate_applied": filer_rate_applies,
        "overseas_treated_as_filer": bool(overseas_nicop_poc and not atl),
        "warnings": warnings,
        "not_modelled": p["not_modelled_unverified"],
        "section_ref": cfg["section_ref"],
        "effective_from": p["effective_from"],
    }


# ------------------------------------------------------ viral-deal math
def compound_claim(monthly_rate_pct, months: int = 12, principal=100000) -> dict:
    """What a 'X% per month' promise really implies if it were true.

    Simple = profit withdrawn monthly. Compound = profit reinvested.
    """
    if months <= 0:
        raise ValueError("months must be positive")
    r = _d(monthly_rate_pct) / 100
    p = _d(principal)
    multiple = (1 + r) ** months  # exact for integer exponent
    simple_total = p * (1 + r * months)
    return {
        "monthly_rate_pct": _d(monthly_rate_pct),
        "months": months,
        "principal": _rupee(p),
        "simple_total": _rupee(simple_total),
        "compound_total": _rupee(p * multiple),
        "compound_multiple": multiple.quantize(Decimal("0.0001"), ROUND_HALF_UP),
        "effective_annual_pct": ((multiple - 1) * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        if months == 12 else None,
        "total_return_pct": ((multiple - 1) * 100).quantize(Decimal("0.01"), ROUND_HALF_UP),
    }


def real_return_pct(nominal_pct, inflation_pct) -> Decimal:
    """Fisher: (1+n)/(1+i) - 1, in percent."""
    n, i = _d(nominal_pct) / 100, _d(inflation_pct) / 100
    return (((1 + n) / (1 + i) - 1) * 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
