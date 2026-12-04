# P1.4 Operational metrics test cases

These cases define the standalone `operational-events.v1` to `operational-metrics.v2` component. Executable coverage is in `agensi-skill/tests/test_operational_metrics.py`.

| ID | Input / variation | Expected behavior |
|---|---|---|
| OT-01 | Multiple distinct, valid event IDs | Count each once; input rows and accepted unique events remain separate. |
| OT-02 | One valid event for each canonical status | Emit all six status counts, including zero-valued status counts. |
| OT-03 | Three declined and two approved events | Decline rate is 60%; numerator 3, denominator 5, with formula and source references. |
| OT-04 | Pending, reversed, void, and unknown events | Count by status, but exclude all four from the decline-rate denominator. |
| OT-05 | No approved or declined events | `not_calculated`, `zero_denominator`; no zero-rate fallback. |
| OT-06 | Missing or blank event ID | Exclude and count as missing; preserve its source reference. |
| OT-07 | Two or more rows share an event ID | Quarantine every row in the duplicate group and report every affected source reference. |
| OT-08 | Duplicate IDs come from different files/rows | Preserve each distinct source reference; never select the first or last row. |
| OT-09 | Invalid timestamp or timestamp without an explicit offset | Exclude as an invalid record; do not infer UTC. |
| OT-10 | Unknown canonical status or missing entity | Exclude and report invalid input. |
| OT-11 | Mixed entity IDs | Do not combine entities; mark the mismatched event invalid and expose the root entity context. |
| OT-12 | Missing or malformed source reference | Exclude and report the event row; do not fabricate provenance. |
| OT-13 | Invalid quantity, missing quantity unit, or invalid amount | Exclude from the fully accepted-event count and identify the invalid field; do not aggregate either value. These unrelated optional-field errors do not alone make a decline-rate result partial. |
| OT-14 | Amount supplied without currency | Exclude as invalid; a missing amount remains distinct from zero. |
| OT-15 | Missing duration with confirmed semantics | Count it as missing; do not substitute zero. |
| OT-16 | Negative or malformed duration | Exclude from duration calculation as invalid; a remaining calculable duration summary is `partial`, while decline-rate status is unaffected by this duration-only error. |
| OT-17 | Duration semantics absent or unconfirmed | Duration summary is explicitly unavailable; do not derive duration from event timestamps. |
| OT-18 | Even and odd duration samples | Median is the middle value or Decimal mean of the two middle values; p95 uses nearest rank `ceil(0.95 × n)`. |
| OT-19 | High-precision decimal durations | Use Decimal arithmetic with 34 significant digits and `ROUND_HALF_EVEN`; emit plain decimal strings, never JSON floats. |
| OT-20 | Status/event-type mapping missing or unconfirmed | Preserve mapping/source references, exclude the affected event, and do not calculate an incomplete decline rate. |
| OT-21 | Repeated calculation on identical JSON | Produce identical JSON values and ordering. |
| OT-22 | Malformed JSON, duplicate keys, numeric JSON values, NaN, or Infinity | Return explicit `invalid_input`; do not trust non-string decimal representations. |
| OT-23 | Unsupported schema, malformed root/record shape, or mixed entity data | Return explicit validation status and preserve available row provenance. |
| OT-24 | File over 5 MiB, more than 100,000 event records, or serialized output over 10 MiB | Reject with an explicit limit status; the 100,000-row guard is not a guaranteed supported capacity. Output overflow returns only an `output_too_large` error envelope. |
| OT-25 | Example CLI input | Match `agensi-skill/examples/operational_metrics_output.json` exactly. |
| OT-26 | Processed input rows and output references | Emit exactly one deterministic provenance-registry entry per processed row; all metric, status, diagnostic, and duplicate-group references resolve by provenance ID. |
| OT-27 | 10,000 valid events within the input limit | Complete successfully with serialized output below 10 MiB; store complete mapping definitions once and no repeated full mapping-confirmation objects. |
| OT-28 | Output exceeds 10 MiB | Return a minimal `operational-metrics.v2` envelope with `analysis_status` and error code `output_too_large`, exit 4, and no success-shaped metrics or truncated provenance. |
| OT-29 | Invalid event alongside valid approved and declined events | Keep the rate value from eligible records, mark it `partial` with `excluded_input_records`, and retain package status `invalid_input`. |
| OT-30 | Invalid duration or status-only field | Determine metric completeness separately: an invalid duration does not make the decline rate partial; an unrelated status/type/timestamp error does not make an otherwise complete duration summary partial. |
| OT-31 | Repeated calculations and mapping references | Use deterministic row-based provenance IDs and byte-identical output; each event mapping ID resolves to one mapping definition carrying its confirmation reference. |

The component reports metrics for supplied records only. Event count is not business volume; neither amount nor quantity is summed. The decline rate is the only status rate in scope. Package statuses retain the documented precedence; metric status `partial` preserves a value calculated from the relevant accepted subset and must not be interpreted as a complete result.
