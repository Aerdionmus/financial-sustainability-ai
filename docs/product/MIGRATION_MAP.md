# SustainAI Finance — Prototype Migration Map

**Purpose:** Map inspected prototype components to a proposed skill-oriented product.
**Disposition vocabulary:** **Reuse** = retain substantially as-is after checks; **Refactor** = preserve useful behavior while changing interfaces/logic; **Redesign** = replace the approach; **Remove** = do not carry into V1; **Defer** = revisit only after a defined prerequisite.

This is a design mapping, not a change list that has been implemented. Existing-path observations below come from repository inspection and the user-supplied baseline; no new runtime test is claimed.

## 1. Baseline evidence that informs migration

The user-reported dataset outcomes were good: score 80/no actual anomaly; medium: score 80/high-carbon finding; bad: score 65/four anomalies. The same root causes and recommendations were reportedly returned for all three, and confidence/human-review classifications were counterintuitive. These observations are baseline signals only; they do not validate a replacement methodology.

Code inspection found that the current upload path in `backend/app.py` reads CSV data, uses anomaly count to produce a displayed score (`max(50, 85 - 5 * anomaly_count)`), and supplies column names to a keyword-based intent classifier. `backend/agents/report_understanding.py` guesses report types from headers and aggregates numeric values; it can overwrite transaction volume with row count. Other agents use static anomaly thresholds, generic root-cause fallback text, constant recommendation impacts/confidence, and preset counterfactual output. RAG state is process-global and embedding/retrieval modules load separate sentence-transformer instances.

## 2. Component disposition

| Existing component | Disposition | V1 destination / rationale |
|---|---|---|
| `backend/app.py` | **Remove** | Flask upload/API orchestration is not part of the standalone skill. Replace its analytical responsibilities with explicit CLI input/output contracts; do not port its anomaly-count sustainability score. |
| `backend/__init__.py` | **Remove** | Flask package wiring is not needed in a standalone package. |
| `backend/agents/report_understanding.py` | **Redesign** | Replace header-substring guessing and broad numeric aggregation with schema validation, user-confirmed mapping, canonical facts, and row-level provenance. Do not overwrite volume with row count. |
| `backend/agents/anomaly_detection.py` | **Redesign** | Distinguish data errors from statistical anomalies; disclose method and baseline; require adequate comparable observations. Anomaly labels must not imply wrongdoing or sustainability impact. |
| `backend/agents/intent_classifier.py` | **Remove** | Inferring user intent from the first three CSV column names is not a sound interface. Use the user's explicit request and file/schema questions. |
| `backend/agents/root_cause_reasoning.py` | **Redesign** | Replace generic causes and optional API-dependent fallback with evidence-linked explanations. Label causal hypotheses, list alternatives, and do not claim causation from a correlation/anomaly alone. |
| `backend/agents/action_recommendation.py` | **Redesign** | Remove constant impact/confidence outputs. Recommendations must link to specific findings, state prerequisites/trade-offs, and avoid unsupported quantified benefits. |
| `backend/agents/counterfactual_simulation.py` | **Defer** | Numerical scenarios require validated equations, explicit inputs/assumptions, sensitivity analysis, and review. V1 may present questions to explore, not hard-coded outcomes. |
| `backend/agents/decision_confidence.py` | **Remove** | Do not carry forward an uncalibrated decision-confidence score. Show evidence coverage and unresolved assumptions instead. |
| `backend/agents/agent_confidence.py` | **Remove** | Appears to duplicate confidence behavior without a validated target or calibration set; no V1 probabilistic confidence. |
| `backend/agents/agent_logger.py` | **Refactor** | Retain only if useful as a minimal, privacy-reviewed audit log. Prefer report-level provenance; never log raw sensitive rows or secrets by default. |
| `backend/rag/embed.py` | **Remove** | No embedding model or index needed for deterministic V1 calculations; avoid model download and data exposure. |
| `backend/rag/retrieve.py` | **Remove** | No process-global FAISS retrieval in V1. Use cited user-supplied evidence and stable official reference links in documentation. |
| `backend/utils/helpers.py` | **Refactor** | Review individual generic helpers before reuse. Port only small, tested functions with explicit types and errors; avoid preserving a Flask-era module boundary. |
| `backend/utils/metrics.py` | **Redesign** | Recompute metrics from explicit canonical definitions and denominators. Do not assume simple averages are valid for ratios, rates, or aggregate totals. |
| `dataset/dataset.py` | **Remove** | Synthetic generator is a demo fixture tool, not a production input or reference factor source. Keep outside the package unless separately useful for non-production tests. |
| `dataset/good_finance_data.csv` | **Defer** | May be retained as a labeled synthetic parser fixture after schema review; not a benchmark, truth set, or proof of good sustainability performance. |
| `dataset/medium_finance_data.csv` | **Defer** | Same constraints; do not use its labels as validated environmental ground truth. |
| `dataset/bad_finance_data.csv` | **Defer** | Same constraints; anomalies need a documented expected result and independent review before test use. |
| `frontend/templates/index.html` | **Remove** | Existing static dashboard and frontend/backend parity concerns do not translate to a conversational standalone skill. Do not port hard-coded display values. |
| `requirements.txt` | **Remove** | Do not carry the full web application dependency set into the skill. Select only dependencies required by the eventual package and platform; preferably keep deterministic core dependency-light. |
| `runtime.txt` | **Remove** | Web-host runtime pin is not automatically a skill runtime requirement; verify target platform requirements during packaging. |
| `Dockerfile` | **Remove** | Container deployment is outside the proposed ZIP skill design. |
| `README.md` | **Refactor** | Retain project history and prototype run instructions where useful, but add a clear distinction between the prototype and the future skill; link to product docs. |
| `docs/product/*.md` | **Reuse** | These design documents describe proposed behavior only. Keep as repository documentation, not necessarily in the compact runtime ZIP. |

## 3. Migration sequence

1. Approve definitions, supported jurisdictions, data boundaries, privacy rules, and the no-composite-score decision.
2. Review and freeze canonical data contracts and mapping questions.
3. Implement and independently test deterministic calculations and explicit errors.
4. Add emissions only with reviewed factor provenance and compatible unit/scope handling.
5. Build the B1–B11 evidence register and correct status semantics.
6. Draft skill instructions that explain questions, outputs, and limitations; do not delegate arithmetic to free-form generation.
7. Run contract, formula, privacy, grounding, and package-isolation tests; then validate in Agensi.

For sequencing, dependencies, and acceptance criteria, see [DEVELOPMENT_BACKLOG.md](./DEVELOPMENT_BACKLOG.md).
