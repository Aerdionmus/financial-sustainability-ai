# SustainAI Finance CSV validator

This folder is an isolated first implementation milestone for Agensi.io. It provides deterministic CSV structure checks, tentative dataset-family classification, candidate column mappings, and source-row references. It does not import from or modify the Flask application.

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

The output is `operational-metrics.v1`. It reports input rows, accepted unique event count, missing IDs, duplicate groups/rows, invalid and unconfirmed records, six canonical status counts, decline rate, duration summary, diagnostics, and source references. All records sharing a duplicate ID are quarantined. Decline rate is `declined / (approved + declined) × 100`; pending, reversed, void, and unknown are excluded. No amounts or quantities are summed.

Duration summaries use supplied `duration_seconds` only when start/end and timezone semantics are confirmed. The median uses Decimal arithmetic; p95 is nearest rank (`ceil(0.95 × n)`). Missing or unconfirmed semantics leave the summary unavailable. Results describe the supplied records only and do not imply complete business coverage.

Limits are 5 MiB per JSON input, 100,000 events, 2,048 characters for text references, and 10 MiB for output. Overall status is `calculated`, `calculated_with_warnings`, `needs_user_confirmation`, `insufficient_data`, or `invalid_input`. Currency values are checked for three-uppercase-letter code shape, not against an ISO currency registry.

Run the operational-specific tests with:

```text
python3 -m unittest discover -s tests -p 'test_operational_metrics.py' -v
```

Expected behavior is summarized in [the P1.4 operational test cases](docs/product/OPERATIONAL_TEST_CASES.md).

## 2026 VSME Basic evidence register

`scripts/build_vsme_evidence_register.py` consumes a canonical `vsme-evidence-input.v1` JSON package and emits a `vsme-evidence-register.v1` register for every B1–B11 datapoint:

```text
python3 scripts/build_vsme_evidence_register.py examples/vsme_evidence_input.json
```

The 2026 Official Journal catalogue is embedded in the standalone script. CSV validation and candidate mapping do not create confirmed disclosure evidence; a user/adviser must assemble and confirm the JSON handoff. Evidence references are inert identifiers and are not opened or fetched. Status (`available`, `partially_available`, `missing`, `not_applicable`, `unable_to_assess`) is separate from reporting treatment (`reported`, `not_reported_voluntary`, `omitted_under_standard_exception`, `undetermined`). Missing evidence is not zero, conditional datapoints default to unable-to-assess, and size-dependent voluntary treatment is never inferred from employee count.

The tool is an evidence organizer, not a legal applicability engine, compliance assessment, certification, or assurance tool. It records only supplied values, performs no emissions/energy calculation, and does not emit a readiness or confidence score. Information omitted under the Standard's exception requires a B1 cross-reference; omitted values, units, dimensions, boundary, applicability details, notes, and evidence references are excluded from output. Workforce and health-and-safety inputs must remain aggregate.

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

Decimal arithmetic uses 34 significant digits and `ROUND_HALF_EVEN`. Input amount and multiplier strings are limited to 128 characters; derived plain-decimal strings are limited to 256 characters and contain no exponent or insignificant trailing zeroes. Negative zero serializes as `"0"`. Input files are limited to 5 MiB, packages to 100,000 facts, and serialized output to 10 MiB. Duplicate JSON object keys, non-finite numeric constants, malformed types/dates, invalid metadata, duplicate fact identifiers, and duplicate canonical contexts are rejected or blocked for confirmation.

Fact statuses are `prepared`, `needs_user_confirmation`, and `invalid_input`. Root statuses are `prepared`, `prepared_with_warnings`, `needs_user_confirmation`, and `invalid_input`, with invalid input taking precedence over confirmation needs, then warnings. `prepared` means amount transformation is complete only: it is not ratio eligibility. The ratio engine must independently validate cross-fact compatibility. This component does not calculate ratios, aggregate facts, calculate emissions, scores, benchmarks, or recommendations.

Examples: [normalization input](examples/financial_facts_normalization_input.json) and [prepared output](examples/financial_facts_normalization_output.json). Run the new and existing tests together with `python3 -m unittest discover -s tests -v`.

## Deterministic financial ratio engine

`scripts/calculate_financial_ratios.py` independently validates a `financial-facts-prepared.v1` package and calculates exactly five ratios: gross profit margin, operating profit margin, net profit margin, current ratio, and debt ratio (`total_liabilities / total_assets`). It uses only Python's standard library and imports no sibling scripts or external services.

Run from this directory:

```text
python3 scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json
```

The script writes one `financial-ratio-results.v1` JSON object to stdout. The result always includes all five ratio entries, whether calculated or blocked. Ratio formulas use `calculation_amount` only. For input integrity, the engine separately verifies that `normalized_amount` matches `reported_amount × scale_multiplier` using the normalizer's 34-digit `ROUND_HALF_EVEN` arithmetic and plain-decimal formatting; a mismatch is `invalid_input` (`normalized_amount_mismatch`) and is never corrected. The verification result is not used in calculations. The engine preserves formula-ordered fact IDs and matching source references, and independently checks entity, reporting boundary, framework/version, currency, flow period/reporting date, mapping, scale, sign, duplicate candidates, dates, and decimal values. Proposed mappings, unresolved confirmations, ambiguous candidates, and incompatible contexts are never silently selected or aggregated.

Calculations use `Decimal`, 34 significant digits, and `ROUND_HALF_EVEN`. `value` is the full calculation result as a plain decimal string; `display_value` is separately rounded to two decimal places. Debt ratio is stored as a fraction and displayed as a percentage. No currency conversion, `abs()`, implicit rescaling, ratio aggregation, benchmarks, financial-health scores, emissions, or recommendations are performed.

Statuses are `calculated`, `insufficient_data`, `needs_user_confirmation`, `not_calculated`, and `invalid_input`. Only calculated results have numeric strings. A zero denominator uses `not_calculated` with `zero_denominator`; missing facts are never replaced with zero. CLI exit codes are `0` when all ratios calculate, `3` when any ratio is unresolved or not calculated, `4` for invalid input, `5` for unreadable or non-UTF-8 input, and `2` for command-line usage errors. Input is limited to 5 MiB and 100,000 facts; output is limited to 10 MiB.

Examples: [prepared ratio input](examples/financial_ratio_calculation_input.json) and [expected ratio output](examples/financial_ratio_calculation_output.json). Run ratio and existing validator/normalizer tests together:

```text
python3 -m unittest discover -s tests -v
```

## Agensi compatibility

`scripts/analyze_dataset.py` is self-contained and uses only the Python standard library. It has no Flask, FAISS, Transformers, or sibling-script dependency. The input and row limits bound parsing and report size. The script is intended to remain below Agensi's 20 KB per-script logic guideline; verify the exact packaged script size and target-platform behavior during packaging.
