# SustainAI Finance — Initial Financial Analysis Specification

**Status:** V1 and V2 implementation-aligned specification; finance review remains applicable to policy and interpretation.
**Scope:** Five deterministic ratios only. This specification documents calculations but does not provide accounting, audit, investment, regulatory, or lending advice.

## 1. Purpose and boundaries

The initial financial engine calculates a named ratio only when its source facts, mappings, dimensions, and accounting context are adequate. A ratio is an analytical convention, not a financial-health verdict. The engine must expose its exact formula, inputs, period or reporting date, currency, mapping decisions, and limitations.

Supported ratios:

1. Gross profit margin
2. Operating profit margin
3. Net profit margin
4. Current ratio
5. Debt ratio

No other ratios, composite financial-health score, benchmark threshold, forecast, or LLM-generated calculation is in scope. Cash-flow facts may be stored by the data contract but are not used in these five formulas.

## 2. Evidence and calculation principles

- Keep each source statement fact immutable and traceable to file and row. A calculated value references fact IDs; it never replaces source data.
- A proposed account mapping is not a confirmed mapping. Require user confirmation before a proposed mapping can supply a ratio input.
- Blank, missing, zero, not applicable, and unable to assess are distinct. Never impute zero or invent a statement value.
- Do not combine entities, consolidation boundaries, currencies, unit scales, accounting bases, periods, or reporting dates without an explicit, recorded, user-confirmed basis. Monetary facts may use different declared scales only after explicit scale normalization to the same base currency unit.
- Preserve reported signs. Do not apply `abs()`, reverse an expense sign, or reclassify an account silently.
- A valid negative operating or net income and resulting negative margin is a result, not an error. Negative revenue, COGS with an unconfirmed expense sign convention, current assets, current liabilities, total liabilities, or total assets require user confirmation. Do not use absolute values or silently reverse signs.
- Preserve `reported_amount` unchanged. Normalize compatible monetary inputs with the explicit, user-confirmed `scale_multiplier`, retaining the transformation provenance.
- Prepare facts through the standalone normalizer before ratio analysis. Preparation does not establish ratio eligibility; the ratio engine independently checks compatibility and all formula gates.
- In V2, calculate flow ratios within exact income-statement period groups and stock ratios within exact balance-sheet date groups. Grouping isolates results; it does not change the five formulas.
- Do not annualize, prorate, interpolate, aggregate duplicate facts, choose an arbitrary candidate, pair facts across contexts, or treat a missing value as zero.
- Use deterministic decimal arithmetic, precision, rounding, serialization, and display rules defined in §4.2. Display rounding must never feed a calculation.
- Every result is reproducible from the confirmed fact IDs, formula version, and any approved normalization.

## 3. Ratio definitions

The formulas below are conventional product definitions. IFRS does **not** mandate these five ratio formulas. Alternative definitions exist; the product must show the selected formula rather than imply universal comparability.

| Ratio | Canonical formula | Required concepts and statement type | Output unit |
|---|---|---|---|
| Gross profit margin | `(revenue − cost_of_goods_sold) / revenue × 100` | `revenue` and `cost_of_goods_sold`; income statement | Percent |
| Operating profit margin | `operating_income / revenue × 100` | `operating_income` and `revenue`; income statement | Percent |
| Net profit margin | `net_income / revenue × 100` | `net_income` and `revenue`; income statement | Percent |
| Current ratio | `current_assets / current_liabilities` | `current_assets` and `current_liabilities`; balance sheet at one reporting date | Dimensionless multiple, displayed as `x` |
| Debt ratio | `total_liabilities / total_assets` | `total_liabilities` and `total_assets`; balance sheet at one reporting date | Dimensionless ratio; may be displayed as a percentage (`ratio × 100`) |

### 3.1 Gross profit margin

- **Interpretation:** Share of the specified period's revenue remaining after the mapped cost of goods sold (COGS), before operating and other expenses.
- **Convention:** The formula expects revenue and COGS in the same currency and common base currency unit. Their original scales may differ if each has an explicit, user-confirmed scale multiplier and traceable normalization. COGS must be a positive expense magnitude. Preserve reported values; an unconfirmed negative COGS or negative revenue requires confirmation. A confirmed negative COGS expense convention may use an explicit, traceable sign normalization; revenue is never silently reversed.
- **Limitations:** “COGS,” cost of sales, and direct costs can differ by entity and accounting policy. The formula does not determine which costs belong in COGS, account for seasonality, or establish profitability quality. A negative margin is valid when confirmed COGS exceeds revenue.
- **Eligibility:** Both concepts must be uniquely mapped and confirmed, monetary dimensions must be compatible after scale normalization, and both facts must cover the same entity, boundary, compatible user-declared accounting framework/basis, and exact reporting interval. Scale must be known and confirmed. Revenue must be non-zero; zero revenue is `not_calculated`. Negative revenue requires user confirmation and, if confirmed as a valid reported value, is used with its sign unchanged.

### 3.2 Operating profit margin

- **Interpretation:** Operating income as a share of revenue for the same reporting interval.
- **Convention:** `operating_income` means the entity's reported operating profit/loss or an explicitly user-confirmed equivalent. Do not reconstruct it by guessing which expense or income lines are operating.
- **Limitations:** Operating profit presentation and subtotals vary by framework and period. Negative operating income is allowed and produces a negative margin when revenue is a valid positive denominator.
- **Eligibility:** Confirmed `operating_income` and `revenue` facts must have the same entity, boundary, compatible user-declared framework/basis, currency, normalized base unit, and exact reporting interval. Scale must be known and confirmed. Revenue must be non-zero; zero revenue is `not_calculated`. Negative revenue requires user confirmation and, if confirmed as valid, is used with its sign unchanged. Ambiguous labels such as “operating result” require confirmation.

### 3.3 Net profit margin

- **Interpretation:** Reported net income/loss as a share of revenue for the same reporting interval.
- **Convention:** Use the reported net income concept without substituting operating income, cash flow, or a derived profit subtotal.
- **Limitations:** One-off items, tax, financing, and accounting policy can affect comparisons. The ratio does not explain causes. Negative net income is valid and produces a negative margin when revenue is a valid positive denominator.
- **Eligibility:** Confirmed `net_income` and `revenue` facts must have the same entity, boundary, compatible user-declared framework/basis, currency, normalized base unit, and exact reporting interval. Scale must be known and confirmed. Revenue must be non-zero; zero revenue is `not_calculated`. Negative revenue requires user confirmation and, if confirmed as valid, is used with its sign unchanged.

