# Sach Ya Jhooth

Accounting-literacy and scam-defense web app for everyday Pakistanis. Three checks:
**Salary & Tax**, **Plot / Property Trap**, **Viral Deal & Inflation**. Each gives a 4-line verdict
(`TRUE` / `HALF-TRUE` / `TRAP`), an on-screen claim receipt, a copyable WhatsApp caption and a
shareable PNG in two sizes: square 1080x1080 and story 1080x1920. English, Roman Urdu, or both.

**Not tax or legal advice. Verify current SRO / IRIS challan before paying anything.**

## How it works
- All tax and index math is deterministic Python in `src/calculators.py` (Decimal, no LLM).
- Verdict policy (tolerances, red-flag thresholds) is in `src/verifier.py`.
- Rates and provenance flags live in `data/tax_tables.json` (TY2027), checked against FBR primary
  sources on 29 Dec 2026: the TY2027 Withholding Tax Rate Card (PDF/XLSX), Finance Act 2026,
  FBR Circular No. 02 of 2026-27, and the Budget 2026-27 Salient Features.
- PBS basket counts (Urban CPI 356 items / 35 cities / 68 markets; SPI 51 items / 17 cities /
  50 markets, base year 2015-16) were checked against the PBS FAQ page. Re-check if PBS re-bases.
- Privacy: nothing is written to disk or a database. PNGs are built in memory. Never enter CNIC,
  NTN, OTPs, passwords or bank details.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
bash scripts/vendor_fonts.sh                            # optional: restore DejaVu fallback fonts
streamlit run app/streamlit_app.py
```

## Look and feel
Editorial print / investigative-zine style: newsprint `#F6F3EC`, ink `#1C1B18`, hairline rules, and
rubber-stamp verdicts in forest `#14532D` (TRUE), ochre `#92400E` (HALF-TRUE) and crimson `#991B1B` (TRAP).
The UI theme is CSS in `src/ui_theme.py` plus `.streamlit/config.toml`; the cards are drawn in
`src/card_renderer.py` (`render_verdict_card(card, out_path, lang, format="square" | "story")`).
Story cards keep content inside the top/bottom ~250 px safe zones used by Stories UIs.

Optional settings (environment variables, or Streamlit secrets: *Advanced settings > Secrets*; see `.streamlit/secrets.toml.example`):
- `SACH_BRAND_TAG`: the provenance line printed at the bottom of every card (your handle or repo URL).
  Default: "Sach Ya Jhooth \u2022 open-source fact-check". **Set this to your real handle before sharing.**
- `SACH_APP_URL`: your deployed app link; appended to the WhatsApp caption when set.

## Fonts (assets/fonts/)
Bundled under SIL OFL 1.1 (licence files kept beside them):
- **Inter** — `Inter-Regular.ttf`, `Inter-Medium.ttf`, `Inter-SemiBold.ttf`,
  `Inter-Bold-Tabular.ttf`, `Inter-ExtraBold-Tabular.ttf` (body, labels and PKR figures).
  The two `-Tabular` files are Inter Bold/ExtraBold with digits remapped to Inter's own `tnum`
  alternates (`.tf` glyphs), so every digit has the same advance width; Pillow's basic layout
  cannot apply OpenType features at draw time. Licence: `OFL-Inter.txt`.
- **Playfair Display** — `PlayfairDisplay-ExtraBold.ttf` (masthead). Licence:
  `OFL-PlayfairDisplay.txt`.
- **DejaVu 2.37 fallbacks** — `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`, `DejaVuSerif-Bold.ttf`,
  `DejaVuSansCondensed-Bold.ttf` (`DEJAVU-LICENSE.txt`). `bash scripts/vendor_fonts.sh` re-fetches
  these from the official release.

Discovery order: `$SACH_FONT_DIR`, `assets/fonts/`, system fonts, then Pillow's scalable default.
Only Roman-Urdu (Latin script) is rendered. No Urdu-script glyphs.

## Tests and smoke check
```bash
python -m pytest -q            # 228 tests: math, verdicts, renderer (both formats), headless Streamlit flows, deploy checks
python scripts/smoke_test.py   # fonts bundled? PNG renders? app runs headless? pytest passes?
```

## Before you go public
The tax rows in `FBR_SPOTCHECK.md` were checked against the FBR primary documents on 29 Dec 2026.
Cards carry the footer "Checked against FBR TY2027 rate card & Finance Act 2026" (the raw
`VERIFIED_PRIMARY` tag stays in the render report for audit). Product policy thresholds and the
Roman Urdu wording notes in `FBR_SPOTCHECK.md` remain owner/reviewer sign-off items.

## Deploy on Streamlit Community Cloud (free)
1. **Push to GitHub.** Create an empty repo (no README) and push this folder to branch `main`.
   Check `git status` shows no `.env` or `.streamlit/secrets.toml` (both are git-ignored).
2. **Create the app.** At <https://share.streamlit.io> sign in with GitHub, click *Create app*, choose the repo,
   branch `main`, main file path `app/streamlit_app.py`. Open *Advanced settings* and pick **Python 3.12**
   (the version this was tested on; Python can't be changed later without deleting and redeploying).
   Optionally paste your two secrets there.
3. **Deploy and check.** Click *Deploy*. When it loads, run one check per button, download a square and a story PNG.

Limits to plan around (Streamlit docs; they say limits may change without notice):
- Resources: roughly 690 MB minimum to 2.7 GB maximum RAM and up to about 2 CPU cores
  (figures dated February 2024). This app is light, but keep heavy jobs (Whisper, PBS batch parsing)
  in Kaggle or Colab notebooks.
- Apps with no traffic for 12 hours go to sleep. The next visitor clicks "Yes, get this app back up!".
- Streamlit recommends pinning the Streamlit version, which `requirements.txt` does.

## Repo layout
```
app/streamlit_app.py      UI (3 buttons, language toggle, PNG download)
src/calculators.py        deterministic math
src/verifier.py           verdict policy + VerdictCard
src/card_renderer.py      editorial PNG renderer (square + story)
src/ui_theme.py           newsprint CSS for the app
src/receipt_html.py       on-screen claim receipt
src/app_helpers.py        UI strings + input conversion
data/tax_tables.json      rates + provenance flags
assets/fonts/             bundled Inter, Playfair Display and DejaVu fonts (+ licences)
.streamlit/config.toml    theme + telemetry off
scripts/                  vendor_fonts.sh, smoke_test.py
tests/                    pytest suite
```
