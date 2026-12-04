# SustainAI Finance — Financial Statement Fact Contract

**Status:** V1 and V2 implementation-aligned contract; finance and data review remains applicable to policy and interpretation.
**Purpose:** Define the provenance-preserving financial-fact input and ratio-result contracts. The standalone tools implement the documented schemas but do not validate complete accounting-standards compliance.

## 1. Contract principles

Represent each reported account/concept as an individual statement fact. Do not start from precomputed ratios or aggregate KPI columns. Preserve the source amount, label, context, and source reference so a reviewer can trace every result back to its evidence.

- A fact records either a **flow over a reporting period** or a **balance at one reporting date**. They are not interchangeable.
- `income_statement` and `cash_flow_statement` facts require a start and end date. `balance_sheet` facts require a reporting date. Do not substitute one kind of date for another.
- The source facts remain unchanged. Any normalization, mapping confirmation, or aggregation is explicit, versioned, and traceable. Scale normalization preserves the reported amount and records the user-confirmed multiplier and derived amount.
- Preparation keeps three separate amounts: the exact `reported_amount`; `normalized_amount` after the explicitly confirmed positive fact-level scale multiplier; and `calculation_amount` after any explicitly confirmed sign treatment. The normalizer preserves all input fields and adds these derived fields; it never calculates ratios.
- Missing, blank, zero, not applicable, and malformed values are distinct states. A missing amount is never filled with zero.
- Proposed mappings are candidates, not facts about meaning. Only a user-confirmed mapping is eligible to supply an initial ratio.
- `reported_amount` and `scale_multiplier` are decimal strings, not JSON numbers. Each is limited to 128 characters and must match the documented decimal grammar; scientific notation is allowed. Do not trim whitespace or convert numeric JSON values into decimal strings.
- This contract does not determine the entity's framework, account classification, accounting treatment, or correctness of reported statements.

## 2. Individual financial fact

The following fields define the proposed logical record. “Required” means required for a fact to be eligible for ratio analysis; a staged upload may retain incomplete records with validation issues, but it must not treat them as calculation-ready.

