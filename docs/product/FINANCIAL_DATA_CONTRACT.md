# SustainAI Finance — Financial Statement Fact Contract

**Status:** Proposed Milestone 2 contract; finance and data review required before implementation.
**Purpose:** Define the provenance-preserving input model for deterministic ratio analysis. This is a specification, not an implemented schema or accounting standards compliance engine.

## 1. Contract principles

Represent each reported account/concept as an individual statement fact. Do not start from precomputed ratios or aggregate KPI columns. Preserve the source amount, label, context, and source reference so a reviewer can trace every result back to its evidence.

- A fact records either a **flow over a reporting period** or a **balance at one reporting date**. They are not interchangeable.
- `income_statement` and `cash_flow_statement` facts require a start and end date. `balance_sheet` facts require a reporting date. Do not substitute one kind of date for another.
- The source facts remain unchanged. Any normalization, mapping confirmation, or aggregation is explicit, versioned, and traceable. Scale normalization preserves the reported amount and records the user-confirmed multiplier and derived amount.
- Preparation keeps three separate amounts: the exact `reported_amount`; `normalized_amount` after the explicitly confirmed positive fact-level scale multiplier; and `calculation_amount` after any explicitly confirmed sign treatment. The normalizer preserves all input fields and adds these derived fields; it never calculates ratios.
- Missing, blank, zero, not applicable, and malformed values are distinct states. A missing amount is never filled with zero.
- Proposed mappings are candidates, not facts about meaning. Only a user-confirmed mapping is eligible to supply an initial ratio.
- Amounts are represented as exact decimal strings, not binary floating-point JSON numbers.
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
| `reported_amount` | Required for analysis | Exact decimal string parsed from the statement, retaining its reported sign. A blank is represented as missing with a validation issue, not `"0"`. |
| `currency_code` | Monetary facts | Currency explicitly declared by the source/user (ISO 4217 code where applicable). Do not infer from locale, symbol, or entity location. |
| `unit` | Required | Unit represented by the reported amount (for ratios in this milestone, a monetary unit). |
| `scale_multiplier` | Required for analysis | Explicit positive decimal multiplier to base currency units (for example, `1000` for amounts explicitly reported in thousands); use `1` only when base units are explicitly established. The multiplier must be user-confirmed. |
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

The prepared fact preserves every source field and adds `reported_amount`, `normalized_amount`, `sign_normalization`, `calculation_amount`, `preparation_status`, and `issues`. Missing or unresolved amount/scale never becomes zero. Unresolved mapping or sign confirmation may allow a valid normalized amount to be retained, but `calculation_amount` remains null. Only negative COGS may be sign-transformed, with its negative normalized amount retained and its calculation amount made positive under the specific confirmation treatment. Other confirmed unusual negative values keep their reported sign.

The normalizer uses Python `Decimal` with 34 significant digits and `ROUND_HALF_EVEN`; input decimal and multiplier strings have a 128-character limit and derived plain-decimal strings have a 256-character limit. It preserves currency without conversion. Confirmation references are retained upstream assertions, not independently authenticated actor/event evidence. A `prepared` fact is amount-transformation complete only; a ratio engine must repeat cross-fact eligibility checks.

### 4.2.2 Deterministic ratio engine

The standalone ratio engine consumes the prepared package, `financial-facts-prepared.v1`, and emits `financial-ratio-results.v1`. It does not import the validator or normalizer; it independently rechecks the input structure, fact status, mapping confirmation, framework metadata, source references, dates, currency/unit, scale confirmation, sign treatment, decimal values, duplicate IDs, and cross-fact compatibility. It uses only Python's standard library and calculates no ratios other than the five specified in the [analysis specification](./FINANCIAL_ANALYSIS_SPEC.md).

The engine selects candidates only by exact `canonical_concept` or `proposed_concept` equality with a required concept. Proposed mappings are retained as candidates but are never promoted to confirmed. Because this milestone has no period/entity selector or aggregation rule, more than one candidate for any required concept blocks that ratio with `needs_user_confirmation` and `conflicting_facts`; the engine does not choose, sum, average, or discard a fact. Duplicate fact IDs are invalid. Unrelated facts are not used.

