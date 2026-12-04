# SustainAI Finance — Independent Financial Ratio Test Cases

**Status:** V1 calculation fixtures and V2 implementation-aligned acceptance scenarios; these complement, but do not replace, executable tests or runtime verification.
**Purpose:** Independently check formulas, eligibility, grouping, and status behavior.

## 1. Fixture conventions

- Unless a case overrides context, facts belong to `entity_id=demo-co`, `boundary=demo-co only`, user-declared `accounting_framework=IFRS for SMEs`, and currency `EUR`. This is synthetic fixture metadata, not a claim that the framework applies to any real entity.
- Framework versions are unspecified in the common context unless a case states otherwise. The same declared framework is used across each ratio's inputs. Both unknown versions can proceed only when the missing version does not affect the relevant mapping or classification.
- Flow cases use the income-statement period `2026-01-01` through `2026-03-31`. Balance-sheet cases use `reporting_date=2026-03-31`.
- Monetary values use an explicit, user-confirmed scale; the default multiplier is `1` for stated base currency units. All values are finite and source-referenced unless explicitly missing or invalid.
- Facts used by one ratio have compatible, user-declared framework/basis metadata. Unknown metadata is explicit and never inferred.
- Income and expense signs are as stated. For gross margin, COGS is a positive expense magnitude. A sign confirmation is a structured object containing `reference`, ISO timestamp `confirmed_at`, `policy_version`, `treatment`, and `reason`; it authorizes a treatment but does not itself change the reported amount.
- A `needs_user_confirmation` case has no numeric result until resolved. A blank is missing, never zero.
- These values are synthetic arithmetic fixtures, not benchmarks or expected business performance.

Status definitions are in [FINANCIAL_ANALYSIS_SPEC.md](./FINANCIAL_ANALYSIS_SPEC.md). `not_calculated` is used for a valid zero denominator; `insufficient_data` for absent required facts; `needs_user_confirmation` for unresolved dimensions/mappings; `invalid_input` for malformed or contradictory input.

## 2. Gross profit margin

Formula: `(revenue − cost_of_goods_sold) / revenue × 100`.

| ID | Input facts / variation | Hand calculation | Expected |
|---|---|---|---|
| GM-01 | Revenue `100,000 EUR`; COGS `60,000 EUR`; same Q1 period | `(100,000 − 60,000) / 100,000 × 100 = 40%` | `calculated`, `40%` |
| GM-02 | Revenue `0 EUR`; COGS `60,000 EUR` | Denominator is zero | `not_calculated`, reason `zero_denominator` |
| GM-03 | Revenue `100,000 EUR`; COGS blank | No substitution for missing COGS | `insufficient_data`, reason `missing_input` |
| GM-04 | Revenue `100,000 EUR`; COGS `60,000 USD` | No FX conversion | `needs_user_confirmation`, reason `currency_mismatch` |
| GM-05 | Revenue `100,000 EUR` for 2026-01-01–2026-03-31; COGS `60,000 EUR` for 2026-04-01–2026-06-30 | Flow intervals differ | `needs_user_confirmation`, reason `period_mismatch` |
| GM-06 | Revenue `100,000 EUR`; source label “costs” could mean COGS or operating expenses | Mapping is unresolved; do not calculate | `needs_user_confirmation`, reason `mapping_unconfirmed` |
| GM-07 | Revenue `50,000 EUR`; COGS `80,000 EUR`; same Q1 period | `(50,000 − 80,000) / 50,000 × 100 = −60%` | `calculated`, `−60%`; negative gross profit is retained |
| GM-08 | Revenue reported as `100 EUR thousands`, confirmed multiplier `1000`; COGS reported as `60,000 EUR`, confirmed multiplier `1` | Normalize to `100,000 EUR` and `60,000 EUR`; `(100,000 − 60,000) / 100,000 × 100 = 40%` | `calculated`, `40%`; preserve both reported amounts and both scale confirmations |
| GM-09 | Revenue `100` with no confirmed scale (units vs thousands unresolved); COGS `60,000 EUR` | Do not infer scale or calculate | `needs_user_confirmation`, reason `scale_ambiguous` |
| GM-10 | Revenue `−100,000 EUR`; COGS `60,000 EUR`; no sign confirmation | Negative revenue is unusual and sign is unconfirmed | `needs_user_confirmation`, reason `sign_confirmation_required`; no numeric result |
| GM-11 | Revenue `100,000 EUR`; COGS `−60,000 EUR`; no sign confirmation | Do not reverse COGS or use absolute value | `needs_user_confirmation`, reason `sign_confirmation_required`; no numeric result |
| GM-12 | Revenue `100,000 EUR`; COGS `59,995 EUR`; same Q1 period | Full result `(100,000 − 59,995) / 100,000 × 100 = 40.005`; display rounds half-even to `40.00` | `calculated`, `value="40.005"`, `display_value="40.00"` |
| GM-13 | Revenue `−100,000 EUR` with `sign_confirmation={reference:"sign-001", confirmed_at:"2026-04-15T10:00:00Z", policy_version:"sign-policy.v1", treatment:"preserve_reported_sign", reason:"Credit-note reversal confirmed"}`; COGS `60,000 EUR`; same Q1 period | `(-100,000 − 60,000) / -100,000 × 100 = 160%`; retain the negative revenue sign | `calculated`, `160%`; preserve the sign-confirmation reference and disclose the unusual interpretation; not comparable to the conventional positive-revenue margin |
| GM-14 | Revenue `100,000 EUR`; COGS reported `−60,000 EUR` with treatment `normalize_cogs_to_positive_expense_magnitude` in structured sign confirmation | After the separately recorded normalization, COGS calculation amount is `60,000`; `(100,000 − 60,000) / 100,000 × 100 = 40%` | `calculated`, `40%` only after the normalization stage; retain reported COGS `−60,000`, the sign-confirmation reference, and transformation provenance |

