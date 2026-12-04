# Agensi standalone finance and sustainability components

Agensi contains six independent standalone Python CLI components:

1. Dataset analysis.
2. Financial fact validation.
3. Financial fact normalization.
4. Financial ratio calculation.
5. Operational metrics calculation.
6. VSME evidence-register generation.

Each component accepts its own input contract and can be run independently.
The package does not provide an integrated end-to-end orchestrator: any
handoffs between stages, including required user confirmations, are explicit.
These tools do not import from or modify the Flask application.

## Python runtime

The standalone scripts require Python 3.11 or newer. Python 3.9 and 3.10 are
not supported. The complete test suite has been run locally on Python 3.11 and
3.12; Python 3.13 and newer have not been verified in this checkout.

Agensi's packaging documentation describes scripts running unchanged as
temporary files in the buyer's session, but does not specify that session's
Python version. Confirm that the execution environment provides Python 3.11 or
newer; compatibility with an unspecified hosted runtime is not guaranteed.
The repository-relative commands below are for local checkout use; agents
running under Agensi must follow the temporary-file workflow in `SKILL.md`.

## Run

From this directory:

```text
python3 scripts/analyze_dataset.py examples/operational_transactions.csv
```

The command writes one JSON report to standard output. It returns exit code `2` when analysis status is `failed`; `needs_user_input` is a successfully generated report, not a validation success. No output file is created unless the caller redirects stdout.

Declare a family and explicitly confirm individual candidate mappings when known:

```text
python3 scripts/analyze_dataset.py examples/operational_transactions.csv \
  --family operational_transactions \
  --map entity_id=entity_id \
  --map event_id=event_id \
  --map event_timestamp=event_timestamp \
  --map event_type=event_type \
  --map status=status \
  --map source_reference=source_reference
```

The included CSV contains synthetic records. Automatic analysis returns
`needs_user_input` until the family and column meanings are confirmed. The
explicit mappings produce `complete` for CSV structural validation only; the
validator does not create canonical operational events.

`--map SOURCE=FIELD` can be repeated. The selected target must be among the script's documented candidates for that source column and family. Rejected/unknown mappings remain questions; the script never accepts arbitrary remappings as established fact.

Run the standard-library tests from this directory:

```text
python3 -m unittest discover -s tests -v
```

## Supported dataset-family candidates

Family and field matching is based only on normalized header names. It produces candidates and questions; it cannot establish a column's business meaning. Four supported family identifiers are:

- `financial_statement_facts`
- `operational_transactions`
- `energy_emissions_activity`
- `sustainability_disclosure_evidence`

Fields and aliases follow [the product data contracts](docs/product/DATA_CONTRACTS.md). A family is a detected candidate, not an accepted declaration. Missing required headers, unsupported columns, duplicate headers, ties, and non-canonical header aliases require review. Currency, units, periods, accounting basis, scope, and boundary must be confirmed by the user before downstream analysis.

Operational classification is conservative: all required event-level fields (`entity_id`, `event_id`, `event_timestamp`, `event_type`, `status`, and `source_reference`, including documented aliases) must appear before the family can be proposed. `txn_volume`, `decline_rate`, and `delay_hours` do not establish transaction semantics or map to operational fields.

## Deterministic operational metrics

The CSV validator emits candidate mappings and source-row references, not canonical event records. Confirm mappings upstream and provide an `operational-events.v1` JSON package to `scripts/calculate_operational_metrics.py`; this script does not read CSV or infer mappings.

Run from this directory:

```text
python3 scripts/calculate_operational_metrics.py examples/operational_events_input.json
```

Each event carries source and canonical event-type/status values. Root-level mapping tables associate source values with canonical values and confirmation references. Unconfirmed mappings are excluded, preserved in diagnostics, and prevent a reliable decline rate. The root entity must match each event. Timestamps require an explicit UTC offset; decimal quantities, amounts, and durations are strings.

The output is `operational-metrics.v2`. Each processed input row appears exactly once in `provenance_registry` with a deterministic row-based `provenance_id`, canonical event details, mapping IDs, acceptance/exclusion state, per-metric eligibility, and validation information. `mapping_definitions` stores each mapping and its confirmation reference once. Metric results, status groups, diagnostics, and duplicate groups point to registry entries by provenance ID; resolve event IDs and source references through that registry. No full provenance objects or mapping-confirmation objects are repeated in metric results.

