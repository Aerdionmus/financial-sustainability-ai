# SustainAI Finance — Agent and Skill Architecture

**Status:** Proposed design for a future Agensi.io skill package. This document does not create the package or modify application code.

## 1. Architecture decision

Use a single transparent, sequential workflow with deterministic calculations and a language model only for explanation and user interaction. The financial-analysis handoff is:

```text
CSV input
        |
        v
1. CSV validation
        |
        v
2. Financial fact extraction and assembly
        |
        v
3. Proposed account mapping
        |
        v
4. User confirmation
        |
        v
5. Canonical financial fact validation
        |
        v
6. Deterministic ratio calculation
        |
        v
7. Evidence-linked, versioned JSON output
```

The existing CSV validator performs file/schema checks and candidate family/column detection; it does **not** extract or create confirmed financial facts. Fact assembly, candidate account mapping, user confirmation, canonical financial validation, and ratio calculation are distinct stages. The five-ratio formulas and per-ratio JSON contract are defined in [FINANCIAL_ANALYSIS_SPEC.md](./FINANCIAL_ANALYSIS_SPEC.md) and [FINANCIAL_DATA_CONTRACT.md](./FINANCIAL_DATA_CONTRACT.md).

Do not introduce a multi-agent hierarchy in V1. Separate responsibilities in the workflow, but keep arithmetic, validation, and status decisions deterministic and inspectable.

The P2.1 VSME evidence path is a separate standalone workflow:

```text
Disclosure sources and entity context
        |
        v
User/adviser confirms extracted values, applicability, reporting treatment, and references
        |
        v
vsme-evidence-input.v1 JSON
        |
        v
build_vsme_evidence_register.py (embedded 2026 B1–B11 catalogue)
        |
        v
vsme-evidence-register.v1 (default)
or vsme-evidence-register.v2 (--output-version v2)
```

The CSV validator emits candidate family/column mappings and source-row references only. It does not create canonical disclosure evidence or a VSME register. The evidence-register script consumes explicit JSON, does not parse CSV or read evidence references, and imports no sibling scripts. Evidence status and reporting treatment remain separate; the tool organizes supplied evidence and makes no applicability, compliance, certification, or assurance decision. See [the complete P2.1 contract](./VSME_EVIDENCE_SPEC.md).

V1 remains the backward-compatible default. V2 adds structured limitations,
module/evidence coverage, employee-scope comparison, and temporal observations;
it does not alter the V1 input contract or determine eligibility, applicability,
disclosure completeness, or legal validity.

## 2. Responsibility boundaries

| Component | Responsibility | Must not do |
|---|---|---|
| `SKILL.md` instructions | Explain supported inputs, ask clarifying questions, invoke an approved standalone script, interpret its structured output, and format the user report | Claim a script succeeded when it failed; invent inputs, formulas, factors, thresholds, or source evidence |
| Standalone analysis script | Validate its explicit inputs, validate confirmed fact contracts, calculate approved metrics deterministically, and produce structured JSON/errors. P2.1's evidence register embeds the 2026 B1–B11 catalogue and consumes `vsme-evidence-input.v1`. | Depend on Flask, FAISS, Transformers, sibling package modules/files, external APIs, or LLM arithmetic; fetch network resources; or return success-shaped defaults |
| Language model | Explain already-calculated results, ask follow-up questions, summarize limitations, and draft recommendations linked to finding IDs | Independently recompute authoritative values, infer missing data, certify compliance, or present hypotheses as facts |
| User/adviser | Confirm mappings, boundary, accounting basis, applicability, and business context; review consequential outputs | Treat output as audit assurance or an automated decision |

## 3. Agensi package constraints