## 3. Operating profit margin

Formula: `operating_income / revenue × 100`.

| ID | Input facts / variation | Hand calculation | Expected |
|---|---|---|---|
| OM-01 | Operating income `12,000 EUR`; revenue `100,000 EUR`; same Q1 period | `12,000 / 100,000 × 100 = 12%` | `calculated`, `12%` |
| OM-02 | Operating income `12,000 EUR`; revenue `0 EUR` | Denominator is zero | `not_calculated`, reason `zero_denominator` |
| OM-03 | Revenue `100,000 EUR`; operating income blank | No substitution from another profit line | `insufficient_data`, reason `missing_input` |
| OM-04 | Operating income `12,000 EUR`; revenue `100,000 USD` | No FX conversion | `needs_user_confirmation`, reason `currency_mismatch` |
| OM-05 | Operating income for 2026-01-01–2026-03-31; revenue for 2026-04-01–2026-06-30 | Flow intervals differ | `needs_user_confirmation`, reason `period_mismatch` |
| OM-06 | Revenue `100,000 EUR`; source label “operating result” has not been tied to the entity's reported subtotal | Mapping/framework unresolved | `needs_user_confirmation`, reason `mapping_unconfirmed` |
| OM-07 | Operating income `−8,000 EUR` with no sign confirmation; revenue `100,000 EUR`; same Q1 period | `−8,000 / 100,000 × 100 = −8%` | `calculated`, `−8%`; operating loss is retained and requires no sign normalization |

## 4. Net profit margin

Formula: `net_income / revenue × 100`.

| ID | Input facts / variation | Hand calculation | Expected |
|---|---|---|---|
| NM-01 | Net income `8,000 EUR`; revenue `100,000 EUR`; same Q1 period | `8,000 / 100,000 × 100 = 8%` | `calculated`, `8%` |
| NM-02 | Net income `8,000 EUR`; revenue `0 EUR` | Denominator is zero | `not_calculated`, reason `zero_denominator` |
| NM-03 | Revenue `100,000 EUR`; net income blank | No substitution from operating income | `insufficient_data`, reason `missing_input` |
| NM-04 | Net income `8,000 EUR`; revenue `100,000 USD` | No FX conversion | `needs_user_confirmation`, reason `currency_mismatch` |
| NM-05 | Net income for 2026-01-01–2026-03-31; revenue for 2026-04-01–2026-06-30 | Flow intervals differ | `needs_user_confirmation`, reason `period_mismatch` |
| NM-06 | Revenue `100,000 EUR`; source label “profit” could refer to gross, operating, or net profit | Mapping is unresolved | `needs_user_confirmation`, reason `mapping_unconfirmed` |
| NM-07 | Net income `−12,000 EUR` with no sign confirmation; revenue `100,000 EUR`; same Q1 period | `−12,000 / 100,000 × 100 = −12%` | `calculated`, `−12%`; net loss is retained and requires no sign normalization |