| Field | Requirement | Definition and validation |
|---|---|---|
| `fact_id` | Required | Stable identifier within the analysis package; not derived from sensitive account text. |
| `entity_id` | Required | Entity to which the fact belongs. Facts for different entities are not combined implicitly. |
| `reporting_boundary` | Required | Entity-only, consolidated group, or another explicitly described boundary. The value must agree across ratio inputs. |
| `statement_type` | Required | One of `income_statement`, `balance_sheet`, or `cash_flow_statement`. |
| `period_start` | Flow facts | ISO date for the first day covered by an income-statement or cash-flow fact. Must be no later than `period_end`. |
| `period_end` | Flow facts | ISO date for the last day covered by an income-statement or cash-flow fact. |
| `reporting_date` | Balance facts | ISO date on which a balance-sheet amount is measured. A balance fact must not be assigned a flow period instead. |
| `accounting_framework` | Required field; nullable only when explicitly unknown | Must identify the accounting framework or accounting basis declared by the user, such as IFRS, IFRS for SMEs, or a named local accounting framework. This contract remains framework-neutral; it does not prescribe which framework applies. Never infer the value. |
| `framework_metadata_status` | Required | `user_declared` when `accounting_framework` names the user-declared basis; `unknown` when the framework metadata is not known. If `unknown`, set `accounting_framework` and `framework_version` to null; do not infer them. |
| `framework_version` | If known | Edition/effective version as declared by the source/user. Unknown is explicit; it is not guessed. |
| `original_account_label` | Required | Exact source label, preserved for review. It does not by itself establish a canonical meaning. |
| `canonical_concept` | After confirmation | Approved concept identifier. Null until a mapping is user-confirmed. For this milestone the ratio concepts are `revenue`, `cost_of_goods_sold`, `operating_income`, `net_income`, `current_assets`, `current_liabilities`, `total_liabilities`, and `total_assets`. |
| `proposed_concept` | Optional | Candidate mapping generated from a label or user suggestion. Never use as a confirmed concept. |
| `mapping_status` | Required | One of `unmapped`, `proposed`, `user_confirmed`, `rejected`, or `conflicting`. |
| `mapping_confirmation` | When confirmed | User/action reference, timestamp, and mapping-policy version sufficient to audit who/what confirmed the mapping. Do not store credentials. |
| `reported_amount` | Required for analysis | Exact decimal string parsed from the statement, retaining its reported sign; at most 128 characters. Accept optional leading sign, integer or decimal forms (including `.5` and `1.`), and scientific notation, including leading integer zeros and trailing fractional zeros. Reject malformed syntax, non-finite strings, non-string types, and JSON numeric values as `invalid_decimal`. A blank is represented as missing with a validation issue, not `"0"`. |
| `currency_code` | Monetary facts | Currency explicitly declared by the source/user (ISO 4217 code where applicable). Do not infer from locale, symbol, or entity location. |
| `unit` | Required | Unit represented by the reported amount (for ratios in this milestone, a monetary unit). |
| `scale_multiplier` | Required for analysis | Explicit positive decimal-string multiplier of at most 128 characters to base currency units (for example, `1000` for amounts explicitly reported in thousands); use `1` only when base units are explicitly established. Use the same decimal grammar as `reported_amount`; JSON numeric values are rejected as `invalid_decimal`. A well-formed zero or negative multiplier is `invalid_scale_multiplier`; a missing multiplier retains confirmation-required semantics. The multiplier must be user-confirmed. |
| `scale_source` | Required for analysis | Source note describing the declared amount scale; never infer scale from numeric magnitude. |
| `scale_confirmation_reference` | Required for analysis | Reference to the user's confirmation of the scale multiplier, including when it is `1`. Unknown or ambiguous scale is not calculation-eligible. |
| `sign_confirmation` | Conditional; otherwise null | Structured confirmation for unusual negative values. When present, it contains `reference`, ISO `confirmed_at` timestamp, `policy_version`, `treatment`, and `reason`. Allowed treatments are `preserve_reported_sign` and `normalize_cogs_to_positive_expense_magnitude`. Negative revenue, current assets, current liabilities, total liabilities, and total assets require `preserve_reported_sign`; negative COGS requires `normalize_cogs_to_positive_expense_magnitude`. Negative operating income and net income remain valid reported losses and do not require sign normalization. This metadata records authorization only; it does not itself transform `reported_amount`. |
| `source_file_reference` | Required | Safe relative/reference identifier for the uploaded source file; avoid exposing absolute local paths in outputs. |
| `source_row_reference` | Required | Stable reference to the source record as supplied by the parser/validator. Preserve it without renumbering. |
| `notes` | Optional | User-provided context or provenance. Treat as untrusted text; never execute it or treat it as calculation instructions. |
| `source_provenance` | Recommended | Source statement/page/sheet, extraction method, and any source version needed to reproduce the fact. |

### 2.1 Statement-type constraints

| `statement_type` | Required temporal fields | Initial ratio use |
|---|---|---|
| `income_statement` | `period_start`, `period_end`; no `reporting_date` as a substitute | Supplies revenue, COGS, operating income, or net income to the three margins. Input facts must cover the exact same interval. |
| `balance_sheet` | `reporting_date`; no period used as a substitute | Supplies current assets, current liabilities, total liabilities, or total assets to the two point-in-time ratios. Input facts must share the same reporting date. |
| `cash_flow_statement` | `period_start`, `period_end`; no `reporting_date` as a substitute | Retained for future analysis, but not used in the five initial ratios. Never substitute cash flow for income or a balance. |

Reject contradictory temporal shapes as `invalid_input` for calculation, while retaining the source record and issue. A full-period annual income statement and a quarter-to-date statement are not aligned merely because their end dates match.

## 3. Mapping and confirmation

Mapping operates on the original label and available statement context. Header/name matching can suggest candidates but cannot prove accounting meaning. Mapping is concept- and entity-context-specific; one label may mean different things in different charts of accounts.