All six canonical statuses are counted. The rate is `declined / (approved + declined) × 100`; pending, reversed, void, and unknown are excluded. A metric whose relevant records were excluded can retain its value with status `partial` and reason `excluded_input_records`; unrelated invalid fields do not make every metric partial. Package statuses retain the precedence `invalid_input`, `needs_user_confirmation`, `insufficient_data`, `calculated_with_warnings`, `calculated`. A package may be `invalid_input` while a metric remains `calculated` or `partial`. No amounts or quantities are summed.

Duration summaries use supplied `duration_seconds` only when start/end and timezone semantics are confirmed. The median uses Decimal arithmetic; p95 is nearest rank (`ceil(0.95 × n)`). Missing or unconfirmed semantics leave the summary unavailable. Results describe the supplied records only and do not imply complete business coverage.

Limits are 5 MiB per JSON input, an absolute 100,000-row safety guard, 2,048 characters for text references, and 10 MiB for serialized output. The row guard is not a guaranteed supported capacity; effective capacity depends on both byte limits and the input. If complete output exceeds 10 MiB, the CLI returns a minimal `output_too_large` error envelope without metrics or truncated provenance (exit code 4). Normal package statuses are `calculated`, `calculated_with_warnings`, `needs_user_confirmation`, `insufficient_data`, and `invalid_input`. Currency values are checked for three-uppercase-letter code shape, not against an ISO currency registry.

**v1-to-v2 migration:** Input remains `operational-events.v1` and the command is unchanged. Replace v1 nested reference objects with `provenance_registry` lookups; use mapping IDs to resolve `mapping_definitions`; handle metric status `partial` and the `output_too_large` envelope.

Run the operational-specific tests with:

```text
python3 -m unittest discover -s tests -p 'test_operational_metrics.py' -v
```

Expected behavior is summarized in [the P1.4 operational test cases](docs/product/OPERATIONAL_TEST_CASES.md).

## 2026 VSME Basic evidence register

`scripts/build_vsme_evidence_register.py` consumes `vsme-evidence-input.v1`.
It emits `vsme-evidence-register.v1` by default, preserving the existing V1
contract, or emits the additive `vsme-evidence-register.v2` contract when
explicitly selected:

```text
python3 scripts/build_vsme_evidence_register.py examples/vsme_evidence_input.json
python3 scripts/build_vsme_evidence_register.py --output-version v2 examples/vsme_evidence_input.json
```

The embedded catalogue is based on Commission Delegated Regulation (EU)
2026/1560, Annex I — Voluntary Standard, but has not been fully reconciled line
by line and must not be treated as exhaustive. Annex I, Appendix C contains
background information for financial market participants; Annex II contains
value-chain-cap datapoints. CSV validation and candidate mapping do not create
confirmed disclosure evidence; a user/adviser must assemble and confirm the
JSON handoff. Evidence references are inert identifiers and are not opened or
fetched. Status (`available`, `partially_available`, `missing`,
`not_applicable`, `unable_to_assess`) is separate from reporting treatment
(`reported`, `not_reported_voluntary`, `omitted_under_standard_exception`,
`undetermined`). Missing evidence is not zero, conditional datapoints default
to unable-to-assess, and size-dependent voluntary treatment is never inferred
from employee count.

The tool is an evidence organizer/register generator, not a legal applicability
engine or compliance assessment. It does not certify VSME compliance,
determine complete undertaking eligibility, guarantee disclosure completeness,
provide audit assurance, or fully validate every Annex I applicability rule.
It records only supplied values, performs no emissions/energy calculation,
and does not emit a readiness or confidence score. Information omitted under
the Standard's paragraph 22 exception requires a B1 cross-reference; omitted
values, units, dimensions, boundary, applicability details, notes, and
evidence references are excluded from output. Workforce and health-and-safety
inputs must remain aggregate.

