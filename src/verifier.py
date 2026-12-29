"""Verdict engine for Sach Ya Jhooth.

All numbers come from src/calculators.py (deterministic, Decimal-based). This
module only classifies, words and packages the results. It never recomputes
tax slabs itself and it carries the provenance / uncertainty flags from
data/tax_tables.json onto every card.

Thresholds below are PRODUCT POLICY, not statute. Edit them in one place.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional

from . import calculators as calc

Verdict = Literal["TRUE", "HALF-TRUE", "TRAP"]
_SEVERITY = {"TRUE": 0, "HALF-TRUE": 1, "TRAP": 2}

# ------------------------------------------------------------ policy knobs
# Claimed-vs-computed tolerance: |delta| <= max(abs, pct * computed)
SALARY_TRUE_ABS, SALARY_TRUE_PCT = 100, Decimal("0.01")      # PKR / month
SALARY_HALF_ABS, SALARY_HALF_PCT = 1_000, Decimal("0.10")
PROP_TRUE_ABS, PROP_TRUE_PCT = 1_000, Decimal("0.01")        # PKR on the tax amount
PROP_HALF_ABS, PROP_HALF_PCT = 10_000, Decimal("0.10")
# Viral deals: a fixed promised monthly return at/above this is auto-TRAP.
# A judgement call, not a legal threshold. Change if you disagree.
RED_FLAG_MONTHLY_PCT = Decimal("5")
CLAIM_MATCH_TOL_PP = Decimal("1")        # percentage points
SPI_CPI_HALF_TRUE_PP = Decimal("0.5")    # |SPI - CPI| at or below this => HALF-TRUE
# Old (pre-Finance Act 2026) salaried surcharge, used ONLY to explain a mismatch.
OLD_SURCHARGE_RATE = Decimal("0.09")
OLD_SURCHARGE_THRESHOLD = 10_000_000

VERIFY_BADGE = "Verify current SRO / IRIS challan"

SALARY_NOT_MODELLED = (
    "Allowances/exemptions and tax credits",
    "Income other than salary",
    "Provincial or other levies",
)
VIRAL_NOT_MODELLED = (
    "Whether the scheme is real, licensed or able to pay",
    "Fees, delays, lock-ins and default risk",
)


@dataclass
class VerdictCard:
    check_type: Literal["salary", "property", "viral_deal", "inflation"]
    verdict: Verdict
    headline: str
    pocket_impact_pkr: int                 # magnitude, never negative
    pocket_impact_label: str               # says what the number means and its direction
    why_it_breaks: str
    next_safe_step: str
    last_verified: str
    effective_label: str
    verification_status: str
    not_modelled: list[str] = field(default_factory=list)
    valuation_gap_warning: Optional[str] = None
    source_conflict_note: Optional[str] = None
    notes: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    verify_badge: str = VERIFY_BADGE
    why_short: Optional[str] = None          # one/two-line version for the share card
    next_step_short: Optional[str] = None    # one-line version for the share card
    comparison: Optional[dict] = None        # {left_label,left_value,right_label,right_value} in PKR

    def to_dict(self) -> dict:
        return asdict(self)

    def four_lines(self) -> list[str]:
        return [
            f"Verdict: {self.verdict}",
            f"Pocket Impact: PKR {self.pocket_impact_pkr:,} ({self.pocket_impact_label})",
            f"Why It Breaks: {self.why_it_breaks}",
            f"Next Safe Step: {self.next_safe_step} [Last verified {self.last_verified}]",
        ]


def plain_status(card: VerdictCard) -> str:
    """Plain-language provenance for receipts and cards (display only; no math).

    Raw enum tags (e.g. VERIFIED_PRIMARY / verified_primary) stay on the card object
    and in the render report for audit instead of facing the public.
    """
    s = card.verification_status or ""
    if "PBS_BASE" in s or "inflation_reference" in s:
        return "PBS basket counts verified; your SPI/CPI figures are user-supplied"
    if card.check_type == "viral_deal":
        return "No check that the scheme exists, is licensed or can pay"
    if s.startswith("VERIFIED_PRIMARY"):
        return "Checked against FBR TY2027 rate card & Finance Act 2026"
    if s.startswith("SECONDARY_SOURCES_ONLY"):
        ty = "current"
        m = re.search(r"TY(\d{4})", card.effective_label or "")
        if m:
            ty = f"TY{m.group(1)}"
        return f"Preliminary rates \u2014 confirm with the FBR {ty} PDF"
    return s.replace("_", " ").strip().capitalize() or "Status not recorded"


# ------------------------------------------------------------------ helpers
def _worse(a: Verdict, b: Verdict) -> Verdict:
    return a if _SEVERITY[a] >= _SEVERITY[b] else b


def _classify_delta(delta: int, computed: int, true_abs, true_pct, half_abs, half_pct) -> Verdict:
    d, c = abs(Decimal(delta)), Decimal(computed)
    if d <= max(Decimal(true_abs), true_pct * c):
        return "TRUE"
    if d <= max(Decimal(half_abs), half_pct * c):
        return "HALF-TRUE"
    return "TRAP"


def _provenance(tables: dict, section: str | None) -> tuple[str, str, str]:
    meta = tables["meta"]
    effective = (f"Effective {meta['effective_from']} (TY{meta['tax_year']}), "
                 f"rates valid to {meta['effective_to']}")
    status = meta["verification_level"]
    if section:
        status = f"{status} / {tables[section].get('status', 'unknown')}"
    return meta["last_verified"], effective, status


def _pkr(n: int) -> str:
    return f"PKR {n:,}"


def _num(x) -> str:
    """Display-only: Decimal('20.0000') -> '20', Decimal('4.1667') -> '4.1667'. Never used for math."""
    return format(Decimal(str(x)).normalize(), "f")


# ------------------------------------------------------------------- salary
def verify_salary(monthly_salary, claimed_monthly_tax, atl: bool = True,
                  tables: dict | None = None) -> VerdictCard:
    tables = tables or calc.load_tables()
    r = calc.salary_check(monthly_salary, claimed_monthly_tax, atl, tables)
    computed, claimed, delta = r["monthly_tax"], r["claimed_monthly_tax"], r["monthly_delta"]
    verdict = _classify_delta(delta, computed, SALARY_TRUE_ABS, SALARY_TRUE_PCT,
                              SALARY_HALF_ABS, SALARY_HALF_PCT)
    last, eff, status = _provenance(tables, "salaried")
    sal = tables["salaried"]

    notes = [sal["scope_note"], sal["atl_effect"]]
    if not atl:
        notes.append("You said you are not on the ATL: salary slabs are unchanged, but other "
                     "withholdings (property, vehicles, banking) can cost far more.")
    notes.append(sal["surcharge_note"])
    legacy_myth = False
    if r["annual_income"] > OLD_SURCHARGE_THRESHOLD and verdict != "TRUE":
        old = Decimal(r["annual_tax"]) * (1 + OLD_SURCHARGE_RATE) / 12
        if abs(Decimal(claimed) - old) <= max(Decimal(SALARY_TRUE_ABS), SALARY_TRUE_PCT * old):
            legacy_myth = True
            notes.append("Legacy-myth check: the claimed figure matches the OLD 9% surcharge on "
                         "salaried income above Rs 10 million. Finance Act 2026 removed that "
                         "surcharge for salaried persons, so ask HR to remove it. "
                         "Verify current SRO / IRIS challan.")

    if verdict == "TRUE":
        why = (f"Slab {r['slab_number']} math gives {_pkr(computed)}/month on "
               f"{_pkr(r['annual_income'])}/year, within tolerance of the claimed {_pkr(claimed)}.")
        step = "Keep your payslip. Confirm the final figure on your HR tax computation."
    else:
        direction = "more" if delta > 0 else "less"
        why = (f"Slab {r['slab_number']} math gives {_pkr(computed)}/month, but the claim is "
               f"{_pkr(claimed)}: {_pkr(abs(delta))} {direction} per month.")
        step = ("Ask HR for the line-by-line tax computation and compare it with the TY2027 "
                "salaried slabs. Do not sign off on the figure until it matches.")
    if verdict == "TRUE":
        why_s = f"Slab {r['slab_number']} math: {_pkr(computed)}/month. Matches the claim."
        next_s = "Keep your payslip; confirm with HR's tax computation."
    else:
        why_s = (f"Slab math gives {_pkr(computed)}/month; the claim is "
                 f"{_pkr(abs(delta))} {'more' if delta > 0 else 'less'} per month.")
        next_s = "Ask HR for the tax computation; match it to TY2027 slabs."
    cmp_ = {"left_label": "Claimed / year", "left_value": claimed * 12,
            "right_label": "Computed / year", "right_value": computed * 12}
    label = ("Per year, claim is OVER the computed tax" if r["annual_delta"] > 0
             else "Per year, claim is UNDER the computed tax" if r["annual_delta"] < 0
             else "Claim matches computed tax")
    return VerdictCard(
        check_type="salary", verdict=verdict, headline="Salary tax claim",
        pocket_impact_pkr=abs(r["annual_delta"]), pocket_impact_label=label,
        why_it_breaks=why, next_safe_step=step, last_verified=last, effective_label=eff,
        verification_status=status, not_modelled=list(SALARY_NOT_MODELLED), notes=notes,
        why_short=why_s, next_step_short=next_s, comparison=cmp_,
        details={"computed": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()},
                 "legacy_surcharge_myth": legacy_myth},
    )


# ----------------------------------------------------------------- property
def verify_property(declared_price, official_valuation, role: str, atl: bool,
                    overseas_nicop_poc: bool = False, claimed_tax=None,
                    tables: dict | None = None) -> VerdictCard:
    tables = tables or calc.load_tables()
    p = tables["property"]
    r = calc.property_advance_tax(declared_price, official_valuation, role, atl,
                                  overseas_nicop_poc, tables)
    last, eff, status = _provenance(tables, "property")
    section, tax = r["section"], r["advance_tax"]

    verdict: Verdict = "TRUE"
    claim_delta = None
    if claimed_tax is not None:
        claim_delta = int(Decimal(str(claimed_tax)).quantize(Decimal("1"), ROUND_HALF_UP)) - tax
        verdict = _classify_delta(claim_delta, tax, PROP_TRUE_ABS, PROP_TRUE_PCT,
                                  PROP_HALF_ABS, PROP_HALF_PCT)

    gap_warning = None
    if r["valuation_gap"] > 0:
        gap_warning = (f"valuation_gap_warning: official valuation is {_pkr(r['valuation_gap'])} "
                       "above the declared price. Under-declaring does not reliably lower tax and "
                       "invites scrutiny. "
                       + ("Seller: tax shown is on the declared price; exposure on the valuation "
                          f"is {_pkr(r['alt_tax_on_other_base'])}." if role == "seller" else
                          "Buyer: tax is computed on the higher of valuation and declared price "
                          "(conservative modelling assumption)."))
        verdict = _worse(verdict, "HALF-TRUE")

    conflict_note = None
    non_filer_rate_used = not r["filer_rate_applied"]
    if non_filer_rate_used:
        verdict = _worse(verdict, "TRAP")
        if p.get("conflicts"):
            conflict_note = "source_conflict_note: " + " ".join(p["conflicts"])

    # Pocket impact: pick the most relevant PKR figure
    filer_tax = None
    if claim_delta is not None:
        impact = abs(claim_delta)
        label = (f"Claimed {section} is OVER the computed amount" if claim_delta > 0
                 else f"Claimed {section} is UNDER the computed amount" if claim_delta < 0
                 else f"Claimed {section} matches the computed amount")
    elif non_filer_rate_used:
        filer_tax = calc.property_advance_tax(declared_price, official_valuation, role, True,
                                              False, tables)["advance_tax"]
        impact = tax - filer_tax
        label = f"Extra {section} as a non-filer versus a filer"
    elif r["valuation_gap"] > 0:
        impact = abs(tax - r["alt_tax_on_other_base"])
        label = (f"{section} gap: valuation versus declared price")
    else:
        impact, label = 0, f"No gap found. Estimated {section}: {_pkr(tax)}"

    base_txt = (f"{section} at {r['rate_pct']}% on {_pkr(r['taxable_base'])} = {_pkr(tax)}")
    reasons = [base_txt]
    if claim_delta not in (None, 0):
        reasons.append(f"claimed {_pkr(int(claimed_tax))} differs by {_pkr(abs(claim_delta))}")
    if non_filer_rate_used:
        reasons.append("non-filer rate applies (filer rate would be "
                       f"{_pkr(filer_tax)})")
    if r["overseas_treated_as_filer"]:
        reasons.append("filer rate used for an overseas NICOP/POC holder, subject to FBR approval")
    if gap_warning:
        reasons.append("valuation exceeds declared price")
    why = "; ".join(reasons) + "."

    step = ("Confirm your ATL status with FBR, then get the exact amount on the IRIS e-challan "
            "before paying. Budget separately for the items not modelled below.")

    sp = [f"{section} {r['rate_pct']}% on {_pkr(r['taxable_base'])} = {_pkr(tax)}"]
    if claim_delta not in (None, 0):
        sp.append(f"claim off by {_pkr(abs(claim_delta))}")
    if non_filer_rate_used:
        sp.append("non-filer rate")
    if gap_warning:
        sp.append("valuation above price")
    why_s = "; ".join(sp) + "."
    next_s = "Confirm ATL status; pay only on the IRIS e-challan."
    if claim_delta is not None:
        cmp_ = {"left_label": f"Claimed {section}", "left_value": tax + claim_delta,
                "right_label": f"Computed {section}", "right_value": tax}
    elif non_filer_rate_used:
        cmp_ = {"left_label": f"Non-filer {section}", "left_value": tax,
                "right_label": f"Filer {section}", "right_value": filer_tax}
    elif r["valuation_gap"] > 0:
        on_val = r["alt_tax_on_other_base"] if role == "seller" else tax
        on_dec = tax if role == "seller" else r["alt_tax_on_other_base"]
        cmp_ = {"left_label": "Tax on valuation", "left_value": on_val,
                "right_label": "Tax on declared", "right_value": on_dec}
    else:
        cmp_ = None

    notes = [p["late_filer_tier"]] + list(p["modelling_assumptions"])
    return VerdictCard(
        check_type="property", verdict=verdict, headline=f"Property {section} check",
        pocket_impact_pkr=int(impact), pocket_impact_label=label,
        why_it_breaks=why, next_safe_step=step, last_verified=last, effective_label=eff,
        verification_status=status, not_modelled=list(p["not_modelled_unverified"]),
        why_short=why_s, next_step_short=next_s, comparison=cmp_,
        valuation_gap_warning=gap_warning, source_conflict_note=conflict_note, notes=notes,
        details={"computed": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()}},
    )


# -------------------------------------------------------------- viral deals
def verify_viral_deal(monthly_rate_pct, months: int = 12, principal=100_000,
                      claimed_total_return_pct=None, inflation_pct=None,
                      tables: dict | None = None) -> VerdictCard:
    """Check a 'X% per month' promise. This verifies ARITHMETIC only."""
    tables = tables or calc.load_tables()
    g = calc.compound_claim(monthly_rate_pct, months, principal)
    rate = g["monthly_rate_pct"]
    simple_pct = rate * months
    compound_pct = g["total_return_pct"]
    gap_pkr = g["compound_total"] - g["simple_total"]
    last, eff, status = _provenance(tables, None)
    notes = ["Verdict covers arithmetic only. It does not confirm the scheme exists, is licensed, "
             "or can pay."]

    verdict: Verdict = "TRUE"
    mismatch = None
    if claimed_total_return_pct is not None:
        c = Decimal(str(claimed_total_return_pct))
        if (abs(c - simple_pct) > CLAIM_MATCH_TOL_PP and abs(c - compound_pct) > CLAIM_MATCH_TOL_PP):
            verdict, mismatch = "HALF-TRUE", c
    if rate >= RED_FLAG_MONTHLY_PCT:
        verdict = "TRAP"

    rate_txt, simple_txt, comp_txt = _num(rate), _num(simple_pct), _num(compound_pct)
    why = (f"{rate_txt}% a month for {months} months turns {_pkr(g['principal'])} into "
           f"{_pkr(g['simple_total'])} if profit is withdrawn, or {_pkr(g['compound_total'])} "
           f"if reinvested ({comp_txt}% total, {g['compound_multiple']}x).")
    if rate >= RED_FLAG_MONTHLY_PCT:
        why += (f" A guaranteed {rate_txt}% monthly is above the {_num(RED_FLAG_MONTHLY_PCT)}% "
                "red-flag line used by this app (a policy setting, not a law).")
    if mismatch is not None:
        why += (f" The stated {_num(mismatch)}% matches neither the simple ({simple_txt}%) nor the "
                f"compounded ({comp_txt}%) figure.")
    if inflation_pct is not None and months == 12:
        rr = calc.real_return_pct(g["effective_annual_pct"], inflation_pct)
        notes.append(f"After {_num(inflation_pct)}% inflation the compounded annual return is "
                     f"{_num(rr)}% in real terms.")
    elif inflation_pct is not None:
        notes.append("Inflation adjustment is only computed for 12-month claims.")

    step = ("Do not send money until you have the operator's written licence number and have "
            "verified it directly with the regulator. Ask where the profit comes from.")
    why_s = (f"{rate_txt}%/month for {months} months: {_pkr(g['simple_total'])} simple, "
             f"{_pkr(g['compound_total'])} compounded."
             + (" Above the red-flag line." if rate >= RED_FLAG_MONTHLY_PCT else ""))
    next_s = "Don't pay until the licence is verified with the regulator."
    cmp_ = {"left_label": "Compounded", "left_value": g["compound_total"],
            "right_label": "Simple", "right_value": g["simple_total"]}
    return VerdictCard(
        check_type="viral_deal", verdict=verdict, headline=f"{rate_txt}% monthly claim",
        pocket_impact_pkr=gap_pkr,
        pocket_impact_label=f"Compounded minus simple return on {_pkr(g['principal'])}",
        why_it_breaks=why, next_safe_step=step, last_verified=last,
        effective_label="Pure arithmetic: no tax rates used",
        verification_status=status, not_modelled=list(VIRAL_NOT_MODELLED), notes=notes,
        why_short=why_s, next_step_short=next_s, comparison=cmp_,
        details={"growth": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in g.items()}},
    )


# ---------------------------------------------------------------- inflation
def verify_inflation_claim(spi_pct, cpi_pct, basket_pkr=100_000,
                           tables: dict | None = None) -> VerdictCard:
    """Check 'weekly SPI = real inflation'. Figures are supplied by the user."""
    tables = tables or calc.load_tables()
    spi, cpi = Decimal(str(spi_pct)), Decimal(str(cpi_pct))
    gap = spi - cpi
    impact = int((abs(gap) / 100 * Decimal(str(basket_pkr))).quantize(Decimal("1"), ROUND_HALF_UP))
    verdict: Verdict = "HALF-TRUE" if abs(gap) <= SPI_CPI_HALF_TRUE_PP else "TRAP"
    ref = tables["inflation_reference"]
    meta = tables["meta"]
    cpi_c, spi_c = ref["urban_cpi"], ref["spi"]
    why = (f"SPI ({_num(spi)}%) and Urban CPI ({_num(cpi)}%) differ by {_num(abs(gap))} points. SPI tracks "
           f"{spi_c['items']} weekly essentials in {spi_c['cities']} cities; Urban CPI covers "
           f"{cpi_c['items']} items across {cpi_c['cities']} cities, so one is not 'real inflation'. "
           "Even when the numbers are close they measure different baskets.")
    step = ("Compare year-on-year figures from the same month on the PBS website. "
            "Do not use one weekly SPI print as your household inflation rate.")
    why_s = (f"SPI {_num(spi)}% vs CPI {_num(cpi)}%: different baskets ({spi_c['items']} vs "
             f"{cpi_c['items']} items), so not 'real inflation'.")
    next_s = "Compare year-on-year PBS figures for the same month."
    bsk = Decimal(str(basket_pkr))
    cmp_ = {"left_label": "Cost at SPI rate",
            "left_value": int((bsk * spi / 100).quantize(Decimal("1"), ROUND_HALF_UP)),
            "right_label": "Cost at CPI rate",
            "right_value": int((bsk * cpi / 100).quantize(Decimal("1"), ROUND_HALF_UP))}
    return VerdictCard(
        check_type="inflation", verdict=verdict, headline="SPI vs Urban CPI claim",
        pocket_impact_pkr=impact,
        pocket_impact_label=f"Yearly distortion on {_pkr(int(basket_pkr))} of spending",
        why_it_breaks=why, next_safe_step=step,
        last_verified=f"{ref['last_verified']} (PBS basket counts); your SPI/CPI figures are user-supplied",
        effective_label="Uses the inflation numbers you entered",
        verification_status=f"{meta['verification_level']} / inflation_reference: {ref['status']}",
        not_modelled=["Your own household basket", "Regional price differences"],
        notes=[ref["note"], f"Basket counts: SPI {spi_c['items']} items / {spi_c['cities']} cities / "
               f"{spi_c['markets']} markets; Urban CPI {cpi_c['items']} items / {cpi_c['cities']} cities / "
               f"{cpi_c['markets']} markets.",
               "Both inputs must be on the same basis (for example year-on-year). "
               "Never TRUE: different baskets, so equality is at best HALF-TRUE (policy)."],
        details={"gap_pp": str(gap)},
        why_short=why_s, next_step_short=next_s, comparison=cmp_,
    )