| `mapping_status` | `canonical_concept` | Calculation eligibility |
|---|---|---|
| `unmapped` | Null | Not eligible; request mapping or mark not applicable. |
| `proposed` | Null; candidate in `proposed_concept` | Not eligible; ask user to confirm or correct. |
| `user_confirmed` | Confirmed concept | Eligible subject to all other validation gates. |
| `rejected` | Null | Not eligible; preserve decision and do not repeatedly suggest as accepted. |
| `conflicting` | Null | Not eligible until contradictory mapping decisions/source facts are reconciled. |

Confirmation applies to the actual statement context and should record the original label, selected concept, entity/framework context, actor or confirmation mechanism, time, and mapping-policy version. A model or heuristic suggestion alone is not user confirmation.

Do not silently:

- Map “debt” to `total_liabilities`; debt may mean borrowings only.
- Map “costs” to `cost_of_goods_sold`; it may include operating or other costs.
- Treat “profit,” “earnings,” “operating result,” or “net result” as a specific canonical concept without context and confirmation.
- Infer current/non-current classification from “short-term,” maturity text, or account names.
- Convert negative expense presentation to positive magnitude.

## 4. Normalization and compatibility rules

1. **Entity and boundary:** Select facts for one entity and one consistent reporting boundary.
2. **Accounting basis:** `accounting_framework` must identify a user-declared framework/basis (for example IFRS, IFRS for SMEs, or a named local framework), with `framework_metadata_status=user_declared`. The contract is framework-neutral and does not validate complete standards compliance. For one ratio, require the same declared framework/basis on all input facts. Known versions must match. One known version and one unknown version always requires confirmation. If both versions are unknown, calculation may proceed only when the missing version does not affect the relevant mapping or classification; otherwise ask for confirmation. Represent unknown framework metadata with `framework_metadata_status=unknown` and null framework/version fields; never infer a framework. Follow the [analysis specification](./FINANCIAL_ANALYSIS_SPEC.md) for framework-version reason codes.
3. **Statement and time:** Use only income-statement facts for margins and only balance-sheet facts for current/debt ratios. Match exact flow intervals or exact reporting dates.
4. **Currency:** Require identical currency for each ratio. A mismatch blocks calculation. No implicit FX conversion; any future conversion must be separately recorded with rate source, rate date, method, and user approval.
5. **Unit/scale:** Preserve `reported_amount` unchanged. Apply only an explicit, user-confirmed positive `scale_multiplier` to derive `normalized_amount = reported_amount × scale_multiplier` in base currency units. Retain the multiplier, scale source, confirmation reference, and normalized amount as transformation provenance. Different original scales are allowed when they normalize to the same base currency unit and currency. Scale `1` also requires confirmation that the input is already in base units. Unknown or ambiguous scale blocks calculation with `needs_user_confirmation`; never infer scale from magnitude.
6. **Sign:** Preserve reported signs. Negative revenue, current assets, current liabilities, total liabilities, and total assets require a structured `sign_confirmation` with treatment `preserve_reported_sign`. Negative COGS requires a structured confirmation with treatment `normalize_cogs_to_positive_expense_magnitude` before it may be used in the gross-margin calculation; the transformation itself belongs to the calculation/normalization stage and must be separately recorded in provenance. Negative operating income and net income are valid reported losses and require no sign normalization. Do not use absolute values or silently invert signs.
7. **Duplicates and aggregation:** Multiple source rows for one canonical concept and context are not automatically additive duplicates or components. Flag duplicates/conflicts and require an explicit selection or aggregation rule. Preserve all fact references and the rule/version if aggregation is approved.
8. **Missing and zero:** Missing input produces `insufficient_data`; it is not zero. A valid zero denominator produces `not_calculated` with `zero_denominator`. Do not emit infinity, NaN, or a numeric placeholder.
9. **Conflicting source values:** Two different values for the same concept/context require reconciliation. Do not choose the most recent, largest, or “best-looking” value automatically.
10. **Negative values:** Retain reported values. Negative operating/net income can be a valid loss and may be calculated when all other requirements pass. Negative revenue, COGS with an unconfirmed expense sign convention, current assets, current liabilities, total liabilities, or total assets require `needs_user_confirmation`. Once confirmed as valid, use the signed amount unchanged; only COGS may require an explicit, traceable sign normalization to the formula's positive expense-magnitude convention. Do not use absolute values or silently reverse signs. Use `not_calculated` only for a zero denominator, not for an unusual negative value.