Ratio formulas use only each prepared fact's `calculation_amount`. As an input-integrity check only, the engine recomputes `reported_amount × scale_multiplier` with the normalizer's 34-significant-digit `ROUND_HALF_EVEN` context and canonical plain-decimal formatting, then compares it with `normalized_amount`. A mismatch is `invalid_input` with `normalized_amount_mismatch`; the check never repairs or replaces any amount, and its recomputed value is never used in a ratio. The engine does not rescale for calculations, use absolute values, or alter signs. It requires the same entity, reporting boundary, declared framework/basis, currency, and exact flow period or balance reporting date. Confirmed facts may have different original scale multipliers because normalization has already converted their calculation amounts to base currency units; each source reference retains the multiplier, source, and confirmation reference.

Framework compatibility is explicit: different declared frameworks or known versions require confirmation; one known version and one unknown version requires confirmation. If the framework itself is unknown, calculation is blocked. When the same user-declared framework is present and all relevant mappings/classifications have valid user confirmations, two unknown versions may proceed; this relies on those confirmations resolving the relevant mapping/classification, not on an inferred framework version. The engine does not validate complete accounting-standards compliance.

Each result preserves formula-operand ordering in `input_fact_ids` and the parallel `source_references` array, with candidate fact IDs sorted lexicographically within each operand. The source reference carries reported, normalized, and calculation amounts, currency, framework/version, scale confirmation, sign confirmation, sign-normalization details, and source file/row. If a candidate's ID or source path is malformed, the result is `invalid_input`; unusable ID/reference strings are represented as empty strings and unsafe source paths are not echoed.

The output always contains all five ratio entries. Every entry has an explicit status, formula and version, units, context, candidate IDs, provenance, reason, and limitations. `calculated` is the only status with a numeric `value` and `display_value`; those values are strings, never JSON numbers. `value` uses the 34-significant-digit Decimal result serialized in plain notation. `display_value` is rounded separately to two places using `ROUND_HALF_EVEN`; it is never fed back into a calculation. Debt ratio stores the fractional result and presents its percentage only as `display_value`. A valid zero denominator is `not_calculated` with `zero_denominator`; missing facts are `insufficient_data`; unresolved mappings, signs, or dimensions are `needs_user_confirmation`; malformed or structurally contradictory facts are `invalid_input`.

The ratio engine reads at most 5 MiB and 100,000 facts and limits output to 10 MiB. It rejects duplicate JSON keys, JSON numeric values, malformed/non-finite decimal strings, and malformed prepared schemas. It performs no FX conversion, cross-fact aggregation, scoring, benchmarking, emissions calculations, or recommendations. Run it from `agensi-skill/`:

```text
python scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
```

The input and expected output are [the prepared ratio input](../../agensi-skill/examples/financial_ratio_calculation_input.json) and [the ratio result](../../agensi-skill/examples/financial_ratio_calculation_output.json).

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

The standalone CSV validator in [agensi-skill](../../agensi-skill/README.md) performs deterministic file validation and proposes dataset-family/column candidates. It does **not** extract or create confirmed financial facts, confirm accounting meanings, or validate this financial fact contract. Financial fact extraction/assembly and mapping confirmation are separate stages after CSV preflight.

The CSV validator does not itself extract financial facts, establish account meaning, or create confirmed financial facts. The standalone calculation component must remain independent: the normalizer and future ratio engine consume an explicit package, revalidate their inputs, and return deterministic, evidence-linked JSON. They must not depend on Flask, FAISS, Transformers, external APIs, sibling modules, or LLM arithmetic. Keep them separate from the existing Flask application and original AI modules. See [the agent architecture](./AGENT_ARCHITECTURE.md) and [the migration map](./MIGRATION_MAP.md).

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
