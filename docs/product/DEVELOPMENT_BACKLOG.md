# SustainAI Finance — Development Backlog

**Status:** Proposed backlog; no implementation work is included in this documentation task.
**Estimate scale:** Low = bounded change with clear inputs; Medium = multiple contracts or validation paths; High = significant domain review, integration, or uncertain external requirements. Estimates are relative sizing, not duration promises.

Tasks are dependency ordered. A task may begin only when its listed prerequisites are accepted. Do not add a composite score or unreviewed thresholds as a shortcut.

## Phase 0 — Product and governance decisions

### P0.1 — Approve scope, users, and safety boundaries
- **Estimate:** Medium
- **Depends on:** None
- **Deliverable:** Signed-off V1 scope, target users, jurisdictions, privacy posture, supported use, and explicit non-goals.
- **Acceptance criteria:**
  - Product is described as analysis/readiness assistance, not audit, certification, compliance guarantee, or financial/legal advice.
  - User-facing and internal language distinguishes observations, calculations, anomalies, interpretations, and hypotheses.
  - No universal composite sustainability score is included.
  - Data retention, personal data handling, and external-model/network policy are decided.

### P0.2 — Approve canonical definitions and review ownership
- **Estimate:** Medium
- **Depends on:** P0.1
- **Deliverable:** Named finance and sustainability reviewers; approved formula dictionary, units, reporting-period rules, and standards/version policy.
- **Acceptance criteria:**
  - Each supported ratio has a canonical formula, prerequisites, sign/period conventions, and undefined-case handling.
  - No threshold is represented as universal; any future benchmark has a source, population, geography, period, and review.
  - Current official EFRAG, GHG Protocol, IFRS, and Agensi references are checked before implementation/release.

## Phase 1 — Contracts and deterministic core

### P1.1 — Define and freeze CSV contracts
- **Estimate:** Medium
- **Depends on:** P0.1, P0.2
- **Deliverable:** Versioned contract for financial statement facts, operational transactions, energy/emissions activities, and disclosure evidence.
- **Acceptance criteria:**
  - Required fields, enums, dates, currency, units, sign conventions, keys, and source-reference format are documented.
  - Tests distinguish empty, zero, invalid, missing, user-confirmed N/A, and unable-to-assess.
  - Ambiguous header or status mapping asks for confirmation rather than guessing.
  - Contract examples parse successfully and are labeled as fictional.

### P1.2 — Build CSV validation and provenance
- **Estimate:** High
- **Depends on:** P1.1
- **Deliverable:** Standalone, bounded parser/validator producing structured errors, warnings, and accepted rows with source references.
- **Acceptance criteria:**
  - Malformed file, invalid dates/numbers, mixed incompatible dimensions, duplicate IDs, and missing required fields produce explicit row/field diagnostics.
  - No malformed row is silently discarded; exclusions are counted and explained.
  - Formula-like cell text is treated as data and never executed.
  - File size/row limits and failure status are explicit; failures never appear as successful empty reports.

### P1.3 — Implement canonical financial mappings and ratios
- **Estimate:** High
- **Depends on:** P0.2, P1.1, P1.2
- **Deliverable:** Deterministic calculations for the reviewed V1 financial metric subset.
- **Acceptance criteria:**
  - Unit tests use independently hand-calculated examples and verify formula, currency, period, and source lineage.
  - Zero denominator returns an explicit undefined/not-calculated state, not zero or infinity.
  - Negative equity, missing average balances, partial periods, and absent components are disclosed and handled as specified.
  - No unrequested currency conversion, annualization, or account reclassification occurs.

### P1.4 — Implement operational measures
- **Estimate:** Medium
- **Depends on:** P1.1, P1.2
- **Deliverable:** Standalone `operational-events.v1` to `operational-metrics.v1` event-count, decline-rate, and optional duration component.
- **Acceptance criteria:**
  - CSV validation/mapping remains a separate handoff; proposed mappings are never promoted by the metrics engine.
  - Row count and business transaction volume are never conflated; amounts and quantities are not aggregated.
  - Unique event IDs, missing IDs, all-row duplicate quarantine, invalid records, and source references are reported and tested.
  - Counts cover all six canonical statuses; the only status rate explicitly includes approved/declined and excludes pending/reversed/void/unknown.
  - Duration summaries consume supplied durations only when start/end and timezone semantics are confirmed; p95 uses documented nearest-rank Decimal arithmetic.
  - Standard-library script, versioned JSON input/output, deterministic CLI, and complete Agensi test-suite verification are delivered.

## Phase 2 — Sustainability evidence and emissions

### P2.1 — Implement EFRAG VSME Basic evidence register
- **Status:** Implemented and verified.
- **Estimate:** High
- **Depends on:** P0.2, P1.1, P1.2
- **Deliverable:** Standalone `vsme-evidence-input.v1` to `vsme-evidence-register.v1` evidence register, with the 2026 Official Journal catalogue embedded in the script.
- **Acceptance criteria:**
  - Every B1–B11 datapoint, supplemental item, requirement class, and conditional context is documented in [VSME_EVIDENCE_SPEC.md](./VSME_EVIDENCE_SPEC.md).
  - Evidence status is distinct from reporting treatment; missing, partial, user-confirmed N/A, and unable-to-assess remain distinct. No missing value becomes zero.
  - Employee count does not automatically infer the <=10-employee voluntary treatment; the script makes no legal applicability or compliance conclusion.
  - Duplicate evidence IDs, repeated logical datapoints, conflicts, omissions, privacy limits, provenance, CLI statuses, and resource limits are tested and documented.
  - CSV validation/mapping remains a separate handoff; the register consumes canonical JSON only and imports no sibling script.
  - The 2026 Official Journal publication and applicability conditions are documented with test cases in [VSME_TEST_CASES.md](./VSME_TEST_CASES.md).

