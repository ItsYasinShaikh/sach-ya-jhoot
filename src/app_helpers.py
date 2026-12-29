"""Thin, testable glue between the Streamlit UI and the verifier.

No tax or index math lives here: every figure comes from src/calculators.py via
src/verifier.py. This module only converts UI inputs (monthly vs annual) and
holds the UI strings. Nothing is written to disk.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from . import calculators as calc
from . import verifier as v
from .card_renderer import CHECK_LABELS, SECTION_LABELS

# (English, Roman Urdu). Roman-Urdu wording needs native review before launch.
UI = {
    "title": ("Sach Ya Jhooth", "Sach Ya Jhooth"),
    "tagline": ("Check viral money claims before they cost you.",
                "Viral paison ke daawon ko kharch hone se pehle parkhein."),
    "privacy": ("Nothing you type is saved. Never enter CNIC, NTN, OTP or passwords.",
                "Aap ka likha hua kuch save nahin hota. CNIC, NTN, OTP ya password kabhi na likhein."),
    "disclaimer": ("Not tax/legal advice. Verify current SRO / IRIS challan.",
                   "Yeh tax/qanooni mashwara nahin. Maujooda SRO / IRIS challan check karein."),
    "check": ("Check", "Jaanch karein"),
    "not_modelled": ("Not modelled (check these yourself)", "Shamil nahin (khud check karein)"),
    "download": ("Download PNG", "PNG download karein"),
    "language": ("Language", "Zubaan"),
    "receipt": ("Claim receipt", "Daawe ki parchi"),
    "share_title": ("Share it", "Share karein"),
    "caption_title": ("WhatsApp caption", "WhatsApp caption"),
    "format_square": ("Square 1080\u00d71080 (chat / feed)", "Square 1080\u00d71080 (chat / feed)"),
    "format_story": ("Story 1080\u00d71920 (Status / Stories)", "Story 1080\u00d71920 (Status / Stories)"),
    "need_claim": ("Enter the tax figure you were told to get a verdict.",
                   "Verdict ke liye batayi gayi tax raqam likhein."),
}


def t(key: str, lang: str) -> str:
    en, ur = UI[key]
    if en == ur:
        return en
    return {"en": en, "ur": ur}.get(lang, f"{en} \u00b7 {ur}")


_BUTTON_LABELS = dict(CHECK_LABELS)
_BUTTON_LABELS["viral_deal"] = ("Viral Deal & Inflation Check", "Viral Deal aur Mehngai ki Jaanch")


def check_label(kind: str, lang: str) -> str:
    en, ur = _BUTTON_LABELS[kind]
    return {"en": en, "ur": ur}.get(lang, f"{en} \u00b7 {ur}")


_SWITCH = {"salary": ("Salary", "Tankhwah"), "property": ("Property", "Jaidad"),
           "viral": ("Viral / Inflation", "Viral / Mehngai")}


def switch_label(mode: str, lang: str) -> str:
    """Short labels for the 3-button switcher (full names appear as the form heading).

    In 'both' mode the shared word is not repeated: 'Viral / Inflation · Mehngai',
    not 'Viral / Inflation · Viral / Mehngai', so the button stays two lines on phones.
    """
    en, ur = _SWITCH[mode]
    if lang == "en":
        return en
    if lang == "ur":
        return ur
    en_head, _, en_tail = en.partition(" / ")
    ur_head, _, ur_tail = ur.partition(" / ")
    if en_tail and ur_head == en_head:
        return f"{en} \u00b7 {ur_tail}"
    return f"{en} \u00b7 {ur}"


def section_label(key: str, lang: str) -> str:
    en, ur = SECTION_LABELS[key]
    return {"en": en, "ur": ur}.get(lang, f"{en} \u00b7 {ur}")


# ------------------------------------------------------------ conversions
def _d(x) -> Decimal:
    return Decimal(str(x))


def to_monthly(amount, period: str) -> Decimal:
    """'monthly' or 'annual' -> monthly Decimal."""
    if period not in ("monthly", "annual"):
        raise ValueError("period must be 'monthly' or 'annual'")
    return _d(amount) if period == "monthly" else _d(amount) / 12


def monthly_rate_from_input(value, period: str) -> Decimal:
    """'per_month' as is; 'per_year' divided by 12 (simple), to 4 dp."""
    if period not in ("per_month", "per_year"):
        raise ValueError("period must be 'per_month' or 'per_year'")
    r = _d(value) if period == "per_month" else _d(value) / 12
    return r.quantize(Decimal("0.0001"), ROUND_HALF_UP)


# ------------------------------------------------------------------ runners
def run_salary(amount, period: str, atl: bool, claimed_tax=None, claimed_period: str = "monthly",
               tables: dict | None = None):
    """Returns (card_or_None, computed_dict). Without a claim there is no verdict."""
    monthly = to_monthly(amount, period)
    if claimed_tax is None:
        return None, calc.salary_check(monthly, None, atl, tables)
    claimed_m = to_monthly(claimed_tax, claimed_period)
    card = v.verify_salary(monthly, claimed_m, atl, tables)
    return card, card.details["computed"]


def run_property(declared, valuation, role: str, atl: bool, overseas: bool = False, claimed=None,
                 tables: dict | None = None):
    return v.verify_property(declared, valuation, role, atl, overseas, claimed, tables)


def run_viral(rate, period: str, months: int, principal, claimed_total_pct=None, inflation_pct=None,
              tables: dict | None = None):
    monthly = monthly_rate_from_input(rate, period)
    return v.verify_viral_deal(monthly, int(months), principal, claimed_total_pct, inflation_pct,
                               tables)


def run_inflation(spi_pct, cpi_pct, spending, tables: dict | None = None):
    return v.verify_inflation_claim(spi_pct, cpi_pct, spending, tables)


# ------------------------------------------------------------ share helpers
def whatsapp_caption(card: v.VerdictCard, lang: str = "both", app_url: str = "") -> str:
    """Paste-ready caption: verdict, 4 short lines, disclaimer. Plain text, WhatsApp *bold*."""
    why = card.why_short or card.why_it_breaks
    nxt = card.next_step_short or card.next_safe_step
    cl = "ur" if lang == "ur" else "en"   # keep the caption labels short
    lab = lambda key: section_label(key, cl)  # noqa: E731
    lines = [
        f"*SACH YA JHOOTH* \u2014 *{card.verdict}*",
        f"{lab('impact')}: PKR {card.pocket_impact_pkr:,} ({card.pocket_impact_label})",
        f"{lab('why')}: {why}",
        f"{lab('next')}: {nxt}",
        f"{card.verify_badge}. Not tax/legal advice. "
        f"{lab('verified')}: {card.last_verified}.",
    ]
    if app_url:
        lines.append(app_url)
    return "\n".join(lines)