### 3.4 Current ratio

- **Interpretation:** Reported current assets relative to reported current liabilities at a point in time. A result below `1x` means current liabilities exceed current assets in the selected statements; it is not, on its own, a conclusion about solvency or liquidity.
- **Convention:** Use statement-classified totals. Do not infer current/non-current classification from account names or rebuild the totals from unconfirmed account mappings.
- **Limitations:** Liquidity, timing, asset quality, operating cycles, restrictions, and liability settlement patterns are not represented by this ratio. Classification is framework- and entity-dependent.
- **Eligibility:** Confirmed `current_assets` and `current_liabilities` facts must match entity, boundary, compatible user-declared framework/basis, currency, normalized base unit, and reporting date. Scale must be known and confirmed. Zero current liabilities is `not_calculated`; negative current assets or liabilities require confirmation and, if confirmed as valid, are used with their signs unchanged.

### 3.5 Debt ratio

- **Interpretation:** Total liabilities relative to total assets at a point in time. For example, `0.60` is also `60%` of assets financed by liabilities under this definition.
- **Convention:** “Debt ratio” in this product means `total_liabilities / total_assets`; it does not mean interest-bearing debt divided by assets. Do not map a field named only “debt” to total liabilities without confirmation.
- **Limitations:** This measure does not distinguish interest-bearing debt from trade payables or other liabilities and does not establish repayment capacity. A zero asset denominator is undefined. Negative or unusual liability/asset totals require sign and source review and may make the result's interpretation unusual.
- **Eligibility:** Confirmed `total_liabilities` and `total_assets` facts must match entity, boundary, compatible user-declared framework/basis, currency, normalized base unit, and reporting date. Scale must be known and confirmed. Zero total assets is `not_calculated`. Negative `total_liabilities` or `total_assets` requires user confirmation; if confirmed as valid, calculate using the reported signs unchanged. Never apply absolute values.

## 4. Input eligibility and result statuses

Apply the following gates before calculating:

1. Parse and validate the source values without changing them.
2. Resolve a unique canonical concept for each required input. `user_confirmed` mappings are eligible; `proposed`, `unmapped`, `rejected`, or conflicting mappings are not.
3. Select exactly one compatible fact (or an explicitly approved aggregation) for each required concept.
4. Check statement type, entity, boundary, compatible framework/basis metadata, reporting interval/date, currency, explicitly confirmed scale, and sign convention. Normalize different declared monetary scales into the common base unit before calculation; never infer or silently convert currency.
5. Calculate only after all gates pass and the denominator is non-zero.

| Status | Meaning |
|---|---|
| `calculated` | Every required fact and context is present, valid, aligned, and confirmed; a finite result was produced. |
| `insufficient_data` | One or more required facts or dimensions are absent. Missing is not zero. |
| `needs_user_confirmation` | A mapping, sign convention, framework/basis compatibility, currency/scale treatment, period/date selection, duplicate mapping, or conflicting source value is unresolved. |
| `not_calculated` | The ratio was not requested or the formula is undefined for the supplied valid inputs, such as a zero denominator. Include a reason. |
| `invalid_input` | A required source value or structural dimension is invalid, such as a non-finite amount, impossible date range, or invalid scale. Include the affected fact/field. |

Do not silently select one status from conflicting sources. A report may include other eligible ratios while one ratio is blocked; report each ratio's status independently.

### 4.1 Common rules

- **Same entity and boundary:** All inputs for one ratio must refer to the same entity and consolidation boundary. Do not combine parent and subsidiary facts implicitly.
- **Flow period alignment:** The three margins use income-statement flows with identical `period_start` and `period_end`. Partial periods are allowed only as the stated period; never annualize or prorate silently.
- **Point-in-time alignment:** Current and debt ratios use balance-sheet facts measured at the same `reporting_date`. Do not pair a closing balance with another date.
- **Currency:** Numerator and denominator must use the same currency code. A mismatch yields `needs_user_confirmation`; do not convert currencies. Any future FX conversion must be a separately sourced, dated, user-confirmed transformation.
- **Scale:** Preserve `reported_amount` unchanged. Apply only an explicit, user-confirmed `scale_multiplier` to derive a normalized amount in base currency units, and retain the multiplier, confirmation, source, and normalized result as provenance. Different original scales are compatible when they normalize to the same base unit and currency. Unknown or ambiguous scale yields `needs_user_confirmation`; never infer scale from magnitude, file name, or formatting.
- **Framework metadata:** `accounting_framework` identifies the framework or accounting basis declared by the user (for example, IFRS, IFRS for SMEs, or a named local framework). The contract remains framework-neutral and does not validate complete standards compliance. Inputs to one ratio must have the same declared framework/basis. Known framework versions must match. One known version and one unknown version always requires confirmation. If both versions are unknown, calculation may proceed only when the missing version does not affect the relevant mapping or classification; otherwise require confirmation. Represent unknown framework/version metadata explicitly and never infer it.
- **Duplicate concepts:** If multiple facts map to one required concept, do not sum or choose the latest automatically. Require an explicit aggregation or source-selection rule and retain every source reference.
- **Conflicting values:** Different values for the same entity, statement, concept, period/date, boundary, basis, currency, or scale require reconciliation by the user. Do not choose one silently.
- **Negative values:** Do not clamp, take absolute values, or assume a sign reversal. Negative operating income, net income, and resulting margins are calculable when the source mapping and sign convention are confirmed. Negative revenue, COGS with an unconfirmed expense sign, current assets, current liabilities, total liabilities, or total assets yield `needs_user_confirmation`. Once confirmed as valid, preserve the signed value; only COGS may require an explicit sign normalization to the formula's positive expense-magnitude convention, with provenance.
- **Zero denominator:** Return `not_calculated` with `reason: "zero_denominator"`. Do not return zero, infinity, or a success-shaped empty number.

### 4.2 Deterministic calculation precision

