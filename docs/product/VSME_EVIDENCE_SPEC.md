# P2.1 — 2026 Voluntary Standard evidence register

## Purpose and normative baseline

`build_vsme_evidence_register.py` converts `vsme-evidence-input.v1` into `vsme-evidence-register.v1` by default, or into `vsme-evidence-register.v2` when explicitly selected. Both record user-supplied evidence and gaps for the Basic Module B1–B11. V2 adds structured limitations, module/evidence coverage, and temporal/scope observations; it does not change the input contract or make legal determinations.

The catalogue is based on Commission Delegated Regulation (EU) 2026/1560, OJ L, 21 September 2026, paragraphs 27–43. The 2025 Recommendation is not the implementation baseline.

- [Official Journal — Commission Delegated Regulation (EU) 2026/1560, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560)

The Standard is voluntary and intended for undertakings that do not exceed an average of 1,000 employees in the preceding financial year. Applying the Basic Module is a prerequisite for the Comprehensive Module. The script records user-declared entity context and selected option; it does not determine eligibility, applicability, or compliance. The B1 compliance declaration must be supplied by the user, is labelled unverified, and is never generated, inferred, endorsed, or certified by the script.

Annex I is the Voluntary Standard. Annex I, Appendix C contains background
information for financial market participants; Annex II lists value-chain-cap
datapoints. The paragraph 2 employee scope threshold is separate from Annex
II's 10-employee categories.

## Embedded Basic Module catalogue

Each listed item has a separate evidence record and status. `conditional_on_activity`, `conditional_on_legal_requirement`, `conditional_on_event`, and `if_applicable` are not conclusions; until the user supplies a position, the generated record is `unable_to_assess`. `voluntary_for_10_or_less` is never inferred from employee count. Where a requirement is both activity-dependent and size-dependent, the catalogue carries the activity class and a separate `size_treatment`.

| Disclosure / paragraph | Catalogue datapoints | Requirement treatment |
|---|---|---|
| B1 / 27–28 | Selected Option A/B; explicit user-provided compliance declaration that refers to the selected option; omitted disclosures; individual/consolidated basis; subsidiaries and registered addresses; legal form; NACE codes; total assets; turnover; overall headcount/FTE; primary operations country; significant asset locations; owned/leased/managed-site geolocation; certifications and labels | Essential, except omissions and subsidiaries/certifications where conditional, and site data associated with the entity's sites. The declaration is preserved verbatim as user-reported and unverified; selecting an option alone is not a declaration |
| B2 / 29–30 | Practices; sustainability policies and public availability; separate environmental, social, and governance policies; future initiatives/plans being implemented; policy implementation targets; explicit user declaration that none have been put in place | Conditional on the undertaking having the relevant activity/practice/policy/initiative; absence is never inferred |
| B3 / 32–33 | Total energy in MWh; information-availability-dependent supplied breakdown by electricity/fuels and renewable/non-renewable/total; estimated gross Scope 1 and location-based Scope 2 in tCO2eq | Total energy and Scope 1/2 have an essential base requirement and a separate `voluntary_for_10_or_less` size treatment. The energy breakdown is conditional on the undertaking being able to obtain the information and has no size exception. Scope 3 is supplemental, not a B3 Basic Module datapoint |
| B4 / 34 | Own-operation pollutant emissions to air, water, or soil reportable to competent authorities; emissions voluntarily reported under an Environmental Management System | Separate legal-reporting conditional and voluntary EMS datapoints; preserve pollutant, medium, quantity/unit when supplied, period, authority/EMS context, and references |
| B5 / 35 | Sites/locations in or near a named biodiversity-sensitive area | Conditional on user-confirmed site/location context; the script never classifies an area from address or coordinates |
| B6 / 36–37 | Total water withdrawal; consumption for significantly water-consuming production processes; water consumed at water-stress sites; separate supporting withdrawal/discharge source values | Withdrawal is essential with a separate size exception for undertakings with 10 or fewer employees. Consumption and water-stress datapoints are activity-conditional and also carry that separate size exception. No significance, water stress, or withdrawal-minus-discharge calculation is inferred |
| B7 / 38–39 | Whether/how circular-economy principles are applied; total, hazardous, and non-hazardous waste; waste diverted to recycling/preparation for reuse; annual mass-flow of relevant materials | Preserve each datapoint's essential or activity-conditional base requirement and the separate size exception for undertakings with 10 or fewer employees. Annual mass-flow remains activity-conditional |
| B8 / 40 | Employee count by temporary/permanent contract type and gender; employment-contract country when operating in multiple countries | The overall employee count is B1 context, not an additional B8 datapoint. B8 contains only the required aggregate breakdowns; country breakdown is conditional on multi-country operations |
| B9 / 41 | Number and rate of recordable work-related accidents; fatalities from recordable accidents and ill health | Essential; the legal-restriction qualifier applies specifically to fatalities under paragraph 41(b), not to accident counts or rates. Rates retain denominator definition and methodology; no incident narratives or medical details |
| B10 / 42 | Minimum-wage position by country/basis; gender pay gap; collective-bargaining coverage; annual training hours per employee | Pay gap is conditional on an existing EU or national legal reporting requirement. Other listed datapoints are essential |
| B11 / 43 | Convictions and total fines for anti-corruption/anti-bribery violations during the reporting period | Conditional on convictions/fines occurring; user-confirmed zero remains a reported zero |

