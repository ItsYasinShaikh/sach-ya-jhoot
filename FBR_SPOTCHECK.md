# FBR spot-check: pre-launch checklist

**Status: FBR tax rows checked on 29 Dec 2026** against FBR's official TY2027 withholding tax rate card
(PDF and XLSX), the Finance Act 2026 / Income Tax Ordinance 2001 (amended up to 30 June 2026) /
FBR Circular No. 02 of 2026-27, the Budget 2026-27 Salient Features, and FBR's overseas FAQ page.
`meta.verification_level` is now `VERIFIED_PRIMARY` and `meta.last_verified` is `2026-12-29`.

This file records what the app uses and what the primary documents say. The earlier values had come
from news and advisory sources only; they are kept below for audit so every changed row is traceable.

**Official sources checked:**
1. FBR withholding tax rate card page: <https://fbr.gov.pk/withholding-tax-rate-card/174298/174301>
2. Rate card PDF (TY2027): <https://download1.fbr.gov.pk/Docs/202681113864992WithholdingTaxRatesCard2027.pdf>
3. Rate card XLSX (TY2027): <https://download1.fbr.gov.pk/Docs/2026811148258398WithholdingTaxRatesCard2027.xlsx>
4. Finance Act 2026: <https://download1.fbr.gov.pk/Docs/20266291261044366FinanceAct2026.pdf>
5. Income Tax Ordinance 2001, amended up to 30 June 2026: <https://download1.fbr.gov.pk/Docs/2026724177725705IncomeTaxOrdinanace2001.pdf>
6. FBR Circular No. 02 of 2026-27: <https://download1.fbr.gov.pk/Docs/202698139527880CircularNo2of2026-27.pdf>
7. Budget 2026-27 salient features: <https://fbr.gov.pk/Budget2026-27/SalientFeatures/Salient-Feature.pdf>
8. FBR overseas FAQ: <https://fbr.gov.pk/overseas-faqs/174240/174248>

Paths are in `data/tax_tables.json`. Values below copy the JSON exactly. FBR's rate card states that
the original statute prevails if the card contains an error.

## A. Tax year and dates

| JSON path | Current value | Check | FBR says |
|---|---|---|---|
| `meta.tax_year` | `2027` | [x] matches | TY2027 rate card / Finance Act 2026 (tax year 1 Jul 2026 - 30 Jun 2027). |
| `meta.effective_from` | `2026-07-01` | [x] matches | Finance Act 2026 applies from 1 July 2026; rate card updated to 30 June 2026 under Finance Act 2026. |
| `meta.effective_to` | `2027-06-30` | [x] matches | End of tax year 2027 (1 July 2026 - 30 June 2027). |

## B. Salaried slabs (`salaried.slabs`, status `verified_primary`)

Tax on a slab = `fixed` + `rate` x (income - `lower`). `upper: null` means no upper limit. All amounts in PKR per year.
FBR rate card rows 11-18, Circular No. 02 of 2026-27 (paras 7-8), and the substituted table in
Income Tax Ordinance 2001 (First Schedule, Part I, Division I, clause (2)) match every row below.

| JSON path | lower | upper | fixed | rate | Check | FBR says |
|---|---|---|---|---|---|---|
| `salaried.slabs[0]` | 0 | 600,000 | 0 | 0 | [x] matches | Up to Rs 600,000: 0% (clause (2), Division I, Part I, First Schedule). |
| `salaried.slabs[1]` | 600,000 | 1,200,000 | 0 | 0.01 | [x] matches | Rs 600,000-1,200,000: 1% of amount exceeding Rs 600,000. |
| `salaried.slabs[2]` | 1,200,000 | 2,200,000 | 6,000 | 0.11 | [x] matches | Rs 1,200,000-2,200,000: Rs 6,000 + 11% of amount exceeding Rs 1,200,000. |
| `salaried.slabs[3]` | 2,200,000 | 3,200,000 | 116,000 | 0.20 | [x] matches | Rs 2,200,000-3,200,000: Rs 116,000 + 20% of amount exceeding Rs 2,200,000. |
| `salaried.slabs[4]` | 3,200,000 | 4,100,000 | 316,000 | 0.25 | [x] matches | Rs 3,200,000-4,100,000: Rs 316,000 + 25% of amount exceeding Rs 3,200,000. |
| `salaried.slabs[5]` | 4,100,000 | 5,600,000 | 541,000 | 0.29 | [x] matches | Rs 4,100,000-5,600,000: Rs 541,000 + 29% of amount exceeding Rs 4,100,000. |
| `salaried.slabs[6]` | 5,600,000 | 7,000,000 | 976,000 | 0.32 | [x] matches | Rs 5,600,000-7,000,000: Rs 976,000 + 32% of amount exceeding Rs 5,600,000. |
| `salaried.slabs[7]` | 7,000,000 | none (`null`) | 1,424,000 | 0.35 | [x] matches | Above Rs 7,000,000: Rs 1,424,000 + 35% of amount exceeding Rs 7,000,000. |