- Parse amounts and scale multipliers as base-10 decimals; do not use binary floating-point arithmetic.
- Use a decimal context with **34 significant digits** and **round-half-to-even** (`ROUND_HALF_EVEN`) for scale normalization and formula operations. During standalone fact preparation, trap `Inexact` and reject scale normalization that would discard non-zero significant digits; exact operations that discard only insignificant trailing zeros remain valid. Ratio formula operations retain the configured 34-digit context and rounding behavior. This is the fixed internal precision for the initial engine.
- `value` in the output contract is the full computed decimal result at that internal precision, serialized as a plain decimal string without exponent notation or insignificant trailing zeros; serialize negative zero as `"0"`.
- `display_value` is a separate presentation value rounded with the same half-even mode to two decimal places. For debt ratio, `value` retains the decimal fraction (for example, `"0.6"`), and `display_value` is `value × 100` rounded to two decimal places (for example, `"60.00"`). For the other four ratios, `display_value` is the calculated value rounded to two decimal places. Use a display-rounding context with enough precision for the full integer part plus two fractional places (at least 36 significant digits); display margins in percent, current ratio in multiples, and debt ratio as a percentage. `display_unit` identifies that presentation unit.
- Never use `display_value` as a calculation input. Keep the 34-significant-digit `value` for downstream deterministic processing and source-linked reporting.
- For any denominator equal to zero after normalization, do not divide; return `not_calculated` with `reason.code = "zero_denominator"`. A negative denominator is not treated as zero and must pass the sign-confirmation rules.

### 4.2.1 Prepared financial facts

The standalone normalizer accepts `financial-facts.v1` and returns `financial-facts-prepared.v1`. Its root object contains `schema_version`, `input_schema_version`, `preparation_status`, `facts`, and `package_issues`. Every fact retains all original fields and metadata, including source, entity, reporting context, mapping, currency, scale, and sign confirmations, and adds:

| Field | Type | Meaning |
|---|---|---|
| `reported_amount` | Decimal string or null | Exact copy of the input source value, including original formatting and sign; null when absent. Never overwritten. Input strings are limited to 128 characters; JSON numeric values are rejected. |
| `normalized_amount` | Decimal string or null | `reported_amount × scale_multiplier` after the positive, fact-level multiplier and its source/reference are present and confirmed. |
| `sign_normalization` | Object or null | Null unless negative COGS is explicitly confirmed for normalization; then `{ "factor": "-1", "confirmation_reference": string }`. The original `sign_confirmation` remains preserved on the fact. |
| `calculation_amount` | Decimal string or null | `normalized_amount` after only an explicitly authorized COGS sign transformation; otherwise its unchanged signed value. Null while required amount, scale, mapping, or sign confirmation is unresolved. |
| `preparation_status` | String enum | `prepared`, `needs_user_confirmation`, or `invalid_input`. |
| `issues` | Array of objects | Each issue contains `code`, `severity` (`error` or `confirmation_required`), and `field`. Issues do not echo raw financial values. |

Amounts are parsed as base-10 `Decimal`, multiplied in a 34-significant-digit context with `ROUND_HALF_EVEN`, and serialized as plain decimal strings with no exponent or insignificant trailing zeroes. The normalizer rejects inexact multiplication caused by the precision limit with `decimal_precision_exceeded`; mathematically exact operations remain acceptable, including operations that signal `Rounded` only because insignificant trailing zeros are discarded. Underflow, overflow, and other Decimal arithmetic failures remain `decimal_arithmetic_error`. Derived negative zero is `"0"`. Display rounding is not used in preparation. Preserve reported amounts even when normalization cannot proceed; missing amounts never become zero.

The `financial-facts.v1` input contract requires `reported_amount` and `scale_multiplier` to be strings of at most 128 characters. The decimal grammar is `[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?` (ASCII digits): optional leading sign, integer or decimal forms including `.5` and `1.`, leading integer zeros, trailing fractional zeros, and scientific notation. Whitespace is not trimmed. Malformed syntax, wrong types, non-finite strings, and JSON numeric values in either field use `invalid_decimal`. A well-formed zero or negative multiplier uses `invalid_scale_multiplier`; missing amount and scale values retain their missing/confirmation-required semantics. Bare JSON `NaN`, `Infinity`, and `-Infinity` use `nonstandard_json_constant`; duplicate keys use `duplicate_json_key`.

The normalizer parses JSON integer, decimal, and exponent tokens without converting them to binary floats. Numeric values in unknown fact properties are rejected with `unsupported_fact_json_number`, because fact properties are retained in the prepared output. Numeric values in known non-decimal fields continue through their existing field validation and are emitted as null in the invalid report. Invalid numeric amount and multiplier fields are emitted as null. Unknown root properties remain warning-and-ignore (`unknown_root_field`); their values are not retained.

The validator's `valid` status confirms the input contract, required fields, types, decimal strings, mappings, confirmations, and temporal rules. It does not calculate normalized amounts or guarantee that normalization will succeed. The normalizer may reject an otherwise valid input for inexact arithmetic (`decimal_precision_exceeded`), Decimal arithmetic failure (`decimal_arithmetic_error`), or a derived amount whose canonical plain-decimal representation exceeds 256 characters (`derived_amount_too_large`). Input validity and normalization representability are separate checks; the normalizer alone enforces the 34-digit arithmetic and 256-character derived-output limit.

Derived plain-decimal strings are projected before formatting and rejected if longer than 256 characters. The normalizer accepts at most 5 MiB and 100,000 facts and limits its serialized output to 10 MiB. It rejects malformed dates/statement structure, invalid metadata, duplicate fact IDs, and duplicate canonical contexts. It has no dependencies beyond Python's standard library.

Scale, mapping, and sign confirmation references are upstream assertions. The normalizer preserves the references and does not authenticate the actor or event behind them. It never infers scale or currency, converts currencies, uses `abs()`, or silently reverses signs. Negative COGS keeps its negative `normalized_amount` and receives a positive `calculation_amount` only with `normalize_cogs_to_positive_expense_magnitude`. Negative revenue and unusual negative balance values require `preserve_reported_sign` and retain their sign; negative operating and net income remain losses without sign normalization.

Fact status is `invalid_input` when any validation error exists, otherwise `needs_user_confirmation` when any required confirmation is unresolved, otherwise `prepared`. Root status precedence is `invalid_input` (any invalid fact or package error), `needs_user_confirmation` (any fact needs confirmation), `prepared_with_warnings` (otherwise valid input has a warning), then `prepared`. A `prepared` fact is only amount-transformation complete; it is not automatically eligible for a ratio. The ratio engine independently checks cross-fact entity, boundary, framework/version, period/date, currency, mapping, scale, sign, and duplicate compatibility.

