---
name: sustainai-finance
description: Use the standalone Agensi Finance tools to validate CSVs, validate and prepare financial facts, calculate five financial ratios, calculate confirmed operational metrics, or build a VSME Basic evidence register.
---

# SustainAI Finance

## 1. Purpose and intended users

This skill describes the standalone, deterministic command-line tools in
`agensi-skill/`. It is intended for implementation engineers, data analysts,
and finance or sustainability reviewers preparing structured data for human
confirmation and review.

The tools are independent components. They do not form an end-to-end
orchestrator: a user or upstream process must create and confirm the JSON
handoff between applicable stages.

## 2. Available capabilities

| Capability | Script | What it does |
|---|---|---|
| CSV preflight and mapping candidates | `scripts/analyze_dataset.py` | Checks CSV structure, classifies candidate dataset families, suggests candidate column mappings, and reports source-row references. It does not create canonical facts or events. |
| Financial fact validation | `scripts/validate_financial_facts.py` | Validates `financial-facts.v1` structure, metadata, mappings, confirmations, amounts, and provenance. It does not normalize amounts or calculate ratios. |
| Financial fact preparation | `scripts/normalize_financial_facts.py` | Revalidates `financial-facts.v1` and emits prepared facts with explicit scale and authorized sign transformations. It does not calculate ratios. |
| Financial ratio calculation | `scripts/calculate_financial_ratios.py` | Independently validates prepared facts and calculates exactly five specified ratios. |
| Operational metrics | `scripts/calculate_operational_metrics.py` | Validates canonical event records and calculates event counts, a decline rate, and conditionally available duration summaries. |
| VSME evidence register | `scripts/build_vsme_evidence_register.py` | Organizes user-supplied evidence and gaps for Basic Module disclosures B1–B11 using the 2026 Official Journal catalogue. |

All scripts are standalone Python programs using the standard library. They do
not import sibling scripts, call external services, or make network requests.

## 3. Supported input formats and schemas

- **CSV preflight:** UTF-8 CSV with a header row. Candidate families are
  `financial_statement_facts`, `operational_transactions`,
  `energy_emissions_activity`, and `sustainability_disclosure_evidence`.
  Family and column matching are suggestions; they do not establish business
  meaning. `--map SOURCE=FIELD` accepts only a candidate allowed by the script.
- **Financial facts:** `financial-facts.v1`, a JSON object with `schema_version`
  and a `facts` array. The same input schema is accepted by the validator and
  normalizer.
- **Prepared financial facts:** `financial-facts-prepared.v1`, containing
  `input_schema_version`, `preparation_status`, `facts`, and `package_issues`,
  in addition to `schema_version`. This is the ratio engine's input; it does not
  consume raw financial facts directly.
- **Operational events:** `operational-events.v1`, with an entity, explicit
  event-type and status mapping tables, and an `events` array. Each event
  contains source and canonical values plus a source reference.
- **VSME evidence:** `vsme-evidence-input.v1`, identifying
  `EU-VSME`, the 2026 Official Journal publication dated 2026-09-21, entity
  context, and evidence items. Numeric values are decimal strings, not JSON
  numbers.

JSON scripts reject unsupported schemas and malformed or duplicate-key JSON;
numeric measures must use the contract's decimal-string representation. Refer
to `docs/product/` for complete field definitions.

## 4. Execution workflow and invocation

Run commands from the `agensi-skill/` directory. Use the script matching the
input contract; no command runs the complete workflow automatically.

```sh
python3 scripts/analyze_dataset.py examples/operational_transactions.csv
python3 scripts/analyze_dataset.py examples/operational_transactions.csv \
  --family operational_transactions \
  --map entity_id=entity_id \
  --map event_id=event_id \
  --map event_timestamp=event_timestamp \
  --map event_type=event_type \
  --map status=status \
  --map source_reference=source_reference

python3 scripts/validate_financial_facts.py examples/financial_facts_valid.json
python3 scripts/normalize_financial_facts.py examples/financial_facts_valid.json
python3 scripts/calculate_financial_ratios.py examples/financial_ratio_calculation_input.json

python3 scripts/calculate_operational_metrics.py examples/operational_events_input.json
python3 scripts/build_vsme_evidence_register.py examples/vsme_evidence_input.json
```