## C. Salary surcharge, ATL effect, scope

| JSON path / code | Current value | Check | FBR says |
|---|---|---|---|
| `salaried.surcharge_rate` | `"0"` (no surcharge for salaried; note cites Finance Act 2026 and Circular 02 of 2026-27 para 8) | [x] matches | Finance Act 2026 substituted section 4AB: no surcharge for an individual deriving salary income. The 10% surcharge continues for other individuals/AOPs above Rs 10 million. |
| `src/verifier.py` `OLD_SURCHARGE_RATE` | `0.09` (the old surcharge, used **only** to flag the "legacy myth") | [x] matches | Circular 02 of 2026-27 para 8 confirms the old salaried surcharge was 9% above Rs 10 million and was withdrawn by Finance Act 2026. |
| `src/verifier.py` `OLD_SURCHARGE_THRESHOLD` | `10000000` (annual income above which the old surcharge applied) | [x] matches | Circular 02 of 2026-27 para 8 and section 4AB: Rs 10 million threshold. |
| `salaried.atl_effect` | "Salary slabs are the same whether or not you are on the ATL: FBR's rate card lists one set of section 149 salary rates under R.10(a) of the Tenth Schedule, with no separate non-ATL column." | [x] matches | Rate card rows 11-18 list one salary rate per slab and no non-ATL salary rate; reference is Division-I Part-I First Schedule read with R.10(a) of Tenth Schedule. |
| `salaried.scope_note` | Slabs apply where salary exceeds 75% of taxable income for TY2027; otherwise the non-salaried individual table applies; app models salary-only cases | [x] matches | Income Tax Ordinance 2001 (amended up to 30 June 2026), First Schedule Part I Division I clause (2): "Where the income of an individual chargeable under the head 'salary' exceeds seventy-five per cent of his taxable income, the rates of tax to be applied shall be as set out in the following table". Clause (1) covers other individuals. |

## D. 236C (seller) and 236K (buyer) advance tax

FBR rate card rows 143-145 (236C) and 150-152 (236K), the rate card XLSX, Income Tax Ordinance 2001
(amended up to 30 June 2026: Division X and Division XVIII, Part IV of the First Schedule),
Finance Act 2026, and Circular No. 02 of 2026-27 (para 21) were checked.

| JSON path | Current value | Check | FBR says |
|---|---|---|---|
| `property["236C_seller"].filer_rate` | `"0.0275"` (2.75%) | [x] matches | 2.75% of gross consideration received for ATL persons, flat across all value bands. |
| `property["236C_seller"].non_filer_rate` | `"0.115"` (11.5%) | [x] matches | 11.5% non-ATL, flat across all value bands (rate card / Tenth Schedule). |
| `property["236K_buyer"].filer_rate` | `"0.0125"` (1.25%) | [x] matches | 1.25% of fair market value for ATL persons, flat across all value bands; Division XVIII, Part IV, First Schedule (Ordinance amended up to 30 June 2026) and Circular 02 of 2026-27 para 21 confirm the flat rate. |
| `property["236K_buyer"].non_filer_bands[0]` | up to 50,000,000 -> `"0.105"` (10.5%) | [x] matches | FMV up to Rs 50 million: 10.5% non-ATL. |
| `property["236K_buyer"].non_filer_bands[1]` | up to 100,000,000 -> `"0.145"` (14.5%) | [x] matches | FMV above Rs 50 million up to Rs 100 million: 14.5% non-ATL. |
| `property["236K_buyer"].non_filer_bands[2]` | above 100,000,000 (`up_to: null`) -> `"0.185"` (18.5%) | [x] matches | FMV above Rs 100 million: 18.5% non-ATL. |

