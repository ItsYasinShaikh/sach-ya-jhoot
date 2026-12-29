"""Newsprint / investigative-zine theme for the Streamlit UI (CSS only, no external assets).

Palette: paper #F6F3EC, ink #1C1B18, verdict inks TRUE #14532D, HALF-TRUE #92400E, TRAP #991B1B.
Fonts are system stacks (nothing is downloaded); the share PNGs use the bundled DejaVu fonts.
CSS selectors target Streamlit's data-testid / st-key-* hooks and are progressive enhancement:
if a hook changes, widgets fall back to Streamlit defaults rather than breaking.
"""

THEME_CSS = """
<style>
:root{--paper:#F6F3EC;--card:#FBF9F4;--ink:#1C1B18;--muted:#6B675F;
--true:#14532D;--half:#92400E;--trap:#991B1B;
--serif:'Iowan Old Style','Palatino Linotype',Palatino,Georgia,'Liberation Serif','DejaVu Serif',serif;
--sans:'Helvetica Neue',Helvetica,Arial,'Liberation Sans','DejaVu Sans',sans-serif;
--cond:'Arial Narrow','Helvetica Neue Condensed','Liberation Sans Narrow','DejaVu Sans Condensed',Arial,sans-serif;}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--paper)!important;color:var(--ink);font-family:var(--sans)}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stStatusWidget"]{display:none!important}
header[data-testid="stHeader"]{background:transparent!important;height:0!important}
.block-container{max-width:760px;padding:1.4rem 1rem 3rem!important}
p,li,label,span,div{font-family:var(--sans)}
hr{border:0;border-top:1px solid var(--ink);margin:1.4rem 0 .6rem}

/* masthead */
.sj-kicker{font:700 .72rem var(--cond);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-top:.4rem}
.sj-mast h1{font:800 clamp(2.2rem,9vw,3.4rem) var(--serif)!important;letter-spacing:-.01em;line-height:1.02;margin:.15rem 0 .25rem;padding:0;color:var(--ink)}
.sj-dek{font:italic 1.02rem var(--serif);color:var(--muted);margin-bottom:.6rem}
.sj-rule{border-top:3px solid var(--ink);border-bottom:1px solid var(--ink);height:4px;margin:.5rem 0 1rem}
.sj-note{border-left:4px solid var(--ink);padding:.35rem .8rem;background:var(--card);font-size:.88rem;margin:.2rem 0 1rem}
.sj-h2{font:800 .8rem var(--cond);letter-spacing:.14em;text-transform:uppercase;border-bottom:1px solid var(--ink);padding-bottom:.25rem;margin:1.6rem 0 .7rem}
.sj-steps{display:flex;gap:.8rem;flex-wrap:wrap;margin:.4rem 0}
.sj-steps div{flex:1 1 180px;border-top:2px solid var(--ink);padding-top:.35rem;font-size:.92rem}
.sj-steps b{font:800 .72rem var(--cond);letter-spacing:.12em;display:block;color:var(--muted)}
.st-key-lang{display:flex;justify-content:flex-end;margin:-.15rem 0 -.15rem}

/* language + format segmented radios (Streamlit 1.5x+: stRadioOption; :has() fallback for older builds) */
.st-key-lang [role="radiogroup"],.st-key-share_fmt [role="radiogroup"]{gap:0!important;flex-wrap:wrap}
.st-key-lang [data-testid="stRadioOption"],.st-key-share_fmt [data-testid="stRadioOption"],.st-key-lang label[data-baseweb="radio"],.st-key-share_fmt label[data-baseweb="radio"]{border:1px solid var(--ink);padding:.2rem .7rem;margin:0 -1px 0 0!important;background:var(--paper);cursor:pointer}
.st-key-lang [data-testid="stRadioOption"]>div>div:first-child,.st-key-share_fmt [data-testid="stRadioOption"]>div>div:first-child,.st-key-lang label[data-baseweb="radio"]>div:first-child,.st-key-share_fmt label[data-baseweb="radio"]>div:first-child{display:none!important}
.st-key-lang [data-testid="stRadioOption"] p,.st-key-share_fmt [data-testid="stRadioOption"] p,.st-key-lang label[data-baseweb="radio"] p,.st-key-share_fmt label[data-baseweb="radio"] p{font:700 .76rem var(--cond)!important;letter-spacing:.06em;text-transform:uppercase;color:var(--ink);margin:0}
.st-key-lang [data-testid="stRadioOption"][data-selected="true"],.st-key-share_fmt [data-testid="stRadioOption"][data-selected="true"],.st-key-lang label:has(input:checked),.st-key-share_fmt label:has(input:checked){background:var(--ink)}
.st-key-lang [data-testid="stRadioOption"][data-selected="true"] p,.st-key-share_fmt [data-testid="stRadioOption"][data-selected="true"] p,.st-key-lang label:has(input:checked) p,.st-key-share_fmt label:has(input:checked) p{color:var(--paper)}

/* three-button switcher: one row even on phones, labels wrap instead of truncating */
.st-key-switcher [data-testid="stHorizontalBlock"]{gap:0!important;flex-wrap:nowrap!important}
.st-key-switcher [data-testid="stColumn"],.st-key-switcher [data-testid="column"]{min-width:0!important;flex:1 1 0!important;width:auto!important}
.st-key-switcher button{border:1.5px solid var(--ink)!important;border-radius:0!important;background:var(--paper)!important;color:var(--ink)!important;min-height:3.6rem;box-shadow:none!important;width:100%;padding:.3rem .35rem}
.st-key-switcher button p,.st-key-switcher [data-testid="stMarkdownContainer"] p{font:800 .72rem var(--cond)!important;text-transform:uppercase;letter-spacing:.05em;color:inherit!important;line-height:1.2;white-space:normal!important;overflow:visible!important;text-overflow:clip!important}
.st-key-switcher [data-testid="stBaseButton-primary"]{background:var(--ink)!important;color:var(--paper)!important}
.st-key-switcher [data-testid="stColumn"]:not(:first-child) button,.st-key-switcher [data-testid="column"]:not(:first-child) button{margin-left:-1.5px}

/* forms */
[data-testid="stForm"]{border:1.5px solid var(--ink)!important;border-radius:0!important;background:var(--card);padding:1rem}
[data-baseweb="input"],[data-baseweb="base-input"],[data-baseweb="input"] input,[data-testid="stNumberInputContainer"],[data-testid="stNumberInput"] div{border-radius:0!important}
[data-baseweb="input"],[data-baseweb="base-input"],[data-testid="stNumberInputContainer"]{background:#fff!important;border-color:var(--ink)!important}
[data-testid="stWidgetLabel"] p{font:700 .78rem var(--cond)!important;letter-spacing:.06em;text-transform:uppercase}
[data-testid="stFormSubmitButton"] button{background:var(--ink)!important;color:var(--paper)!important;border:0!important;border-radius:0!important;padding:.55rem 1.6rem;box-shadow:4px 4px 0 #A8A398}
[data-testid="stFormSubmitButton"] button p{font:800 .85rem var(--cond)!important;letter-spacing:.1em;text-transform:uppercase;color:var(--paper)!important}

/* share actions */
.stDownloadButton button{background:var(--ink)!important;color:var(--paper)!important;border:0!important;border-radius:0!important;padding:.6rem 1.4rem;box-shadow:4px 4px 0 #A8A398;width:100%}
.stDownloadButton button p{font:800 .85rem var(--cond)!important;letter-spacing:.08em;text-transform:uppercase;color:var(--paper)!important}
[data-testid="stCode"],[data-testid="stCode"] pre{border-radius:0!important;border:1px solid var(--ink);background:var(--card)!important}
[data-testid="stImage"] img{border:1px solid var(--ink);box-shadow:6px 6px 0 rgba(28,27,24,.14)}

/* claim receipt */
.sj-rcpt{background:var(--card);border:1.5px solid var(--ink);padding:1.1rem 1.2rem .9rem;box-shadow:6px 6px 0 rgba(28,27,24,.12);margin:1.2rem 0 .4rem;position:relative}
.sj-rhead{display:flex;justify-content:space-between;gap:.5rem;flex-wrap:wrap;font:800 .72rem var(--cond);letter-spacing:.14em;text-transform:uppercase;border-bottom:3px double var(--ink);padding-bottom:.4rem}
.sj-rhead span:last-child{color:var(--muted)}
.sj-top{display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:nowrap;margin-top:.7rem}
.sj-top>div:first-child{min-width:0}
.sj-lbl{font:800 .7rem var(--cond);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.sj-sub{font-size:.95rem;margin-top:.15rem}
.sj-stamp{display:inline-block;border:4px double currentColor;padding:.15rem .9rem .2rem;font:800 1.7rem var(--cond);letter-spacing:.09em;transform:rotate(-6deg);mix-blend-mode:multiply;opacity:.93;margin:.3rem .4rem .2rem 0}
.sj-v-true{color:var(--true)}.sj-v-half{color:var(--half)}.sj-v-trap{color:var(--trap)}
.sj-hero{font:800 clamp(2.3rem,10vw,3.9rem) var(--sans);font-variant-numeric:tabular-nums;font-feature-settings:"tnum";letter-spacing:-.025em;line-height:1.05;margin:.5rem 0 .6rem;white-space:nowrap}
.sj-cur{font:800 .44em var(--cond);letter-spacing:.02em;vertical-align:.16em;margin-right:.14em}
.sj-bar{display:flex;align-items:center;gap:.6rem;margin:.28rem 0;font:700 .72rem var(--cond);letter-spacing:.05em;text-transform:uppercase}
.sj-bar .n{flex:0 0 26%}.sj-bar .v{flex:0 0 28%;text-align:right;font-variant-numeric:tabular-nums;font-size:.8rem}
.sj-track{flex:1;height:15px;border:1px solid var(--ink);background:transparent}
.sj-fill{height:100%}
.sj-sec{border-top:1px solid var(--ink);margin-top:.8rem;padding-top:.4rem}
.sj-sec p{margin:.15rem 0 0;font-size:.98rem;line-height:1.4}
.sj-pill{display:inline-block;border:1px solid var(--ink);padding:.12rem .5rem;font:700 .76rem var(--cond);margin:.25rem .35rem 0 0}
.sj-flag{border-color:var(--trap);color:var(--trap)}
.sj-foot{display:flex;gap:.5rem;flex-wrap:wrap;margin-top:.9rem;align-items:center}
.sj-ink{background:var(--ink);color:var(--paper);padding:.25rem .6rem;font:700 .76rem var(--cond)}
.sj-badge{border:2px solid var(--half);padding:.2rem .6rem;font:800 .76rem var(--cond)}
.sj-meta{font-size:.76rem;color:var(--muted);margin-top:.5rem;line-height:1.35}
.sj-cut{border-top:2px dashed var(--ink);margin:1rem -1.2rem 0;height:0}
.sj-tbl{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
.sj-tbl td{border-bottom:1px solid var(--ink);padding:.4rem .2rem}
.sj-tbl td:last-child{text-align:right;font-weight:800}
::selection{background:var(--ink);color:var(--paper)}

/* phones: keep the 3-button switcher two lines, pin the stamp top-right, give the receipt room */
@media (max-width:560px){
  .block-container{padding:1rem .7rem 2.6rem!important}
  .sj-rcpt{padding:.95rem .85rem .8rem}
  .sj-stamp{flex:0 0 auto;font-size:1.32rem;padding:.12rem .62rem .16rem;margin:.15rem 0 .1rem .3rem;letter-spacing:.06em}
  .sj-stamp+*{clear:none}
  .sj-hero{font-size:clamp(2.05rem,11vw,3.2rem)}
  .st-key-switcher button{min-height:3.3rem;padding:.25rem .18rem}
  .st-key-switcher button p,.st-key-switcher [data-testid="stMarkdownContainer"] p{font-size:.63rem!important;letter-spacing:.02em!important}
  .st-key-switcher [data-testid="stHorizontalBlock"]{gap:0!important}
  .sj-bar .n{flex:0 0 30%}
  .sj-bar .v{flex:0 0 30%}
}
</style>
"""
