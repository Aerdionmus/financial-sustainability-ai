# SustainAI Finance — Analytical Specification

**Status:** Proposed V1 methodology; definitions require finance and sustainability review before implementation.
**Important:** This document defines a transparent analysis proposal. It does not certify compliance, assure reported information, or provide financial, legal, or investment advice.

## 1. Analytical rules

1. Preserve original values and headings; retain a trace from every normalized value to its source row and any user-approved transformation. Keep reported financial amounts unchanged; apply only explicit, user-confirmed scale multipliers and retain the normalized amount and confirmation provenance.
2. Do not equate blank with zero, “not applicable,” or proof that the business does not maintain the information.
3. Keep five evidence classes distinct:
   - **Source fact:** value transcribed from an input, with file and row reference.
   - **Calculated indicator:** deterministic formula with named inputs and units.
   - **Data-quality observation:** validation result, missing field, conflict, or duplicate candidate.
   - **Statistical anomaly:** a record or period unusual under a disclosed method; it is not inherently an error or wrongdoing.
   - **Interpretation/hypothesis:** a possible explanation that must be labeled and not stated as a proven cause.
4. Do not calculate across incompatible periods, currencies, units, consolidation boundaries, or accounting bases without an explicit, recorded conversion/mapping. Different original monetary scales may be normalized to a common base currency unit only using explicit, user-confirmed scale multipliers; never infer scales or silently convert currencies.
5. No universal thresholds or company rankings in V1. Compare periods within the same entity and basis where possible; use external benchmarks only when the user supplies a source that matches geography, industry, period, and business size.
6. A zero denominator makes a ratio undefined; negative or unusual denominators must not be silently clamped or converted to positive values.

## 2. Intake, mapping, and data quality

### 2.1 Validation sequence

1. Run CSV file/schema validation; reject unsupported or malformed input with an explanation. This preflight does not create confirmed financial facts.
2. Extract and assemble individual financial statement facts, preserving source row references, original labels/amounts, statement type, period or reporting date, entity, framework metadata, currency, and declared scale.
3. Propose account mappings as candidates only; preserve the source labels and candidate rationale.
4. Ask the user to confirm mappings, sign conventions, framework/basis metadata, scale multipliers, entity boundary, and other ambiguous dimensions.
5. Validate the confirmed canonical financial facts against the [financial data contract](./FINANCIAL_DATA_CONTRACT.md); retain row-level issues and do not treat unconfirmed proposals as accepted facts.
6. Calculate only from structurally valid, confirmed, dimensionally compatible facts, then return the versioned, evidence-linked result contract in [FINANCIAL_ANALYSIS_SPEC.md](./FINANCIAL_ANALYSIS_SPEC.md).

### 2.2 Data-quality states

| State | Meaning | Required behavior |
|---|---|---|
| `available` | Data is supplied, mapped, and passes relevant validation | May be used with provenance |
| `partially_available` | Some requested data exists, but coverage or required dimensions are incomplete | Calculate only the valid subset; disclose coverage and limitation |
| `missing` | Expected or selected information was not supplied; this does not assert that it is absent or not maintained | Preserve as missing; do not substitute zero |
| `not_applicable` | The user confirms the disclosure/metric does not apply and gives a rationale where needed | Preserve confirmation and rationale; do not infer from a blank |
| `unable_to_assess` | Applicability, scope, meaning, or evidence cannot be established | Ask a question or omit the calculation |

### 2.3 Validation and mapping cases

- Reject or quarantine rows with malformed dates, non-numeric values in required numeric fields, invalid units, or unknown categorical values.
- Flag duplicate identifiers separately from duplicate-looking rows; do not delete possible legitimate repeated events automatically.
- Ask for clarification when one file mixes currencies, periods, reporting boundaries, or units.
- Do not infer a transaction's financial success from a label such as “complete” until the user confirms its meaning.
- Distinguish a missing metric from a confirmed zero. A supplied zero remains a zero only if the input owner confirms it is a measured/reported zero.
- Give each warning a row/field reference and remediation step. Do not use a broad exception handler to return a success-shaped empty report.

## 3. Financial analysis

### 3.1 Canonical ratio definitions proposed for V1