**Source conflicts resolved on 29 Dec 2026:**
- One article (pakobserver.net, "FBR tax for buyers, sellers on property transactions worth Rs5 million at DC rate")
  quoted non-filer rates of **5.5% (236C)** and **2.5% (236K)**. The FBR rate card (PDF/XLSX) and
  Finance Act 2026 / Tenth Schedule say **11.5%** and **10.5-18.5%**. [x] majority is right
  [ ] outlier is right
- FBR's own Budget 2026-27 Salient Features summary says 236K was reduced to **1.5%**, but the
  Income Tax Ordinance 2001 as amended up to 30 June 2026 (Division XVIII), FBR Circular 02 of
  2026-27 (para 21), the Finance Act 2026 amendment records, and the TY2027 rate card all specify
  **1.25%** of fair market value. The app follows the Act/Ordinance, Circular and rate card (1.25%).
  The 5.5%/2.5% outlier is not in any FBR document.

## E. Property tax bases (statutory wording verified; modelling choices documented)

| JSON path / code | What the app does now | Check | FBR / Act says |
|---|---|---|---|
| `property["236C_seller"].base` and `src/calculators.py` `base = declared` | 236C on the **declared price** (gross consideration). If valuation is higher, the app only warns and shows exposure on the valuation. | [x] matches | Section 236C / Division X: 2.75% of "gross amount of consideration received". Using the declared price and only warning on a higher valuation is a documented modelling choice. |
| `property["236K_buyer"].base` and `src/calculators.py` `base = max(declared, valuation)` | 236K on the **higher of valuation and declared price** (a conservative reading of "fair market value"). | [x] matches | Section 236K / Division XVIII: 1.25% (ATL) of "fair market value". Using max(official valuation, declared price) remains a conservative modelling choice, not a statutory formula for every case. |

Source text: `property.modelling_assumptions[0]` and `[1]` (updated to reflect the verified statutory wording).

## F. Filer status rules

| JSON path | Current value | Check | FBR says |
|---|---|---|---|
| `property.late_filer_tier` | Late-filer higher rates abolished by Finance Act 2026; late filers on the ATL pay the filer rate. | [x] matches | Circular 02 of 2026-27 para 28: Rule 1A of the Tenth Schedule (higher late-filer rates for 236C/236K) has been omitted. |
| `property.overseas_filer_rate.rule` | POC/NICOP holder, non-resident (stay under 183 days in the tax year), may pay filer rate under 236C/236K even if a non-filer, after Commissioner approval via IRIS PSID. | [x] matches | FBR overseas FAQ: POC/NICOP + non-resident (stay under 183 days) + approval procedure; clause 111AC Part IV Second Schedule exempts them from ATL-enhanced rates for 236C/236K. |
| `property.overseas_filer_rate.status` | `"verified_primary_but_pre_finance_act_2026_page"`. Source: <https://fbr.gov.pk/overseas-faqs/174240/174248>. **Predates Finance Act 2026; re-check against the 2026-27 rules.** | [x] matches | The FAQ's rate table still shows Finance Act 2025 rates (e.g., 1.5-2.5% / 4.5-5.5% filer), so it must not be used for rates. Its conditions/procedure align with clause 111AC, which Finance Act 2026 did not withdraw; the app still labels the overseas result "subject to FBR approval". |

## G. Items the app tells users it does NOT model (`property.not_modelled_unverified`)

