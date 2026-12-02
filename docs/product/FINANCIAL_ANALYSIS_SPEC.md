# SustainAI Finance — Initial Financial Analysis Specification

**Status:** Proposed Milestone 2 specification; formulas and policy decisions require finance review before implementation.
**Scope:** Five deterministic ratios only. This document does not implement calculations or provide accounting, audit, investment, regulatory, or lending advice.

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
- Apply scale normalization and formula operations in a decimal context with **34 significant digits** and **round-half-to-even** (`ROUND_HALF_EVEN`). This is the fixed internal precision for the initial engine.
- `value` in the output contract is the full computed decimal result at that internal precision, serialized as a plain decimal string without exponent notation or insignificant trailing zeros; serialize negative zero as `"0"`.
- `display_value` is a separate presentation value rounded with the same half-even mode to two decimal places. For debt ratio, `value` retains the decimal fraction (for example, `"0.6"`), and `display_value` is `value × 100` rounded to two decimal places (for example, `"60.00"`). For the other four ratios, `display_value` is the calculated value rounded to two decimal places. Use a display-rounding context with enough precision for the full integer part plus two fractional places (at least 36 significant digits); display margins in percent, current ratio in multiples, and debt ratio as a percentage. `display_unit` identifies that presentation unit.
- Never use `display_value` as a calculation input. Keep the 34-significant-digit `value` for downstream deterministic processing and source-linked reporting.
- For any denominator equal to zero after normalization, do not divide; return `not_calculated` with `reason.code = "zero_denominator"`. A negative denominator is not treated as zero and must pass the sign-confirmation rules.

### 4.2.1 Prepared financial facts

The standalone normalizer accepts `financial-facts.v1` and returns `financial-facts-prepared.v1`. Its root object contains `schema_version`, `input_schema_version`, `preparation_status`, `facts`, and `package_issues`. Every fact retains all original fields and metadata, including source, entity, reporting context, mapping, currency, scale, and sign confirmations, and adds:

| Field | Type | Meaning |
|---|---|---|
| `reported_amount` | Decimal string or null | Exact copy of the input source value, including original formatting and sign; null when absent. Never overwritten. |
| `normalized_amount` | Decimal string or null | `reported_amount × scale_multiplier` after the positive, fact-level multiplier and its source/reference are present and confirmed. |
| `sign_normalization` | Object or null | Null unless negative COGS is explicitly confirmed for normalization; then `{ "factor": "-1", "confirmation_reference": string }`. The original `sign_confirmation` remains preserved on the fact. |
| `calculation_amount` | Decimal string or null | `normalized_amount` after only an explicitly authorized COGS sign transformation; otherwise its unchanged signed value. Null while required amount, scale, mapping, or sign confirmation is unresolved. |
| `preparation_status` | String enum | `prepared`, `needs_user_confirmation`, or `invalid_input`. |
| `issues` | Array of objects | Each issue contains `code`, `severity` (`error` or `confirmation_required`), and `field`. Issues do not echo raw financial values. |

Amounts are parsed as base-10 `Decimal`, multiplied in a 34-significant-digit context with `ROUND_HALF_EVEN`, and serialized as plain decimal strings with no exponent or insignificant trailing zeroes. Derived negative zero is `"0"`. Display rounding is not used in preparation. Preserve reported amounts even when normalization cannot proceed; missing amounts never become zero.

Input decimal strings and scale multipliers are limited to 128 characters each. Derived plain-decimal strings are projected before formatting and rejected if longer than 256 characters. The normalizer accepts at most 5 MiB and 100,000 facts and limits its serialized output to 10 MiB. It rejects duplicate JSON keys, non-finite/non-string numeric amounts, malformed dates/statement structure, invalid metadata, duplicate fact IDs, and duplicate canonical contexts. It has no dependencies beyond Python's standard library.

Scale, mapping, and sign confirmation references are upstream assertions. The normalizer preserves the references and does not authenticate the actor or event behind them. It never infers scale or currency, converts currencies, uses `abs()`, or silently reverses signs. Negative COGS keeps its negative `normalized_amount` and receives a positive `calculation_amount` only with `normalize_cogs_to_positive_expense_magnitude`. Negative revenue and unusual negative balance values require `preserve_reported_sign` and retain their sign; negative operating and net income remain losses without sign normalization.

Fact status is `invalid_input` when any validation error exists, otherwise `needs_user_confirmation` when any required confirmation is unresolved, otherwise `prepared`. Root status precedence is `invalid_input` (any invalid fact or package error), `needs_user_confirmation` (any fact needs confirmation), `prepared_with_warnings` (otherwise valid input has a warning), then `prepared`. A `prepared` fact is only amount-transformation complete; it is not automatically eligible for a ratio. The future ratio engine must independently check cross-fact entity, boundary, framework/version, period/date, currency, mapping, scale, sign, and duplicate compatibility.

Preparation performs no ratio calculation, cross-fact aggregation, emissions calculation, scoring, benchmarking, or recommendation generation. Run the standalone component with:

```text
python scripts/normalize_financial_facts.py examples/financial_facts_normalization_input.json
```