These are common analytical conventions, but alternate definitions exist. The product must show the exact definition used and must not attribute these formulas or thresholds to IFRS or the World Bank. [CFI's ratio overview](https://corporatefinanceinstitute.com/resources/accounting/financial-ratios/) provides an educational overview of common categories and examples. [AccountingCoach's ratio explanations](https://www.accountingcoach.com/financial-ratios/explanation) discusses the period-versus-point-in-time issue and use of average balances. Primary contextual references include [IFRS for SMEs](https://www.ifrs.org/issued-standards/ifrs-for-smes/) and the [World Bank CFRR portal](https://cfrr.worldbank.org/); the latter returned HTTP 403 during research, so no detailed formula claim is attributed to it.

**Milestone 2 scope:** The larger table below is a longer-term candidate catalog, not authorization to implement all listed metrics in the initial financial engine. Milestone 2 is limited to gross profit margin, operating profit margin, net profit margin, current ratio, and debt ratio, as defined in the [Financial Analysis Specification](./FINANCIAL_ANALYSIS_SPEC.md). That specification and its [financial fact contract](./FINANCIAL_DATA_CONTRACT.md) govern the initial scope and eligibility rules.

The candidate table writes margins as fractions; the initial five-ratio specification multiplies the three margin formulas by 100 and returns percentage values. This is a unit/presentation distinction, not a change to the underlying ratio definition; the linked Milestone 2 specification is authoritative for the initial output formula and unit.

| Indicator | Proposed formula | Minimum inputs and caveats |
|---|---|---|
| Gross margin | `(revenue - cost_of_goods_sold) / revenue` | Same period, currency, and revenue basis; undefined when revenue is zero; COGS classification must be confirmed |
| Operating margin | `operating_income / revenue` | Same period and basis; operating-income definition may vary by accounting policy |
| Net margin | `net_income / revenue` | Same period and basis; interpret extraordinary or non-recurring items separately where identified |
| Return on assets (ROA) | `net_income / average_total_assets` | Prefer representative opening/closing or more frequent balances covering the income period; state chosen averaging method |
| Return on equity (ROE) | `net_income / average_total_equity` | Requires compatible average equity; zero or negative equity can make conventional interpretation misleading |
| Current ratio | `current_assets / current_liabilities` | Point-in-time balance sheet; classification and liquidity quality are not captured by the ratio |
| Quick ratio | `(cash_and_equivalents + short_term_investments + net_receivables) / current_liabilities` | Point-in-time; exclude inventory and prepayments only when those components are separately identified; variants exist |
| Cash ratio | `(cash_and_equivalents + short_term_investments) / current_liabilities` | Point-in-time; account classification must be confirmed |
| Debt-to-equity | `interest_bearing_debt / total_equity` | Point-in-time; define debt consistently; zero/negative equity prevents ordinary interpretation |
| Debt ratio | `total_liabilities / total_assets` | Point-in-time; liabilities are not synonymous with interest-bearing debt |
| Interest coverage | `operating_income / interest_expense` | Period-aligned; undefined at zero interest expense and potentially misleading when operating income is negative |
| Operating cash flow ratio | `operating_cash_flow / current_liabilities` | Cash-flow period must align with balance-sheet date; disclose whether closing or average liabilities are used |
| Free cash flow (FCF) | `operating_cash_flow - capital_expenditure` | FCF is a defined product convention, not a standardized reporting measure; confirm capex is a positive outflow magnitude and include period/boundary |
| Asset turnover | `revenue / average_total_assets` | Requires aligned income period and representative average assets; no industry-neutral threshold |
| Receivables turnover | `net_credit_sales / average_net_receivables` | Use net credit sales only if supplied; total sales is a proxy only when explicitly accepted and labeled |
| Inventory turnover | `cost_of_goods_sold / average_inventory` | Requires inventory and COGS with compatible valuation basis; seasonality may distort simple averages |

The first release should implement only ratios whose canonical components can be mapped without ambiguity. Market-value ratios are excluded unless share-price and share-count inputs are deliberately added; private SME data generally will not contain them.

### 3.2 Period and interpretation rules

- Income statement and cash-flow amounts cover an interval; balance-sheet amounts are point-in-time. Do not divide a flow by a closing balance without labeling the method.
- For ROA, ROE, asset turnover, receivables turnover, and inventory turnover, prefer supplied monthly/quarterly balances. If only opening and closing balances are available, use their arithmetic mean and disclose that approximation.
- Present exact reported values alongside derived values. Preserve currency and scale; do not silently annualize partial periods.
- For trend comparisons, require comparable period lengths, account mappings, accounting basis, and entity boundary.
- A ratio is not a universal health verdict. Provide context and caveats rather than fixed “good/bad” thresholds.
- If an input is absent, mark the ratio `insufficient_data` and identify the missing prerequisite. Use `not_calculated` for a valid zero denominator or an unrequested ratio. Do not return zero for either case.

### 3.3 Financial findings

A financial finding should include: `finding_id`, metric, period, value and unit, formula ID/version, input references, comparison basis (if any), interpretation, caveats, and an explicit evidence class. Avoid making a causal claim from a ratio alone.

## 4. Operational analysis

- Consume only user-confirmed canonical records in `operational-events.v1`; CSV structure checks and candidate mappings are not canonical operational events.
- Count unique events by `event_id`. Report input rows, accepted unique events, missing IDs, duplicate-ID groups and affected rows, unconfirmed mappings, and other invalid records separately. Quarantine every row in a duplicate-ID group; never select or silently deduplicate.
- Count all six canonical statuses over valid unique events only: `approved`, `declined`, `pending`, `reversed`, `void`, and `unknown`.
- The only status rate in this milestone is `decline_rate = declined_events / (approved_events + declined_events) × 100`. Report numerator and denominator counts/statuses, formula, excluded statuses (`pending`, `reversed`, `void`, `unknown`), source event references, calculation status, and reason. A zero denominator is `not_calculated`; an unconfirmed required mapping blocks the rate. Do not invent other status rates.
- Keep event count distinct from transaction volume, units, and monetary value. Do not sum `amount` or `quantity`.
- Summarize supplied `duration_seconds` only when start/end semantics and timezone treatment have explicit confirmation. Report valid/missing counts, minimum, median, 95th percentile, and maximum. Define p95 as nearest rank (`ceil(0.95 × n)`, one-based); calculate an even-sized median as the arithmetic mean using Decimal. Never infer duration from event timestamps.
- Results describe only the supplied records and do not imply complete event coverage. Unusual values are anomaly candidates, not errors. Use a disclosed baseline window and method; no anomaly becomes an “incident” without review.
- Do not attribute an operational change to sustainability performance without evidence of a valid relationship.

## 5. Energy and greenhouse-gas analysis

### 5.1 Energy activity

- Normalize energy to MWh only from explicit source units and documented conversion factors.
- Preserve source value, unit, conversion rule, reporting period, site, energy carrier, and boundary.
- Report renewable/non-renewable or energy-source breakdown only where the underlying evidence supports it.

### 5.2 Emissions calculation

For a factor expressed as `kg CO2e / activity unit`:

`emissions_tCO2e = activity_quantity × emission_factor_kgCO2e_per_unit / 1000`

For a factor expressed in `t CO2e / activity unit`, do not divide by 1000 again. Where factors are gas-specific, calculate each gas consistently and apply the cited global-warming-potential (GWP) set/version before summing to CO2e. Never mix factor units, gas bases, or GWP versions.

Every factor used must include:

- Factor value and unit, gas/CO2e basis, activity unit, geography, technology/fuel, and scope/boundary fit.
- Publisher/source URL, publication/version year, access date, and factor-table identifier.
- GWP version and calculation method when relevant.
- Evidence that the factor applies to the reported period and activity.

If a suitable, reviewed factor cannot be established, show the activity quantity and mark emissions `not_calculated`; do not invent, default, or borrow a factor from another geography/year. No factor values are bundled by this proposal.

### 5.3 Scope and reporting

- Scope 1: direct emissions from sources owned or controlled under the declared organizational boundary.
- Scope 2: purchased/acquired energy, with method and factor provenance. Report location-based results where required by the selected framework; market-based results are optional only when qualifying contractual-instrument data and a compatible method are available.
- Scope 3: value-chain categories only when relevant data and a documented method exist. Do not imply completeness from selected categories.
- Keep operational boundary, organizational boundary, reporting period, exclusions, estimates, and recalculations visible.
- Commission Delegated Regulation (EU) 2026/1560, Annex I — Voluntary Standard, as published in the Official Journal, is the VSME baseline. B3 includes total energy consumption, an information-availability-dependent electricity/fuel and renewable/non-renewable breakdown, and estimated gross Scope 1 and location-based Scope 2 emissions. The size-dependent voluntary treatment for undertakings with 10 employees or fewer applies to total energy and Scope 1/2, not to the information-availability-dependent breakdown. Scope 3 is supplemental, not a B3 Basic Module datapoint. The exact catalogue and treatment rules are in [VSME_EVIDENCE_SPEC.md](./VSME_EVIDENCE_SPEC.md).

## 6. EFRAG VSME Basic Module mapping

The implemented P2.1 catalogue follows Commission Delegated Regulation (EU) 2026/1560, Annex I — Voluntary Standard, as published in the Official Journal on 2026-09-21, paragraphs 27–43. The older 2025 Recommendation is not the catalogue baseline. The evidence-register CLI defaults to byte-compatible `vsme-evidence-register.v1`; `--output-version v2` explicitly selects the additive V2 contract. The register is an evidence-organizing aid, not a legal applicability engine, compliance determination, certification, or assurance opinion. See the [versioned input/output and full B1–B11 catalogue](./VSME_EVIDENCE_SPEC.md) and its [test cases](./VSME_TEST_CASES.md).

| Disclosure | 2026 Basic Module subject | Evidence boundary |
|---|---|---|
| B1 | Basis for preparation | User-reported option, reporting basis, entity, size, sector, assets, turnover, sites, and omission cross-references |
| B2 | Sustainability practices, policies, and future initiatives | User-reported existence, implementation, targets, and public availability; no inferred absence |
| B3 | Energy and greenhouse gas emissions | Supplied energy/emissions values only; no factors or calculation; Scope 3 remains supplemental |
| B4 | Pollution of air, water, and soil | Separate legally reportable and voluntary EMS-reported datapoints |
| B5 | Biodiversity | Named location/area context supplied and confirmed by the user |
| B6 | Water | Withdrawal and applicable consumption evidence; no subtraction, intensity, or water-stress inference |
| B7 | Resource use, circular economy, and waste | Circular-economy practices, waste classes/treatment, and conditional significant material flows |
| B8 | Workforce — general characteristics | Aggregate employee counts and applicable contract, gender, and country dimensions |
| B9 | Workforce — health and safety | Aggregate accident/fatality measures; the paragraph 41(b) legal-restriction qualifier applies to fatalities only, not accident counts/rates; rates retain their supplied denominator and methodology |
| B10 | Workforce — remuneration, collective bargaining, and training | Minimum-wage basis, coverage, training, and legally conditional gender pay gap |
| B11 | Corruption and bribery | User-reported convictions and fines in the reporting period; explicit zero differs from missing |

Evidence `status` and `reporting_treatment` are independent. `missing` means no evidence was supplied; `not_applicable` requires explicit user basis, confirmation reference, and timestamp. Conditional datapoints default to `unable_to_assess`; voluntary non-reporting is not N/A. Employee count never automatically applies the ten-employee voluntary treatment. Omission under paragraph 22 requires a controlled category, confirmation reference, review date, and B1 cross-reference; omitted underlying content is not emitted.

## 7. Recommendations, scenarios, and confidence

### 7.1 Recommendations

Each recommendation should contain: linked finding IDs, evidence, proposed action, rationale, prerequisites, expected direction of benefit (qualitative unless a validated calculation supports a number), possible trade-offs, owner, and review prompt. Generic actions not linked to the observed data must be labeled as general guidance or omitted.

Priority labels, if used, are workflow ordering rather than probability or risk scores. Their criteria must be disclosed and user-adjustable; do not present them as calibrated confidence.

### 7.2 Counterfactuals

Do not generate numerical “what-if” savings, emissions, or profit improvements until the product has a validated causal or accounting model, explicit user-approved assumptions, sensitivity analysis, and source evidence. In V1, offer questions for the user to explore rather than fabricated scenario results.

### 7.3 Confidence

Do not emit a probabilistic decision-confidence score in V1. Show evidence coverage and unresolved assumptions explicitly. If a future model emits confidence, it requires a defined target event, representative labeled validation data, calibration testing, subgroup/error analysis, and a human-review policy.

## 8. Standards and reference notes

- [Official Journal — Commission Delegated Regulation (EU) 2026/1560, EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560)
- [GHG Protocol Corporate Standard](https://ghgprotocol.org/corporate-standard), [Scope 2 Guidance](https://ghgprotocol.org/scope-2-guidance), [Scope 3 Calculation Guidance](https://ghgprotocol.org/scope-3-calculation-guidance-2)
- [IFRS S1](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s1-general-requirements/) and [IFRS S2](https://www.ifrs.org/issued-standards/ifrs-sustainability-standards-navigator/ifrs-s2-climate-related-disclosures/) are investor-focused standards, not an SME readiness certification.
- [IFRS for SMEs](https://www.ifrs.org/issued-standards/ifrs-for-smes/): select the edition and effective date appropriate to the reporting jurisdiction and period; do not assume one edition applies globally.
- [World Bank Centre for Financial Reporting Reform](https://cfrr.worldbank.org/): contextual reference; the portal returned HTTP 403 in research, so no detailed technical requirement is attributed to it.
- [CFI financial-ratio overview](https://corporatefinanceinstitute.com/resources/accounting/financial-ratios/) and [AccountingCoach ratio explanations](https://www.accountingcoach.com/financial-ratios/explanation): secondary educational references for common ratio conventions, not accounting standards.