Confirm this list is still the right set of warnings (the app does not compute any of these):
- Stamp duty / registration fee (provincial/ICT, varies)
- Society transfer and NDC fees (society-specific)
- Capital gains tax on immovable property (reported changes in Finance Act 2026; not verified)
- Deemed rental income and other 2026 changes

[x] list is adequate  [ ] add: ______
Note: section 7E (tax on deemed income from immovable property) was omitted by Finance Act 2026
(Circular 02 of 2026-27 para 9). Keeping the cautious warning is harmless; no calculation change.

## H. Policy thresholds (product settings, not law; confirmed unchanged)

| Code location (`src/verifier.py`) | Current value | OK? |
|---|---|---|
| `RED_FLAG_MONTHLY_PCT` | `5` (a promised return of 5% a month or more = TRAP) | [x] unchanged |
| `SPI_CPI_HALF_TRUE_PP` | `0.5` points (gap between SPI and CPI at or below this = HALF-TRUE, otherwise TRAP; never TRUE) | [x] unchanged |
| `CLAIM_MATCH_TOL_PP` | `1` point (a stated total return "matches" simple or compound if within this) | [x] unchanged |
| `SALARY_TRUE_ABS` / `SALARY_TRUE_PCT` | `100` PKR/month or `0.01` (1%) of computed, whichever is larger = TRUE | [x] unchanged |
| `SALARY_HALF_ABS` / `SALARY_HALF_PCT` | `1000` PKR/month or `0.10` (10%), whichever is larger = HALF-TRUE, beyond = TRAP | [x] unchanged |
| `PROP_TRUE_ABS` / `PROP_TRUE_PCT` | `1000` PKR or `0.01` (1%) of the computed tax = TRUE | [x] unchanged |
| `PROP_HALF_ABS` / `PROP_HALF_PCT` | `10000` PKR or `0.10` (10%) = HALF-TRUE, beyond = TRAP | [x] unchanged |
| non-filer rate applies | verdict is always **TRAP** (`verify_property`: `_worse(verdict, "TRAP")`) | [x] unchanged |
| valuation above declared price | verdict is **at least HALF-TRUE** (`verify_property`: `_worse(verdict, "HALF-TRUE")`) | [x] unchanged |

## I. Roman Urdu wording to review with a native reader

Not part of the FBR tax verification; wording was left unchanged for launch.

| Word / label | Where | Used as |
|---|---|---|
| `PHANDA` | `src/card_renderer.py` `URDU_WORD` | stamp caption for TRAP |
| `ADHA SACH` | `src/card_renderer.py` `URDU_WORD` | stamp caption for HALF-TRUE |
| `SACH` | `src/card_renderer.py` `URDU_WORD` | stamp caption for TRUE |
| `Tankhwah` | `src/app_helpers.py` `_SWITCH` | switcher button: Salary |
| `Jaidad` | `src/app_helpers.py` `_SWITCH` | switcher button: Property |
| `Mehngai` | `src/app_helpers.py` `_SWITCH` | switcher button: Inflation |

Also skim the rest of the Roman Urdu strings in `src/app_helpers.py` (`UI`) and `src/card_renderer.py`
(`CHECK_LABELS`, `SECTION_LABELS`): "Faisla", "Jeb par asar", "Kahan ghalat hai", "Agla mehfooz qadam", "Aakhri tasdeeq", "Shamil nahin".

## After you check: how to record the result

1. Fix any differing value in `data/tax_tables.json` (rates are strings so Decimal math stays exact).
   No rate value needed changing on 29 Dec 2026: all salary and property rates matched the FBR documents.
2. Verified sections now use `meta.verification_level` = `VERIFIED_PRIMARY`, `salaried.status` =
   `verified_primary`, `property.status` = `verified_primary`, and `meta.last_verified` = `2026-12-29`.
3. Tests updated with the verified flag/date:
   - `tests/test_verifier.py` asserts `VERIFIED_PRIMARY` and no stale conflict flag.
   - `tests/test_card_renderer.py`: `test_masthead_tags` asserts `VERIFIED 29 DEC 2026`; fine-print test
     asserts the humanized verified line.
4. Run `python -m pytest -q`, then redeploy.