Preparation performs no ratio calculation, cross-fact aggregation, emissions calculation, scoring, benchmarking, or recommendation generation. Run the standalone component with:

```text
python3 scripts/normalize_financial_facts.py examples/financial_facts_normalization_input.json
```

The versioned input/output examples are [the normalization input](../../agensi-skill/examples/financial_facts_normalization_input.json) and [the prepared output](../../agensi-skill/examples/financial_facts_normalization_output.json).

### 4.3 Versioned ratio-result contracts

#### V1: `financial-ratio-results.v1`

The V1 calculation component returns one JSON object containing exactly two root fields: `schema_version` and `ratios`. `schema_version` is the non-null string `"financial-ratio-results.v1"`. `ratios` is an array containing exactly one item for each of the five supported `ratio_id` values, in this order: `gross_profit_margin`, `operating_profit_margin`, `net_profit_margin`, `current_ratio`, `debt_ratio`. Do not omit a blocked or unrequested ratio; represent its status in its item. No other ratio IDs are allowed in this version. V1 remains the default CLI output and its package-wide candidate selection and conflict behavior are unchanged.

Every ratio item contains all fields below. The type and null rules are normative:

| Field | Type | Required / nullable rules |
|---|---|---|
| `ratio_id` | String enum | Required, non-null; one of the five IDs above. |
| `ratio_name` | String | Required, non-null; human-readable name corresponding to `ratio_id`. |
| `status` | String enum | Required, non-null; `calculated`, `insufficient_data`, `needs_user_confirmation`, `not_calculated`, or `invalid_input`. |
| `value` | Decimal string or null | Required; non-null only for `calculated`. Uses the 34-significant-digit serialization rule. |
| `display_value` | Decimal string or null | Required; non-null only for `calculated`; rounded to two decimal places, without a unit suffix. For debt ratio only, multiply the fractional `value` by 100 before rounding. |
| `unit` | String enum | Required, non-null; `percent` for the three margins, `multiple` for current ratio, `ratio` for debt ratio. |
| `display_unit` | String enum | Required, non-null; `%` for margins and debt ratio, `x` for current ratio. |
| `formula` | String | Required, non-null; the exact versioned product formula using canonical concept IDs. |
| `formula_version` | String | Required, non-null; respectively `gross_profit_margin.v1`, `operating_profit_margin.v1`, `net_profit_margin.v1`, `current_ratio.v1`, or `debt_ratio.v1`. |
| `entity_id` | String or null | Required; populated only when one entity is unambiguous. |
| `reporting_boundary` | String or null | Required; populated only when one boundary is unambiguous. |
| `accounting_framework` | String or null | Required; user-declared framework/basis, or null when explicitly unknown or incompatible. |
| `framework_metadata_status` | String enum | Required, non-null; `user_declared`, `unknown`, or `incompatible`. Use `incompatible` when evaluated facts have differing declared frameworks/bases or versions. Do not infer a value. |
| `framework_version` | String or null | Required; common declared version when all evaluated facts match; null when unknown or not common. |
| `period_start` | ISO date string or null | Required; used by flow ratios. Null for balance ratios; null for flow ratios if no single interval is established. |
| `period_end` | ISO date string or null | Required; used by flow ratios. Null for balance ratios; null for flow ratios if no single interval is established. |
| `reporting_date` | ISO date string or null | Required; used by balance ratios. Null for flow ratios; null for balance ratios if no single date is established. |
| `currency_code` | String or null | Required; common declared currency for evaluated input facts, or null if missing/inconsistent. It identifies input currency, not the ratio's `unit`. |
| `input_fact_ids` | Array of strings | Required, non-null; IDs of all supplied facts evaluated for this ratio, including unresolved candidates. Empty if none. Deterministic order: formula operand order, then fact ID lexicographically within an operand. |
| `source_references` | Array of objects | Required, non-null; one per evaluated fact, empty if none, in the same order as `input_fact_ids`. Each object has `fact_id` (string), `source_file_reference` (string), `source_row_reference` (string), `reported_amount` (decimal string or null), `currency_code` (string or null), `accounting_framework` (string or null), `framework_metadata_status` (`user_declared` or `unknown`), `framework_version` (string or null), `scale_source` (string or null), `scale_multiplier` (decimal string or null), `scale_confirmation_reference` (string or null), `sign_confirmation_reference` (string or null), `normalized_amount` (decimal string or null), `sign_normalization` (object or null), and `calculation_amount` (decimal string or null). Preserve the source fact's sign-confirmation reference when present. Normalized/calculation amounts are null until the required scale and any sign treatment are confirmed. |
| `reason` | Object or null | Required; null for `calculated`. Otherwise required object `{ "code": string, "message": string }`. `code` is a stable string from the reason-code list below. |
| `limitations` | Array of strings | Required, non-null; ratio-specific caveats applicable to this result; empty array is allowed. |

`normalized_amount` in `source_references` is the reported amount multiplied by its confirmed scale multiplier, using the specified decimal context; it preserves currency and does not perform FX conversion. Ratio formulas use `calculation_amount`. It equals `normalized_amount` unless an explicitly confirmed sign normalization is needed; then it records the adjusted value. `sign_normalization` is null when no adjustment was made, or an object `{ "factor": "-1", "confirmation_reference": string, "reason": string }` when a confirmed negative COGS expense is converted to the formula's positive expense magnitude. No other automatic sign transform is allowed. This output lineage records transformations alongside the original amount and source row.

**Status-specific rules:**