`supporting` items for B6 and `supplemental` Scope 3 are explicitly labelled in the output catalogue so they are not represented as additional B1–B11 requirements.

## Input contract: `vsme-evidence-input.v1`

The root object has exactly:

```json
{
  "schema_version": "vsme-evidence-input.v1",
  "standard_id": "EU-VSME",
  "standard_version": "2026 Official Journal publication",
  "standard_publication_date": "2026-09-21",
  "entity_context": {
    "entity_id": "demo-co",
    "reporting_period_start": "2026-01-01",
    "reporting_period_end": "2026-12-31",
    "reporting_date": "2026-12-31",
    "reporting_basis": "individual",
    "selected_module": "option_a_basic_only",
    "average_employee_count_preceding_financial_year": "12",
    "reporting_currency": "EUR"
  },
  "evidence_items": []
}
```

`reporting_basis` is `individual` or `consolidated`. `selected_module` is `option_a_basic_only` or `option_b_basic_and_comprehensive`. Employee count, financial values, and all other numbers are decimal strings; the script rejects JSON numeric tokens, including floats and integers. To establish a B3/B6/B7 size treatment, provide `average_employee_count_source_references`, `average_employee_count_confirmation_reference`, and timezone-qualified `average_employee_count_confirmed_at` with the preceding-year average. These fields are provenance for the explicit threshold check, not an independent legal eligibility determination. The employee average never changes the catalogue's base `requirement_class`.

Each evidence item identifies `evidence_id`, `disclosure_id`, `datapoint_id`, one permitted `status`, and `reporting_treatment`. It may also contain `value_text`, `value_decimal`, `unit`, text-valued `dimensions`, `period_start`, `period_end`, `as_of_date`, `boundary`, multiple inert `evidence_references`, `applicability_basis`, `confirmation_reference`, `confirmed_at`, `omission_category`, `omission_review_date`, `omission_still_applicable`, `declaration_attested`, `declared_option`, and `notes`. Optional item fields may be omitted. A B1 `compliance_statement` must be an explicit user-provided statement, preserve its text verbatim, include a source and confirmation reference, and attest the declared Option A or B. It is labelled `user_reported_unverified`; an inconsistent or missing declaration is not generated or repaired. One item represents one dimensional instance; provide separate items for different sites, pollutants, workforce categories, or waste classes.

### Size-dependent non-reporting

The catalogue preserves the underlying requirement in `requirement_class` and records the paragraph-8 exception separately in `size_treatment`. For example, B3 total energy and Scope 1/2 emissions and B6 total withdrawal have an `essential` base requirement; B6 consumption and B7 annual material mass-flow are `conditional_on_activity`; these applicable disclosures carry `voluntary_for_10_or_less`. The B3 energy breakdown instead has `conditional_on_information_availability` and no size exception. A datapoint with a size exception is not voluntary for all undertakings.

`not_reported_voluntary` for one of these datapoints is accepted only when the item is `missing`, has a user confirmation reference, and the entity context supplies a preceding-year average of 10 or fewer with source references, user confirmation reference, and confirmation timestamp. An average of 11 or more is rejected for this treatment. Missing or unconfirmed size context does not establish the exception. The check applies the stated threshold deterministically; it does not decide broader legal eligibility or infer a size treatment from employee count alone.

### Metric-specific values and units

