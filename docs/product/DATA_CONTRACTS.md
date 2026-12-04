# SustainAI Finance — Canonical Data Contracts

**Status:** Proposed CSV contracts and illustrative examples. Examples are fictional and are not dataset baseline results.

## 1. File and value conventions

- UTF-8 CSV with a header row; RFC 4180-style quoting. Empty cells mean “not supplied,” never numeric zero.
- Use ISO-8601 dates (`YYYY-MM-DD`) and timestamps with explicit UTC offset. Use decimal values with `.` as decimal separator; do not infer locale conventions.
- Use ISO 4217 currency codes (for example `EUR`, `USD`) and explicit units. Do not convert currency unless the user supplies or approves an exchange-rate source, date, and method.
- Keep original files and source row numbers. Canonicalization must create a traceable mapped value; it must not overwrite the source.
- Unknown categorical values are rejected for mapping or set to an explicit `unknown` state pending user confirmation; do not guess.
- The data model requires an entity, reporting period or as-of date, reporting boundary, and source reference before a value can support a cross-period or disclosure claim.
- Suggested filenames are descriptive; users may upload one or more CSVs. A file's extension alone does not establish its semantic type.

## 2. Financial statement facts

One row represents one mapped statement line for one entity and period/date.

### 2.1 Schema

| Field | Type / allowed values | Required | Meaning and validation |
|---|---|---:|---|
| `entity_id` | String | Yes | Stable user-defined entity identifier |
| `statement_type` | `income_statement`, `balance_sheet`, `cash_flow` | Yes | Statement family |
| `period_start` | ISO date | For income/cash flow | First day covered by a flow statement |
| `period_end` | ISO date | For income/cash flow | Last day covered; must be on/after start |
| `as_of_date` | ISO date | For balance sheet | Point-in-time statement date |
| `canonical_metric` | Controlled code | After mapping | Metric such as `revenue`, `current_assets`, `operating_cash_flow`; ambiguous source labels require confirmation |
| `account_code` | String | Recommended | Original account identifier, if supplied |
| `account_name` | String | Yes | Original source label |
| `amount` | Decimal | Yes | Mapped amount in the stated currency; preserve sign and record any approved sign normalization |
| `currency` | ISO 4217 code | Yes | Currency of amount |
| `accounting_basis` | String/code | Yes | User-declared basis/standard; do not infer from country or file name |
| `consolidation_boundary` | String | Yes | Entity/group and included operations/sites |
| `source_reference` | String | Yes | File, sheet/table if applicable, and original row or record locator |

For flow statements, `period_start` and `period_end` are required and `as_of_date` is empty. For balance sheets, `as_of_date` is required and flow-period fields are empty. Reject contradictory date combinations. The canonical metric mapping must preserve the original amount and any sign/aggregation transformation.

### 2.2 Illustrative records

Fictional values; the records show normalized fact rows, not financial advice or a benchmark.

```csv
entity_id,statement_type,period_start,period_end,as_of_date,canonical_metric,account_code,account_name,amount,currency,accounting_basis,consolidation_boundary,source_reference
demo-co,income_statement,2026-01-01,2026-03-31,,revenue,4000,Net sales,125000.00,EUR,User-declared basis,Demo entity only,finance_q1.csv:row2
demo-co,income_statement,2026-01-01,2026-03-31,,cost_of_goods_sold,5000,Cost of sales,70000.00,EUR,User-declared basis,Demo entity only,finance_q1.csv:row3
demo-co,balance_sheet,,,2026-03-31,current_assets,1100,Current assets,48000.00,EUR,User-declared basis,Demo entity only,balance_2026-03-31.csv:row2
demo-co,balance_sheet,,,2026-03-31,current_liabilities,2100,Current liabilities,26000.00,EUR,User-declared basis,Demo entity only,balance_2026-03-31.csv:row3
```

### 2.3 Initial metric vocabulary

Possible codes include `revenue`, `net_credit_sales`, `cost_of_goods_sold`, `gross_profit`, `operating_income`, `net_income`, `interest_expense`, `cash_and_equivalents`, `short_term_investments`, `net_receivables`, `inventory`, `current_assets`, `current_liabilities`, `total_assets`, `total_liabilities`, `interest_bearing_debt`, `total_equity`, `operating_cash_flow`, and `capital_expenditure`.