- `calculated`: `value` and `display_value` are decimal strings; `reason` is null; all required inputs, dimensions, mappings, framework/basis metadata, currencies, scales, and signs are eligible and aligned.
- `insufficient_data`, `needs_user_confirmation`, `not_calculated`, and `invalid_input`: `value` and `display_value` are null; `reason` is a non-null object. Preserve any known entity, period/date, currency, candidate fact IDs, and source references without implying calculation eligibility.
- `not_calculated` uses `reason.code = "zero_denominator"` for a valid zero denominator, or `"not_requested"` when the ratio was intentionally not requested. Zero denominator never produces numeric zero, infinity, or NaN.
- `needs_user_confirmation` is used for ambiguous/unconfirmed mapping, scale, framework/basis compatibility, currency treatment, or unusual sign. Do not calculate a provisional number.
- `insufficient_data` is used when required facts or context are absent; it does not mean zero. Use `missing_input` or `missing_context`.
- `needs_user_confirmation` uses the applicable reason code for unresolved mapping, currency, scale, framework/basis/version, period/date, sign, or conflicting facts.
- `invalid_input` is reserved for malformed values or structurally invalid facts (for example, non-decimal amount, invalid scale value, or contradictory temporal shape), not unusual but potentially valid negative values. Use `invalid_input`, `invalid_temporal_shape`, or `invalid_scale`.

Stable `reason.code` values are `not_requested`, `zero_denominator`, `missing_input`, `missing_context`, `mapping_unconfirmed`, `currency_mismatch`, `scale_ambiguous`, `framework_unknown`, `framework_mismatch`, `framework_version_unconfirmed`, `period_mismatch`, `reporting_date_mismatch`, `sign_confirmation_required`, `conflicting_facts`, `normalized_amount_mismatch`, `invalid_input`, `invalid_temporal_shape`, `invalid_scale`, and `other`. Use codes with the status semantics above; do not use `invalid_input` for an unusual sign or unconfirmed interpretation.

Example calculated V1 item (the actual `ratios` array always contains all five items):

```json
{
  "ratio_id": "gross_profit_margin",
  "ratio_name": "Gross Profit Margin",
  "status": "calculated",
  "value": "40",
  "display_value": "40.00",
  "unit": "percent",
  "display_unit": "%",
  "formula": "(revenue - cost_of_goods_sold) / revenue * 100",
  "formula_version": "gross_profit_margin.v1",
  "entity_id": "demo-co",
  "reporting_boundary": "demo-co-only",
  "accounting_framework": "IFRS for SMEs",
  "framework_metadata_status": "user_declared",
  "framework_version": null,
  "period_start": "2026-01-01",
  "period_end": "2026-03-31",
  "reporting_date": null,
  "currency_code": "EUR",
  "input_fact_ids": ["fact-revenue", "fact-cogs"],
  "source_references": [
    {
      "fact_id": "fact-revenue",
      "source_file_reference": "upload-001/statement.csv",
      "source_row_reference": "record-2",
      "reported_amount": "100000",
      "currency_code": "EUR",
      "accounting_framework": "IFRS for SMEs",
      "framework_metadata_status": "user_declared",
      "framework_version": null,
      "scale_source": "Statement header declares base currency units",
      "scale_multiplier": "1",
      "scale_confirmation_reference": "scale-confirmation-002",
      "sign_confirmation_reference": null,
      "normalized_amount": "100000",
      "sign_normalization": null,
      "calculation_amount": "100000"
    },
    {
      "fact_id": "fact-cogs",
      "source_file_reference": "upload-001/statement.csv",
      "source_row_reference": "record-3",
      "reported_amount": "60000",
      "currency_code": "EUR",
      "accounting_framework": "IFRS for SMEs",
      "framework_metadata_status": "user_declared",
      "framework_version": null,
      "scale_source": "Statement header declares base currency units",
      "scale_multiplier": "1",
      "scale_confirmation_reference": "scale-confirmation-003",
      "sign_confirmation_reference": null,
      "normalized_amount": "60000",
      "sign_normalization": null,
      "calculation_amount": "60000"
    }
  ],
  "reason": null,
  "limitations": ["COGS classification is entity-specific."]
}
```

#### V2: `financial-ratio-results.v2`

V2 is selected only with `--output-version v2`; it consumes the same `financial-facts-prepared.v1` input. It groups facts before ratio evaluation and does not change any ratio formula. Its root object has exactly these required, non-null fields:

| Field | Type | Values and semantics |
|---|---|---|
| `schema_version` | String constant | `"financial-ratio-results.v2"`. |
| `package_status` | String enum | `calculated`, `partial`, or `not_calculated`, using the precedence below. |
| `coverage` | Object | Required counts described below. |
| `calculation_groups` | Array of objects | Zero or more identified flow/stock groups. Each group contains only ratios for its family. |
| `unresolved_facts` | Array of objects | Ratio-relevant facts that cannot be safely assigned to a calculation group. Empty is valid. These records never expose monetary amounts. |
| `package_diagnostics` | Array of objects | Sorted, deterministic package-level diagnostics. Empty is valid. |

`calculation_groups` objects have these fields:

| Field | Type | Values and semantics |
|---|---|---|
| `group_id` | String | Deterministic `flow_` or `stock_` identifier defined below. |
| `family` | String enum | `income_statement` (flow) or `balance_sheet` (stock). |
| `status` | String enum | `calculated`, `partial`, or `not_calculated`; derived exclusively from the group's ratio statuses. |
| `context` | Object | The eleven fields and nullability defined below. |
| `ratios` | Array of objects | Exactly three ordered margin results for a flow group, or exactly two ordered balance-sheet results for a stock group. Each ratio object uses the V1 ratio-item fields and types in the preceding table. |

`context` requires `entity_id`, `reporting_boundary`, `statement_type`, `period_start`, `period_end`, `reporting_date`, `accounting_framework`, `framework_metadata_status`, `framework_version`, `currency_code`, and `unit`. In a group, entity, boundary, statement type, framework, `framework_metadata_status`, currency, and unit are non-null strings. `framework_version` is a string or null. Flow groups have ISO date strings for `period_start` and `period_end` and null `reporting_date`; stock groups have null period fields and an ISO date string for `reporting_date`. Grouped facts use `framework_metadata_status=user_declared` and `unit=currency`.

The flow group key is the following ordered canonical tuple:

```text
(
  family,
  entity_id,
  reporting_boundary,
  statement_type,
  period_start,
  period_end,
  reporting_date,
  accounting_framework,
  framework_metadata_status,
  framework_version,
  currency_code,
  unit
)
```

For flow, `family` and `statement_type` are both `income_statement`; `reporting_date` is null. For stock, `family` and `statement_type` are both `balance_sheet`; both period values are null and `reporting_date` is populated. The `context` object omits only the leading `family` element because `family` is a separate group field. `scale_multiplier` is not a grouping dimension: the normalizer has produced base-unit amounts, and each ratio source reference retains the fact-level scale provenance.