## 5. Current ratio

Formula: `current_assets / current_liabilities`. Both facts are balance-sheet values at a point in time.

| ID | Input facts / variation | Hand calculation | Expected |
|---|---|---|---|
| CR-01 | Current assets `150,000 EUR`; current liabilities `100,000 EUR`; both at 2026-03-31 | `150,000 / 100,000 = 1.50` | `calculated`, `1.50x` |
| CR-02 | Current assets `150,000 EUR`; current liabilities `0 EUR` | Denominator is zero | `not_calculated`, reason `zero_denominator` |
| CR-03 | Current assets `150,000 EUR`; current liabilities blank | No substitution for missing liabilities | `insufficient_data`, reason `missing_input` |
| CR-04 | Current assets `150,000 EUR`; current liabilities `100,000 USD` | No FX conversion | `needs_user_confirmation`, reason `currency_mismatch` |
| CR-05 | Current assets as of 2026-03-31; current liabilities as of 2026-02-28 | Reporting dates differ | `needs_user_confirmation`, reason `reporting_date_mismatch` |
| CR-06 | Current assets `150,000 EUR`; label “short-term obligations” could include non-current amounts | Classification/mapping unresolved | `needs_user_confirmation`, reason `mapping_unconfirmed` |
| CR-07 | Current assets `80,000 EUR`; current liabilities `100,000 EUR`; same date | `80,000 / 100,000 = 0.80`; working capital is `−20,000 EUR` | `calculated`, `0.80x`; below `1x` is not an automatic failure verdict |
| CR-08 | Current assets `100,000 EUR`; reported current liabilities `−20,000 EUR`; same date, sign meaning unconfirmed | Do not reverse or take absolute value | `needs_user_confirmation`, reason `sign_confirmation_required` |
| CR-09 | Current assets `−10,000 EUR`; current liabilities `20,000 EUR`; same date, sign meaning unconfirmed | Do not calculate from the unusual negative asset | `needs_user_confirmation`, `sign_confirmation_required`; no numeric result |

## 6. Debt ratio

Formula: `total_liabilities / total_assets`. This product's “debt ratio” is **not** interest-bearing debt divided by assets.

| ID | Input facts / variation | Hand calculation | Expected |
|---|---|---|---|
| DR-01 | Total liabilities `600,000 EUR`; total assets `1,000,000 EUR`; both at 2026-03-31 | `600,000 / 1,000,000 = 0.60` | `calculated`, `value="0.6"`; `display_value="60.00"` |
| DR-02 | Total liabilities `600,000 EUR`; total assets `0 EUR` | Denominator is zero | `not_calculated`, reason `zero_denominator` |
| DR-03 | Total assets `1,000,000 EUR`; total liabilities blank | No substitution for missing liabilities | `insufficient_data`, reason `missing_input` |
| DR-04 | Total liabilities `600,000 EUR`; total assets `1,000,000 USD` | No FX conversion | `needs_user_confirmation`, reason `currency_mismatch` |
| DR-05 | Total liabilities as of 2026-03-31; total assets as of 2026-02-28 | Reporting dates differ | `needs_user_confirmation`, reason `reporting_date_mismatch` |
| DR-06 | Total assets `1,000,000 EUR`; source label “debt” may mean borrowings rather than total liabilities | Do not equate debt with total liabilities | `needs_user_confirmation`, reason `mapping_unconfirmed` |
| DR-07 | Total liabilities `−100,000 EUR`; total assets `1,000,000 EUR`; no sign confirmation | Do not take absolute value or calculate a negative ratio automatically | `needs_user_confirmation`, reason `sign_confirmation_required` |
| DR-08 | Total liabilities `100,000 EUR`; total assets `−1,000,000 EUR`; sign meaning unconfirmed | Negative asset denominator is unusual, not zero | `needs_user_confirmation`, `sign_confirmation_required`; no numeric result |
| DR-09 | Total liabilities `−100,000 EUR` with treatment `preserve_reported_sign`; total assets `1,000,000 EUR`; both at 2026-03-31 | `−100,000 / 1,000,000 = −0.10`; preserve the reported sign | `calculated`, `value="-0.1"`; display `"-10.00"` and disclose the unusual interpretation |
| DR-10 | Total liabilities `100,000 EUR`; total assets `−1,000,000 EUR` with treatment `preserve_reported_sign`; both at 2026-03-31 | `100,000 / −1,000,000 = −0.10`; preserve the reported sign | `calculated`, `value="-0.1"`; display `"-10.00"` and disclose the unusual interpretation |

