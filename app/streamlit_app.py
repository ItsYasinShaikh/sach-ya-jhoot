"""Sach Ya Jhooth: Streamlit front end. Run: streamlit run app/streamlit_app.py"""
import base64
import json
import os
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # Streamlit Cloud only puts app/ on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402

from src import app_helpers as h  # noqa: E402
from src import calculators as calc  # noqa: E402
from src.card_renderer import font_status, render_verdict_card_bytes  # noqa: E402
from src.receipt_html import receipt_html, slab_html  # noqa: E402
from src.ui_theme import THEME_CSS  # noqa: E402

st.set_page_config(page_title="Sach Ya Jhooth", page_icon="\u2696\uFE0F", layout="centered")
st.markdown(THEME_CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def get_tables() -> dict:
    """Static rate tables: loaded once per server process, never user data."""
    return calc.load_tables()


TABLES = get_tables()


def setting(name: str) -> str:
    """Optional setting: environment variable first, then Streamlit secrets. Never raises;
    a missing key (or no secrets file at all) just returns ''."""
    value = os.environ.get(name, "")
    if not value:
        try:
            value = str(st.secrets.get(name, "") or "")
        except Exception:  # no secrets.toml, malformed secrets, etc.
            value = ""
    return value.strip()


APP_URL = setting("SACH_APP_URL")      # '' -> caption has no link line
BRAND_TAG = setting("SACH_BRAND_TAG")  # '' -> renderer uses its default provenance tag
LANG_NAMES = {"both": "Both", "en": "English", "ur": "Roman Urdu"}
MODES = ("salary", "property", "viral")
MODE_KIND = {"salary": "salary", "property": "property", "viral": "viral_deal"}


def h2(text: str):
    st.markdown(f'<div class="sj-h2">{escape(text)}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ masthead
lang = st.radio("Language / Zubaan", list(LANG_NAMES), format_func=LANG_NAMES.get,
                horizontal=True, key="lang", label_visibility="collapsed")
meta = TABLES["meta"]
st.markdown(
    f'<div class="sj-mast"><div class="sj-kicker">PKR \u00b7 Pakistan \u00b7 TY {meta["tax_year"] - 1}-{str(meta["tax_year"])[2:]}'
    f' \u00b7 rates last checked {escape(meta["last_verified"])}</div>'
    f'<h1>Sach Ya Jhooth</h1><div class="sj-dek">{escape(h.t("tagline", lang))}</div></div>'
    f'<div class="sj-rule"></div>'
    f'<div class="sj-note">{escape(h.t("privacy", lang))}</div>', unsafe_allow_html=True)

# --------------------------------------------------------- 3-button switcher
st.session_state.setdefault("mode", None)
with st.container(key="switcher"):
    cols = st.columns(3, gap="small")
    for col, m in zip(cols, MODES):
        if col.button(h.switch_label(m, lang), key=f"btn_{m}", width="stretch",
                      type="primary" if st.session_state["mode"] == m else "secondary"):
            if st.session_state["mode"] != m:
                st.session_state["mode"] = m
                st.session_state["result"] = None
mode = st.session_state["mode"]


def money(label: str, key: str, value=None, step: int = 1000):
    return st.number_input(label, min_value=0, value=value, step=step, format="%d", key=key)


def pct(label: str, key: str, value=None):
    return st.number_input(label, min_value=0.0, value=value, step=0.5, format="%.2f", key=key)


def store(card, computed=None):
    # viral sub-radio ('deal' vs 'inflation') is part of the result identity, so switching it
    # never leaves a stale verdict from the other sub-check on screen.
    st.session_state["result"] = {"mode": mode, "card": card, "computed": computed,
                                  "sub": st.session_state.get("viral_sub")}


# ------------------------------------------------------------------- forms
if mode:
    h2(h.check_label(MODE_KIND[mode], lang))
if mode == "salary":
    with st.form("salary_form"):
        amount = money("Salary (PKR)", "sal_amount", step=5000)
        period = st.radio("Salary is", ["monthly", "annual"], horizontal=True, key="sal_period")
        atl = st.radio("Are you on the ATL (filer list)?", ["Yes", "No"], horizontal=True,
                       key="sal_atl") == "Yes"
        claimed = money("Tax you were told to pay or have deducted (PKR, optional)", "sal_claim",
                        step=500)
        cperiod = st.radio("That tax figure is", ["monthly", "annual"], horizontal=True,
                           key="sal_cperiod")
        go = st.form_submit_button(h.t("check", lang), key="sal_submit")
    if go:
        if amount is None:
            st.error("Enter a salary.")
        else:
            card, computed = h.run_salary(amount, period, atl, claimed, cperiod, TABLES)
            store(card, computed)

elif mode == "property":
    with st.form("prop_form"):
        declared = money("Agreed / declared price (PKR)", "prop_declared", step=100000)
        valuation = money("Official valuation, DC or FBR rate (PKR)", "prop_valuation", step=100000)
        role = st.radio("You are the", ["buyer", "seller"], horizontal=True, key="prop_role")
        atl = st.radio("Are you on the ATL (filer list)?", ["Yes", "No"], horizontal=True,
                       key="prop_atl") == "Yes"
        overseas = st.checkbox("I hold NICOP/POC and stay in Pakistan under 183 days a year "
                               "(only matters if not on the ATL)", key="prop_overseas")
        claimed = money("Advance tax you were quoted (PKR, optional)", "prop_claim", step=1000)
        go = st.form_submit_button(h.t("check", lang), key="prop_submit")
    if go:
        if declared is None or valuation is None:
            st.error("Enter both the declared price and the official valuation.")
        else:
            store(h.run_property(declared, valuation, role, atl, overseas, claimed, TABLES))

elif mode == "viral":
    sub = st.radio("What do you want to check?",
                   ["Viral deal (promised return)", "SPI vs CPI (inflation claim)"],
                   horizontal=True, key="viral_sub")
    if sub.startswith("Viral"):
        with st.form("viral_form"):
            rate = pct("Promised return (%)", "vir_rate")
            period = st.radio("That return is", ["per_month", "per_year"], horizontal=True,
                              format_func=lambda x: "per month" if x == "per_month"
                              else "per year (divided by 12)", key="vir_period")
            months = st.number_input("For how many months?", min_value=1, max_value=120, value=12,
                                     step=1, key="vir_months")
            principal = money("Amount you would put in (PKR)", "vir_principal", value=100000, step=10000)
            claimed = pct("Total return they promise over that time (%, optional)", "vir_claimed")
            infl = pct("Yearly inflation to compare with (%, optional)", "vir_infl")
            go = st.form_submit_button(h.t("check", lang), key="vir_submit")
        if go:
            if rate is None:
                st.error("Enter the promised return.")
            else:
                store(h.run_viral(rate, period, months, principal or 0, claimed, infl, TABLES))
    else:
        with st.form("infl_form"):
            st.caption("Use year-on-year figures for the same period for both numbers.")
            spi = pct("SPI claim (%)", "inf_spi")
            cpi = pct("Urban CPI (%)", "inf_cpi")
            spend = money("Your yearly spending to size the gap (PKR)", "inf_spend", value=100000,
                          step=10000)
            go = st.form_submit_button(h.t("check", lang), key="inf_submit")
        if go:
            if spi is None or cpi is None:
                st.error("Enter both SPI and CPI.")
            else:
                store(h.run_inflation(spi, cpi, spend or 0, TABLES))
else:
    st.markdown(
        '<div class="sj-steps">'
        '<div><b>01</b>Pick a check above.</div>'
        '<div><b>02</b>Type the numbers from the claim.</div>'
        '<div><b>03</b>Get a verdict, the PKR impact and a card to forward.</div></div>',
        unsafe_allow_html=True)


# ------------------------------------------------------------------ sharing
def share_button(png: bytes, caption: str, filename: str):
    """Web Share API (files + text) with graceful fallbacks. Best effort: depends on the browser."""
    b64 = base64.b64encode(png).decode()
    cap = json.dumps(caption).replace("</", "<\\/")
    html = f"""
<div style="font-family:Arial,sans-serif">
<button id="sh" style="background:#1C1B18;color:#F6F3EC;border:0;padding:10px 18px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;cursor:pointer">Share image + caption</button>
<span id="msg" style="margin-left:10px;font-size:13px;color:#6B675F"></span></div>
<script>
const B64="{b64}", CAP={cap}, FN={json.dumps(filename)};
const msg=t=>document.getElementById('msg').textContent=t;
document.getElementById('sh').onclick=async()=>{{
  try {{
    const bin=atob(B64), arr=new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++) arr[i]=bin.charCodeAt(i);
    const file=new File([arr],FN,{{type:'image/png'}});
    if(navigator.canShare && navigator.canShare({{files:[file]}})) {{ await navigator.share({{files:[file],text:CAP}}); msg('Shared.'); }}
    else if(navigator.share) {{ await navigator.share({{text:CAP}}); msg('Caption shared. Use Download for the image.'); }}
    else {{ msg('Sharing is not available in this browser. Use Download, then attach it in WhatsApp.'); }}
  }} catch(e) {{ msg('Share cancelled or blocked here. Use Download instead.'); }}
}};
</script>"""
    components.html(html, height=60)


res = st.session_state.get("result")
same_sub = res is not None and (mode != "viral" or res.get("sub") == st.session_state.get("viral_sub"))
if res and res["mode"] == mode and same_sub:
    card, computed = res["card"], res["computed"]
    if card is None:  # salary without a claim: slab result only, no verdict
        st.markdown(slab_html(computed), unsafe_allow_html=True)
        st.markdown(f'<div class="sj-note">{escape(h.t("need_claim", lang))}</div>', unsafe_allow_html=True)
    else:
        st.markdown(receipt_html(card, lang), unsafe_allow_html=True)
        with st.expander("Notes and assumptions"):
            for n in card.notes:
                st.markdown(f"- {n}")

        h2(h.t("share_title", lang))
        fmt = st.radio("Card format", ["square", "story"], horizontal=True, key="share_fmt",
                       format_func=lambda x: h.t(f"format_{x}", lang), label_visibility="collapsed")
        png = render_verdict_card_bytes(card, lang, fmt, BRAND_TAG or None)
        st.image(png, width=520 if fmt == "square" else 340)
        fname = f"sach-ya-jhooth-{card.verdict.lower()}-{fmt}.png"
        dims = "1080\u00d71080" if fmt == "square" else "1080\u00d71920"
        st.download_button(f"{h.t('download', lang)} \u00b7 {dims}", data=png, file_name=fname, mime="image/png", key="download_png")
        caption = h.whatsapp_caption(card, lang, APP_URL)
        st.markdown(f'<div class="sj-lbl" style="margin-top:1rem">{escape(h.t("caption_title", lang))}'
                    f' \u00b7 tap the copy icon on the box</div>', unsafe_allow_html=True)
        st.code(caption, language=None, wrap_lines=True)
        if st.toggle("Phone share button (beta)", key="share_beta"):
            share_button(png, caption, fname)
        if APP_URL:
            st.caption("Tip: to put the link on your Status image too, paste the app link into any "
                       "free QR maker and add it to the image.")
        else:
            st.caption("Tip: to put a link on your Status, paste your app link into any free QR maker and "
                       "add it to the image. Set SACH_APP_URL in the app secrets to append the link "
                       "to the caption automatically.")

st.divider()
st.caption(h.t("disclaimer", lang))
fs = font_status()
if fs["regular"]["source"] != "bundled":
    st.caption(f"Fonts: {fs['regular']['source']} (bundle DejaVu in assets/fonts/ for consistent cards)")