The presence of a code does not imply it is sufficient for a calculation. The mapping must be reviewed, periods and currency aligned, and required components present. For proposed formulas and caveats, see [ANALYTICAL_SPECIFICATION.md](./ANALYTICAL_SPECIFICATION.md).

## 3. Operational transactions

One row is one event, not necessarily one unit of business volume.

### 3.1 Schema

| Field | Type / allowed values | Required | Meaning and validation |
|---|---|---:|---|
| `entity_id` | String | Yes | Entity owner |
| `event_id` | String | Yes | Stable event identifier; duplicate IDs flagged |
| `event_timestamp` | ISO-8601 timestamp with offset | Yes | Event time and timezone |
| `event_type` | String | Yes | User-confirmed event category |
| `status` | `approved`, `declined`, `pending`, `reversed`, `void`, `unknown` | Yes | Canonical status after user-approved mapping |
| `quantity` | Decimal | Optional | Actual event quantity; unit must be supplied |
| `quantity_unit` | String | If quantity | Explicit unit (not assumed to be transactions) |
| `amount` | Decimal | Optional | Event value, with currency |
| `currency` | ISO 4217 code | If amount | Currency for amount |
| `duration_seconds` | Non-negative decimal | Optional | Duration only when start/end semantics are known |
| `source_reference` | String | Yes | Original file and row/record locator |

### 3.2 Illustrative records

```csv
entity_id,event_id,event_timestamp,event_type,status,quantity,quantity_unit,amount,currency,duration_seconds,source_reference
demo-co,evt-001,2026-03-31T10:15:00+00:00,payment,approved,1,event,125.00,EUR,18.4,transactions_q1.csv:row2
demo-co,evt-002,2026-03-31T10:18:00+00:00,payment,declined,1,event,40.00,EUR,,transactions_q1.csv:row3
```

The example's two rows mean two events; they do not establish total payment volume, a decline rate denominator, or customer count unless those definitions are accepted and all relevant records are present.

### 3.3 Canonical JSON handoff and operational metrics

The CSV validator does not emit canonical event records. Its `accepted_rows`, `rejected_rows`, proposed mappings, mapping questions, and row references are validation evidence only. A user or upstream mapping step must resolve the fields and create `operational-events.v1`; the metrics engine consumes that JSON and never parses CSV or promotes proposed mappings.

The `operational-events.v1` root contains `schema_version`, `entity_id`, `event_type_mappings`, `status_mappings`, and `events`. `duration_semantics` is optional; when absent or null, duration results remain unavailable. Every event repeats the root `entity_id` and includes `event_id`, `event_timestamp`, `source_event_type`, canonical `event_type`, `source_status`, canonical `status`, and `source_reference`. `quantity`, `quantity_unit`, `amount`, `currency`, and `duration_seconds` are optional according to §3.1. Decimal values are JSON strings, not JSON numbers; null or absence means missing, never zero.

```json
{
  "schema_version": "operational-events.v1",
  "entity_id": "demo-co",
  "event_type_mappings": [
    {
      "source_value": "card",
      "canonical_value": "payment",
      "mapping_status": "user_confirmed",
      "confirmation_reference": "event-type-map-1"
    }
  ],
  "status_mappings": [
    {
      "source_value": "settled",
      "canonical_value": "approved",
      "mapping_status": "user_confirmed",
      "confirmation_reference": "status-map-1"
    }
  ],
  "duration_semantics": null,
  "events": [
    {
      "entity_id": "demo-co",
      "event_id": "evt-001",
      "event_timestamp": "2026-03-31T10:15:00+00:00",
      "source_event_type": "card",
      "event_type": "payment",
      "source_status": "settled",
      "status": "approved",
      "quantity": "1",
      "quantity_unit": "event",
      "amount": "125.00",
      "currency": "EUR",
      "duration_seconds": null,
      "source_reference": "transactions_q1.csv:row2"
    }
  ]
}
```

Each package-level mapping table is an array of objects with exactly `source_value`, `canonical_value`, `mapping_status`, and `confirmation_reference`. Mapping status is `user_confirmed` or `unconfirmed`. A confirmed mapping requires a non-empty reference; the `canonical_value` must match the corresponding event field. Status mappings must target one of the six canonical statuses. Every event retains its raw `source_event_type` and `source_status` so the engine can resolve mappings. Missing or unconfirmed mappings are not promoted or counted; affected records are excluded with provenance, and an unresolved mapping on an otherwise eligible event prevents calculation of the decline rate. Any unconfirmed required status mapping prevents the rate even if its event is otherwise excluded.