## 7. Cross-cutting invalid and duplicate cases

| ID | Input facts / variation | Expected |
|---|---|---|
| X-01 | A required amount is `NaN`, infinity, or non-numeric text | `invalid_input`; identify the source fact; no ratio value |
| X-02 | A balance-sheet fact contains a flow period as well as an incompatible `reporting_date` | `invalid_input` for the structurally contradictory temporal shape; do not reinterpret the fact |
| X-03 | Two different values map to the same required concept for the same statement context | `needs_user_confirmation`; retain both source references; do not pick or sum silently |
| X-04 | A source header proposes a canonical concept but has not been user-confirmed | `needs_user_confirmation`; no ratio value |
| X-05 | Facts have different original scales but each multiplier is explicit and user-confirmed (for example, `100` thousands and `60,000` base units in GM-08) | Normalize both to base currency units; calculation may proceed without changing reported values |
| X-06 | A fact has an ambiguous unit scale (for example, units versus thousands) | `needs_user_confirmation`; no scale inferred from amount magnitude |
| X-07 | A required fact has `accounting_framework=null`, `framework_version=null`, and `framework_metadata_status=unknown` | `needs_user_confirmation`, reason `framework_unknown`; never infer a framework |
| X-08 | Facts have incompatible user-declared framework/basis metadata | `needs_user_confirmation`, reason `framework_mismatch`; do not claim standards compliance |
| X-09 | Facts have the same declared framework and the same known framework version | Version metadata is compatible; calculate if all other gates pass |
| X-10 | Facts have the same declared framework but different known versions | `needs_user_confirmation`, reason `framework_mismatch` |
| X-11 | Facts have the same declared framework, with one known version and one unknown version | `needs_user_confirmation`, reason `framework_version_unconfirmed` |
| X-12 | Facts have the same declared framework and both versions are unknown; confirmed mappings/classifications are unaffected by the version | Version uncertainty does not affect this calculation; proceed if all other gates pass |
| X-13 | Facts have the same declared framework and both versions are unknown; the version may affect operating-income mapping or current/non-current classification | `needs_user_confirmation`, reason `framework_version_unconfirmed` |

## 8. Milestone 2.2 normalization tests

These are component-level preparation checks, not ratio calculations. They verify the output contract at `financial-facts-prepared.v1`; a `prepared` fact is not by itself eligible for a ratio.