Design against the current [Agensi packaging documentation](https://www.agensi.io/docs/packaging), and verify it again immediately before packaging:

- ZIP package limit: 50 MB. Do not include a virtual environment, `site-packages`, model weights, generated indexes, or the existing web application.
- Each script's logic must remain below 20 KB.
- Scripts execute independently from temporary files and cannot read sibling package files. Any required schema, small lookup table, or factor data must be embedded in that script or passed as explicit input; there is no hidden sibling-file dependency.
- Include a root-level `SKILL.md` for the intended package. Keep it focused on workflow and tool use; scripts should own deterministic parsing/calculation.
- Minimize package contents and document supported file types, maximum input sizes, and failure behavior.
- Validate the final ZIP in the target platform; local packaging success alone does not prove execution compatibility.

Suggested package shape (future implementation; not created in this task):

```text
SKILL.md
scripts/
  analyze_finance.py
  build_vsme_evidence_register.py
references/
  methodology.md
  data-contracts.md
```

`build_vsme_evidence_register.py` and its versioned input/output contract are implemented in the current repository. The broader package and root-level `SKILL.md` remain future packaging work.

Before relying on separate scripts, confirm that each script is independently invocable and that required small constants/schemas are inline or passed in. Do not import a sibling Python module as a shortcut.

## 4. Calculation and reporting contract

The standalone financial calculation component returns its own `{ "schema_version": "financial-ratio-results.v1", "ratios": [...] }` object. The overall workflow may embed those five unchanged ratio items in its `financial_metrics` section; the language model must not recalculate or silently rewrite them. The financial-ratio items must conform to the explicit contract in [FINANCIAL_ANALYSIS_SPEC.md](./FINANCIAL_ANALYSIS_SPEC.md). The following remains a proposed high-level product envelope:

```json
{
  "schema_version": "1.0",
  "analysis_status": "complete_with_warnings",
  "entity_context": {
    "entity_id": "demo-co",
    "period_start": "2026-01-01",
    "period_end": "2026-03-31",
    "currency": "EUR",
    "boundary": "User-declared boundary"
  },
  "input_summary": [],
  "mapping_questions": [],
  "data_quality": {
    "accepted_rows": 0,
    "excluded_rows": 0,
    "issues": []
  },
  "financial_metrics": [],
  "operational_metrics": [],
  "environmental_metrics": [],
  "vsme_readiness": [],
  "findings": [],
  "recommendations": [],
  "limitations": []
}
```

This is a shape illustration, not a complete schema. Counts above are placeholders, not actual analysis results. A metric item should include ID, value, unit, period, formula/version, source references, status, and caveats. A finding should include evidence class and linked inputs. Do not include a universal `sustainability_score`, uncalibrated `confidence_score`, or hard-coded recommendation.

Expected `analysis_status` values: `complete`, `complete_with_warnings`, `needs_user_input`, or `failed`. A parse/validation failure is `failed` or `needs_user_input`, with errors; it is never an empty “successful” report.

## 5. Failure and safety behavior

- Fail explicitly on unsupported format, unreadable file, invalid schema, oversized input, incompatible units, duplicate canonical keys, or unresolved required mapping. Preserve row-level errors where possible.
- Keep warnings separate from blocking errors. State which rows and metrics are affected.
- Do not silently drop malformed rows or choose one of conflicting mappings.
- Do not make network calls, retrieve external factors, or send user data to an external API in V1. A future, explicit factor registry must have provenance and versioning.
- Do not accept secrets in the report. No API key is required for deterministic analysis; if an optional hosted model is ever considered, privacy, consent, retention, and key-handling need a separate design.
- Treat CSV cell contents as data, not executable instructions. Do not execute formulas, macros, shell commands, or embedded instructions.
- Avoid collecting personal data that is unnecessary for entity-level analysis. Workforce data should be aggregated and handled with jurisdiction-specific privacy review.
- Never return “compliant,” “certified,” “audited,” “safe investment,” or equivalent conclusions.

## 6. Why not reuse the existing runtime architecture directly?

The existing Flask app and agent modules belong to the prototype baseline, not the proposed Agensi skill. The analyzed path uses static heuristics and preset outputs, while the skill environment requires a compact, standalone workflow. The design therefore avoids Flask, FAISS, downloaded transformer models, mandatory API credentials, and sibling-module dependencies. Module-specific disposition is documented in [MIGRATION_MAP.md](./MIGRATION_MAP.md).

## 7. Validation strategy for a future implementation

1. **Contract tests:** malformed headers, blank vs zero, invalid dates, unknown units, mixed currencies, duplicate identifiers, and ambiguous status mappings.
2. **Formula tests:** hand-calculated examples; period alignment; zero denominators; negative/zero equity; missing prerequisites; no implicit annualization.
3. **GHG tests:** factor/unit mismatch, missing geography/version, kg-to-tonne conversion exactly once, gas-specific GWP provenance, and no result without a factor.
4. **VSME tests:** B1–B11 identifiers, evidence links, and correct separation among missing, N/A, and unable-to-assess.
5. **Grounding tests:** every recommendation links to a finding; no generic recommendation when no supporting evidence exists; hypotheses remain labeled.
6. **Package tests:** ZIP below 50 MB; no environment/site-packages; each script independently runs from a temporary location; each script's logic remains below 20 KB; target-platform invocation works.
7. **Privacy tests:** no network access, no secrets in output, bounded file handling, and safe treatment of CSV text.

## 8. References

- [Agensi packaging](https://www.agensi.io/docs/packaging)
- [Official Journal — Commission Delegated Regulation (EU) 2026/1560, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560)
- [GHG Protocol Corporate Standard](https://ghgprotocol.org/corporate-standard), [Scope 2 Guidance](https://ghgprotocol.org/scope-2-guidance), and [Scope 3 Calculation Guidance](https://ghgprotocol.org/scope-3-calculation-guidance-2)
- [IFRS S1](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s1-general-requirements/) and [IFRS S2](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s2-climate-related-disclosures/)