| Metric family | Validation |
|---|---|
| B1 overall employees | Non-negative `headcount` or `FTE`; headcount is integral and FTE may be decimal |
| B3 energy/emissions | Non-negative; energy uses `MWh`, gross Scope 1/2 uses `tCO2eq` |
| B3 energy breakdown | Each supplied cell has exactly `energy_source` (`electricity` or `fuels`) and `energy_class` (`renewable`, `non_renewable`, or `total`) dimensions and an `MWh` value. Partial cells remain partial; no cells or totals are calculated |
| B4 pollutant-emissions quantities | When a numeric amount emitted is supplied, require a non-negative `value_decimal` and an explicit unit. Units remain pollutant-specific and are not checked against a universal registry or converted. Textual or reference-only evidence is preserved, flagged `human_review_required`, and causes a warning status; it is not treated as a validated numeric quantity. This sign rule is an application-level validation policy, not a claim that the Standard itself prescribes a universal non-negative data rule |
| B6 water | Non-negative volume in `m3`, `L`, or `ML`; units must match for the same datapoint, period, and boundary, not across distinct water metrics |
| B7 waste/material flow | Non-negative mass in `kg` or `t`; waste-generated class datapoints are compared together for matching periods/boundaries, while annual material flow is a separate metric. Waste diversion is `0–100` with `%` or `0–1` with the explicit `proportion` unit |
| B8 workforce breakdowns | Non-negative `headcount` or `FTE`; headcount is integral. Each record contains only its required aggregate dimension: `contract_type`, `gender_category`, or `country` |
| B9 accidents/fatalities | Non-negative integer counts with `accidents` or `fatalities`; rates are non-negative, require an explicit unit, denominator definition, and methodology |
| B10 remuneration/workforce | Minimum-wage position is `yes` or `no`; collective bargaining is `0–100%`; training hours are non-negative. Gender pay gap retains a signed supplied value and uses `%` |
| B11 convictions/fines | Convictions are non-negative integers with unit `convictions`; fines are non-negative and retain a three-letter uppercase currency unit |

These are validation rules only. The script does not convert units, derive totals, calculate withdrawal minus discharge, calculate rates or averages, or normalise reported values.

For quantitative datapoints, `value_decimal` is the structured numeric value and `unit` is its explicit unit; explanatory prose belongs in `notes`. `value_text` is not accepted as a parallel representation, even where it appears to agree with `value_decimal`, and the engine does not parse natural language to compare values. The B4 non-numeric evidence exception above is retained only for source representations that need human review.

Evidence dates must be ISO calendar dates. Supplied period start/end values must be paired and agree with the entity reporting period; a mismatch is diagnosed rather than silently reconciled. A decimal string must be finite, no longer than 128 characters, and accompanied by a unit. A `missing`, `not_applicable`, or `unable_to_assess` item cannot carry a reported value or unit; any supplied numeric metric is nevertheless checked for metric-specific validity. Explicit zero remains valid when properly reported as available evidence. B3 uses MWh for energy and tCO2eq for Scope 1/2. Currency is recorded as a three-letter uppercase unit, not checked against a currency registry.

### Duplicate and conflict behavior

- Every `evidence_id` must be unique. If duplicated, all supplied records remain visible and are flagged; none is selected.
- A logical datapoint key is `(disclosure_id, datapoint_id, dimensions, period_start, period_end, as_of_date, boundary)`.
- Repeated logical keys are retained. Identical signatures are reported as duplicate records; differing status/treatment/value/unit/applicability are reported as conflicts. Values are not merged, overwritten, averaged, or reconciled.
- Records are ordered deterministically by evidence ID, dimensions, then input position.

## Evidence status and reporting treatment

Only these evidence statuses are emitted:

| Status | Meaning and input requirements |
|---|---|
| `available` | Sufficient supplied information; provide a value or reference and at least one source reference |
| `partially_available` | Some information exists; include an explanation of what remains unavailable and source references |
| `missing` | Expected or selected information was not supplied; it cannot contain a numeric value and is never zero by default |
| `not_applicable` | Requires user-declared `applicability_basis`, `confirmation_reference`, and timezone-qualified `confirmed_at` |
| `unable_to_assess` | Requires a reason in `notes`; used by default for conditional datapoints until the user clarifies applicability |

The separate `reporting_treatment` is `reported`, `not_reported_voluntary`, `omitted_under_standard_exception`, or `undetermined`. The default for an unprovided essential or voluntary datapoint is `missing`; the default for an unprovided conditional datapoint is `unable_to_assess`. A voluntary decision is never converted to `not_applicable`. `not_reported_voluntary` is accepted for a base-voluntary datapoint or, with the size evidence above, a datapoint whose catalogue carries the size exception.

The script records Option A/B from user-provided context as B1 evidence, but does not generate a compliance declaration. An explicitly attested declaration must identify the option it claims; that structured option is checked against the selected option, while the statement text is preserved verbatim and flagged for human review rather than interpreted for legal meaning. If no declaration is supplied, it remains missing. The system does not endorse, certify, or independently verify the statement.