The result status is per ratio: `calculated`, `insufficient_data`, `needs_user_confirmation`, `not_calculated`, or `invalid_input`. Refer to [the analysis specification](./FINANCIAL_ANALYSIS_SPEC.md) for precise status semantics and formula eligibility.

### 4.1 Standalone fact preparation

The normalizer consumes `financial-facts.v1` and returns `financial-facts-prepared.v1`. It independently revalidates the package rather than treating an earlier validator report as proof. Its root status is `prepared`, `prepared_with_warnings`, `needs_user_confirmation`, or `invalid_input`; each fact is `prepared`, `needs_user_confirmation`, or `invalid_input`. Errors take precedence over confirmation needs, which take precedence over warnings. See §4.2.1 of the [analysis specification](./FINANCIAL_ANALYSIS_SPEC.md) for the complete field, status, precision, bounds, and serialization rules.

The validator's `valid` status means the input contract and required field, mapping, confirmation, and temporal checks pass; it does not predict whether normalization arithmetic or output representation will succeed. The validator does not calculate `reported_amount × scale_multiplier`. The normalizer may subsequently return `invalid_input` for `decimal_precision_exceeded`, `derived_amount_too_large`, or a Decimal arithmetic failure.

Both components reject JSON numeric values in `reported_amount` and `scale_multiplier` as `invalid_decimal`; amount values must be strings. The decimal-string grammar is `[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?` (ASCII digits, optional sign and exponent); no whitespace is trimmed. Bare JSON `NaN`, `Infinity`, and `-Infinity` are rejected as `nonstandard_json_constant`, and duplicate JSON object keys as `duplicate_json_key`. Decimal strings `"NaN"`, `"Infinity"`, and `"-Infinity"` are rejected as `invalid_decimal`. Wrong types and malformed decimal syntax use `invalid_decimal`; well-formed zero or negative scale multipliers use `invalid_scale_multiplier`. Missing/null/empty amounts remain missing, never zero; missing scale retains confirmation-required semantics.

The normalizer parses JSON integer, decimal, and exponent tokens without converting them to binary floats. Numeric values in unknown fact properties are explicitly rejected with `unsupported_fact_json_number` rather than retained or converted. Numeric values in known non-decimal fields continue through their existing field validation and are emitted as null in the invalid report. Invalid numeric amount and multiplier fields are reported as `invalid_decimal` and emitted as null. Unknown root properties retain their warning-and-ignore behavior (`unknown_root_field`); their values, including numeric values, are not retained.

The prepared fact preserves every source field and adds `reported_amount`, `normalized_amount`, `sign_normalization`, `calculation_amount`, `preparation_status`, and `issues`. Missing or unresolved amount/scale never becomes zero. Unresolved mapping or sign confirmation may allow a valid normalized amount to be retained, but `calculation_amount` remains null. Only negative COGS may be sign-transformed, with its negative normalized amount retained and its calculation amount made positive under the specific confirmation treatment. Other confirmed unusual negative values keep their reported sign.

The normalizer uses Python `Decimal` with a 34-significant-digit context and `ROUND_HALF_EVEN`. Arithmetic that loses non-zero significant digits at that precision is rejected as `invalid_input` with `decimal_precision_exceeded`; mathematically exact operations remain acceptable, including those that discard only insignificant trailing zeros. Input decimal and multiplier strings have a 128-character limit and derived plain-decimal strings have a 256-character limit. The 256-character bound and arithmetic checks apply during normalization, not validator input validation. It preserves currency without conversion. Confirmation references are retained upstream assertions, not independently authenticated actor/event evidence. A `prepared` fact is amount-transformation complete only; a ratio engine must repeat cross-fact eligibility checks.

### 4.2.2 Deterministic ratio engine