The versioned input/output examples are [the normalization input](../../agensi-skill/examples/financial_facts_normalization_input.json) and [the prepared output](../../agensi-skill/examples/financial_facts_normalization_output.json).

### 4.3 Versioned per-ratio JSON output contract

The calculation component returns one JSON object containing exactly two root fields: `schema_version` and `ratios`. `schema_version` is the non-null string `"financial-ratio-results.v1"`. `ratios` is an array containing exactly one item for each of the five supported `ratio_id` values, in this order: `gross_profit_margin`, `operating_profit_margin`, `net_profit_margin`, `current_ratio`, `debt_ratio`. Do not omit a blocked or unrequested ratio; represent its status in its item. No other ratio IDs are allowed in this version.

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

Example calculated item (the actual `ratios` array always contains all five items):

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

### 4.4 Standalone deterministic ratio engine

The ratio engine is implemented by `agensi-skill/scripts/calculate_financial_ratios.py`. It accepts only `financial-facts-prepared.v1`, independently checks each ratio's candidate facts and compatibility, and writes one `financial-ratio-results.v1` object to stdout. It uses Python's standard library only and imports no sibling scripts, external services, Flask components, or LLM arithmetic.

Run it from `agensi-skill/`:

```text
python scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
```

The package root contains exactly `schema_version`, `input_schema_version`, `preparation_status`, `facts`, and `package_issues`. The engine rejects malformed JSON, duplicate object keys, JSON numeric values, non-finite amounts, unsafe source references, invalid decimal strings, malformed mapping/confirmation metadata, invalid statement/date structure, and invalid or unresolved scale/sign treatment. Input is limited to 5 MiB and 100,000 facts; output is limited to 10 MiB.

For each ratio, candidate facts are facts whose `canonical_concept` or `proposed_concept` matches one of that ratio's required concepts. Only `mapping_status=user_confirmed` with valid mapping confirmation can be used. Candidate facts in a proposed or unresolved mapping remain in `input_fact_ids` and `source_references` but cannot be calculated. Ratio formulas use only `calculation_amount`. As an input-integrity check only, the engine recomputes `reported_amount × scale_multiplier` with the normalizer's 34-significant-digit `ROUND_HALF_EVEN` context and canonical plain-decimal formatting, then compares it with `normalized_amount`. A mismatch is `invalid_input` with `normalized_amount_mismatch`; the check never repairs or replaces any amount, and its recomputed value is never used in a ratio. The engine does not apply `abs()`, aggregate facts, convert currencies, rescale values for calculation, or change signs. The normalizer's sign-normalization metadata and confirmation reference are preserved in lineage.

There is no period/entity selection or aggregation request in this milestone. More than one candidate for a required concept therefore returns `needs_user_confirmation` with `conflicting_facts`, even when candidates represent separate periods; the engine never chooses one by source order, date, size, or recency. Duplicate fact IDs are `invalid_input`. Candidate and provenance order is formula operand order, then fact ID lexicographically within each operand; `source_references` always follows `input_fact_ids`.

All facts used in one ratio must share entity, reporting boundary, declared framework/basis, currency, and exact flow period or balance reporting date. Different confirmed scale multipliers are allowed because the normalizer has already produced base-unit `calculation_amount` values; the multiplier and scale confirmation remain in source lineage. Different currencies are never converted. A known-version mismatch, one-known/one-unknown version pair, unknown framework, or other unresolved compatibility dimension requires confirmation.

When all facts declare the same framework/basis and both versions are unknown, the engine permits calculation only when every required mapping is user-confirmed with valid confirmation metadata. This uses the accepted mapping confirmation as evidence that the relevant concept/classification was resolved; it does not infer a framework version or claim standards compliance. If that confirmation is absent or invalid, the result is not calculated.

The formula calculations use `Decimal` with precision 34 and `ROUND_HALF_EVEN`. Ratios retain their full 34-significant-digit value as plain decimal strings; display values are rounded separately to two decimal places. Debt ratio `value` remains a fraction and only `display_value` is multiplied by 100. A zero denominator returns `not_calculated` with `zero_denominator`. Negative operating and net income remain valid losses. Unusual negative revenue/balance amounts require the contract's preserve-sign confirmation; negative COGS requires the confirmed COGS transformation. Confirmed unusual negative signs are retained or explicitly transformed as documented and disclosed in limitations.

Failure precedence is deterministic: invalid input, user confirmation, insufficient data, zero denominator, then calculation. Entity or boundary mismatch uses `needs_user_confirmation` with `other`; period, reporting-date, currency, framework, scale, mapping, sign, duplicate, and invalid-value cases use the applicable stable reason codes in §4.3. CLI exit codes are `0` when all five ratios calculate, `3` when any ratio is unresolved or not calculated, `4` for invalid input, `5` for unreadable/non-UTF-8 input, and `2` for command-line usage errors.

The ratio engine performs no accounting-standard compliance validation, audit, assurance, benchmark comparison, health scoring, emissions calculation, recommendations, currency conversion, or account aggregation. These ratios are analytical calculations, not an accounting opinion or regulatory certification.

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

Before implementation, finance reviewers must approve:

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