The group ID is computed by serializing this tuple as compact JSON with `ensure_ascii=True` and `separators=(",", ":")`, encoding the resulting string as UTF-8, and taking its SHA-256 hexadecimal digest. Prefix the digest with `flow_` for income-statement groups or `stock_` for balance-sheet groups. The group ordering is deterministic. Different periods, reporting dates, entities, boundaries, frameworks, currencies, and units are never combined to complete a ratio. There is no implicit FX conversion, annualization, proration, interpolation, duplicate aggregation, arbitrary fact selection, or missing-as-zero behavior.

Each group's ratio objects have the same fields, types, formula strings, formula versions, statuses, reason objects, and limitations as V1. Only the family-specific ratio IDs are emitted: flow groups contain `gross_profit_margin`, `operating_profit_margin`, and `net_profit_margin`; stock groups contain `current_ratio` and `debt_ratio`. `input_fact_ids` and parallel `source_references` include that group's candidate facts in formula-operand order, then fact-ID order within each operand. They do not draw inputs from another group. Ratio statuses remain `calculated`, `insufficient_data`, `needs_user_confirmation`, `not_calculated`, or `invalid_input`; only `calculated` has non-null decimal-string `value` and `display_value`. A valid zero denominator is `not_calculated` with `zero_denominator`. Formula definitions and limitations remain those in §3.

Group status is `calculated` when every ratio in that group is calculated, `partial` when at least one calculates and another does not, and `not_calculated` when none calculate. Unresolved facts do not affect any group status. Package status is:

- `not_calculated` when zero emitted ratio results have status `calculated`, regardless of invalid or unresolved conditions.
- `partial` when at least one ratio is calculated but another is blocked, or an invalid/unresolved condition exists elsewhere.
- `calculated` when at least one ratio is emitted, every emitted ratio is calculated, and no invalid or unresolved conditions exist.

Therefore, `calculated` means all emitted ratio results calculated; it does not assert that both flow and stock families were present. For example, a package with all three flow margins calculated and no balance-sheet groups has `package_status=calculated`.

`coverage` has exactly these fields:

| Field | Type | Meaning |
|---|---|---|
| `income_statement` | Object | Contains non-negative integer `group_count` and `unresolved_fact_count`. |
| `balance_sheet` | Object | Contains non-negative integer `group_count` and `unresolved_fact_count`. |
| `unclassified_unresolved_fact_count` | Non-negative integer | Unresolved facts whose family cannot be identified. |

Each group count reconciles with the corresponding family in `calculation_groups`. Family unresolved counts plus the unclassified count reconcile with `unresolved_facts`. Coverage counts presence, not successful calculation or completeness.

Every `unresolved_facts` item has the following required fields:

| Field | Type | Nullability and semantics |
|---|---|---|
| `fact_id` | String or null | Null only when the fact ID is absent or invalid. |
| `concept` | String or null | Canonical/proposed ratio concept when identifiable; otherwise null. |
| `family` | String or null | `income_statement`, `balance_sheet`, or null when no family can be established. |
| `resolution_status` | String enum | `insufficient_data`, `needs_user_confirmation`, or `invalid_input`, using invalid > confirmation > insufficient precedence. |
| `reason_codes` | Array of strings | Required, non-null, sorted and unique; ratio-engine reason codes only. Empty is valid. |
| `source_issue_codes` | Array of strings | Required, non-null, sorted and unique; original normalizer issue codes only. Empty is valid. Do not merge this code system with `reason_codes`. |
| `unresolved_dimensions` | Array of strings | Required, non-null, sorted and unique; names of dimensions or mapping fields preventing safe grouping. Empty is valid. |
| `context` | Object | The eleven context fields listed above, each a string or null. Invalid values are represented as null. |
| `source_reference` | Object | Required; `source_file_reference` and `source_row_reference` are each string or null. Missing/invalid references are JSON null, not empty strings. |

Unresolved-fact objects do not include reported, normalized, or calculation amounts. Missing or malformed context is kept as an unresolved fact instead of being assigned to a plausible group. Valid explicit `framework_metadata_status=unknown` with null framework/version fields is confirmation-required; a missing status is invalid. A fact with a complete identifiable context but an invalid amount remains in its group, where its affected ratio is `invalid_input`.

Every `package_diagnostics` item has these required fields:

| Field | Type | Nullability and semantics |
|---|---|---|
| `code` | String | Diagnostic code. V2 defines `invalid_package`, `input_too_large`, `fact_limit_exceeded`, `output_too_large`, `invalid_fact`, `unresolved_fact_context`, and `incompatible_context_candidate`; normalizer package warning codes may also appear. |
| `severity` | String enum | `error` or `warning`. |
| `affected_group_id` | String or null | Present for an identifiable affected group; otherwise null. |
| `affected_ratio_id` | String or null | One of the five ratio IDs when a single ratio is affected; otherwise null. |
| `candidate_concept` | String or null | Required; string for a concept-specific cross-context diagnostic, null when no missing concept is involved. |
| `affected_fact_ids` | Array of strings | Required, non-null, sorted and unique; empty is valid. |
| `candidate_fact_ids` | Array of strings | Required, non-null, sorted and unique; empty is valid. |
| `context_dimensions` | Array of strings | Required, non-null, sorted and unique; empty is valid. |
| `message` | String | Required, non-null explanatory text. |

Cross-context diagnostics aggregate on `(affected_group_id, affected_ratio_id, candidate_concept)` and preserve all sorted candidate IDs and differing context dimensions when output fits. They explain why a missing concept was not filled from another group; they do not change ratio status or establish that a candidate is a valid counterpart. Invalid facts with identifiable context receive group/ratio diagnostics; facts that cannot be grouped receive unresolved-context diagnostics and remain outside all groups. Missing framework status can produce both `invalid_fact` and `unresolved_fact_context`; valid explicit unknown metadata with null framework/version fields produces unresolved context without being labelled invalid.

A concept-specific diagnostic excerpt from an actual V2 engine response has the same required fields as every other diagnostic:

```json
{
  "code": "incompatible_context_candidate",
  "severity": "warning",
  "affected_group_id": "flow_5fccc224f55cc5f8e1d6f56a428983279cebcd336d1fe060bc12a0648c9a12c8",
  "affected_ratio_id": "gross_profit_margin",
  "candidate_concept": "cost_of_goods_sold",
  "affected_fact_ids": ["2025-revenue"],
  "candidate_fact_ids": ["2026-cost-of-goods-sold"],
  "context_dimensions": ["period_end", "period_start"],
  "message": "A candidate fact for a missing ratio concept exists in a different context; it was not combined."
}
```

For diagnostics not tied to a missing concept, `candidate_concept` is `null`; it remains required and participates in the diagnostic aggregation key.

V2 accepts a non-empty facts array of at most 100,000 objects. Empty facts, malformed structure, unsupported input schema, and package-level errors are `invalid_package`. Fact-level invalidity is retained and isolated when its context is identifiable. The input file limit is 5 MiB. Output is limited to 10 MiB of UTF-8 serialized JSON including its final newline; each ratio result string is limited to 256 characters.

Before ratio arithmetic, the engine creates group ratio skeletons and all known identifiers, references, unresolved facts, diagnostics, and coverage. It computes a conservative report by setting each group and package status to the longest enum value (`not_calculated`), each ratio status to `needs_user_confirmation`, each possible ratio `value` and `display_value` to 256 characters, each possible reason code/message to 256 characters, and including the possible unusual-sign limitation. The existing source references, repeated fact IDs, candidate references, dimensions, and diagnostics remain in the skeleton. It serializes this upper bound with the production compact JSON serializer (`ensure_ascii=True`), encodes as UTF-8, adds the final newline, and compares the byte count with 10 MiB. Cross-context candidate references also have a pre-evaluation lower-bound guard; it rejects early rather than truncating candidate IDs. A report accepted by preflight cannot exceed the output limit.

If preflight fails, stdout contains this bounded V2 envelope and no ratio evaluation has started:

```json
{
  "schema_version": "financial-ratio-results.v2",
  "package_status": "not_calculated",
  "coverage": {
    "income_statement": {"group_count": 0, "unresolved_fact_count": 0},
    "balance_sheet": {"group_count": 0, "unresolved_fact_count": 0},
    "unclassified_unresolved_fact_count": 0
  },
  "calculation_groups": [],
  "unresolved_facts": [],
  "package_diagnostics": [{
    "code": "output_too_large",
    "severity": "error",
    "affected_group_id": null,
    "affected_ratio_id": null,
    "candidate_concept": null,
    "affected_fact_ids": [],
    "candidate_fact_ids": [],
    "context_dimensions": [],
    "message": "V2 output preflight exceeded the 10 MiB limit; ratio evaluation was not started."
  }]
}
```

#### V2 fact and package status mapping

| Input condition | V2 treatment |
|---|---|
| Missing entity, boundary, period/date, currency, or unit context that is required for grouping | Unresolved fact with `resolution_status=insufficient_data` and applicable `missing_context` reason; emit `unresolved_fact_context`; no arbitrary group status changes; exit `3` unless another invalid condition exists. |
| `framework_metadata_status=unknown` with null framework/version | Unresolved fact with `needs_user_confirmation`, reason `framework_unknown`; emit `unresolved_fact_context`, not an invalid-fact diagnostic solely for being unknown; exit `3` absent invalidity. |
| Missing `framework_metadata_status` | Unresolved fact with `resolution_status=invalid_input`, reason codes including `invalid_input` and `missing_context`, and original `source_issue_codes` such as `missing_required_field`; emit both `invalid_fact` and `unresolved_fact_context`; exit `4`. |
| Complete context, unconfirmed/proposed mapping | Keep in its group; affected ratio is `needs_user_confirmation` with `mapping_unconfirmed`; group status follows its ratios; exit `3` absent invalidity. |
| Complete identifiable context, invalid amount or other invalid fact content | Keep in its group; affected ratio is `invalid_input`; emit `invalid_fact`, not `unresolved_fact_context` solely for the amount; package exit `4`. |
| Malformed grouping field or unusable context identity | Do not assign to a group; unresolved fact is `invalid_input`; emit `invalid_fact` and `unresolved_fact_context`; exit `4`. |
| Empty `facts` array | Reject as `invalid_package`, `package_status=not_calculated`; V2 CLI exit `4`. The normalizer's prepared-facts contract also rejects empty facts. |

#### CLI, coexistence, and exits

Run from `agensi-skill/`:

```text
python3 scripts/calculate_financial_ratios.py prepared.json
python3 scripts/calculate_financial_ratios.py --output-version v1 prepared.json
python3 scripts/calculate_financial_ratios.py --output-version v2 prepared.json
```

Omitting `--output-version` selects V1. V2 never rewrites or converts V1 results. V2 exit codes are `0` for `package_status=calculated`; `3` for incomplete, confirmation-required, or unresolved results without invalid input; `4` for invalid fact/package or input/output/fact-count limit errors; `5` for unreadable or invalid UTF-8 input; and `2` for argument/usage errors. A non-zero exit does not necessarily mean every calculation failed: when preflight passes, successful groups remain in stdout even if another group is invalid or incomplete.

### 4.4 Standalone deterministic ratio engine

The standalone script `agensi-skill/scripts/calculate_financial_ratios.py` accepts only `financial-facts-prepared.v1`, uses Python's standard library, and imports no sibling scripts, external services, Flask components, or LLM arithmetic. Its prepared-input root has exactly `schema_version`, `input_schema_version`, `preparation_status`, `facts`, and `package_issues`. V2 permits root `preparation_status=invalid_input` so identifiable fact-level errors can be isolated; an error in root `package_issues` is a package-level rejection. The facts array must contain at least one fact object. Empty facts are rejected by the prepared-facts contract and produce V2 `invalid_package`, `package_status=not_calculated`, exit `4`.

The default invocation remains V1. V1 gathers candidates package-wide by exact `canonical_concept` or `proposed_concept`, so multiple candidates for one required concept block that ratio with `conflicting_facts`, including candidates from distinct periods. It always emits all five ratio IDs. V2 is opt-in and groups facts by exact context before evaluation. V2 does not change formula arithmetic, sign rules, mapping requirements, or limitations. A complete group can remain calculated if another group is incomplete or invalid; all successful groups are retained in stdout when preflight passes.