The standalone ratio engine consumes `financial-facts-prepared.v1` and supports two output contracts: `financial-ratio-results.v1` and `financial-ratio-results.v2`. V1 remains the default and is not converted automatically. V2 is selected explicitly. The engine independently rechecks package structure, fact status, mapping confirmation, framework metadata, source references, dates, currency/unit, scale confirmation, sign treatment, decimal values, duplicate IDs, and compatibility. It uses only Python's standard library and implements the five formulas in the [analysis specification](./FINANCIAL_ANALYSIS_SPEC.md).

V1 retains its package-wide candidate selection: candidates are collected by exact `canonical_concept` or `proposed_concept` equality, and multiple candidates for a required concept block that ratio with `needs_user_confirmation` and `conflicting_facts`, even if they belong to different periods or entities. It returns all five ratio IDs in its existing two-root-field structure. No V1 selection, conflict, or output behavior is implicitly migrated.

V2 partitions confirmed-concept facts into independent calculation groups. Its flow key is the ordered tuple `(family, entity_id, reporting_boundary, statement_type, period_start, period_end, reporting_date, accounting_framework, framework_metadata_status, framework_version, currency_code, unit)`, with `family="income_statement"` and `reporting_date=null`. Its stock key uses the same tuple order with `family="balance_sheet"`, `statement_type="balance_sheet"`, null flow dates, and the exact `reporting_date`. The output `context` object contains the eleven fact-context fields after `family`; `family` is a separate group field. Only `user_declared` framework metadata can be grouped. A null `framework_version` is allowed when all facts in the ratio share the same declared framework and have unknown versions. `scale_multiplier` is deliberately not a key because normalized calculation amounts are in base units; scale provenance remains attached to each fact.

The group ID is deterministic: serialize the ordered tuple using compact JSON with `ensure_ascii=True` and `separators=(",", ":")`, encode as UTF-8, compute SHA-256, and prepend `flow_` for income-statement groups or `stock_` for balance-sheet groups. Different periods, dates, entities, reporting boundaries, frameworks, currencies, or units never combine to complete a ratio. No implicit FX conversion, annualization, proration, interpolation, duplicate aggregation, arbitrary fact selection, or missing-as-zero behavior is performed.

Each V2 group contains three flow ratios or two stock ratios. Its status is derived only from those ratio results: `calculated` when all calculate, `partial` when at least one calculates and another does not, and `not_calculated` when none calculate. Unresolved facts are not assigned to arbitrary groups and never change group status. They affect package diagnostics, coverage, package status, and exit code only. Package status is `not_calculated` when no ratio result is calculated; `partial` when at least one is calculated but another is blocked or any invalid/unresolved condition exists; and `calculated` when at least one result is emitted, all emitted results calculate, and there are no invalid or unresolved conditions. Thus `calculated` means all emitted results calculated; it does not require both flow and stock families.

V2's `coverage` reports group counts for `income_statement` and `balance_sheet`, unresolved-fact counts assignable to each family, and `unclassified_unresolved_fact_count` for facts without an identifiable family. Group counts reconcile with `calculation_groups`; unresolved counts reconcile with `unresolved_facts`. Coverage is not a success or completeness score.

V2 unresolved-fact records preserve `fact_id`, `concept`, `family`, `resolution_status`, ratio-engine `reason_codes`, original normalizer `source_issue_codes`, `unresolved_dimensions`, a context object, and source references. The two code arrays are separate, sorted, unique, required, non-null, and may be empty. Monetary amounts are not exposed. Absent or invalid source-file/row references are JSON null. Diagnostics have required nullable group, ratio, and candidate-concept fields; concept-specific cross-context diagnostics aggregate on `(affected_group_id, affected_ratio_id, candidate_concept)`. They preserve all candidate IDs when the complete report fits and never imply that an incompatible candidate is a valid counterpart.

Ratio formulas still use `calculation_amount`; V2 changes grouping and result organization, not accounting formulas. Calculations use `Decimal` with 34 significant digits and `ROUND_HALF_EVEN`. `value` and `display_value` are plain decimal strings, separately calculated and rounded; only calculated ratios have non-null values. Debt ratio stores its fraction in `value` and its percentage in `display_value`. A zero denominator is `not_calculated / zero_denominator`; missing facts are not zero. The engine performs no standards-compliance validation, scoring, benchmarking, emissions calculation, or recommendations.