### P2.2 — Establish emissions factor governance
- **Estimate:** High
- **Depends on:** P0.2, P1.1, P1.2
- **Deliverable:** Factor-selection process and registry schema; initial factor set only if separately approved.
- **Acceptance criteria:**
  - Each factor has source, version/year, geography, unit, fuel/activity, scope, gas/CO2e basis, and GWP version where relevant.
  - Matching requires compatible activity unit, period, boundary, geography, and method.
  - Unit tests confirm kg-to-tonne conversion happens exactly once and gas-specific factors use the declared GWP.
  - Missing or mismatched factors yield “not calculated,” never a default factor or zero emissions.
  - No factor is shipped until a domain reviewer approves its provenance and application.

### P2.3 — Calculate energy and emissions indicators
- **Estimate:** High
- **Depends on:** P2.2, P1.2
- **Deliverable:** Energy totals and supported Scope 1/2/3 calculations with method and evidence trace.
- **Acceptance criteria:**
  - Energy conversions to MWh are explicit, tested, and traceable to supplied units.
  - Scope classification and boundary are user-confirmed or explicitly unclassified.
  - Location-based Scope 2 is distinguishable; market-based output is shown only when its data/method prerequisites are satisfied.
  - Partial Scope 3 coverage is not presented as a complete value-chain inventory.
  - Activity totals remain visible when emissions cannot be calculated.

## Phase 3 — Findings, report, and skill package

### P3.1 — Create evidence-linked finding and recommendation format
- **Estimate:** Medium
- **Depends on:** P1.3, P1.4, P2.1, P2.3
- **Deliverable:** Structured findings and recommendation schema for narrative generation.
- **Acceptance criteria:**
  - Each calculation has formula/version and source inputs; each recommendation links to finding IDs.
  - Generic causes are not presented as observed facts.
  - Recommendations state prerequisites, caveats, and qualitative benefit direction; quantified benefit requires a validated calculation.
  - No numerical counterfactual is emitted without an approved model and user-visible assumptions.
  - Confidence is not emitted as a probability until a validation/calibration program is approved.

### P3.2 — Implement standalone report generation
- **Estimate:** Medium
- **Depends on:** P3.1
- **Deliverable:** Versioned JSON plus readable report with scope, data quality, metrics, evidence, and limitations.
- **Acceptance criteria:**
  - Output follows the approved contract and never includes a universal sustainability score.
  - Every missing metric has a reason/status; nulls are not rendered as zero.
  - A reviewer can reproduce each deterministic value from the input references and formula definition.
  - Partial analysis and hard failures are clearly distinguished.

### P3.3 — Write Agensi skill instructions and package
- **Estimate:** Medium
- **Depends on:** P3.2
- **Deliverable:** Root-level `SKILL.md`, standalone scripts, and concise references packaged as ZIP.
- **Acceptance criteria:**
  - Scripts execute independently from a temporary working directory and do not read sibling package files.
  - Each script's logic is below 20 KB; package is below 50 MB and contains no venv/site-packages or model weights.
  - Instructions ask for missing context and preserve evidence/limitations in the final report.
  - Target Agensi platform execution is tested; current packaging documentation is rechecked.

## Phase 4 — Quality and release

### P4.1 — Build evaluation fixtures and regression suite
- **Estimate:** High
- **Depends on:** P1.2, P1.3, P1.4, P2.1, P2.3, P3.2
- **Deliverable:** Version-controlled synthetic fixtures with independently reviewed expected outputs.
- **Acceptance criteria:**
  - Cases cover good/ordinary/poor financial patterns without using a single score as truth.
  - Cases cover missing vs zero, bad mappings, unusual but valid records, incomplete emissions evidence, and VSME status distinctions.
  - Each expected output has a reviewer and rationale; old prototype outputs are not treated as ground truth.
  - Regression test proves distinct inputs do not receive identical generic causes/actions unless evidence genuinely supports that result.

### P4.2 — Security, privacy, and package review
- **Estimate:** High
- **Depends on:** P3.3, P4.1
- **Deliverable:** Review record covering local data processing, parser limits, secrets, logs, network use, data retention, and platform behavior.
- **Acceptance criteria:**
  - No raw financial/workforce data or credentials leak to logs or external services.
  - Resource limits and unsafe/malformed CSV cases are tested.
  - Package contents and script isolation are verified against current Agensi constraints.
  - All findings are resolved or explicitly accepted by the product owner before release.

## Suggested release gates

1. Do not implement release UI or packaging before P0.1–P0.2 and P1.1 are approved.
2. Do not show financial results before P1.3 tests pass.
3. Do not show emissions results before P2.2 factor governance is approved and P2.3 tests pass.
4. Do not call results “VSME compliant” or “certified”; the feature is a readiness/evidence aid.
5. Do not ship the package before P3.3 and P4.2 acceptance criteria are met.