When supplied, `duration_semantics` contains `mapping_status`, `start_semantics`, `end_semantics`, `timezone_treatment`, and `confirmation_reference`. A confirmed object requires non-empty semantics and a confirmation reference. The engine summarizes only supplied `duration_seconds`; timestamps are never treated as duration endpoints. The 95th percentile uses nearest rank, `ceil(0.95 × n)`, with ranks starting at one. Even-sized medians use the arithmetic mean under a 34-significant-digit Decimal context with `ROUND_HALF_EVEN`.

The standalone script `agensi-skill/scripts/calculate_operational_metrics.py` accepts this contract and emits `operational-metrics.v2`. Each processed input row has exactly one entry in `provenance_registry`, identified by a deterministic row ID such as `r1`. The entry preserves its input row, event ID, source reference, timestamp, canonical event type/status, mapping IDs, accepted/excluded state, per-metric eligibility, exclusion reason, validation issues, and unresolved mappings. `mapping_definitions` stores each validated event-type and status mapping, including its confirmation reference, once; IDs such as `event_type-1` are assigned in sorted source-value order. Per-event mapping IDs resolve to this catalogue.

The normal report root contains `schema_version`, `analysis_status`, `entity_context`, row and quality counts, `status_counts_scope`, `status_counts`, `decline_rate`, `duration_summary`, `data_quality`, `mapping_definitions`, `provenance_registry`, and `limitations`. An output-size failure is a separate minimal error envelope, not this report shape.

Metric results, status groups, and data-quality diagnostics refer to `provenance_registry` using `provenance_ids` (or `provenance_id` for a single record). Partial metric results include `excluded_provenance_ids` as well as IDs used for the retained value. Duplicate groups list the IDs of every quarantined row. `status_counts` includes all six statuses and its `status_counts_scope` is `decline_rate_eligible`; event IDs and full reference objects are resolved from the registry. The duration summary uses `provenance_ids` for observed durations and `missing_duration_provenance_ids` for records counted as missing. Accepted and excluded rows are identified by each registry entry's `record_status`, replacing the v1 duplicated `source_references` arrays.

The only rate is `declined_events / (approved_events + declined_events) × 100`; pending, reversed, void, and unknown are explicit exclusions. An unresolved mapping on an otherwise eligible event, or any unconfirmed required status mapping, makes the decline rate `needs_user_confirmation`; a zero denominator is `not_calculated` with `zero_denominator`. No amount or quantity is aggregated. All results describe only supplied records and may not represent complete business coverage.

Package-level statuses retain this precedence: `invalid_input`, `needs_user_confirmation`, `insufficient_data`, `calculated_with_warnings`, then `calculated`. A package can be `invalid_input` while retaining a metric result. Metric statuses are `invalid_input`, `needs_user_confirmation`, `not_calculated` or `insufficient_data`, `partial`, and `calculated`. A metric is `partial` when potentially relevant records were excluded but a value is still available; the value is retained with reason code `excluded_input_records`. `calculated` means all records relevant to that metric were accounted for, not that every unrelated input field passed validation. Decline-rate eligibility depends on event identity, entity, timestamp, source reference, canonical type/status, and confirmed mappings; invalid amount, quantity, or duration fields do not by themselves make that rate partial. Duration input eligibility depends on event identity, entity, source reference, and supplied duration; calculation additionally requires confirmed duration semantics. Unrelated status/type/timestamp errors do not by themselves make the duration result partial.

Input is limited to 5 MiB, the event array has an absolute safety guard of 100,000 rows, and serialized output is limited to 10 MiB. The 100,000-row guard is not a guaranteed supported capacity: effective capacity depends on both byte limits and the contents of the records. If the complete serialized report exceeds 10 MiB, the CLI returns only a minimal `operational-metrics.v2` error envelope with `analysis_status: "output_too_large"` and error code `output_too_large`; it does not truncate or return partial report data and exits with code 4.

