# P2.1 VSME evidence-register test cases

Executable coverage is in `agensi-skill/tests/test_vsme_evidence_register.py`. This document records expected behavior against `vsme-evidence-input.v1` and Commission Delegated Regulation (EU) 2026/1560, OJ L, 21 September 2026 ([EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560)).

| ID | Input / variation | Expected behavior |
|---|---|---|
| VC-01 | Empty evidence list | Emit every B1–B11 datapoint; essential/voluntary defaults are `missing`, conditional defaults are `unable_to_assess`. |
| VC-02 | User selects Option A or B without a declaration | Record the option separately; leave the B1 declaration missing and do not generate one. |
| VC-03 | User confirms a zero count/value | Preserve decimal string `"0"` as `available`; do not infer zero from absent evidence. |
| VC-04 | Missing value versus explicit zero | Keep `missing` and null distinct from a reported numerical zero. |
| VC-05 | `partially_available` without explanation | Reject the item and require a description of what remains unavailable. |
| VC-06 | `not_applicable` without basis, confirmation reference, or timestamp | Reject; do not infer N/A from blank values. |
| VC-07 | `unable_to_assess` without a reason | Reject; include a reason for every unable-to-assess record. |
| VC-08 | Base-voluntary datapoint not reported | Preserve `not_reported_voluntary`; do not convert it to N/A. |
| VC-09 | Employee average is 10 or less, 11, or 12 | Keep base requirement class unchanged. Accept the size exception only for a sourced, user-confirmed average of 10 or less and a confirmed non-reporting decision; reject 11/12. |
| VC-10 | B3 total energy and breakdown cells | Require non-negative MWh; represent electricity/fuels × renewable/non-renewable/total by explicit dimensions; preserve partial/duplicate/conflicting cells and calculate neither conversions nor totals. |
| VC-11 | B3 Scope 1/2 values | Store tCO2eq with source references; do not select factors or calculate emissions. |
| VC-12 | Scope 3 supplemental datapoint | Mark catalogue scope as supplemental and never present it as a Basic Module B3 requirement. |
| VC-13 | B4 pollutant record | Preserve pollutant, air/water/soil medium, value/unit if supplied, period, legal authority or EMS context, and references. |
| VC-14 | B5 biodiversity location without named area/user confirmation | Do not infer sensitivity; require user-supplied site, named area, and confirmation context. |
| VC-15 | B6 significant water consumption or water-stress site | Require user-declared activity/context; preserve withdrawal and discharge source values without calculating their difference. |
| VC-16 | B7 material flow | Require user-declared significant-material-flow context; preserve waste classes and proportions without inventing them. |
| VC-17 | B8 workforce breakdown | Preserve aggregate counts and only the applicable contract-type, gender, or country dimension; require headcount/FTE and do not add an overall B8 count. B1 remains the overall employee-count datapoint. |
| VC-18 | B9 accident rate | Preserve the supplied rate, period, denominator definition, and methodology; reject incident narratives and medical details. |
| VC-19 | B10 gender pay gap | Require user-declared legal reporting basis/reference; do not infer a reporting obligation. |
| VC-20 | B11 convictions/fines | Preserve reporting period and currency; user-confirmed zero remains zero; absent data remains unable-to-assess. |
| VC-21 | B1 consolidated subsidiaries | Preserve each subsidiary and registered address as separate dimension-specific evidence; no list is silently flattened or overwritten. |
| VC-22 | Certification/label or public policy | Preserve issuer/date/rating or public-availability context when supplied; do not generate such claims. |
| VC-23 | Each of the four paragraph-22 omission categories | Accept only controlled category values, confirmation reference, reassessment date, and matching B1 omitted-disclosure record. |
| VC-24 | Omission lacks B1 cross-reference or reassessment date | Mark input invalid; do not copy omitted values, units, dimensions, boundary, applicability details, notes, or references to output. |
| VC-25 | Multiple evidence references on one record | Preserve each reference as inert text; never open or fetch it. |
| VC-26 | Duplicate evidence IDs | Preserve and flag all records; no record is selected as authoritative. |
| VC-27 | Same logical datapoint key repeated with different values/status | Preserve every record and issue a conflict diagnostic; do not merge, average, or overwrite. |
| VC-28 | Same logical datapoint key repeated identically | Preserve each and report a duplicate-record group. |
| VC-29 | Evidence period differs from entity period | Preserve the validation diagnostic and return `invalid_input`; do not silently relabel dates. |
| VC-30 | Missing source reference, malformed date, invalid dimension, or unknown datapoint | Reject the affected input item and identify input index and reason. |
| VC-31 | Malformed JSON, duplicate keys, numeric JSON token, or unsupported input schema | Return explicit `invalid_input` and nonzero CLI status; an unsupported `--output-version` is a usage error with no JSON fallback. |
| VC-32 | NaN/Infinity, malformed decimal, numeric float/int, or overlong decimal | Reject; all numerical values must be finite bounded decimal strings. |
| VC-33 | Input over 5 MiB, more than 100,000 items, or output over 10 MiB | Return explicit limit error; never a success-shaped partial register. |
| VC-34 | Repeat identical input | Produce deterministic output and ordering with no floating-point values. |
| VC-35 | Output inspection | Include all B1–B11; no compliance/sustainability score, certification statement, legal conclusion, or assurance opinion. |
| VC-36 | B1 explicit compliance declaration | Preserve the user-provided text verbatim, require a source and confirmation reference, label it user-reported/unverified, and flag missing, selection-only, or option-inconsistent declarations without generating or certifying one. |
| VC-37 | Size treatment without employee provenance | Reject size-based voluntary non-reporting when average count, source reference, user confirmation reference, or timestamp is absent/unconfirmed; do not infer eligibility. |
| VC-38 | B3 total energy/Scope 1/2, B6 or B7 datapoint with size exception | Preserve the applicable essential/activity-conditional base `requirement_class` and separate `voluntary_for_10_or_less` `size_treatment`; do not apply the size exception to the information-availability-dependent B3 breakdown. |
| VC-39 | B6 water and B7 mass metrics | Reject negative values, unsupported units, and inconsistent volume/mass units within the relevant comparison and period; do not convert or derive water consumption. |
| VC-40 | B7 waste-diversion proportion | Accept `0–100%` or `0–1` with explicit `proportion`; reject out-of-range values and arbitrary units. |
| VC-41 | B8 employee counts | Require non-negative `headcount` or `FTE`, integer headcount, decimal-capable FTE, and only the exact required breakdown dimension; reject `kg` and personal-level dimensions. |
| VC-42 | B9 safety metrics | Require non-negative integer accidents/fatalities with count units; reject negative/fractional counts. Rates require non-negative values, a unit, denominator definition, and methodology. |
| VC-43 | B10 remuneration and training | Enforce yes/no minimum-wage position, 0–100% bargaining coverage, non-negative training hours, and preserve signed gender pay-gap values. |
| VC-44 | B11 convictions and fines | Require non-negative integer convictions and non-negative fines with currency retained. |
| VC-45 | Zero values and numeric validation | Accept explicitly reported zero in valid units; reject negative B3 energy, B8 `kg`, negative fractional B9 counts, 150% bargaining coverage, and negative fractional B11 convictions. |
| VC-46 | Paragraph 22 omission | Keep the B1 cross-reference and reassessment requirements; do not expose omitted underlying values, dimensions, or references in output. |
| VC-47 | Unavailable status with a value/unit; valid zero | Reject reported values/units on `missing`, `not_applicable`, and `unable_to_assess` records; still run metric-specific validation on any supplied numeric value, and accept a valid explicitly reported zero as `available`. |
| VC-48 | Omission reassessment | Require explicit entity reporting date, matching omission review date, timestamp/reference, and a user attestation that the exception still applies; reject a false attestation and redact omitted data from records, diagnostics, and provenance. |
| VC-49 | Unit-comparison grouping | Compare B6 units only within the same datapoint, period, and boundary; compare B7 waste classes as a related waste breakdown while keeping annual material flow separate. |
| VC-50 | B1 structured declaration attestation | Preserve declaration text without keyword inference; retain structured user attestation and selected option separately and flag declarations for human review without implying verification. |
| VC-51 | Quantitative field semantics | Require quantitative datapoints to use `value_decimal` plus `unit`; reject `value_text` alone or alongside a decimal, including apparently matching text/decimal values. Keep `value_text` for non-quantitative datapoints and use `notes` for explanation; see VC-52 for B4 source representations retained for review. |
| VC-52 | B4 pollutant-emissions amount | Accept non-negative numeric amounts and zero with an explicit, otherwise unrestricted unit; reject negative amounts. Preserve text/reference-only evidence and flag it for human review rather than treating it as a validated numeric quantity. |
| VC-53 | B4 unavailable evidence | Preserve missing, not-applicable, and unable-to-assess evidence without requiring a numeric amount; retain valid applicability notes, confirmation references, and supporting evidence references. |
| VC-54 | Output version selection | Default and explicit V1 output match the V1 golden fixture byte-for-byte; explicit V2 output matches a separate deterministic V2 fixture; unsupported output versions return usage errors. |
| VC-55 | V2 limitation records | Separate implementation limitations, checks not assessed, and input-specific warnings into structured records with stable IDs, categories, affected scopes, states, user impacts, and references; keep validation diagnostics in `data_quality`. |
| VC-56 | V2 user-declared `not_applicable` | Preserve status, basis, confirmation reference, and timestamp; add `user_declared` provenance and `not_independently_verified` verification. B3 total-energy assertions receive a non-fatal paragraph 32 warning without changing the user's status. |
| VC-57 | V2 Option A and Option B module coverage | Report Basic B1–B11 generation and selected Option A/B separately. For Option B, mark Comprehensive C1–C9 selected but not generated; never report a module as completed or compliant. |
| VC-58 | V2 employee scope | Compare only the contracted preceding-year average field with the 1,000 threshold; cover 1,000, 1,001, and 5,000, plus missing/invalid values and incomplete provenance. Emit a non-fatal warning above the threshold and never determine eligibility. |
| VC-59 | V2 evidence coverage | Distinguish catalogue datapoints and generated record instances from supplied evidence items and records whose identifiers link to disclosures; report status counts by exact origin (`catalogue_default`, `entity_context.<field>`, `evidence_item`) and reconcile them with aggregate counts; keep disclosure completeness `not_assessed`. |
| VC-60 | V2 temporal assessment | List performed and unperformed checks; do not report temporal checks as performed for a missing, non-array, or over-limit `evidence_items`; flag a reporting date outside the declared period for review, show differing evidence `as_of_date` values, and do not require them to equal the reporting date or make legal-validity determinations. Permanent `not_assessed` checks include reasons. |
| VC-61 | V2 B9 qualifier | Attach the paragraph 41(b) legal-restriction qualifier to the fatalities datapoint only; do not attach it to accident counts or rates. |
| VC-62 | V2 regulatory references | Distinguish Annex I — Voluntary Standard, Annex I, Appendix C — financial-market-participant background, and Annex II — value-chain-cap datapoints; do not conflate the 1,000-employee scope threshold with Annex II categories. |
| VC-63 | V2 paragraph 22 omission | Preserve validation for disclosure, confirmation/timestamp, matching reassessment date, and B1 cross-reference; reject false reassessment and keep omitted underlying information redacted. |
| VC-64 | Malformed `evidence_items` in V2 | Test `{}`, missing `evidence_items`, and null, string, or object values. Return one JSON `invalid_input` document with the documented invalid-input exit status, no traceback, and no performed temporal checks; confirm default and explicit V1 remain safe. |
| VC-65 | Wrong-typed lookup fields | Supply arrays, objects, nulls, and booleans for disclosure/datapoint identifiers, status, reporting treatment, controlled text values, and metric units. Default V1, explicit V1, and V2 return one JSON `invalid_input` document with structured validation errors and no traceback or successful analysis. |
| VC-66 | Self-referencing list and dictionary traversal | Directly inspect a self-referencing list and dictionary; iterative numeric detection terminates and returns false when no numeric value is present. |
| VC-67 | Mutual and repeated container references | Traverse mutually-referencing list/dictionary containers and repeated references to the same container; terminate without reporting a number when none is present. |
| VC-68 | Numeric values inside cyclic containers | Directly verify that exact integers and floats reachable in cyclic lists or dictionaries are detected, while booleans inside cyclic containers are not treated as numbers. |
| VC-69 | Cyclic in-memory register input | Pass cyclic values to `calculate_register()`; traversal terminates and normal validation reports invalid input, including numeric-in-JSON validation when a cycle contains a number. The cycle regression runs in a child process with a hard timeout. |
| VC-70 | V2 temporal comparison with list or object identifiers | Use a differing valid `as_of_date` to generate a temporal comparison while disclosure/datapoint identifiers contain lists or objects. Default V1, explicit V1, and V2 retain `invalid_input` diagnostics; V2 emits `null` for non-string temporal identifiers and does not echo marker content. |
| VC-71 | V2 temporal comparison with null or Boolean identifiers | Generate comparisons with null and Boolean identifiers in each identifier position. Preserve identifier validation errors and invalid-input status; do not echo malformed values in any output mode. |
| VC-72 | Mixed and valid identifiers in temporal comparisons | Mix malformed identifier types across both fields and verify no nested temporal output leaks their contents; valid string identifiers remain verbatim in V2 comparisons. |
| VC-73 | Deeply nested CLI input | Exercise nested JSON at depths 400, 500, 600, and 990 in `notes` and another input field; return a structured invalid-input or invalid-JSON response without traceback in default V1, explicit V1, and V2. |
| VC-74 | B1 compliance-record field sanitization | Supply malformed array/object values across copied compliance fields. Keep the input invalid and its structured issues, sanitize output values, preserve valid declaration text and Boolean attestations, and do not echo marker content in any output mode. |
| VC-75 | Unknown and invalid omission identifier pairs | Cover unknown string pairs, non-string identifiers, and the invalid-status `{}` case for `B99`/`nope` without a B1 reference. Preserve unknown-identifier and status errors; do not emit `omission_missing_b1_reference` or generate a supplied B1 reference for an unknown pair. |