V2 limits input to 5 MiB and 100,000 facts, output to 10 MiB including the final newline, and each ratio result string to 256 characters. Before ratio evaluation, it constructs an upper-bound report containing all already-known groups, repeated ratio objects, IDs/references, unresolved facts, diagnostics, and coverage. It bounds possible ratio values, display values, reasons, and limitations, serializes with the production JSON serializer, encodes the result as UTF-8, includes the final newline, and compares the byte count with 10 MiB. Cross-context candidate IDs are aggregated without truncation; if their reference lower bound alone exceeds the limit, preflight rejects early. A report that fails preflight returns the fixed bounded V2 `output_too_large` envelope documented in the analysis specification; ratio evaluation is not started. If preflight passes, successful groups remain in stdout even when another group is invalid or incomplete.

V1 remains the default invocation. Run commands from `agensi-skill/`:

```text
python3 scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v1 examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v2 examples/financial_ratio_calculation_v2_input.json
```

Exit codes are `0` for a calculated V2 package, `3` for incomplete, confirmation-required, or unresolved results without invalid input, `4` for invalid fact/package or input/output/fact-count limit errors, `5` for unreadable or invalid UTF-8 input, and `2` for argument/usage errors. A non-zero exit does not necessarily mean all calculations failed. Existing V1 invocations and its five-ratio output are unchanged.

The V1 input and output examples are [the prepared ratio input](../../agensi-skill/examples/financial_ratio_calculation_input.json) and [the ratio result](../../agensi-skill/examples/financial_ratio_calculation_output.json). V2 examples are the [multi-period flow input](../../agensi-skill/examples/financial_ratio_calculation_v2_input.json), its [actual CLI output](../../agensi-skill/examples/financial_ratio_calculation_v2_output.json), and the [mixed flow/stock input](../../agensi-skill/examples/financial_ratio_calculation_v2_mixed_input.json) with its [actual CLI output](../../agensi-skill/examples/financial_ratio_calculation_v2_mixed_output.json).

## 5. Illustrative records

The following JSON is illustrative only; it is not a validated production schema. It shows a confirmed flow fact, a proposed balance mapping that is not calculation-eligible, and a cash-flow fact that cannot be substituted into a ratio. A real package must also include source and confirmation details where required.