**v1-to-v2 migration:** The input remains `operational-events.v1` and the CLI invocation is unchanged. Consumers should replace v1 full objects in `source_references`, status counts, metric evidence, and diagnostics with `provenance_registry` lookups by `provenance_id`; replace repeated mapping-confirmation objects with `mapping_definitions` lookups by mapping ID; handle metric status `partial`; and handle the `output_too_large` error envelope. The output schema version is now `operational-metrics.v2`.

The engine validates currency-code shape as three uppercase letters; it does not authenticate membership in an ISO currency registry. See [OPERATIONAL_TEST_CASES.md](./OPERATIONAL_TEST_CASES.md) for executable behavior and cases.

## 4. Energy and emissions activity

One row is one activity record; derived emissions are not source activity data. Use a separate factor registry or include factor provenance in a linked evidence record.

### 4.1 Schema

| Field | Type / allowed values | Required | Meaning and validation |
|---|---|---:|---|
| `entity_id` | String | Yes | Entity owner |
| `activity_id` | String | Yes | Stable record identifier |
| `period_start`, `period_end` | ISO dates | Yes | Activity coverage; validate chronology |
| `site_id` | String | Recommended | Site/facility; use explicit `entity_wide` only when supported |
| `activity_type` | String | Yes | E.g. purchased electricity, natural gas, vehicle fuel, water, waste |
| `quantity` | Decimal | Yes | Source activity quantity, not emissions |
| `unit` | String | Yes | Explicit unit (e.g. `kWh`, `MWh`, `litre`, `m3`, `tonne`) |
| `scope` | `scope_1`, `scope_2`, `scope_3:<category>`, `unclassified` | Yes after confirmation | User-confirmed scope and organizational boundary; do not infer from activity label alone |
| `energy_source` | String | If energy activity | Fuel/carrier or purchased energy type |
| `renewable_classification` | `renewable`, `non_renewable`, `mixed`, `unknown`, `not_applicable` | If relevant | Evidence-backed energy classification; `not_applicable` requires confirmation |
| `factor_id` | String | Required to calculate emissions | Link to factor registry entry; blank means no emissions calculation |
| `factor_value` | Decimal | With factor | Exact source value; never supplied by a default |
| `factor_unit` | String | With factor | E.g. `kgCO2e/kWh`; must match activity unit or have a documented conversion |
| `factor_source` | URL/text | With factor | Publisher/source, version/year, and factor identifier |
| `factor_geography` | String | With factor | Applicable geography/grid/fuel context |
| `gwp_version` | String | If gas-specific | GWP assessment/version when needed |
| `boundary` | String | Yes | Included entity, site, or activity boundary |
| `source_reference` | String | Yes | Original file and row/record locator |

### 4.2 Illustrative activity row (emissions intentionally not calculated)

```csv
entity_id,activity_id,period_start,period_end,site_id,activity_type,quantity,unit,scope,energy_source,renewable_classification,factor_id,factor_value,factor_unit,factor_source,factor_geography,gwp_version,boundary,source_reference
demo-co,energy-001,2026-01-01,2026-03-31,site-a,purchased_electricity,12500,kWh,scope_2,electricity,unknown,,,,,,,Demo site only,utility_bills.csv:row2
```

This row supports an activity quantity only. It must not be shown as zero emissions; the factor has not been supplied.

## 5. Sustainability disclosure/evidence register

**Historical proposal:** the CSV row below predates P2.1 and is retained for traceability. It is not the P2.1 engine input and must not be used as its contract. The 2026 implementation is the versioned `vsme-evidence-input.v1` JSON contract in §5.3 and [VSME_EVIDENCE_SPEC.md](./VSME_EVIDENCE_SPEC.md).

One row in the historical proposal represented a user response/evidence item for a disclosure or metric; it did not prove the disclosure was complete.

### 5.1 Schema and states

