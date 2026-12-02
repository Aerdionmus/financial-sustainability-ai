# SustainAI Finance — Product Brief

**Status:** Proposed product direction; documentation only
**Evidence basis:** Existing repository inspection and the user-supplied runtime baseline. No new application run or dataset upload is claimed here.

## 1. Product intent

SustainAI Finance is intended to help small and medium-sized businesses (SMEs) understand financial and sustainability information they already hold, identify data gaps and explainable indicators, and prepare evidence-backed information for internal decisions and value-chain requests.

The product should be a transparent analysis assistant, not an autonomous auditor, accountant, lender, investment adviser, legal adviser, or sustainability certifier. It must distinguish source facts from calculations, anomalies, interpretations, and hypotheses. It must make uncertainty and missing evidence visible instead of filling gaps with plausible-sounding estimates.

## 2. Problem and opportunity

SMEs often have financial and operational records in spreadsheets, while environmental and social information may be dispersed across bills, policies, and informal records. Existing prototype behavior suggests that presentation can look more conclusive than its evidence: the supplied baseline showed the same generic causes and recommendations across three distinct datasets, and confidence/review classifications that did not track the observed findings reliably.

The product opportunity is to make the analytical path inspectable:

1. Validate and map the user's data.
2. Show what is present, absent, ambiguous, or inconsistent.
3. Calculate only indicators whose inputs and definitions are available.
4. Link each finding to its input rows, formula, period, and assumptions.
5. Explain implications and offer proportionate next steps without overstating causation.

## 3. Target users and jobs to be done

| User | Job to be done | Product support |
|---|---|---|
| SME owner or finance lead | Understand financial trends and risks from existing records | Explain defined metrics, periods, prerequisites, and limitations |
| Operations or sustainability lead | Organize energy, emissions, workforce, water, waste, and policy evidence | Map source information to a traceable disclosure/data checklist |
| Accountant or SME adviser | Review calculations and identify information to request | Inspect mappings, formulas, source references, and unresolved questions |
| Value-chain or finance requester | Receive consistently structured SME information | Export a clearly scoped, source-linked report; never imply third-party assurance |

## 4. Product principles

- **Evidence before explanation:** no finding without a cited input, defined calculation, or explicitly labeled hypothesis.
- **Unknown is not zero:** blank, unavailable, not applicable, and unable to assess are distinct states.
- **No universal composite sustainability score in V1:** separate financial, operational, environmental, data-completeness, and disclosure-readiness results.
- **No invented emissions factors or benchmark thresholds:** use a cited and versioned factor/benchmark or report that analysis cannot be completed.
- **Transparent calculations:** expose formula, units, period, source data, and assumptions.
- **User-confirmed mapping:** suggest likely column mappings, but require confirmation when meaning or units are ambiguous.
- **Privacy by default:** process supplied data locally in the skill workflow; do not require an external model API key or upload data to a service.
- **Human review for decisions:** outputs support investigation; they do not make credit, investment, hiring, procurement, or compliance decisions.

## 5. V1 scope

### In scope

- CSV intake for three explicit data families: financial statement facts, operational transactions, and energy/emissions activities.
- A separate evidence register for the 2026 Voluntary Standard Basic Module B1–B11, based on the Official Journal publication and the `vsme-evidence-input.v1` handoff.
- Schema checks, type and unit checks, duplicate detection, period/boundary checks, and an interactive mapping/clarification step.
- Deterministic, named financial ratios and operational summaries when their required inputs are available.
- Greenhouse-gas calculations only when a compatible, traceable activity factor and boundary are provided or selected from a future reviewed registry.
- A structured report with findings, evidence references, limitations, and recommendations.
- A standalone Agensi.io skill package designed around its packaging constraints (see [AGENT_ARCHITECTURE.md](./AGENT_ARCHITECTURE.md)).

### Out of scope

- Universal “sustainability”, creditworthiness, ESG, or readiness scores.
- Audits, certification, regulatory filing, assurance, investment advice, or legal conclusions.
- Automatic classification of an SME's regulatory obligations or applicability.
- Imputing missing business data, emission factors, currencies, or accounting policies.
- Predictive forecasts and numerical counterfactuals without validated models and user-approved assumptions.
- Unverified cross-company rankings or industry thresholds.
- A Flask web application, hosted backend, FAISS index, bundled language model, or mandatory OpenAI credentials in the V1 skill.