V2 adds structured limitations, records user-declared `not_applicable` as
unverified, reports Option A/B and Basic/Comprehensive generation separately,
and distinguishes generated catalogue records from supplied and linked
evidence. Option B does not cause this component to generate Comprehensive
datapoints; disclosure completeness remains `not_assessed`. V2 compares only
the entity's explicit preceding-year average employee field to the 1,000
threshold in Annex I, paragraph 2 and never determines overall eligibility.
This threshold is separate from Annex II's 10-employee value-chain-cap
categories.

V2 warns, without making legal determinations, when the reporting date is
outside the declared period, when the supplied average exceeds 1,000, when
employee provenance is incomplete, and when B3 total-energy is declared
`not_applicable` without establishing paragraph 32's voluntary treatment for
undertakings with 10 employees or fewer. Different evidence `as_of_date`
values are shown for review; they are not required to equal the reporting
date.

Limits are 5 MiB input, 100,000 evidence items, 2,048 characters per text value, and 10 MiB serialized output. CLI exits `0` for generated registers including warnings, `4` for invalid input or limits, `5` for unreadable/non-UTF-8 input, and `2` for usage errors. The full contract, catalogue, omissions, and limitations are in [VSME_EVIDENCE_SPEC.md](docs/product/VSME_EVIDENCE_SPEC.md); expected scenarios are in [VSME_TEST_CASES.md](docs/product/VSME_TEST_CASES.md).

Run its focused tests with:

```text
python3 -m unittest discover -s tests -p 'test_vsme_evidence_register.py' -v
```

Aggregate KPI-style CSVs (for example, columns such as `txn_volume`,
`decline_rate`, `carbon_intensity`, or `sustainability_score`) are not
event-level transaction records and are not mapped to canonical fields by this
milestone. Their values are not treated as validated benchmarks.

## Validation behavior and limits

- Reads UTF-8 CSV (including a UTF-8 BOM) using only Python's standard library.
- Default hard limits: 5 MiB file, 100,000 data records, 256 columns, and 256 KiB per field.
- Detects empty files/header rows, blank header cells, duplicate headers, malformed quoting, row-width mismatches, missing cells, invalid finite-decimal fields, malformed declared ISO dates/timestamps, and exact duplicate-row candidates.
- A blank is counted as missing; numeric zero is retained and counted separately. Duplicate candidates are reported but never removed.
- `accepted_rows` counts structurally valid CSV records under the checks applicable to the selected mappings. It does not mean rows have been approved for financial or sustainability analysis.
- Mixed confirmed currencies, units, accounting bases, scopes, boundaries, or reporting dates are flagged for confirmation; values themselves are not repeated in those questions.
- Source rows refer to physical CSV line numbers where each record begins. Multiline records are supported.
- Raw row values are never copied into the report or logged. The analyzer does not execute spreadsheet formulas or cell text, make network calls, invoke shell commands, load external APIs, or import sibling modules.
- Validation is syntactic and schema-oriented only. It does not calculate financial ratios, classify ESG performance, calculate emissions, or create recommendations.

Status values:

- `complete`: all parsed records passed and no unresolved mapping questions remain.
- `complete_with_warnings`: parsing completed, with missing values, duplicates, or other non-fatal findings.
- `needs_user_input`: family, mapping, or schema context needs human confirmation.
- `failed`: unreadable/empty/oversized input, malformed CSV parsing, no data records, or processing limit exceeded. Partial row references remain in the report when available.

The JSON output shape is demonstrated in [examples/sample_output.json](examples/sample_output.json).

## Financial fact contract validator

`scripts/validate_financial_facts.py` independently validates a JSON package conforming to `financial-facts.v1`. It uses only Python's standard library and has no Flask, sibling-script, external API, or network dependency.

Run from this directory:

```text
python3 scripts/validate_financial_facts.py examples/financial_facts_valid.json
```

The script can also be invoked by absolute path from another working directory; the input path is interpreted relative to the caller's current directory. Use `--help` for CLI usage. It writes one versioned validation report to stdout and no diagnostics or raw financial records to stderr.

Exit codes:

- `0`: `valid` or `valid_with_warnings`.
- `3`: `needs_user_confirmation`; the package is structurally usable but has incomplete or unconfirmed facts/mappings.
- `4`: `invalid`; schema, fact, JSON, or configured size/count validation failed.
- `5`: input file is unreadable or is not valid UTF-8.
- `2`: command-line usage error (including a missing file argument).

