"""HTML for the on-screen 'Claim Receipt' and the slab-only result. All dynamic text is escaped."""
from __future__ import annotations

from html import escape as e

from .app_helpers import section_label, t
from .card_renderer import date_tag, flag_texts, not_modelled_short, ty_tag
from .verifier import VerdictCard, plain_status

_CLS = {"TRUE": "sj-v-true", "HALF-TRUE": "sj-v-half", "TRAP": "sj-v-trap"}
_HEX = {"TRUE": "#14532D", "HALF-TRUE": "#92400E", "TRAP": "#991B1B"}


def _bars(card: VerdictCard) -> str:
    c = card.comparison
    if not c:
        return ""
    rows = [(c["left_label"], c["left_value"], _HEX[card.verdict]), (c["right_label"], c["right_value"], "#1C1B18")]
    mx = max(v for _, v, _ in rows) or 1
    out = []
    for name, val, color in rows:
        pct = round(100 * val / mx, 1) if mx else 0
        out.append(f'<div class="sj-bar"><span class="n">{e(name)}</span>'
                   f'<span class="sj-track"><div class="sj-fill" style="width:{pct}%;background:{color}"></div></span>'
                   f'<span class="v">PKR {int(val):,}</span></div>')
    return "".join(out)


def receipt_html(card: VerdictCard, lang: str = "both") -> str:
    """One HTML string with no blank lines (Markdown would otherwise end the HTML block)."""
    pills = "".join(f'<span class="sj-pill">{e(x)}</span>' for x in not_modelled_short(card))
    flags = "".join(f'<span class="sj-pill sj-flag">\u25b2 {e(x)}</span>' for x in flag_texts(card))
    dt = date_tag(card)
    head_r = f"{e(ty_tag(card))}" + (f" \u00b7 {e(dt)}" if dt else "")
    parts = [
        '<div class="sj-rcpt">',
        f'<div class="sj-rhead"><span>{e(t("receipt", lang))}</span><span>{head_r}</span></div>',
        '<div class="sj-top"><div>',
        f'<div class="sj-lbl">{e(section_label("impact", lang))}</div>',
        f'<div class="sj-sub">{e(card.pocket_impact_label)}</div></div>',
        f'<div class="sj-stamp {_CLS[card.verdict]}">{e(card.verdict)}</div></div>',
        f'<div class="sj-hero"><span class="sj-cur">PKR</span> {card.pocket_impact_pkr:,}</div>',
        _bars(card),
        f'<div class="sj-sec"><div class="sj-lbl">{e(section_label("why", lang))}</div><p>{e(card.why_it_breaks)}</p></div>',
        f'<div class="sj-sec"><div class="sj-lbl">{e(section_label("next", lang))}</div><p>{e(card.next_safe_step)}</p></div>',
        f'<div class="sj-sec"><div class="sj-lbl">{e(section_label("not_modelled", lang))}</div>{pills}{flags}</div>',
        '<div class="sj-foot">',
        f'<span class="sj-ink">{e(section_label("verified", lang))}: {e(card.last_verified)}</span>',
        f'<span class="sj-badge">{e(card.verify_badge)}</span></div>',
        f'<div class="sj-meta">{e(card.effective_label)}<br>Status: {e(plain_status(card))}</div>',
        '<div class="sj-cut"></div>',
        '</div>',
    ]
    return "".join(parts)


def slab_html(computed: dict) -> str:
    rows = [("Tax per year", computed["annual_tax"]), ("Tax per month", computed["monthly_tax"]),
            ("Take-home per month", computed["take_home_monthly"])]
    body = "".join(f"<tr><td>{e(k)}</td><td>PKR {v:,}</td></tr>" for k, v in rows)
    return (f'<div class="sj-rcpt"><div class="sj-rhead"><span>TY2027 slab result</span>'
            f'<span>Slab {int(computed["slab_number"])}</span></div><table class="sj-tbl">{body}</table></div>')