## 6. User-facing report

The report should show, in order:

1. **Scope and inputs:** file names, entity, period, currency, reporting boundary, mappings, and analysis version.
2. **Data quality:** accepted/rejected rows, ambiguous mappings, duplicate candidates, missing required dimensions, and unresolved questions.
3. **Financial indicators:** only calculable measures, formula and component values, source period, comparison context, and limitations.
4. **Operational indicators:** explicit transaction counts and rates with their denominators; never treat file row count as transaction volume unless that is the declared measure.
5. **Environmental indicators:** activity data, factor provenance, unit conversions, scope and boundary; show “not calculated” when evidence is insufficient.
6. **VSME evidence register:** B1–B11 statuses, reporting treatments, and evidence pointers; not a legal applicability decision, compliance assessment, certification, assurance, or score.
7. **Findings and actions:** observed fact, derived metric, anomaly, interpretation, and hypothesis kept distinct; actions linked to findings.
8. **Limitations and review prompts:** questions the user or adviser must resolve.

No finding should hide an unavailable input behind a numeric default. A JSON contract proposal is in [AGENT_ARCHITECTURE.md](./AGENT_ARCHITECTURE.md).

## 7. Baseline evidence and design response

The following are the user's reported baseline outcomes, not fresh measurements made while preparing this product brief:

| Supplied dataset | Reported sustainability score | Reported observation |
|---|---:|---|
| Good | 80 | No actual anomaly reported |
| Medium | 80 | High-carbon finding |
| Bad | 65 | Four anomalies |

The user also reported identical root causes and recommendations for all three datasets and counterintuitive confidence/human-review classifications. These results motivate removal of generic findings and uncalibrated confidence, not a claim that the datasets validate a new scoring method. The baseline could not establish live API responses or frontend/backend parity, so those remain unknown.

## 8. Success measures

Initial product success should be measured by correctness and inspectability, not a single user outcome score:

- Every displayed metric has a formula, unit, period, and traceable inputs.
- Missing, zero, not applicable, and unable-to-assess cases remain distinguishable end to end.
- Invalid or ambiguous input results in a clear question or an explicit calculation omission, not a silent fallback.
- Every recommendation cites one or more findings and states its assumptions.
- A reviewer can reproduce each deterministic result from the exported inputs and calculation definitions.
- Users can identify which VSME disclosures lack evidence without being told that they are certified or compliant.

## 9. Assumptions and open decisions

- Initial users are SMEs and their advisers; the first supported jurisdiction, languages, and accounting regimes are not yet selected.
- The 2026 Official Journal publication is the B1–B11 catalogue baseline. The evidence register organizes user-supplied information; it does not determine legal applicability or compliance.
- User-selected reporting boundary, currency, accounting basis, factor source, and period are required context where relevant.
- Financial ratio formulas in [ANALYTICAL_SPECIFICATION.md](./ANALYTICAL_SPECIFICATION.md) are proposed canonical product conventions. Ratio definitions vary; they are not attributed to IFRS or World Bank publications, and no universal “good” threshold is asserted.
- A qualified finance and sustainability reviewer should approve definitions, labels, and example reports before release.

## 10. Primary references

- [Agensi packaging documentation](https://www.agensi.io/docs/packaging)
- [EFRAG Voluntary Standard — official journal publication](https://knowledgehub.efrag.org/eng/interactive/voluntary-standard/standard-for-voluntary-use/voluntary-standard-official-journal-publication)
- [GHG Protocol Corporate Standard](https://ghgprotocol.org/corporate-standard), [Scope 2 Guidance](https://ghgprotocol.org/scope-2-guidance), and [Scope 3 Calculation Guidance](https://ghgprotocol.org/scope-3-calculation-guidance-2)
- [IFRS S1](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s1-general-requirements/), [IFRS S2](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s2-climate-related-disclosures/), and [IFRS for SMEs](https://www.ifrs.org/issued-standards/ifrs-for-smes/)