The CSV fixture contains synthetic records. Automatic analysis returns
`needs_user_input` because family and column meanings remain unconfirmed. The
explicit command confirms all six candidate mappings and returns `complete`
for CSV structural validation (4 accepted rows, 0 rejected); neither result
creates canonical operational events.

The CSV checker does not assemble financial facts or canonical events.
Operational metrics require a separately assembled `operational-events.v1`
package. For financial analysis, the caller supplies the `financial-facts.v1`
package to the validator and/or normalizer, then supplies a prepared package to
the ratio engine. Each script can also be invoked by path with its own JSON
input. Use `python3 scripts/<script>.py --help` where supported for CLI details.

Run tests from this directory with:

```sh
python3 -m unittest discover -s tests -v
```

## 5. Output formats and interpretation

Each CLI writes one JSON report to standard output; it does not create an
output file unless the caller redirects stdout.

- **CSV checker:** schema version `1.0`; statuses are `complete`,
  `complete_with_warnings`, `needs_user_input`, or `failed`. Accepted rows
  passed structural checks only; they are not approved for downstream use.
- **Financial validator:** `financial-fact-validation.v1`; status is `valid`,
  `valid_with_warnings`, `needs_user_confirmation`, or `invalid`.
- **Normalizer:** `financial-facts-prepared.v1`; root statuses are `prepared`,
  `prepared_with_warnings`, `needs_user_confirmation`, or `invalid_input`.
  Preparation is not ratio eligibility.
- **Ratio engine:** `financial-ratio-results.v1`; always returns the five
  specified ratio entries. Per-ratio statuses distinguish `calculated`,
  `insufficient_data`, `needs_user_confirmation`, `not_calculated`, and
  `invalid_input`. A zero denominator is `not_calculated`, not a zero result.
- **Operational metrics:** `operational-metrics.v1`; reports accepted and
  excluded records, counts for six statuses, the decline-rate result, optional
  duration summary, diagnostics, and provenance. A partial set may yield
  metrics while warnings and exclusions disclose incomplete input.
- **VSME register:** `vsme-evidence-register.v1`; reports every B1–B11
  datapoint, supplied records and defaults, inventory counts, data-quality
  diagnostics, provenance, and limitations. `generated`,
  `generated_with_warnings`, and `invalid_input` describe processing status,
  not compliance.

Exit codes and size limits are script-specific; consult the relevant product
specification or `--help` before automating around them.

## 6. Evidence provenance and validation principles

- Preserve original values and source references. Candidate mappings are not
  confirmed mappings; explicit user confirmation is required wherever the
  contract calls for it.
- Keep reported, normalized, and calculation amounts distinct. Scale
  multipliers and permitted sign treatment require explicit confirmation.
- Missing values are not zero. A zero is retained only when explicitly
  supplied as a value.
- Do not infer units, currency, periods, boundaries, event meaning,
  applicability, or emission factors. Decimal arithmetic is used where the
  calculation contract requires it; JSON floating-point numbers are not used
  for measures or calculated values.
- Operational status and event-type mappings must be confirmed. Duration
  summaries require confirmed duration semantics; timestamps are not used to
  infer durations.
- VSME applicability and size-dependent voluntary treatment are not inferred.
  Not-applicable and omission treatments require the contract's user-provided
  basis, confirmation, and references. The B1 declaration is user supplied,
  preserved, and labelled unverified. Omitted underlying information is
  excluded from register output.
- Evidence references are treated as inert identifiers: scripts do not open,
  fetch, or execute them.

## 7. Limitations and unsupported claims

These tools do not provide accounting opinions, audits, assurance, legal advice,
legal applicability decisions, certification, or determinations of regulatory
compliance. Financial ratios are analytical calculations, not a financial
health verdict. The VSME register is an evidence organizer, not a compliance
assessment. No component creates missing evidence, invents emission factors,
calculates emissions in the VSME register, or supplies sustainability or
compliance scores, recommendations, or external benchmarks.

Results describe only the supplied data and may not represent complete
business, financial, or disclosure coverage. Human review and confirmation
remain necessary.

## 8. Reference specifications

- `README.md` — component usage and additional behavior.
- `docs/product/DATA_CONTRACTS.md` — CSV and operational handoff contracts.
- `docs/product/FINANCIAL_DATA_CONTRACT.md` and
  `docs/product/FINANCIAL_ANALYSIS_SPEC.md` — financial schemas and methods.
- `docs/product/VSME_EVIDENCE_SPEC.md` — VSME catalogue and evidence contract.