Both versions use only `calculation_amount` in formulas and preserve formula-operand order in `input_fact_ids` and matching `source_references`. The engine separately verifies that `normalized_amount` matches `reported_amount × scale_multiplier` using the normalizer's 34-significant-digit `ROUND_HALF_EVEN` context; mismatch is `invalid_input / normalized_amount_mismatch`, and the recomputed amount is never substituted. Confirmed scale multipliers remain in lineage but are not reapplied. The engine never uses absolute values, converts currencies, annualizes, prorates, interpolates, aggregates duplicate facts, or chooses a fact by source order/date/size/recency.

Within a ratio, entity and boundary must match; framework/version, currency, statement type, and exact temporal dimensions must be eligible. A declared framework with both versions unknown may proceed when relevant mappings/classifications are confirmed; no version is inferred. Valid explicit unknown framework metadata with null framework/version fields is unresolved and confirmation-required. Missing framework metadata status is invalid. Missing context is unresolved; malformed context is invalid and cannot be assigned to an arbitrary group. A complete-context invalid amount remains in its V2 group and invalidates only the affected ratio. Unconfirmed mappings remain candidates and require confirmation. Duplicate fact IDs are invalid. Ratio blocker precedence is invalid input, user confirmation, insufficient data, zero denominator, then calculation.

Calculations use `Decimal` with precision 34 and `ROUND_HALF_EVEN`. `value` and `display_value` are plain decimal strings limited to 256 characters; display rounding is separate and never feeds calculation. Debt ratio stores a fraction in `value` and presents a percentage in `display_value`. A zero denominator returns `not_calculated / zero_denominator`; negative operating and net income remain valid losses. Other unusual negative signs require the documented confirmation and are retained or explicitly transformed as specified.

Run the CLI from `agensi-skill/`:

```text
python3 scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v1 examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v2 examples/financial_ratio_calculation_v2_input.json
python3 scripts/calculate_financial_ratios.py --output-version v2 examples/financial_ratio_calculation_v2_mixed_input.json
```

Exit codes are `0` for calculated V2 output, `3` for incomplete, confirmation-required, or unresolved results without invalid input, `4` for invalid facts/packages or input/output/fact-count limits, `5` for unreadable or invalid UTF-8 input, and `2` for argument/usage errors. V1 remains the default and preserves its existing behavior. A non-zero exit does not necessarily mean every V2 group failed.

V2 input is limited to 5 MiB and 100,000 facts; serialized output is limited to 10 MiB including the final newline. Before ratio evaluation, a deterministic upper-bound report includes the already-built group/ratio skeletons, repeated IDs and references, unresolved facts, diagnostics, and coverage; possible ratio values/display values and reason strings are bounded at 256 characters, and the possible unusual-sign limitation is included. The production compact JSON serializer (`ensure_ascii=True`) is used, then the bound is encoded as UTF-8 and counted with the final newline. If it exceeds 10 MiB, the documented fixed `output_too_large` envelope is returned and no ratio evaluation starts. Candidate-reference growth is also checked without truncation. No capacity claim beyond these limits is implied.

The engine performs no accounting-standard compliance validation, audit, assurance, benchmark comparison, health scoring, emissions calculation, recommendations, currency conversion, or account aggregation. These ratios are analytical calculations, not an accounting opinion or regulatory certification.

## 5. Accounting framework and definitions

Keep three different things explicit:

1. **Framework requirements:** The accounting standard and version the entity declares for its statements. IFRS is an important reference but is not assumed for every SME. IFRS for SMEs and local accounting frameworks are distinct; applicability is not inferred from geography or company size.
2. **Conventional ratio definitions:** The five formulas above are analytical conventions. They are not IFRS-prescribed ratios and do not establish compliance.
3. **Product decisions:** Canonical concepts, sign handling, currency/scale rules, confirmation requirements, and output statuses are SustainAI Finance policies. Version and review them independently from accounting standards.

### 5.1 Current and non-current classification

For entities reporting under IAS 1, use the entity's reported current/non-current classifications under the applicable IAS 1 edition and amendments. In general, IAS 1 classifies assets as current based on the operating cycle, trading purpose, expected realization within twelve months, or cash/cash-equivalent status subject to restrictions; liability classification considers the operating cycle, trading purpose, settlement within twelve months, and the entity's right at the reporting date to defer settlement. The precise conditions and covenant rules depend on the applicable requirements and reporting period.

The engine does not implement an IAS 1 classifier. It uses reported `current_assets` and `current_liabilities` totals or explicitly confirmed mappings. If classifications are absent, mixed, or ambiguous, ask for confirmation or do not calculate the current ratio. Do not assume all SMEs use IAS 1.

### 5.2 Operating profit and IFRS 18

The meaning and presentation of operating profit can vary. IFRS 18 introduces a defined operating profit or loss subtotal and replaces IAS 1 for annual reporting periods beginning on or after 1 January 2027, with earlier application permitted; local endorsement and the entity's selected framework/effective date still matter. Do not assume IFRS 18 applies to every SME or period.

For this product, map `operating_income` to the entity's reported subtotal only after confirming the source label, framework/version, period, and mapping. Do not reconstruct a subtotal from account lines or assume values prepared under different presentation regimes are comparable. Tag comparisons with their basis and version.

## 6. Review gates and unresolved decisions

The following policy and interpretation questions remain for finance review; they do not change the implemented formula or serialization contracts:

- The exact account-mapping guidance for revenue, COGS, operating income, and net income.
- How source expense signs are represented and when a sign normalization is permitted.
- The acceptable aggregation of multiple source accounts into one canonical concept.
- Framework/version fields, IAS 1 classification context, and treatment of the IFRS 18 transition in comparisons.
- Whether the fixed 34-significant-digit, half-even precision and two-decimal display policy is acceptable to finance reviewers; any change must be versioned and reflected in the test fixtures.
- Finance review of the policy that a confirmed negative revenue or unusual balance-sheet amount is calculated with its reported sign unchanged, with the unusual sign clearly disclosed as a limitation.

No benchmark thresholds, “good/bad” labels, or composite score are defined by this specification.

## 7. Related documents

- [Financial fact contract](./FINANCIAL_DATA_CONTRACT.md)
- [Independent numerical test cases](./FINANCIAL_TEST_CASES.md)
- [Existing analytical principles](./ANALYTICAL_SPECIFICATION.md)
- [Existing product data contracts](./DATA_CONTRACTS.md)
- [Agent and skill architecture](./AGENT_ARCHITECTURE.md)