## Information omitted under paragraph 22

Allowed categories are seriously prejudicial commercial position; trade secret/protected intellectual property or know-how; classified information; and other Union/national legal, privacy, or security protection. An omitted item requires a confirmation reference, timezone-qualified confirmation timestamp, and review date matching an explicit entity `reporting_date`; the user must also attest `omission_still_applicable: true` at that date. A separate available B1 `omitted_disclosures` record must identify it using dimensions `omitted_disclosure_id` and `omitted_datapoint_id`. The script does not judge whether the omission is legally justified. For an omitted record, output is allowlisted to the datapoint identity, status/treatment, omission category, confirmation reference, reassessment date, and an `underlying_information_excluded` marker. Values, units, dimensions, boundary, applicability details, notes, source references, and identifiers are not emitted in the omitted record or omission-specific diagnostics. An explicit false reassessment is rejected rather than retaining the omission treatment.

## Output contract: `vsme-evidence-register.v1`

V1 remains the default and its serialized output is backward-compatible.

The output includes:

- `schema_version`, `analysis_status`, 2026 standard identity/version/publication date, and entity/reporting context.
- All disclosures B1–B11, catalogue metadata, separate base requirement class and size treatment, and each datapoint's evidence records. Missing catalogue entries receive explicit default records.
- `evidence_inventory` counts by status and disclosure.
- `data_quality` counts, duplicate/conflict groups, input issues, and invalid-item diagnostics.
- Aggregate `source_references` and limitations.

`analysis_status` is `generated`, `generated_with_warnings`, or `invalid_input`; it is a processing status, not a compliance/evidence score. No compliance, sustainability, confidence, certification, or assurance score is produced. CLI exit codes are `0` for a generated register (including warnings), `4` for invalid input/limit failures, `5` for unreadable or non-UTF-8 input, and `2` for usage errors. Input is limited to 5 MiB and 100,000 evidence items; serialized output is limited to 10 MiB.

Workforce inputs must be aggregate; B8/B9 reject free-form values/notes for available records. B9 rate records retain denominator and methodology dimensions. Evidence references are treated as inert strings: they are never opened, fetched, or executed. The script uses only the Python standard library and imports no sibling modules.

## Output contract: `vsme-evidence-register.v2`

Select V2 explicitly with `--output-version v2`; `--output-version {v1,v2}`
defaults to V1. Unsupported versions are usage errors. The input remains
`vsme-evidence-input.v1`.

V2 retains disclosures, evidence records, and `data_quality`, and adds
structured `limitations.implementation`, `limitations.not_assessed`, and
`limitations.input_specific` records. Input validation diagnostics remain in
`data_quality`. User-declared `not_applicable` records are explicitly marked
`user_declared` and `not_independently_verified`; references and timestamps do
not authenticate a person or establish legal applicability. B3 total-energy
`not_applicable` receives a non-fatal paragraph 32 warning and the user's
status is not changed. When the input contains paragraph 22 omission treatment,
V2 adds a scoped `not_assessed` limitation: the component records the supplied
treatment but does not determine whether its legal grounds are satisfied.

`module_coverage` distinguishes the user-selected option, Basic B1–B11
generation, and Comprehensive C1–C9 generation. Option B does not mean
Comprehensive reporting is complete: this component generates only the Basic
register, and completeness remains `not_assessed`. `evidence_inventory`
separates catalogue records generated, emitted record instances, supplied
evidence records, records linked by catalogue identifiers, and unassessed
disclosure completeness. Emitted-instance status counts include generated
catalogue defaults, entity-context records, and supplied evidence records
retained in the register; they do not count every supplied input item or measure
completeness.

V2 compares only the explicitly contracted average employee count for the
preceding financial year with the Annex I paragraph 2 threshold of 1,000.
Values above it and incomplete provenance may produce non-fatal warnings; no
overall eligibility determination is made. V2 also reports performed and
unperformed temporal checks, flags reporting dates outside the declared
period for review, and displays differing evidence `as_of_date` values
without requiring equality or assessing legal validity.

The V2 references distinguish Annex I, Annex I Appendix C, and Annex II. Its
B9 paragraph 41(b) legal-restriction qualifier applies to fatalities only,
not accident counts or rates. Paragraph 22 omission validation and redaction
remain in force, including reassessment and B1 cross-reference requirements.
The separate package specification documents the V1 and V2 golden fixtures.