```json
{
  "schema_version": "financial-facts.v1",
  "facts": [
    {
      "fact_id": "fact-001",
      "entity_id": "demo-co",
      "reporting_boundary": "demo-co-only",
      "statement_type": "income_statement",
      "period_start": "2026-01-01",
      "period_end": "2026-03-31",
      "reporting_date": null,
      "accounting_framework": "IFRS for SMEs",
      "framework_metadata_status": "user_declared",
      "framework_version": null,
      "original_account_label": "Sales revenue",
      "canonical_concept": "revenue",
      "proposed_concept": null,
      "mapping_status": "user_confirmed",
      "mapping_confirmation": {
        "reference": "confirmation-001",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "mapping-policy.v1"
      },
      "reported_amount": "100000.00",
      "currency_code": "EUR",
      "unit": "currency",
      "scale_multiplier": "1",
      "scale_source": "Statement header declares EUR in base units",
      "scale_confirmation_reference": "scale-confirmation-001",
      "sign_confirmation": null,
      "source_file_reference": "upload-001/statement.csv",
      "source_row_reference": "record-2",
      "notes": null,
      "source_provenance": "Income statement, Q1 2026"
    },
    {
      "fact_id": "fact-002",
      "entity_id": "demo-co",
      "reporting_boundary": "demo-co-only",
      "statement_type": "balance_sheet",
      "period_start": null,
      "period_end": null,
      "reporting_date": "2026-03-31",
      "accounting_framework": "IFRS for SMEs",
      "framework_metadata_status": "user_declared",
      "framework_version": null,
      "original_account_label": "Short-term obligations",
      "canonical_concept": null,
      "proposed_concept": "current_liabilities",
      "mapping_status": "proposed",
      "mapping_confirmation": null,
      "reported_amount": "25000.00",
      "currency_code": "EUR",
      "unit": "currency",
      "scale_multiplier": "1",
      "scale_source": "Statement header declares EUR in base units",
      "scale_confirmation_reference": "scale-confirmation-002",
      "sign_confirmation": null,
      "source_file_reference": "upload-001/statement.csv",
      "source_row_reference": "record-8",
      "notes": null,
      "source_provenance": "Statement of financial position, 2026-03-31"
    },
    {
      "fact_id": "fact-003",
      "entity_id": "demo-co",
      "reporting_boundary": "demo-co-only",
      "statement_type": "cash_flow_statement",
      "period_start": "2026-01-01",
      "period_end": "2026-03-31",
      "reporting_date": null,
      "accounting_framework": "IFRS for SMEs",
      "framework_metadata_status": "user_declared",
      "framework_version": null,
      "original_account_label": "Net cash from operating activities",
      "canonical_concept": null,
      "proposed_concept": null,
      "mapping_status": "unmapped",
      "mapping_confirmation": null,
      "reported_amount": "12000.00",
      "currency_code": "EUR",
      "unit": "currency",
      "scale_multiplier": "1",
      "scale_source": "Statement header declares EUR in base units",
      "scale_confirmation_reference": "scale-confirmation-003",
      "sign_confirmation": null,
      "source_file_reference": "upload-001/statement.csv",
      "source_row_reference": "record-15",
      "notes": null,
      "source_provenance": "Cash flow statement, Q1 2026"
    }
  ]
}
```

In the example, `fact-001` can be a revenue input only if the other required facts pass all eligibility checks. `fact-002` must not be used for current ratio until confirmed. `fact-003` remains a cash-flow fact and is not a substitute for income or balance-sheet values.

## 6. Relationship to existing components

The financial-analysis handoff is:

```text
CSV validation
→ financial fact extraction/assembly
→ proposed account mapping
→ user confirmation
→ canonical financial fact validation
→ Decimal normalization and prepared facts
→ deterministic ratio calculation
→ evidence-linked JSON output
```

The standalone CSV validator in [the package README](../../agensi-skill/README.md) performs deterministic file validation and proposes dataset-family/column candidates. It does **not** extract or create confirmed financial facts, confirm accounting meanings, or validate this financial fact contract. Financial fact extraction/assembly and mapping confirmation are separate stages after CSV preflight.

The CSV validator does not itself extract financial facts, establish account meaning, or create confirmed financial facts. The normalizer and ratio engine consume explicit versioned inputs, independently validate their contracts, and return deterministic, evidence-linked JSON. They use the Python standard library and do not depend on Flask, FAISS, Transformers, external APIs, sibling modules, or LLM arithmetic. Each component is invoked separately; this package has no end-to-end orchestrator. See [the agent architecture](./AGENT_ARCHITECTURE.md) and [the migration map](./MIGRATION_MAP.md).

## 7. Remaining open decisions

- How prepared packages and transformation provenance are persisted, versioned, and retained across sessions.
- The exact supported currency-code registry and handling for non-ISO or multi-currency statements.
- How jurisdictional adoption and effective-date applicability are recorded when the declared framework is known but local endorsement or the applicable period-specific adoption is not established.
- Which aggregation patterns, if any, finance approves for multiple accounts contributing to one canonical concept.
- How user confirmation events are authenticated and audited without retaining unnecessary personal data. Normalizer confirmation references alone are upstream assertions and are not authenticated by that component.
- How source references are represented for files with multiple header rows, merged cells, or multi-line records while preserving stable, reproducible row references.

These are explicit design decisions; no implementation should silently choose them.

## 8. Related documents

- [Financial analysis specification](./FINANCIAL_ANALYSIS_SPEC.md)
- [Independent numerical test cases](./FINANCIAL_TEST_CASES.md)
- [Existing product data contracts](./DATA_CONTRACTS.md)