| ID | Input / variation | Expected preparation behavior |
|---|---|---|
| FN-01 | Reported amount `"100.00"`, confirmed multiplier `"1"` | Preserve `"100.00"` in `reported_amount`; serialize normalized/calculation values as `"100"`. |
| FN-02 | Reported `"100.00"`, confirmed multiplier `"1000"` | `normalized_amount="100000"`; preserve multiplier, scale source, and confirmation reference. |
| FN-03 | Reported `"1.5"`, confirmed fractional multiplier `"0.1"` | `normalized_amount="0.15"` using Decimal arithmetic. |
| FN-04 | Two compatible facts use different explicitly confirmed multipliers | Normalize each fact independently to base currency units; preserve the separate source amounts and do not aggregate. |
| FN-05 | Missing multiplier, scale source, or scale confirmation reference | `needs_user_confirmation`; keep a present reported amount; normalized and calculation values are null. |
| FN-06 | Multiplier is malformed or over 128 characters | `invalid_decimal`; no derived amount. A well-formed zero or negative multiplier is `invalid_scale_multiplier`. |
| FN-07 | Reported amount or scale multiplier is exactly 128 characters, then 129 characters | Both components accept a valid 128-character decimal string and reject a 129-character string as `invalid_decimal`. |
| FN-08 | Decimal multiplication would discard non-zero significant digits at 34-digit precision, including half-even ties | `invalid_input` with error issue `decimal_precision_exceeded` on `normalized_amount`; preserve the source string and clear all derived amounts. |
| FN-09 | Small/large scientific-notation input and values with trailing zeroes | Derived values use plain decimal notation without exponent or insignificant trailing zeroes. |
| FN-10 | A derived negative zero | Serialize the derived value as `"0"`; preserve the original reported sign/string. |
| FN-11 | JSON numeric amount or multiplier, non-finite decimal string, bare `NaN`/`Infinity`, non-decimal string, or malformed JSON | Amount/multiplier numeric values and malformed decimal strings are `invalid_decimal`; bare non-standard constants are `nonstandard_json_constant`; reject duplicate JSON keys as `duplicate_json_key`. |
| FN-12 | Negative COGS with the correct confirmed treatment | Keep negative `reported_amount` and `normalized_amount`; use positive `calculation_amount`; record factor `"-1"` and confirmation reference. |
| FN-13 | Negative COGS without confirmation or with `preserve_reported_sign` | `needs_user_confirmation`; preserve normalized negative value; calculation value is null. |
| FN-14 | Negative revenue or unusual negative balance value with `preserve_reported_sign` | Keep the sign in all amount representations; no sign normalization. |
| FN-15 | Negative operating income or net income | Valid loss; retain the negative calculation amount without sign confirmation or transformation. |
| FN-16 | Proposed/unmapped account mapping with valid amount and scale | May retain normalized amount; never promote the mapping; `calculation_amount` remains null and status needs confirmation. |
| FN-25 | Exact multiplication discards only insignificant trailing zeros at 34-digit precision | Keep the fact valid and serialize the exact numeric result without insignificant trailing zeros. |
| FN-26 | Paired validator/normalizer input has valid decimal strings, mappings, confirmations, and temporal fields | Validator `valid` means input-contract validation passed; it does not guarantee normalization success. |
| FN-27 | Valid input multiplication loses non-zero digits at 34-digit precision | Validator remains `valid`; normalizer returns `invalid_input` with `decimal_precision_exceeded`. This is an intentional pipeline distinction. |
| FN-28 | Valid input derives a canonical plain-decimal amount over 256 characters | Validator remains `valid`; normalizer returns `invalid_input` with `derived_amount_too_large`. Exactly 256 characters remains acceptable. |
| FN-29 | JSON integer, decimal, or exponent number occurs in an amount, multiplier, fact property, or unknown root property | Amount/multiplier numeric values are `invalid_decimal` and output as null. Numeric values in unknown fact properties are explicitly rejected as `unsupported_fact_json_number`; known non-decimal fields retain their existing field validation and are nulled in invalid reports. Unknown root properties keep the `unknown_root_field` warning-and-ignore behavior, including when their values contain numbers. Bare `NaN`/`Infinity` constants remain rejected as `nonstandard_json_constant`. |
| FN-17 | Missing reported amount | Reported, normalized, and calculation amounts remain null; never substitute zero. |
| FN-18 | Scale source text suggests a different scale from the explicit confirmed multiplier | Use only the explicit multiplier; never infer or override scale from prose, magnitude, label, or currency. |
| FN-19 | Invalid date/statement shape, framework metadata, mapping/sign confirmation, currency/unit, or unsafe source path | `invalid_input`; do not produce calculation-ready amounts. |
| FN-20 | Duplicate fact identifiers | Root and affected facts are `invalid_input`; no duplicate fact is calculation-ready. |
| FN-21 | Duplicate canonical context | Affected facts require confirmation; retain their separate amounts but block calculation amounts. |
| FN-22 | Duplicate JSON keys, oversized input/output, or excess fact count | Reject with a deterministic package issue and no successful status. |
| FN-23 | Different currencies or multiple facts in one package | Preserve each currency and fact separately; no currency conversion, cross-fact aggregation, or ratio calculation. |
| FN-24 | Valid scale/sign confirmation references | Preserve upstream references; do not claim independent authentication of the confirming person or event. |