The validator checks schema version, fact identifiers, statement and temporal shape, actual ISO calendar dates, declared/unknown framework metadata, supported concepts and mapping confirmation, decimal-string amounts, currency/unit and scale metadata, conditional sign confirmation, safe provenance references, duplicate facts, and staged-upload completeness. `valid` means the fact package passed this contract validator; it is not a ratio result, calculation-readiness claim, or accounting-compliance conclusion. Unmapped/proposed facts and incomplete required metadata remain `needs_user_confirmation`; missing values are never treated as zero.

The input is limited to 5 MiB and 100,000 facts. Duplicate JSON object keys and non-standard numeric constants such as `NaN` and `Infinity` are rejected. Monetary amounts and scale multipliers must be finite decimal strings. The validator preserves reported amounts and validates sign-confirmation metadata but does not normalize scales, transform signs, convert currencies, calculate ratios, or generate scores/recommendations. Negative operating and net income are accepted as reported losses without sign normalization; unusual negative revenue/asset/liability values and negative COGS require the contract's structured treatment confirmation.

See [the valid fact package](examples/financial_facts_valid.json) and [its validation output](examples/financial_fact_validation_output.json). Tests are run together with the existing CSV validator tests using:

```text
python3 -m unittest discover -s tests -v
```

## Decimal financial fact normalizer

`scripts/normalize_financial_facts.py` independently revalidates a `financial-facts.v1` package and prepares amount representations for later ratio analysis. It uses only Python's standard library; it does not import the validator or any sibling module.

Run from this directory:

```text
python3 scripts/normalize_financial_facts.py examples/financial_facts_normalization_input.json
```

The script writes one `financial-facts-prepared.v1` JSON report to stdout. Exit codes are `0` for `prepared` or `prepared_with_warnings`, `3` for `needs_user_confirmation`, `4` for `invalid_input`, `5` for unreadable or non-UTF-8 input, and `2` for command-line usage errors.

Each prepared fact retains its original fields and adds `reported_amount`, `normalized_amount`, `sign_normalization`, `calculation_amount`, `preparation_status`, and `issues`. `reported_amount` is copied exactly, including formatting. `normalized_amount` uses only the explicitly confirmed fact-level positive `scale_multiplier`; `calculation_amount` applies only an explicitly authorized negative-COGS transformation. Scale confirmation references (including a multiplier of `1`) are preserved as upstream assertions; this component does not authenticate the actor or event. Currency is never converted. Missing amounts never become zero, and unresolved mapping, scale, or sign information cannot produce a calculation-ready amount.

Decimal arithmetic uses a 34-significant-digit context and `ROUND_HALF_EVEN`. Arithmetic that loses non-zero significant digits at that precision is rejected as `invalid_input` with `decimal_precision_exceeded`; mathematically exact operations remain acceptable, including those that discard only insignificant trailing zeros. Input amount and multiplier strings are limited to 128 characters; derived plain-decimal strings are limited to 256 characters and contain no exponent or insignificant trailing zeroes. Negative zero serializes as `"0"`. Input files are limited to 5 MiB, packages to 100,000 facts, and serialized output to 10 MiB. Duplicate JSON object keys, non-finite numeric constants, malformed types/dates, invalid metadata, duplicate fact identifiers, and duplicate canonical contexts are rejected or blocked for confirmation.

Fact statuses are `prepared`, `needs_user_confirmation`, and `invalid_input`. Root statuses are `prepared`, `prepared_with_warnings`, `needs_user_confirmation`, and `invalid_input`, with invalid input taking precedence over confirmation needs, then warnings. `prepared` means amount transformation is complete only: it is not ratio eligibility. The ratio engine must independently validate cross-fact compatibility. This component does not calculate ratios, aggregate facts, calculate emissions, scores, benchmarks, or recommendations.

Examples: [normalization input](examples/financial_facts_normalization_input.json) and [prepared output](examples/financial_facts_normalization_output.json). Run the new and existing tests together with `python3 -m unittest discover -s tests -v`.

## Deterministic financial ratio engine