| Field | Type / allowed values | Required | Meaning and validation |
|---|---|---:|---|
| `entity_id` | String | Yes | Entity owner |
| `framework` | `EFRAG_VSME` or declared framework ID | Yes | Framework/version selected by user |
| `disclosure_id` | `B1`–`B11` for VSME Basic | Yes | Disclosure reference |
| `metric_id` | String | Optional | Sub-metric identifier where useful |
| `status` | `available`, `partially_available`, `missing`, `not_applicable`, `unable_to_assess` | Yes | Historical status vocabulary; never infer `not_applicable` from blank |
| `value` | Text/decimal | Optional | Supplied fact or narrative; include unit for numeric values |
| `unit` | String | If numeric | Explicit measurement unit |
| `period_start`, `period_end`, `as_of_date` | ISO dates | As relevant | Time context for the evidence |
| `boundary` | String | If relevant | Entity/sites/population covered |
| `evidence_reference` | String | When available | Source file, record, policy, bill, or evidence URI |
| `owner_confirmation` | String | For status confirmation | Historical field; avoid unnecessary personal data |
| `notes` | String | Optional | Explanation, caveat, or reason for user-confirmed N/A |

### 5.2 Illustrative evidence record

```csv
entity_id,framework,disclosure_id,metric_id,status,value,unit,period_start,period_end,as_of_date,boundary,evidence_reference,owner_confirmation,notes
demo-co,EFRAG_VSME,B2,practices,partially_available,The business records an energy-saving initiative.,,,,,Demo entity only,initiative-register.csv:row4,Finance lead confirmed 2026-04-05,Policy evidence not yet attached
```

### 5.3 P2.1 2026 Voluntary Standard JSON handoff

The standalone `agensi-skill/scripts/build_vsme_evidence_register.py` consumes `vsme-evidence-input.v1` and emits `vsme-evidence-register.v1` by default. `--output-version v2` explicitly selects the additive `vsme-evidence-register.v2` contract; the input schema remains unchanged. The embedded datapoint catalogue follows Commission Delegated Regulation (EU) 2026/1560, Annex I — Voluntary Standard, as published in the Official Journal on 2026-09-21, paragraphs 27–43; the 2025 Recommendation is historical only and is not mixed into this catalogue.

The root identifies `schema_version`, `standard_id`, `standard_version`, `standard_publication_date`, `entity_context`, and `evidence_items`. Entity context records the reporting period, individual/consolidated basis, selected Option A/B, optional preceding-year average employee count, and optional currency. It does not determine legal eligibility or reporting applicability.

Each evidence item uses an `evidence_id`, B1–B11 `disclosure_id`, catalogue `datapoint_id`, one of the five evidence statuses, and a separate reporting treatment. Values are decimal strings, never JSON numbers; evidence references are arrays of inert identifiers. `dimensions` supports repeated site, pollutant, workforce, waste, and other category-specific entries. Duplicate IDs and conflicting logical datapoint records are preserved and diagnosed, never overwritten or reconciled.

Every catalogue datapoint appears even when no response is supplied. Essential and voluntary missing responses default to `missing`; conditional datapoints default to `unable_to_assess`. `not_applicable` requires explicit basis, confirmation reference, and timezone-qualified confirmation time. `not_reported_voluntary` is a reporting treatment and never becomes N/A. Employee count does not automatically trigger the size-dependent voluntary treatment.

Information omitted under paragraph 22 requires one of the four standard omission categories, a confirmation reference, review date, and an available B1 omission reference. Omitted values, units, dimensions, boundary, applicability details, notes, and evidence references are excluded from output. Reassessment at each reporting date remains the undertaking's responsibility.

V2 separately reports Option A/B selection, Basic B1–B11 generation, and Comprehensive C1–C9 as not generated by this component. It distinguishes catalogue entries and emitted records from supplied and catalogue-linked evidence; disclosure completeness remains `not_assessed`. A user-declared `not_applicable` status is marked `not_independently_verified`. The V2 1,000-employee comparison uses only the contracted average for the preceding financial year and is not an eligibility determination. Annex I, Appendix C is financial-market-participant background information; Annex II contains value-chain-cap datapoints, which this component does not apply.

See [the full 2026 catalogue and both output contracts](./VSME_EVIDENCE_SPEC.md), [P2.1 test cases](./VSME_TEST_CASES.md), and the [Official Journal text on EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560).

## 6. Output and error contract

Reports should preserve status, units, period, evidence references, calculation version, and limitations. Any generated JSON should use explicit `null` only for an absent optional value and pair it with a reason/status; it must not replace missing data with numeric zero.

Validation errors should identify file, row, field, reason, and whether the row was excluded, quarantined, or needs confirmation. A failed parse must not return a successful empty analysis. See the proposed output shape in [AGENT_ARCHITECTURE.md](./AGENT_ARCHITECTURE.md).