## 9. Milestone 2.3 ratio-engine cases

The standalone ratio engine accepts `financial-facts-prepared.v1`, emits all five ratio entries in `financial-ratio-results.v1`, and independently checks compatibility. Executable cases are in `agensi-skill/tests/test_financial_ratios.py`; the following summary records the required behaviors and expected results.

| ID | Input / variation | Expected |
|---|---|---|
| RE-01 | Revenue `100,000`, COGS `60,000`, operating income `12,000`, net income `8,000`, current assets `150,000`, current liabilities `100,000`, total liabilities `600,000`, total assets `1,000,000`, aligned EUR contexts | All five entries present: gross margin `40`, operating margin `12`, net margin `8`, current ratio `1.5`, debt ratio fraction `0.6` / display `60.00`. |
| RE-02 | Operating income `−8,000`; net income `−12,000`; revenue `100,000` | Calculated margins `−8` and `−12`; negative losses are not sign-normalized or rejected. |
| RE-03 | Zero revenue, current liabilities, or total assets, one denominator at a time | The affected ratio is `not_calculated`, `zero_denominator`; no numeric value. |
| RE-04 | Each required concept absent, one at a time | Affected ratio is `insufficient_data`, `missing_input`; missing is never zero. |
| RE-05 | Null calculation amount with missing reported amount; malformed, non-finite, or JSON-numeric calculation amount | Missing amount is `insufficient_data`; malformed amount is `invalid_input`; no fabricated calculation value. |
| RE-06 | Entity or reporting-boundary mismatch | `needs_user_confirmation`; no fact is chosen or consolidated implicitly. |
| RE-07 | Currency mismatch | `needs_user_confirmation`, `currency_mismatch`; no conversion. |
| RE-08 | Different income-statement period or balance-sheet reporting date | `needs_user_confirmation`, `period_mismatch` or `reporting_date_mismatch`. |
| RE-09 | Different declared frameworks or different known versions | `needs_user_confirmation`, `framework_mismatch`. |
| RE-10 | Same declared framework, one known and one unknown version | `needs_user_confirmation`, `framework_version_unconfirmed`. |
| RE-11 | Same declared framework, both versions unknown, with user-confirmed mappings | May calculate if all other compatibility gates pass; no version is inferred. |
| RE-12 | Framework itself unknown | `needs_user_confirmation`, `framework_unknown`. |
| RE-13 | Proposed mapping or missing mapping confirmation | `needs_user_confirmation`, `mapping_unconfirmed`; candidate remains visible in provenance. |
| RE-14 | Multiple candidates for one required concept, whether duplicate rows or distinct sources | `needs_user_confirmation`, `conflicting_facts`; preserve all candidate references and do not select, sum, or average. |
| RE-15 | Duplicate fact identifiers | `invalid_input`; no affected ratio is calculated. |
| RE-16 | Negative COGS with the correct confirmed normalization | Use its positive `calculation_amount`; preserve negative reported/normalized values and sign-confirmation provenance. |
| RE-17 | Negative COGS without the required confirmation | `needs_user_confirmation`, `sign_confirmation_required`; do not reverse or take absolute value. |
| RE-18 | Negative revenue or unusual negative balance value without preserve-sign confirmation | `needs_user_confirmation`, `sign_confirmation_required`. |
| RE-19 | Confirmed negative revenue, liabilities, or assets | Calculate with the signed `calculation_amount`; disclose unusual interpretation. |
| RE-20 | Explicitly normalized facts with different confirmed scales | Use prepared `calculation_amount` values; preserve each reported amount and scale reference; no further scaling or aggregation. |
| RE-21 | `40.005` percent result rounded for display | Preserve `value="40.005"` and round display half-even to `"40.00"`; display value never feeds calculation. |
| RE-22 | Debt ratio `0.6` | Store `value="0.6"` as a fraction and `display_value="60.00"` as a percentage. |
| RE-23 | Repeating Decimal result | Use 34 significant digits and `ROUND_HALF_EVEN`; serialize as a plain decimal string. |
| RE-24 | Repeated execution of identical valid input | Produce byte-stable JSON values/order and the same five ratio entries. |
| RE-25 | Missing source references, malformed dates, contradictory statement temporal shape, unsupported schema, duplicate JSON keys, malformed JSON, non-finite constants, and oversized file | Return explicit `invalid_input` ratio results; do not echo unsafe source paths or raw financial values. |
| RE-26 | Valid output and invalid/blocked output | All five ratio IDs remain present; only calculated results have `value` and `display_value`; no JSON floating-point values appear. |
| RE-27 | Normalizer output example | Contains no ratio results; ratio calculation remains a separate component. |
| RE-28 | Normalized amount differs from reported amount multiplied by the confirmed scale, including zero and sign cases | `invalid_input`, `normalized_amount_mismatch`; retain supplied amounts unchanged and do not calculate from the recomputed value. Matching positive, negative operating-income, and confirmed negative-COGS values remain eligible under the normalizer's 34-digit `ROUND_HALF_EVEN` context. |
| RE-29 | Actual normalizer CLI output passed directly to the ratio engine | The prepared JSON remains unchanged and contains no ratios; available gross and operating margins calculate, while the three ratios missing required concepts return `insufficient_data`. Separately, the ratio-engine fixture calculates all five ratios. |