`scripts/calculate_financial_ratios.py` independently validates a `financial-facts-prepared.v1` package and calculates exactly five ratios: gross profit margin, operating profit margin, net profit margin, current ratio, and debt ratio (`total_liabilities / total_assets`). It uses only Python's standard library and imports no sibling scripts or external services. V1 remains the default and preserves its package-wide candidate behavior. V2 is opt-in and evaluates facts in independent flow-period and stock-date groups.

Run from this directory:

```text
python3 scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v1 examples/financial_ratio_calculation_input.json
python3 scripts/calculate_financial_ratios.py --output-version v2 examples/financial_ratio_calculation_v2_input.json
python3 scripts/calculate_financial_ratios.py --output-version v2 examples/financial_ratio_calculation_v2_mixed_input.json
```

The default and explicit V1 invocation write one `financial-ratio-results.v1` object with all five ratio entries, whether calculated or blocked. V2 writes `financial-ratio-results.v2`, with independent groups keyed by entity, reporting boundary, statement family/type, exact period or reporting date, framework metadata/version, currency, and unit. Each flow group has three margins; each stock group has current and debt ratios. Scale multiplier is not a grouping key. Unresolved facts remain outside identifiable groups and do not change arbitrary group status. Successful groups remain in the output when another group is incomplete or invalid, provided output preflight passes.

Both versions use `calculation_amount` only. For input integrity, the engine separately verifies that `normalized_amount` matches `reported_amount × scale_multiplier` using the normalizer's 34-digit `ROUND_HALF_EVEN` arithmetic and plain-decimal formatting; mismatch is `invalid_input / normalized_amount_mismatch` and is never corrected or used in calculations. The engine preserves formula-ordered fact IDs and source references and checks context, mapping, scale, sign, duplicate candidates, dates, and decimal values. Proposed mappings, unresolved confirmations, ambiguous candidates, and incompatible contexts are never silently selected or aggregated.

Calculations use `Decimal`, 34 significant digits, and `ROUND_HALF_EVEN`. `value` is the full calculation result as a plain decimal string; `display_value` is separately rounded to two decimal places. Debt ratio is stored as a fraction and displayed as a percentage. Statuses are `calculated`, `insufficient_data`, `needs_user_confirmation`, `not_calculated`, and `invalid_input`. A zero denominator uses `not_calculated / zero_denominator`; missing facts are never zero. V2 group status reflects only that group's ratios. Package status is `not_calculated` if no ratio calculates, `partial` if at least one calculates but another is blocked or any invalid/unresolved condition exists, otherwise `calculated`. Package status and exit code are independent.

V2 limits input to 5 MiB and 100,000 facts; output is limited to 10 MiB including the final newline. Preflight serializes a conservative upper-bound report, including repeated IDs/references, unresolved facts, diagnostics, and coverage, with bounded result strings and no diagnostic truncation. An oversized report returns the fixed `output_too_large` envelope before ratio evaluation. Exit codes: `0` calculated; `3` incomplete/confirmation-required/unresolved without invalidity; `4` invalid fact/package or input/output/fact-count limit; `5` unreadable or invalid UTF-8 input; `2` command-line usage error. V1 remains default; V2 must be selected explicitly.

Examples: [V1 prepared ratio input](examples/financial_ratio_calculation_input.json) and [V1 output](examples/financial_ratio_calculation_output.json); [V2 multi-period input](examples/financial_ratio_calculation_v2_input.json) and [actual output](examples/financial_ratio_calculation_v2_output.json); [V2 mixed flow/stock input](examples/financial_ratio_calculation_v2_mixed_input.json) and [actual output](examples/financial_ratio_calculation_v2_mixed_output.json). See [financial data contract](docs/product/FINANCIAL_DATA_CONTRACT.md), [analysis specification](docs/product/FINANCIAL_ANALYSIS_SPEC.md), and [acceptance cases](docs/product/FINANCIAL_TEST_CASES.md). Run ratio and existing validator/normalizer tests together:

```text
python3 -m unittest discover -s tests -v
```

## Agensi compatibility

`scripts/analyze_dataset.py` is self-contained and uses only the Python standard library. It has no Flask, FAISS, Transformers, or sibling-script dependency. The input and row limits bound parsing and report size. The script is intended to remain below Agensi's 20 KB per-script logic guideline; verify the exact packaged script size and target-platform behavior during packaging.