## 10. V2 acceptance scenarios A–Y

These scenarios use the implemented `financial-ratio-results.v2` contract and the corrected H8B.1/H8B.2 semantics. Unless a row says otherwise, inputs are valid prepared facts with explicit mapping and scale confirmations, and all values are synthetic. Group status depends only on that group's ratios; unresolved facts never change an arbitrary group's status.

| ID | Input / variation | Expected V2 behavior |
|---|---|---|
| A | One complete income-statement period; no balance-sheet facts | Emit one flow group with three calculated margins. `package_status=calculated`; absent stock families do not make it partial; exit `0`. |
| B | Two complete periods for the same entity, boundary, framework, currency, and unit, with different amounts | Emit two independently identified flow groups, three margins each; no ratio may use fact IDs from the other period. Both groups and package are calculated; exit `0`. |
| C | Three complete periods, supplied out of chronological order | Emit three separate groups in deterministic order; each ratio retains only its period's inputs. Reordering source facts does not change results or group IDs. |
| D | Overlapping or different-length flow intervals | Treat each exact `(period_start, period_end)` pair as a distinct group. Do not annualize, prorate, interpolate, or combine intervals. |
| E | Same period and financial values for two entities | Emit independent groups by entity; no cross-entity completion. |
| F | Same entity and period but different reporting boundaries | Emit independent groups by boundary; do not combine entity-only and consolidated facts. |
| G | Complete income-statement facts and complete balance-sheet facts | Emit flow and stock groups separately, with three margins and two point-in-time ratios respectively; no temporal-model substitution. |
| H | Two balance-sheet dates for the same entity and boundary | Emit separate stock groups for each exact `reporting_date`; do not combine dates. |
| I | Same period but different user-declared frameworks | Partition into separate groups; no cross-framework completion. |
| J | Same declared framework with different known versions, or one known and one null version | Partition by version; do not pair facts across groups. With a single group where both versions are null, calculation may proceed when all other gates and relevant confirmations pass; no version is inferred. |
| K | Earlier period has valid revenue, COGS, operating income, and net income. Later period has valid revenue, COGS, and operating income, but invalid net income. | Earlier ratio statuses are `[calculated, calculated, calculated]`; later statuses are `[calculated, calculated, invalid_input]`. Later gross inputs are `[revenue, COGS]`, operating inputs `[operating income, revenue]`, and net inputs `[net income, revenue]`, all from the later period. Earlier group is `calculated`; later group and package are `partial`; CLI exit `4`. Successful earlier results remain in stdout when preflight passes. |
| L | One complete group and one incomplete group | The complete group stays `calculated`; the incomplete group's status follows only its own ratios (for example, `partial` if any ratio calculates). Package status is `partial`; exit `3` absent invalidity. |
| M | Duplicate candidates for a required concept in the same context | Do not sum, average, or select a candidate. Affected ratios are `needs_user_confirmation / conflicting_facts`; group status is determined by its full set of ratio results. |
| N | Duplicate fact identifiers | Mark affected ratio results invalid and emit `invalid_fact`; do not silently deduplicate. CLI exit `4`. |
| O | `framework_metadata_status=unknown`, with framework and version null | Keep each ratio-relevant fact unresolved with `needs_user_confirmation / framework_unknown`; do not create an arbitrary group. Emit `unresolved_fact_context`; exit `3` absent invalidity. |
| P | `framework_metadata_status` is absent | Unresolved fact has `resolution_status=invalid_input`, reason codes including `invalid_input` and `missing_context`, and original source issue `missing_required_field`. Emit both `invalid_fact` and `unresolved_fact_context`; exit `4`. |
| Q | A successful group plus a separate fact with missing entity, boundary, or temporal context | Keep the successful group's status unchanged. Record the fact as unresolved with `insufficient_data / missing_context`; package is `partial`; exit `3` absent invalidity. |
| R | Complete group context but an unconfirmed/proposed mapping | Keep the fact in the identifiable group, but do not use the proposed mapping as confirmed. Affected ratios require confirmation; no arbitrary group status change; exit `3` absent invalidity. |
| S | Successful group plus a malformed/invalid-context fact whose identity cannot be established | Keep the successful group `calculated`; report the other fact as unresolved `invalid_input`, with both `invalid_fact` and `unresolved_fact_context`. Package is `partial`; exit `4`. |
| T | Prepared package contains an empty `facts` array | Reject as `invalid_package`; return `package_status=not_calculated` with no calculation groups; CLI exit `4`. |
| U | A group's denominator is zero and another group is valid | The affected ratio is `not_calculated / zero_denominator`; other ratios/groups remain isolated and calculable. Package status is `partial` if at least one ratio calculates; exit `3`. |
| V | A required concept exists only in incompatible contexts | Emit `incompatible_context_candidate` diagnostics with required `candidate_concept`, aggregation key `(affected_group_id, affected_ratio_id, candidate_concept)`, all sorted candidate IDs, and differing context dimensions. Do not use candidates to complete the ratio. |
| W | Same valid input supplied in different fact orders | Emit structurally identical deterministic output, canonical group IDs, and sorted group/diagnostic ordering. |
| X | Facts use different confirmed scale multipliers but normalize to base units; or a valid context contains an invalid amount | Scale multiplier does not split a group and is not reapplied; preserve each scale reference. An invalid amount remains isolated in its identifiable group and affects only its ratio, with package exit `4` if invalid. |
| Y | Input/fact/output size boundaries | Exactly 5 MiB of valid JSON passes the input-size gate; 5 MiB + 1 byte returns `input_too_large`/error and exit `4`. Exactly `MAX_FACTS` passes the fact-count gate; `MAX_FACTS + 1` returns `fact_limit_exceeded`/error and exit `4` (a patched limit may make the test efficient). The conservative output upper bound at exactly the configured limit passes; one byte over returns the fixed `output_too_large` envelope before ratio evaluation. Count serialized JSON as UTF-8 bytes including the final newline; never truncate diagnostics or candidate IDs. |

`package_status` and CLI exit are independent. If at least one ratio calculates and another is blocked, the package is `partial`; an invalid fact still makes the CLI exit `4`. If no ratio calculates, package status is `not_calculated` even when unresolved or invalid conditions exist. A successful group is retained for any non-zero exit when normal output preflight succeeds.

## 11. Review use

These are specification-level expected results for independent implementation tests. A future automated suite should encode each case, assert both status and value/reason, and verify source fact lineage. A passing arithmetic test does not validate account mappings or establish a universal interpretation.
