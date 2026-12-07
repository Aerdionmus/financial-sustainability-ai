#!/usr/bin/env python3
"""Build a deterministic evidence register for the 2026 EU Voluntary Standard."""

import argparse
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path

INPUT_SCHEMA = "vsme-evidence-input.v1"
OUTPUT_SCHEMA = "vsme-evidence-register.v1"
OUTPUT_SCHEMA_V2 = "vsme-evidence-register.v2"
STANDARD_ID = "EU-VSME"
STANDARD_VERSION = "2026 Official Journal publication"
PUBLICATION_DATE = "2026-09-21"
OFFICIAL_JOURNAL_URL = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1560"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_ITEMS = 100_000
MAX_TEXT = 2_048
MAX_DECIMAL_TEXT = 128
STATUSES = ("available", "partially_available", "missing", "not_applicable", "unable_to_assess")
TREATMENTS = ("reported", "not_reported_voluntary", "omitted_under_standard_exception", "undetermined")
REQUIREMENT_CLASSES = {
    "essential", "if_applicable", "voluntary",
    "conditional_on_legal_requirement", "conditional_on_activity", "conditional_on_event",
    "conditional_on_information_availability",
}
SIZE_TREATMENTS = {"voluntary_for_10_or_less"}
ITEM_REQUIRED = {
    "evidence_id", "disclosure_id", "datapoint_id", "status", "reporting_treatment",
}
OMISSION_CATEGORIES = {
    "seriously_prejudicial_commercial_position",
    "trade_secret_or_protected_ip",
    "classified_information",
    "other_union_or_national_legal_privacy_security_obligation",
}
DECIMAL_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z"
)
DATE_FIELDS = {"period_start", "period_end", "as_of_date", "omission_review_date"}
ITEM_FIELDS = {
    "evidence_id", "disclosure_id", "datapoint_id", "status", "reporting_treatment",
    "value_text", "value_decimal", "unit", "dimensions", "period_start", "period_end",
    "as_of_date", "boundary", "evidence_references", "applicability_basis",
    "confirmation_reference", "confirmed_at", "omission_category",
    "omission_review_date", "omission_still_applicable", "declaration_attested",
    "declared_option", "notes",
}
ROOT_FIELDS = {
    "schema_version", "standard_id", "standard_version", "standard_publication_date",
    "entity_context", "evidence_items",
}
ENTITY_FIELDS = {
    "entity_id", "reporting_period_start", "reporting_period_end", "reporting_basis",
    "reporting_date",
    "selected_module", "average_employee_count_preceding_financial_year",
    "average_employee_count_source_references",
    "average_employee_count_confirmation_reference",
    "average_employee_count_confirmed_at", "reporting_currency",
}
DISCLOSURES = (
    ("B1", "Basis for preparation", "27–28", (
        ("selected_reporting_option", "Selected reporting option", "essential", None, None, "standard"),
        ("compliance_statement", "Explicit user-provided statement of compliance using the selected option (unverified)", "essential", "Preserve the undertaking's declaration verbatim; never generate or endorse it.", None, "standard"),
        ("omitted_disclosures", "Disclosures omitted under the Standard's information-omission provision", "conditional_on_event", "Only when information is omitted under paragraph 22.", None, "standard"),
        ("reporting_basis", "Individual or consolidated reporting basis", "essential", None, None, "standard"),
        ("subsidiaries_and_registered_addresses", "Subsidiaries and registered addresses covered by a consolidated report", "if_applicable", "Required when reporting on a consolidated basis.", None, "standard"),
        ("legal_form", "Legal form", "essential", None, None, "standard"),
        ("nace_sector_codes", "NACE sector classification code or codes", "essential", None, None, "standard"),
        ("balance_sheet_total_assets", "Balance-sheet size / total assets", "essential", "Monetary amount and currency.", None, "standard"),
        ("turnover", "Turnover", "essential", "Monetary amount and currency.", None, "standard"),
        ("employee_count_headcount_or_fte", "Number of employees in headcount or FTE", "essential", "Specify headcount or FTE.", None, "standard"),
        ("primary_operations_country", "Country of primary operations", "essential", None, None, "standard"),
        ("significant_asset_locations", "Locations of significant assets", "essential", None, None, "standard"),
        ("site_geolocations", "Geolocation of owned, leased or managed sites", "essential", "Record site/location information supplied by the undertaking.", None, "standard"),
        ("sustainability_certifications_and_labels", "Sustainability-related certifications and labels", "if_applicable", "Include issuer, date and rating where relevant.", None, "standard"),
    )),
    ("B2", "Practices, policies and future initiatives for transitioning towards a more sustainable economy", "29–30", (
        ("sustainability_practices", "Existing sustainability practices", "conditional_on_activity", "The undertaking states whether it has put such practices in place.", None, "standard"),
        ("sustainability_policies", "Sustainability policies and public availability", "conditional_on_activity", "Capture whether policies are publicly available.", None, "standard"),
        ("environmental_policies", "Separate environmental policies", "conditional_on_activity", None, None, "standard"),
        ("social_policies", "Separate social policies", "conditional_on_activity", None, None, "standard"),
        ("governance_policies", "Separate governance policies", "conditional_on_activity", None, None, "standard"),
        ("future_initiatives_and_plans", "Future initiatives or forward-looking plans being implemented", "conditional_on_activity", None, None, "standard"),
        ("policy_implementation_targets", "Targets used to monitor policy implementation", "conditional_on_activity", None, None, "standard"),
        ("no_practices_policies_or_initiatives_declaration", "User declaration that none have been put in place", "if_applicable", "Do not infer a negative declaration from missing evidence.", None, "standard"),
    )),
    ("B3", "Energy and greenhouse gas emissions", "32–33", (
        ("total_energy_consumption_mwh", "Total energy consumption", "essential", "MWh; voluntary only when the confirmed size exception applies.", "voluntary_for_10_or_less", "standard"),
        ("energy_consumption_breakdown", "Energy consumption breakdown by source and energy class", "conditional_on_information_availability", "Report when the undertaking can obtain the necessary information; do not calculate totals or fill absent cells.", None, "standard"),
        ("scope1_gross_ghg_emissions_tco2eq", "Estimated absolute gross Scope 1 GHG emissions", "essential", "Record supplied values only; no emissions calculation or factors.", "voluntary_for_10_or_less", "standard"),
        ("scope2_location_based_gross_ghg_emissions_tco2eq", "Estimated absolute gross location-based Scope 2 GHG emissions", "essential", "Record supplied values only; no emissions calculation or factors.", "voluntary_for_10_or_less", "standard"),
        ("scope3_supplemental_information", "Supplemental Scope 3 information", "voluntary", "Supplemental information only; not a B3 Basic Module datapoint.", None, "supplemental"),
    )),
    ("B4", "Pollution of air, water and soil", "34", (
        ("pollutant_emissions_legally_reportable", "Pollutant emissions reportable to competent authorities", "conditional_on_legal_requirement", "Own-operation emissions to air, water or soil required by EU or national law.", None, "standard"),
        ("pollutant_emissions_reported_under_ems", "Pollutant emissions voluntarily reported under an EMS", "voluntary", "Own-operation emissions to air, water or soil reported under an Environmental Management System.", None, "standard"),
    )),
    ("B5", "Biodiversity", "35", (
        ("biodiversity_sensitive_sites", "Sites or locations in or near a biodiversity-sensitive area", "conditional_on_activity", "Capture the named area and user-confirmed location context; do not infer sensitivity.", None, "standard"),
    )),
    ("B6", "Water", "36–37", (
        ("total_water_withdrawal", "Total water withdrawal", "essential", "Amount drawn into the organisation or facility boundary.", "voluntary_for_10_or_less", "standard"),
        ("water_consumption_significant_processes", "Water consumption for significantly water-consuming production processes", "conditional_on_activity", "Significance is user-declared; preserve withdrawal and discharge source values without calculating their difference.", "voluntary_for_10_or_less", "standard"),
        ("water_stress_site_consumption", "Water consumed at sites in areas with water stress", "conditional_on_activity", "Do not infer water stress; provide site context and evidence.", "voluntary_for_10_or_less", "standard"),
        ("water_withdrawal_supporting_source", "Supporting withdrawal source for reported water consumption", "conditional_on_activity", "Supporting source value only; no difference is calculated.", "voluntary_for_10_or_less", "supporting"),
        ("water_discharge_supporting_source", "Supporting discharge source for reported water consumption", "conditional_on_activity", "Supporting source value only; no difference is calculated.", "voluntary_for_10_or_less", "supporting"),
    )),
    ("B7", "Resource use, circular economy and waste management", "38–39", (
        ("circular_economy_principles", "Whether and how circular economy principles are applied", "essential", None, "voluntary_for_10_or_less", "standard"),
        ("total_waste_generated", "Total weight of waste generated", "essential", None, "voluntary_for_10_or_less", "standard"),
        ("hazardous_waste", "Hazardous waste generated", "essential", None, "voluntary_for_10_or_less", "standard"),
        ("non_hazardous_waste", "Non-hazardous waste generated", "essential", None, "voluntary_for_10_or_less", "standard"),
        ("waste_diverted_to_recycling_or_reuse", "Proportion of waste diverted to recycling or preparation for reuse", "essential", "Express as a bounded percentage or proportion.", "voluntary_for_10_or_less", "standard"),
        ("annual_material_mass_flow", "Annual mass-flow of relevant materials", "conditional_on_activity", "Only where the undertaking operates in a sector using significant material flows; do not infer sector eligibility.", "voluntary_for_10_or_less", "standard"),
    )),
    ("B8", "Workforce — General characteristics", "40", (
        ("employees_by_contract_type", "Employees by temporary or permanent contract", "essential", "Use dimensions for contract type and headcount/FTE.", None, "standard"),
        ("employees_by_gender", "Employees by gender", "essential", "Use aggregate data and source categories; avoid individual-level data.", None, "standard"),
        ("employees_by_contract_country", "Employees by country of employment contract", "if_applicable", "Required if the undertaking operates in more than one country.", None, "standard"),
    )),
    ("B9", "Workforce — Health and safety", "41", (
        ("recordable_work_related_accidents", "Number of recordable work-related accidents", "essential", "Aggregate only; preserve period and definitions.", None, "standard"),
        ("rate_recordable_work_related_accidents", "Rate of recordable work-related accidents", "essential", "Preserve denominator definition and methodology; do not calculate.", None, "standard"),
        ("fatalities_work_related_accidents_and_ill_health", "Fatalities from recordable work-related accidents and ill health", "essential", "Subject to legal restrictions; do not collect names or medical details.", None, "standard"),
    )),
    ("B10", "Workforce — Remuneration, collective bargaining and training", "42", (
        ("employees_at_or_above_applicable_minimum_wage", "Whether employees receive pay at or above applicable minimum wage", "essential", "Country and direct national-law or collective-agreement basis must be user supplied.", None, "standard"),
        ("gender_pay_gap", "Gender pay gap", "conditional_on_legal_requirement", "Only where already required by EU law or other national regulations; do not infer the obligation.", None, "standard"),
        ("employees_covered_by_collective_bargaining", "Percentage covered by collective bargaining agreements", "essential", None, None, "standard"),
        ("annual_training_hours_per_employee", "Average annual training hours per employee", "essential", "Record supplied information; do not calculate an average.", None, "standard"),
    )),
    ("B11", "Convictions and fines for corruption and bribery", "43", (
        ("corruption_bribery_convictions", "Convictions during the reporting period", "conditional_on_event", "A user-confirmed zero is valid; absent evidence is not zero.", None, "standard"),
        ("corruption_bribery_fines", "Total fines incurred during the reporting period", "conditional_on_event", "Preserve currency and period; a user-confirmed zero is valid.", None, "standard"),
    )),
)

CATALOGUE = {
    disclosure_id: {
        "title": title,
        "standard_paragraph": paragraph,
        "datapoints": {
            datapoint_id: {
                "title": label,
                "requirement_class": requirement,
                "condition": condition,
                "size_treatment": size_treatment,
                "catalogue_scope": scope,
            }
            for datapoint_id, label, requirement, condition, size_treatment, scope in datapoints
        },
    }
    for disclosure_id, title, paragraph, datapoints in DISCLOSURES
}
DP_LOOKUP = {
    (disclosure_id, datapoint_id): metadata
    for disclosure_id, disclosure in CATALOGUE.items()
    for datapoint_id, metadata in disclosure["datapoints"].items()
}
CONTEXT_DATAPOINTS = {
    ("B1", "selected_reporting_option"): "selected_module",
    ("B1", "reporting_basis"): "reporting_basis",
}
ENERGY_SOURCES = {"electricity", "fuels"}
ENERGY_CLASSES = {"renewable", "non_renewable", "total"}
VOLUME_UNITS = {"m3", "L", "ML"}
MASS_UNITS = {"kg", "t"}
B6_VOLUME_DATAPOINTS = {
    "total_water_withdrawal", "water_consumption_significant_processes",
    "water_stress_site_consumption", "water_withdrawal_supporting_source",
    "water_discharge_supporting_source",
}
B7_MASS_DATAPOINTS = {
    "total_waste_generated", "hazardous_waste", "non_hazardous_waste",
    "annual_material_mass_flow",
}
B7_WASTE_BREAKDOWN_DATAPOINTS = {
    "total_waste_generated", "hazardous_waste", "non_hazardous_waste",
}
METRIC_RULES = {
    ("B1", "employee_count_headcount_or_fte"): ("employee_count", None),
    ("B3", "total_energy_consumption_mwh"): ("energy", "MWh"),
    ("B3", "energy_consumption_breakdown"): ("energy", "MWh"),
    ("B3", "scope1_gross_ghg_emissions_tco2eq"): ("energy", "tCO2eq"),
    ("B3", "scope2_location_based_gross_ghg_emissions_tco2eq"): ("energy", "tCO2eq"),
    ("B4", "pollutant_emissions_legally_reportable"): ("pollutant", None),
    ("B4", "pollutant_emissions_reported_under_ems"): ("pollutant", None),
    ("B6", "total_water_withdrawal"): ("volume", None),
    ("B6", "water_consumption_significant_processes"): ("volume", None),
    ("B6", "water_stress_site_consumption"): ("volume", None),
    ("B6", "water_withdrawal_supporting_source"): ("volume", None),
    ("B6", "water_discharge_supporting_source"): ("volume", None),
    ("B7", "total_waste_generated"): ("mass", None),
    ("B7", "hazardous_waste"): ("mass", None),
    ("B7", "non_hazardous_waste"): ("mass", None),
    ("B7", "annual_material_mass_flow"): ("mass", None),
    ("B7", "waste_diverted_to_recycling_or_reuse"): ("proportion", None),
    ("B8", "employees_by_contract_type"): ("employee_count", None),
    ("B8", "employees_by_gender"): ("employee_count", None),
    ("B8", "employees_by_contract_country"): ("employee_count", None),
    ("B9", "recordable_work_related_accidents"): ("count", "accidents"),
    ("B9", "rate_recordable_work_related_accidents"): ("rate", None),
    ("B9", "fatalities_work_related_accidents_and_ill_health"): ("count", "fatalities"),
    ("B10", "employees_covered_by_collective_bargaining"): ("percentage", "%"),
    ("B10", "annual_training_hours_per_employee"): ("training", "hours_per_employee_per_year"),
    ("B10", "gender_pay_gap"): ("pay_gap", "%"),
    ("B11", "corruption_bribery_convictions"): ("count", "convictions"),
    ("B11", "corruption_bribery_fines"): ("currency", None),
}
METRIC_NEGATIVE_MESSAGES = {
    "energy": "B3 energy and emissions values cannot be negative.",
    "pollutant": "Pollutant emissions quantities cannot be negative.",
    "volume": "B6 water values cannot be negative.",
    "mass": "B7 waste and material mass cannot be negative.",
    "employee_count": "Employee counts cannot be negative.",
    "count": "Accident, fatality, and conviction counts cannot be negative.",
    "rate": "Accident rates cannot be negative.",
    "training": "Annual training hours cannot be negative.",
    "currency": "Fine amounts cannot be negative.",
}


def _text(value, limit=MAX_TEXT):
    return (
        isinstance(value, str) and bool(value.strip()) and value == value.strip()
        and len(value) <= limit
        and not any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
    )


def _iso_date(value):
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 128 or value.endswith("-00:00"):
        return False
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        return "T" in value and parsed.tzinfo is not None and parsed.utcoffset() is not None
    except ValueError:
        return False


def _decimal(value):
    if not isinstance(value, str) or len(value) > MAX_DECIMAL_TEXT or not DECIMAL_PATTERN.fullmatch(value):
        return False
    try:
        return Decimal(value).is_finite()
    except (DecimalException, ValueError):
        return False


def _contains_number(value):
    pending = [value]
    visited_containers = set()
    while pending:
        current = pending.pop()
        if type(current) in (int, float):
            return True
        if isinstance(current, dict):
            identity = id(current)
            if identity in visited_containers:
                continue
            visited_containers.add(identity)
            for key, item in current.items():
                pending.append(key)
                pending.append(item)
        elif isinstance(current, list):
            identity = id(current)
            if identity in visited_containers:
                continue
            visited_containers.add(identity)
            pending.extend(current)
    return False


def _issue(code, message, index=None, evidence_id=None):
    result = {"code": code, "message": message}
    if index is not None:
        result["input_index"] = index
    if _text(evidence_id, 256):
        result["evidence_id"] = evidence_id
    return result


def _empty_record(disclosure_id, datapoint_id):
    metadata = DP_LOOKUP[(disclosure_id, datapoint_id)]
    conditional = metadata["requirement_class"] in {
        "if_applicable", "conditional_on_activity", "conditional_on_event",
        "conditional_on_legal_requirement", "conditional_on_information_availability",
    }
    record = {
        "evidence_id": None,
        "status": "unable_to_assess" if conditional else "missing",
        "reporting_treatment": "undetermined",
        "value_text": None,
        "value_decimal": None,
        "unit": None,
        "dimensions": {},
        "period_start": None,
        "period_end": None,
        "as_of_date": None,
        "boundary": None,
        "evidence_references": [],
        "applicability_basis": None,
        "confirmation_reference": None,
        "confirmed_at": None,
        "omission_category": None,
        "omission_review_date": None,
        "notes": (
            "Applicability or evidence has not been confirmed by the user."
            if conditional else "No evidence item was supplied."
        ),
        "origin": "catalogue_default",
        "validation_issues": [],
        "quality_flags": [],
    }
    if (disclosure_id, datapoint_id) == ("B1", "compliance_statement"):
        record["verification_status"] = "not_provided"
        record["declaration_attested"] = None
        record["declared_option"] = None
    return record


def _context_record(disclosure_id, datapoint_id, context):
    record = _empty_record(disclosure_id, datapoint_id)
    field = CONTEXT_DATAPOINTS[(disclosure_id, datapoint_id)]
    value = context[field]
    record.update(
        status="available",
        reporting_treatment="reported",
        value_text=value,
        notes=None,
        origin=f"entity_context.{field}",
    )
    return record


def _size_treatment_basis_status(entity):
    count = entity.get("average_employee_count_preceding_financial_year")
    if count is None:
        return "not_provided"
    if not _decimal(count):
        return "unconfirmed"
    if Decimal(count) > Decimal("10"):
        return "declared_over_10"
    references = entity.get("average_employee_count_source_references")
    confirmed_at = entity.get("average_employee_count_confirmed_at")
    if (
        not isinstance(references, list) or not references
        or not all(_text(reference) for reference in references)
        or not _text(entity.get("average_employee_count_confirmation_reference"))
        or not _timestamp(confirmed_at)
    ):
        return "unconfirmed"
    return "confirmed_10_or_less"


def _validate_entity(value):
    errors = []
    if not isinstance(value, dict) or set(value) - ENTITY_FIELDS:
        return None, [_issue("invalid_entity_context", "Entity context has an invalid structure.")]
    required = {
        "entity_id", "reporting_period_start", "reporting_period_end",
        "reporting_basis", "selected_module",
    }
    if required - set(value):
        errors.append(_issue("missing_entity_context_field", "Required entity context is missing."))
    if not _text(value.get("entity_id")):
        errors.append(_issue("invalid_entity_id", "Entity identifier is missing or invalid."))
    for field in ("reporting_period_start", "reporting_period_end"):
        if not _iso_date(value.get(field)):
            errors.append(_issue("invalid_reporting_period", "Reporting period date is invalid."))
    if (
        _iso_date(value.get("reporting_period_start"))
        and _iso_date(value.get("reporting_period_end"))
        and value["reporting_period_start"] > value["reporting_period_end"]
    ):
        errors.append(_issue("invalid_reporting_period", "Reporting period start is after its end."))
    reporting_date = value.get("reporting_date")
    if reporting_date is not None and not _iso_date(reporting_date):
        errors.append(_issue("invalid_reporting_date", "Reporting date must be an ISO calendar date."))
    if not isinstance(value.get("reporting_basis"), str) or value.get("reporting_basis") not in {"individual", "consolidated"}:
        errors.append(_issue("invalid_reporting_basis", "Reporting basis must be individual or consolidated."))
    if not isinstance(value.get("selected_module"), str) or value.get("selected_module") not in {
        "option_a_basic_only", "option_b_basic_and_comprehensive",
    }:
        errors.append(_issue("invalid_selected_module", "Selected module must be Option A or Option B."))
    employees = value.get("average_employee_count_preceding_financial_year")
    if employees is not None and (not _decimal(employees) or Decimal(employees) < 0):
        errors.append(_issue("invalid_employee_count_context", "Employee count context must be a non-negative decimal string."))
    employee_references = value.get("average_employee_count_source_references")
    if employee_references is not None and (
        not isinstance(employee_references, list) or len(employee_references) > 100
        or any(not _text(reference) for reference in employee_references)
    ):
        errors.append(_issue("invalid_employee_count_references", "Employee-count source references must be a bounded array of inert text identifiers."))
    employee_confirmation = value.get("average_employee_count_confirmation_reference")
    if employee_confirmation is not None and not _text(employee_confirmation):
        errors.append(_issue("invalid_employee_count_confirmation", "Employee-count confirmation reference is invalid."))
    employee_confirmed_at = value.get("average_employee_count_confirmed_at")
    if employee_confirmed_at is not None and not _timestamp(employee_confirmed_at):
        errors.append(_issue("invalid_employee_count_timestamp", "Employee-count confirmation requires an ISO timestamp with an explicit UTC offset."))
    if employees is None and any((
        employee_references is not None,
        employee_confirmation is not None,
        employee_confirmed_at is not None,
    )):
        errors.append(_issue("size_context_without_employee_count", "Employee-count provenance requires a preceding-year average."))
    currency = value.get("reporting_currency")
    if currency is not None and (not _text(currency, 3) or not re.fullmatch(r"[A-Z]{3}", currency)):
        errors.append(_issue("invalid_reporting_currency", "Reporting currency must be a three-letter uppercase code."))
    safe = {
        field: value.get(field)
        for field in ENTITY_FIELDS
        if field in value and (value[field] is None or _text(value[field]))
    } if isinstance(value, dict) else {}
    if isinstance(value, dict) and "reporting_date" in value:
        safe["reporting_date"] = reporting_date if _iso_date(reporting_date) else None
    if isinstance(employee_references, list) and all(_text(reference) for reference in employee_references):
        safe["average_employee_count_source_references"] = employee_references
    safe["size_treatment_basis_status"] = _size_treatment_basis_status(safe)
    return safe, errors


def _validate_compliance_attestation(item, selected_module, add):
    if not _text(item.get("value_text")):
        add("explicit_compliance_declaration_required", "B1 requires a user-supplied declaration value.")
    if item.get("declaration_attested") is not True:
        add("declaration_attestation_required", "B1 requires explicit user attestation of the supplied declaration.")
    declared_option = item.get("declared_option")
    if declared_option not in ("option_a_basic_only", "option_b_basic_and_comprehensive"):
        add("declared_option_required", "B1 requires a structured declaration of Option A or Option B.")
    elif declared_option != selected_module:
        add("declaration_option_mismatch", "Structured declared_option must match the selected module.")
    references = item.get("evidence_references")
    if not isinstance(references, list) or not references:
        add("declaration_source_reference_required", "The user-supplied declaration requires a source reference.")
    if not _text(item.get("confirmation_reference")):
        add("declaration_confirmation_required", "The user-provided declaration requires a confirmation reference.")
    if not _timestamp(item.get("confirmed_at")):
        add("declaration_confirmation_timestamp_required", "The user-provided declaration requires a timezone-qualified confirmation timestamp.")


def _validate_metric_item(key, value, unit, dimensions, add, value_text=None):
    rule = METRIC_RULES.get(key)
    if rule is None:
        return
    kind, expected_unit = rule
    if value_text is not None and not (kind == "pollutant" and value is None):
        add(
            "quantitative_value_text_not_allowed",
            "Quantitative datapoints use value_decimal and unit; put explanatory prose in notes.",
        )
    if value is None or not _decimal(value):
        if kind == "pollutant":
            return
        add("metric_decimal_required", "This metric requires a finite Decimal-string value.")
        return
    amount = Decimal(value)
    if kind == "energy":
        if unit != expected_unit:
            add("invalid_metric_unit", f"This B3 metric requires unit {expected_unit}.")
    elif kind == "volume":
        if not isinstance(unit, str) or unit not in VOLUME_UNITS:
            add("invalid_volume_unit", "B6 water metrics require an explicitly supported volume unit (m3, L, or ML).")
    elif kind == "mass":
        if not isinstance(unit, str) or unit not in MASS_UNITS:
            add("invalid_mass_unit", "B7 mass metrics require kg or t.")
    elif kind == "employee_count":
        if not isinstance(unit, str) or unit not in {"headcount", "FTE"}:
            add("employee_count_unit_required", "Employee counts must use headcount or FTE.")
    elif kind == "count":
        if unit != expected_unit:
            add("invalid_count_unit", f"This count requires unit {expected_unit}.")
    elif kind == "percentage":
        if unit != "%":
            add("invalid_metric_unit", "Collective-bargaining coverage requires unit %.")
    elif kind == "training":
        if unit != "hours_per_employee_per_year":
            add("invalid_metric_unit", "Annual training requires hours_per_employee_per_year.")
    elif kind == "pay_gap" and unit != "%":
        add("invalid_metric_unit", "Gender pay gap requires the reported percentage unit %.")
    elif kind == "currency":
        if not isinstance(unit, str) or not re.fullmatch(r"[A-Z]{3}", unit):
            add("invalid_currency_unit", "B11 fines require a three-letter uppercase currency unit.")
    elif kind == "proportion":
        upper = Decimal("100") if unit == "%" else Decimal("1") if unit == "proportion" else None
        if upper is None:
            add("invalid_proportion_unit", "Waste diversion must use % or the explicitly documented unit proportion.")
        elif amount < 0 or amount > upper:
            add("proportion_out_of_range", "Waste diversion must be within 0–100% or 0–1 proportion.")

    if kind in METRIC_NEGATIVE_MESSAGES and amount < 0:
        add("negative_metric_value", METRIC_NEGATIVE_MESSAGES[kind])
    if kind == "employee_count" and unit == "headcount" and amount != amount.to_integral_value():
        add("fractional_headcount", "Headcount values must be integral.")
    if kind == "count" and amount != amount.to_integral_value():
        add("fractional_count", "Accident, fatality, and conviction counts must be integers.")
    if kind == "percentage" and (amount < 0 or amount > 100):
        add("percentage_out_of_range", "Collective-bargaining coverage must be within 0–100%.")
    if key == ("B3", "energy_consumption_breakdown"):
        if set(dimensions) != {"energy_source", "energy_class"}:
            add("invalid_energy_breakdown_dimensions", "Energy breakdown requires exactly energy_source and energy_class dimensions.")
        if dimensions.get("energy_source") not in ENERGY_SOURCES or dimensions.get("energy_class") not in ENERGY_CLASSES:
            add("invalid_energy_breakdown_cell", "Energy breakdown dimensions must identify electricity/fuels and renewable/non_renewable/total.")


def _validate_item(item, index, entity):
    errors = []
    if not isinstance(item, dict):
        return None, [_issue("invalid_evidence_item", "Evidence item must be an object.", index)]
    evidence_id = item.get("evidence_id")
    add = lambda code, message: errors.append(_issue(code, message, index, evidence_id))
    disclosure_id = item.get("disclosure_id")
    datapoint_id = item.get("datapoint_id")
    key_fields_valid = isinstance(disclosure_id, str) and isinstance(datapoint_id, str)
    if not isinstance(disclosure_id, str):
        add("invalid_disclosure_id", "Disclosure identifier must be text.")
    if not isinstance(datapoint_id, str):
        add("invalid_datapoint_id", "Datapoint identifier must be text.")
    key = (disclosure_id, datapoint_id)
    is_compliance_declaration = (
        key_fields_valid and key == ("B1", "compliance_statement")
    )
    is_omission = item.get("reporting_treatment") == "omitted_under_standard_exception"
    if set(item) - ITEM_FIELDS:
        add("unexpected_evidence_field", "Evidence item contains unexpected fields.")
    if not is_compliance_declaration and any(
        field in item for field in ("declaration_attested", "declared_option")
    ):
        add("declaration_fields_not_applicable", "Structured declaration fields are only valid for the B1 compliance statement.")
    if not is_omission and "omission_still_applicable" in item:
        add("orphaned_omission_reassessment", "Omission reassessment fields require omitted_under_standard_exception treatment.")
    if ITEM_REQUIRED - set(item):
        add("missing_evidence_field", "Evidence item is missing required fields.")
    if not _text(evidence_id, 256):
        add("invalid_evidence_id", "Evidence identifier is missing or invalid.")
    metadata = (
        DP_LOOKUP.get((disclosure_id, datapoint_id))
        if key_fields_valid
        else None
    )
    if key_fields_valid and metadata is None:
        add("unknown_datapoint", "Disclosure or datapoint is not in the embedded Basic Module catalogue.")
    status_value = item.get("status")
    treatment_value = item.get("reporting_treatment")
    status = status_value if isinstance(status_value, str) else None
    treatment = treatment_value if isinstance(treatment_value, str) else None
    if status not in STATUSES:
        add("invalid_evidence_status", "Evidence status is not one of the five permitted values.")
    if treatment not in TREATMENTS:
        add("invalid_reporting_treatment", "Reporting treatment is not permitted.")
    for field in ("value_text", "unit", "boundary", "applicability_basis",
                  "confirmation_reference", "omission_category", "notes"):
        value = item.get(field)
        if value is not None and not _text(value):
            add("invalid_text_field", f"{field} must be a bounded non-empty string when supplied.")
    decimal_value = item.get("value_decimal")
    if decimal_value is not None and not _decimal(decimal_value):
        add("invalid_decimal", "Numerical values must be finite decimal strings.")
    if decimal_value is not None and not _text(item.get("unit")):
        add("missing_unit", "A decimal value requires an explicit unit.")
    dimensions = item.get("dimensions", {})
    if (
        not isinstance(dimensions, dict) or len(dimensions) > 20
        or any(not _text(key, 128) or not _text(value) for key, value in dimensions.items())
    ):
        add("invalid_dimensions", "Dimensions must be a bounded object of text keys and values.")
        dimensions = {}
    references = item.get("evidence_references", [])
    if (
        not isinstance(references, list) or len(references) > 100
        or any(not _text(reference) for reference in references)
    ):
        add("invalid_evidence_references", "Evidence references must be a bounded array of inert text identifiers.")
        references = []
    dates = {}
    for field in DATE_FIELDS:
        value = item.get(field)
        if value is not None and not _iso_date(value):
            add("invalid_date", f"{field} must be an ISO calendar date.")
        dates[field] = value if _iso_date(value) else None
    if (dates["period_start"] is None) != (dates["period_end"] is None):
        add("incomplete_period", "Evidence period requires both start and end dates.")
    if dates["period_start"] and dates["period_end"] and dates["period_start"] > dates["period_end"]:
        add("invalid_evidence_period", "Evidence period start is after its end.")
    if (
        dates["period_start"] and dates["period_end"]
        and entity.get("reporting_period_start") and entity.get("reporting_period_end")
        and (dates["period_start"], dates["period_end"]) != (
            entity["reporting_period_start"], entity["reporting_period_end"]
        )
    ):
        add("reporting_period_mismatch", "Evidence period differs from the entity reporting period.")
    confirmed_at = item.get("confirmed_at")
    if confirmed_at is not None and not _timestamp(confirmed_at):
        add("invalid_confirmation_timestamp", "confirmed_at must be an ISO timestamp with an explicit UTC offset.")
    if status == "available" and not (
        item.get("value_text") is not None or decimal_value is not None or references
    ):
        add("available_without_evidence", "Available status requires a supplied value or evidence reference.")
    if (
        status in {"available", "partially_available"}
        and treatment != "omitted_under_standard_exception"
        and not references
    ):
        add("missing_source_reference", "Available evidence requires at least one inert source reference.")
    if status == "partially_available" and not _text(item.get("notes")):
        add("partial_status_requires_explanation", "Partially available status requires an explanation of what remains unavailable.")
    has_reported_value = item.get("value_text") is not None or decimal_value is not None
    has_reported_unit = item.get("unit") is not None
    if status == "missing" and has_reported_value:
        add("missing_status_has_value", "Missing evidence cannot contain a reported value; zero must be explicitly reported.")
    if status == "missing" and has_reported_unit:
        add("missing_status_has_unit", "Missing evidence cannot contain a reported unit.")
    if status == "not_applicable" and not all((
        _text(item.get("applicability_basis")),
        _text(item.get("confirmation_reference")),
        _timestamp(confirmed_at),
    )):
        add("not_applicable_requires_confirmation", "Not applicable requires a basis, confirmation reference, and timestamp.")
    if status == "not_applicable" and (has_reported_value or has_reported_unit):
        add("not_applicable_has_value_or_unit", "Not-applicable evidence cannot contain a reported value or unit.")
    if status == "unable_to_assess" and not _text(item.get("notes")):
        add("unable_to_assess_requires_reason", "Unable to assess status requires a reason.")
    if status == "unable_to_assess" and (has_reported_value or has_reported_unit):
        add("unable_to_assess_has_value_or_unit", "Unable-to-assess evidence cannot contain a reported value or unit.")
    if key_fields_valid and key in METRIC_RULES and (
        status in {"available", "partially_available"}
        or (decimal_value is not None and _decimal(decimal_value))
        or item.get("value_text") is not None
    ):
        _validate_metric_item(
            key, decimal_value, item.get("unit"), dimensions, add,
            value_text=item.get("value_text"),
        )
    if is_compliance_declaration and (
        status in {"available", "partially_available"}
        or item.get("value_text") is not None
        or "declaration_attested" in item
        or "declared_option" in item
    ):
        _validate_compliance_attestation(item, entity.get("selected_module"), add)
        if status != "available":
            add("compliance_declaration_must_be_available", "A supplied compliance declaration must have available status.")
    if metadata is not None and status in {"available", "partially_available"}:
        if key_fields_valid and key in CONTEXT_DATAPOINTS:
            context_value = entity.get(CONTEXT_DATAPOINTS[key])
            if item.get("value_text") != context_value:
                add("entity_context_mismatch", "B1 context datapoint must match the declared entity context.")
        if key in {
            ("B1", "balance_sheet_total_assets"),
            ("B1", "turnover"),
        } and decimal_value is not None:
            if not isinstance(item.get("unit"), str) or not re.fullmatch(r"[A-Z]{3}", item["unit"]):
                add("invalid_currency_unit", "Monetary values require a three-letter uppercase currency unit.")
        if key == ("B1", "subsidiaries_and_registered_addresses") and not {
            "subsidiary_name", "registered_address",
        } <= set(dimensions):
            add("subsidiary_context_required", "Each subsidiary record requires its name and registered address.")
        if key == ("B1", "site_geolocations") and not {
            "site_id", "site_geolocation", "site_tenure",
        } <= set(dimensions):
            add("site_geolocation_context_required", "Site records require location, geolocation, and owned/leased/managed context.")
        if key == ("B8", "employees_by_contract_type") and dimensions.get("contract_type") not in {
            "temporary", "permanent",
        }:
            add("contract_type_required", "Contract-type breakdown must identify temporary or permanent employees.")
        if key == ("B8", "employees_by_gender") and not _text(dimensions.get("gender_category")):
            add("gender_category_required", "Gender breakdown must preserve the source category.")
        if key == ("B8", "employees_by_contract_country") and not _text(dimensions.get("country")):
            add("employment_country_required", "Employment-contract country must be identified.")
        expected_b8_dimensions = {
            "employees_by_contract_type": {"contract_type"},
            "employees_by_gender": {"gender_category"},
            "employees_by_contract_country": {"country"},
        }
        if disclosure_id == "B8" and set(dimensions) != expected_b8_dimensions[datapoint_id]:
            add("invalid_employee_breakdown_dimensions", "B8 records must contain only the required aggregate breakdown dimension.")
        if disclosure_id == "B4" and not {
            "pollutant", "environmental_medium",
        } <= set(dimensions):
            add("pollutant_context_required", "Pollutant and environmental medium must be identified.")
        if disclosure_id == "B4" and dimensions.get("environmental_medium") not in {
            "air", "water", "soil",
        }:
            add("invalid_environmental_medium", "Environmental medium must be air, water, or soil.")
        if key == ("B4", "pollutant_emissions_legally_reportable") and not _text(
            dimensions.get("competent_authority")
        ):
            add("pollution_authority_required", "Legally reportable emissions require competent-authority context.")
        if key == ("B4", "pollutant_emissions_reported_under_ems") and not _text(
            dimensions.get("ems_context")
        ):
            add("pollution_ems_context_required", "Voluntary pollutant reporting requires EMS context.")
        if disclosure_id == "B8":
            if item.get("value_text") is not None or item.get("notes") is not None:
                add("aggregate_workforce_data_only", "B8 accepts aggregate counts, not free-form personal information.")
        if disclosure_id == "B9":
            if item.get("value_text") is not None or item.get("notes") is not None:
                add("aggregate_safety_data_only", "B9 accepts aggregate metrics, not incident narratives or medical details.")
            if datapoint_id == "rate_recordable_work_related_accidents" and not {
                "denominator_definition", "methodology",
            } <= set(dimensions):
                add("rate_methodology_required", "Accident rate requires denominator definition and methodology.")
        if key == ("B5", "biodiversity_sensitive_sites"):
            if not {"site_location", "biodiversity_sensitive_area"} <= set(dimensions):
                add("biodiversity_context_required", "B5 requires the relevant site and named sensitive area.")
            if not _text(item.get("applicability_basis")) or not _text(item.get("confirmation_reference")):
                add("biodiversity_confirmation_required", "B5 location context must be user-confirmed and referenced.")
        if key == ("B6", "water_consumption_significant_processes") and not _text(item.get("applicability_basis")):
            add("water_activity_confirmation_required", "Significant water-consuming activity must be user-declared.")
        if key == ("B6", "water_stress_site_consumption"):
            if not {"site_location", "water_stress_context"} <= set(dimensions):
                add("water_stress_context_required", "Water-stress site and user-provided context are required.")
            if not _text(item.get("applicability_basis")):
                add("water_stress_confirmation_required", "Water-stress applicability must be user-declared.")
        if key == ("B7", "annual_material_mass_flow") and not _text(item.get("applicability_basis")):
            add("material_flow_activity_confirmation_required", "Significant material-flow sector context must be user-declared.")
        if key == ("B10", "gender_pay_gap") and not all((
            _text(item.get("applicability_basis")),
            _text(item.get("confirmation_reference")),
        )):
            add("pay_gap_legal_basis_required", "Pay-gap evidence requires a user-declared legal reporting basis and reference.")
        if key == ("B10", "employees_at_or_above_applicable_minimum_wage") and not {
            "country", "minimum_wage_basis",
        } <= set(dimensions):
            add("minimum_wage_context_required", "Minimum-wage information requires country and direct legal or collective-agreement basis.")
        minimum_wage_value = item.get("value_text")
        if key == ("B10", "employees_at_or_above_applicable_minimum_wage") and (
            not isinstance(minimum_wage_value, str)
            or minimum_wage_value not in {"yes", "no"}
        ):
            add("minimum_wage_yes_no_required", "Minimum-wage position must be the controlled value yes or no.")
        if key == ("B10", "employees_at_or_above_applicable_minimum_wage") and (
            decimal_value is not None or item.get("unit") is not None
        ):
            add("minimum_wage_numeric_value_forbidden", "Minimum-wage position must use only the controlled yes/no representation.")
        if key == ("B10", "employees_covered_by_collective_bargaining") and item.get("unit") != "%":
            add("collective_bargaining_unit_required", "Collective-bargaining coverage must be expressed as a percentage.")
        if key == ("B10", "annual_training_hours_per_employee") and item.get("unit") != "hours_per_employee_per_year":
            add("training_unit_required", "Training must use hours_per_employee_per_year; the engine does not calculate averages.")
    if treatment == "reported" and status not in {"available", "partially_available"}:
        add("reported_treatment_status_mismatch", "Reported treatment requires available or partially available evidence.")
    if treatment == "not_reported_voluntary" and metadata is not None:
        base_voluntary = metadata["requirement_class"] == "voluntary"
        size_voluntary = metadata["size_treatment"] in SIZE_TREATMENTS
        if not base_voluntary and not size_voluntary:
            add("not_voluntary_datapoint", "Voluntary non-reporting is not allowed for this catalogue datapoint.")
        if status != "missing" or item.get("value_text") is not None or decimal_value is not None:
            add("voluntary_treatment_requires_missing_status", "Voluntary non-reporting requires missing status and no reported value.")
        if not _text(item.get("confirmation_reference")):
            add("voluntary_nonreporting_confirmation_required", "Voluntary non-reporting requires a user confirmation reference.")
        if size_voluntary and not base_voluntary:
            basis_status = _size_treatment_basis_status(entity)
            if basis_status == "declared_over_10":
                add("size_treatment_exceeds_threshold", "The declared preceding-year average exceeds the 10-employee voluntary threshold.")
            elif basis_status != "confirmed_10_or_less":
                add("size_treatment_basis_unconfirmed", "The 10-or-fewer treatment requires a sourced, user-confirmed preceding-year employee average.")
    if treatment == "omitted_under_standard_exception":
        if not isinstance(item.get("omission_category"), str) or item.get("omission_category") not in OMISSION_CATEGORIES:
            add("invalid_omission_category", "Omission category is missing or not permitted.")
        if not _text(item.get("confirmation_reference")):
            add("omission_confirmation_required", "Omission requires a confirmation reference.")
        if not _timestamp(confirmed_at):
            add("omission_confirmation_timestamp_required", "Omission requires a timezone-qualified confirmation timestamp.")
        if item.get("omission_still_applicable") is not True:
            code = (
                "omission_exception_no_longer_applicable"
                if item.get("omission_still_applicable") is False
                else "omission_reassessment_attestation_required"
            )
            add(code, "The undertaking must confirm that the omission exception still applies at the reporting date.")
        reporting_date = entity.get("reporting_date")
        if not _iso_date(reporting_date):
            add("omission_reporting_date_required", "Omission reassessment requires an explicit reporting date.")
        if dates["omission_review_date"] is None:
            add("omission_review_date_required", "Omission requires a reassessment date.")
        elif _iso_date(reporting_date) and dates["omission_review_date"] != reporting_date:
            add("omission_reassessment_date_mismatch", "Omission reassessment date must match the declared reporting date.")
    elif any(item.get(field) is not None for field in (
        "omission_category", "omission_review_date", "omission_still_applicable",
    )):
        add("orphaned_omission_metadata", "Omission metadata requires omitted_under_standard_exception treatment.")
    if key_fields_valid and key == ("B1", "omitted_disclosures"):
        omitted_pair = (
            dimensions.get("omitted_disclosure_id"),
            dimensions.get("omitted_datapoint_id"),
        )
        if omitted_pair not in DP_LOOKUP:
            add("invalid_b1_omission_reference", "B1 omission record must identify a catalogued disclosure and datapoint.")
    value_text = item.get("value_text")
    unit = item.get("unit")
    boundary = item.get("boundary")
    applicability_basis = item.get("applicability_basis")
    confirmation_reference = item.get("confirmation_reference")
    omission_category = item.get("omission_category")
    declaration_attested = item.get("declaration_attested")
    declared_option = item.get("declared_option")
    notes = item.get("notes")
    omission_still_applicable = item.get("omission_still_applicable")
    record = {
        "evidence_id": evidence_id if _text(evidence_id, 256) else None,
        "status": status if status in STATUSES else None,
        "reporting_treatment": treatment if treatment in TREATMENTS else None,
        "value_text": value_text if _text(value_text) else None,
        "value_decimal": decimal_value if decimal_value is None or _decimal(decimal_value) else None,
        "unit": unit if _text(unit) else None,
        "dimensions": dimensions,
        "period_start": dates["period_start"],
        "period_end": dates["period_end"],
        "as_of_date": dates["as_of_date"],
        "boundary": boundary if _text(boundary) else None,
        "evidence_references": references,
        "applicability_basis": applicability_basis if _text(applicability_basis) else None,
        "confirmation_reference": confirmation_reference if _text(confirmation_reference) else None,
        "confirmed_at": confirmed_at if _timestamp(confirmed_at) else None,
        "omission_category": (
            omission_category
            if isinstance(omission_category, str) and omission_category in OMISSION_CATEGORIES
            else None
        ),
        "omission_review_date": dates["omission_review_date"],
        "omission_still_applicable": (
            omission_still_applicable
            if isinstance(omission_still_applicable, bool)
            else None
        ),
        "notes": notes if _text(notes) else None,
        "origin": "evidence_item",
        "input_index": index,
        "validation_issues": errors,
        "quality_flags": [],
    }
    if is_compliance_declaration:
        record["verification_status"] = "user_reported_unverified"
        record["declaration_attested"] = (
            declaration_attested if isinstance(declaration_attested, bool) else None
        )
        record["declared_option"] = (
            declared_option
            if isinstance(declared_option, str)
            and declared_option in (
                "option_a_basic_only",
                "option_b_basic_and_comprehensive",
            )
            else None
        )
        record["human_review_required"] = True
        record["quality_flags"].append("declaration_text_requires_human_review")
    if (
        disclosure_id == "B4"
        and isinstance(datapoint_id, str)
        and datapoint_id in {
            "pollutant_emissions_legally_reportable",
            "pollutant_emissions_reported_under_ems",
        }
        and status in {"available", "partially_available"}
        and decimal_value is None
    ):
        record["human_review_required"] = True
        record["quality_flags"].append("pollutant_quantity_requires_human_review")
    return record, errors


def _normalize_key_component(value):
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("boolean", value)
    if isinstance(value, str):
        return ("string", value)
    if isinstance(value, int):
        return ("integer", value)
    if isinstance(value, float):
        return ("number", value.hex())
    if isinstance(value, list):
        return ("array", tuple(_normalize_key_component(item) for item in value))
    if isinstance(value, dict):
        entries = [
            (_normalize_key_component(key), _normalize_key_component(item))
            for key, item in value.items()
        ]
        entries.sort(key=lambda entry: json.dumps(entry, separators=(",", ":")))
        return ("object", tuple(entries))
    return ("other", type(value).__module__, type(value).__qualname__, repr(value))


def _key(record):
    dimensions = json.dumps(record["dimensions"], sort_keys=True, separators=(",", ":"))
    components = (
        record["disclosure_id"],
        record["datapoint_id"],
        dimensions,
        record["period_start"],
        record["period_end"],
        record["as_of_date"],
        record["boundary"],
    )
    return tuple(_normalize_key_component(component) for component in components)


def _validate_comparison_units(records):
    groups = {}
    for record in records:
        if (
            record["status"] not in {"available", "partially_available"}
            or record["reporting_treatment"] == "omitted_under_standard_exception"
        ):
            continue
        disclosure_id = record["disclosure_id"]
        datapoint_id = record["datapoint_id"]
        if disclosure_id == "B6" and datapoint_id in B6_VOLUME_DATAPOINTS:
            code = "inconsistent_volume_units"
            comparison_group = datapoint_id
        elif disclosure_id == "B7" and datapoint_id in B7_MASS_DATAPOINTS:
            code = "inconsistent_mass_units"
            comparison_group = (
                "waste_generated_breakdown"
                if datapoint_id in B7_WASTE_BREAKDOWN_DATAPOINTS
                else datapoint_id
            )
        else:
            continue
        group_key = (
            disclosure_id, comparison_group, record["period_start"],
            record["period_end"], record["boundary"],
        )
        groups.setdefault((group_key, code), []).append(record)
    for (_, code), group in groups.items():
        if len({record["unit"] for record in group}) < 2:
            continue
        message = (
            "Comparable B6 records for one metric, reporting period, and boundary must use one unit."
            if code == "inconsistent_volume_units"
            else "Comparable B7 waste-breakdown or material-flow records must use one mass unit."
        )
        for record in group:
            if not any(issue["code"] == code for issue in record["validation_issues"]):
                record["validation_issues"].append(_issue(
                    code, message, record["input_index"], record["evidence_id"],
                ))


def _signature(record):
    fields = (
        "status", "reporting_treatment", "value_text", "value_decimal", "unit",
        "applicability_basis", "omission_category", "declaration_attested",
        "declared_option",
    )
    return json.dumps(
        [record.get(field) for field in fields],
        ensure_ascii=True,
        separators=(",", ":"),
    )


OMISSION_OUTPUT_FIELDS = (
    "disclosure_id", "datapoint_id", "status", "reporting_treatment",
    "omission_category", "confirmation_reference", "omission_review_date",
    "underlying_information_excluded",
)


def _output_record(record):
    if record["reporting_treatment"] == "omitted_under_standard_exception":
        redacted = {
            field: record[field]
            for field in OMISSION_OUTPUT_FIELDS
            if field != "underlying_information_excluded"
        }
        redacted["underlying_information_excluded"] = True
        return redacted
    if record.get("_omit_provenance"):
        return {
            key: value
            for key, value in record.items()
            if key not in {"evidence_id", "input_index", "evidence_references", "_omit_provenance"}
        }
    return record


def _sanitized_record_issues(record):
    return [
        (
            {"code": issue["code"], "message": issue["message"]}
            if record["reporting_treatment"] == "omitted_under_standard_exception"
            or record.get("_omit_provenance")
            else issue
        )
        for issue in record["validation_issues"]
    ]


def _safe_entity(value):
    return {
        "entity_id": value.get("entity_id"),
        "reporting_period_start": value.get("reporting_period_start"),
        "reporting_period_end": value.get("reporting_period_end"),
        "reporting_date": value.get("reporting_date"),
        "reporting_basis": value.get("reporting_basis"),
        "selected_module": value.get("selected_module"),
        "average_employee_count_preceding_financial_year": value.get(
            "average_employee_count_preceding_financial_year"
        ),
        "average_employee_count_source_references": value.get(
            "average_employee_count_source_references"
        ) or [],
        "average_employee_count_confirmation_reference": value.get(
            "average_employee_count_confirmation_reference"
        ),
        "average_employee_count_confirmed_at": value.get(
            "average_employee_count_confirmed_at"
        ),
        "size_treatment_basis_status": value.get(
            "size_treatment_basis_status", "not_provided"
        ),
        "reporting_currency": value.get("reporting_currency"),
    }


def _register(
    entity=None, records=None, issues=None, invalid_items=None,
    register_status="generated", input_item_count=None,
):
    entity = entity or {}
    records = records or []
    issues = issues or []
    invalid_items = invalid_items or []
    diagnosed_items = list(invalid_items)
    diagnosed_items.extend(
        (
            {"issues": _sanitized_record_issues(item)}
            if item["reporting_treatment"] == "omitted_under_standard_exception"
            else {
                "input_index": item["input_index"],
                "evidence_id": item["evidence_id"],
                "issues": item["validation_issues"],
            }
        )
        for item in records if item["validation_issues"]
    )
    grouped = {}
    for item in records:
        grouped.setdefault((item["disclosure_id"], item["datapoint_id"]), []).append(item)

    disclosures = []
    all_records = []
    by_status = {status: 0 for status in STATUSES}
    by_disclosure = {
        disclosure_id: {status: 0 for status in STATUSES}
        for disclosure_id in CATALOGUE
    }
    for disclosure_id, metadata in CATALOGUE.items():
        datapoints = []
        for datapoint_id, definition in metadata["datapoints"].items():
            entries = grouped.get((disclosure_id, datapoint_id), [])
            if not entries and (disclosure_id, datapoint_id) in CONTEXT_DATAPOINTS:
                field = CONTEXT_DATAPOINTS[(disclosure_id, datapoint_id)]
                if field in entity:
                    entries = [_context_record(disclosure_id, datapoint_id, entity)]
            if not entries:
                entries = [_empty_record(disclosure_id, datapoint_id)]
            entries.sort(key=lambda item: (
                item.get("evidence_id") or "",
                json.dumps(item.get("dimensions", {}), sort_keys=True, separators=(",", ":")),
                item.get("input_index", 0),
            ))
            for entry in entries:
                all_records.append((disclosure_id, datapoint_id, entry))
            datapoints.append({
                "datapoint_id": datapoint_id,
                **definition,
                "records": [_output_record(entry) for entry in entries],
            })
        disclosures.append({
            "disclosure_id": disclosure_id,
            "title": metadata["title"],
            "standard_paragraph": metadata["standard_paragraph"],
            "datapoints": datapoints,
        })
    for disclosure_id, _, entry in all_records:
        status = entry["status"]
        by_status[status] += 1
        by_disclosure[disclosure_id][status] += 1
    source_references = [
        {
            "evidence_id": record["evidence_id"],
            "disclosure_id": disclosure_id,
            "datapoint_id": datapoint_id,
            "references": record["evidence_references"],
        }
        for disclosure_id, datapoint_id, record in all_records
        if (
            record.get("origin") == "evidence_item"
            and record["evidence_references"]
            and record["reporting_treatment"] != "omitted_under_standard_exception"
            and not record.get("_omit_provenance")
        )
    ]
    return {
        "schema_version": OUTPUT_SCHEMA,
        "analysis_status": register_status,
        "standard": {
            "standard_id": STANDARD_ID,
            "standard_version": STANDARD_VERSION,
            "publication_date": PUBLICATION_DATE,
            "scope": "Basic Module B1–B11 evidence register",
        },
        "entity_context": _safe_entity(entity),
        "disclosures": disclosures,
        "evidence_inventory": {
            "datapoint_instance_count": len(all_records),
            "by_status": by_status,
            "by_disclosure": by_disclosure,
        },
        "data_quality": {
            "input_item_count": (
                len(records) + len(invalid_items)
                if input_item_count is None else input_item_count
            ),
            "accepted_item_count": len(records) - sum(
                bool(item["validation_issues"]) for item in records
            ),
            "invalid_item_count": len(diagnosed_items),
            "duplicate_evidence_id_group_count": sum(
                issue["code"] == "duplicate_evidence_id" for issue in issues
            ),
            "duplicate_record_group_count": sum(
                issue["code"] == "duplicate_datapoint_record" for issue in issues
            ),
            "conflicting_record_group_count": sum(
                issue["code"] == "conflicting_datapoint_records" for issue in issues
            ),
            "issues": issues,
            "invalid_items": diagnosed_items,
        },
        "source_references": source_references,
        "limitations": [
            "This is an evidence register for the 2026 Voluntary Standard, not a compliance assessment, legal applicability decision, certification, or assurance opinion.",
            "The Standard is voluntary and intended for undertakings not exceeding an average of 1,000 employees in the preceding financial year; eligibility is not determined here.",
            "Employee counts do not automatically determine size-dependent voluntary treatment.",
            "Results describe only user-supplied information; missing evidence is never zero and no datapoint is inferred as not applicable.",
            "B3 energy and emissions values are recorded only; this component performs no energy conversion, emissions calculation, or factor selection.",
            "Scope 3 is supplemental information and not represented as a B3 Basic Module datapoint.",
            "Information omitted under the Standard exception is not captured; reassessment is required at each reporting date.",
            "Evidence references are inert identifiers and are never opened, fetched, or executed.",
            "Workforce and health-and-safety information must remain aggregated and avoid personal or identifiable incident details.",
        ],
    }


def calculate_register(data):
    root_issues = []
    if not isinstance(data, dict):
        return _register(issues=[_issue("invalid_root", "Input root must be an object.")],
                         register_status="invalid_input")
    if set(data) != ROOT_FIELDS:
        root_issues.append(_issue("invalid_root_fields", "Input root fields do not match the versioned contract."))
    if data.get("schema_version") != INPUT_SCHEMA:
        root_issues.append(_issue("unsupported_schema", "Unsupported VSME evidence input schema."))
    if data.get("standard_id") != STANDARD_ID or data.get("standard_version") != STANDARD_VERSION:
        root_issues.append(_issue("unsupported_standard", "Input must identify the 2026 Official Journal publication."))
    if data.get("standard_publication_date") != PUBLICATION_DATE:
        root_issues.append(_issue("invalid_publication_date", "Publication date must identify the 2026 Official Journal publication."))
    entity, entity_issues = _validate_entity(data.get("entity_context"))
    root_issues.extend(entity_issues)
    entity = entity or {}
    items = data.get("evidence_items")
    input_item_count = len(items) if isinstance(items, list) else 0
    if not isinstance(items, list) or input_item_count > MAX_ITEMS:
        root_issues.append(_issue("invalid_evidence_items", "Evidence items must be a bounded array."))
        items = []
    if _contains_number(data):
        root_issues.append(_issue("json_number_not_allowed", "All numeric input must use decimal strings."))

    records = []
    invalid_items = []
    invalid_omission_items = {}
    id_indices = {}
    omission_indices = set()
    for index, item in enumerate(items, 1):
        if (
            isinstance(item, dict)
            and item.get("reporting_treatment") == "omitted_under_standard_exception"
        ):
            omission_indices.add(index)
        if isinstance(item, dict) and _text(item.get("evidence_id"), 256):
            id_indices.setdefault(item["evidence_id"], []).append(index)
        record, errors = _validate_item(item, index, entity)
        if errors:
            is_compliance_declaration = (
                isinstance(item, dict)
                and (item.get("disclosure_id"), item.get("datapoint_id"))
                == ("B1", "compliance_statement")
            )
            is_omission = index in omission_indices
            valid_omission_key = (
                is_omission
                and isinstance(item.get("disclosure_id"), str)
                and isinstance(item.get("datapoint_id"), str)
                and isinstance(item.get("status"), str)
                and item.get("status") in STATUSES
            )
            valid_compliance_status = (
                is_compliance_declaration
                and isinstance(item.get("status"), str)
                and item.get("status") in STATUSES
            )
            if record is not None and (
                valid_compliance_status or valid_omission_key
            ):
                record["disclosure_id"] = item["disclosure_id"]
                record["datapoint_id"] = item["datapoint_id"]
                records.append(record)
            elif is_omission:
                invalid_omission = {
                    "issues": [
                        {"code": issue["code"], "message": issue["message"]}
                        for issue in errors
                    ],
                }
                invalid_items.append(invalid_omission)
                if (
                    isinstance(item.get("disclosure_id"), str)
                    and isinstance(item.get("datapoint_id"), str)
                ):
                    invalid_omission_items[index] = invalid_omission
            else:
                evidence_id = item.get("evidence_id") if isinstance(item, dict) else None
                invalid_items.append({
                    "input_index": index,
                    "evidence_id": evidence_id if _text(evidence_id, 256) else None,
                    "issues": errors,
                })
        elif record is not None:
            record["disclosure_id"] = item["disclosure_id"]
            record["datapoint_id"] = item["datapoint_id"]
            records.append(record)

    _validate_comparison_units(records)
    issues = list(root_issues)
    records_by_index = {item["input_index"]: item for item in records}
    invalid_by_index = {
        item["input_index"]: item
        for item in invalid_items
        if "input_index" in item
    }
    duplicate_ids = {
        evidence_id: indices
        for evidence_id, indices in id_indices.items()
        if len(indices) > 1
    }
    for evidence_id, indices in sorted(duplicate_ids.items()):
        contains_omission = any(index in omission_indices for index in indices)
        issue = _issue(
            "duplicate_evidence_id",
            "Evidence identifier is duplicated; all records are retained and flagged.",
            evidence_id=None if contains_omission else evidence_id,
        )
        if not contains_omission:
            issue["input_indices"] = indices
        issues.append(issue)
        for index in indices:
            record = records_by_index.get(index)
            invalid_item = invalid_by_index.get(index)
            if contains_omission and record is not None:
                record["_omit_provenance"] = True
            duplicate_issue = _issue(
                "duplicate_evidence_id",
                "Evidence identifier is duplicated; this record is not uniquely addressable.",
                None if contains_omission else index,
                None if contains_omission else evidence_id,
            )
            if record is not None:
                record["quality_flags"].append("duplicate_evidence_id")
                record["validation_issues"].append(duplicate_issue)
            elif invalid_item is not None:
                invalid_item["issues"].append(duplicate_issue)

    logical_groups = {}
    for record in records:
        logical_groups.setdefault(_key(record), []).append(record)
    for group in logical_groups.values():
        if len(group) < 2:
            continue
        signatures = {_signature(record) for record in group}
        conflict = len(signatures) > 1
        code = "conflicting_datapoint_records" if conflict else "duplicate_datapoint_record"
        contains_omission = any(
            record["reporting_treatment"] == "omitted_under_standard_exception"
            for record in group
        )
        issue = _issue(
            code,
            "Conflicting values are preserved without selecting or reconciling a record."
            if conflict else "Repeated datapoint records are preserved; references are not merged.",
            evidence_id=None if contains_omission else group[0]["evidence_id"],
        )
        if not contains_omission:
            issue["evidence_ids"] = sorted(record["evidence_id"] for record in group)
            issue["input_indices"] = sorted(record["input_index"] for record in group)
        issues.append(issue)
        for record in group:
            record["quality_flags"].append(code)

    b1_omissions = set()
    for record in records:
        if record["disclosure_id"] == "B1" and record["datapoint_id"] == "omitted_disclosures":
            dimensions = record["dimensions"]
            if record["status"] == "available":
                disclosure_id = dimensions.get("omitted_disclosure_id")
                datapoint_id = dimensions.get("omitted_datapoint_id")
                if (disclosure_id, datapoint_id) in DP_LOOKUP:
                    b1_omissions.add((disclosure_id, datapoint_id))
    for index in sorted(omission_indices):
        if index in records_by_index:
            continue
        item = items[index - 1]
        disclosure_id = item.get("disclosure_id")
        datapoint_id = item.get("datapoint_id")
        if (
            not isinstance(disclosure_id, str)
            or not isinstance(datapoint_id, str)
            or (disclosure_id, datapoint_id) not in DP_LOOKUP
            or (disclosure_id, datapoint_id) in b1_omissions
        ):
            continue
        issue = _issue(
            "omission_missing_b1_reference",
            "Omitted datapoint is not identified in the B1 omission record.",
        )
        issues.append(issue)
        invalid_item = invalid_omission_items.get(index)
        if invalid_item is not None:
            invalid_item["issues"].append({
                "code": issue["code"],
                "message": issue["message"],
            })
    for record in records:
        if record["reporting_treatment"] != "omitted_under_standard_exception":
            continue
        disclosure_id = record.get("disclosure_id")
        datapoint_id = record.get("datapoint_id")
        if not isinstance(disclosure_id, str) or not isinstance(datapoint_id, str):
            continue
        pair = (disclosure_id, datapoint_id)
        if pair in DP_LOOKUP and pair not in b1_omissions:
            contains_omission = record["reporting_treatment"] == "omitted_under_standard_exception"
            issue = _issue(
                "omission_missing_b1_reference",
                "Omitted datapoint is not identified in the B1 omission record.",
                None if contains_omission else record["input_index"],
                None if contains_omission else record["evidence_id"],
            )
            record["validation_issues"].append(issue)
            issues.append(issue)

    has_errors = bool(root_issues or invalid_items or any(
        item["validation_issues"] for item in records
    ))
    has_warnings = bool(issues or any(
        record["status"] in {"missing", "partially_available", "unable_to_assess"}
        or record["reporting_treatment"] in {"not_reported_voluntary", "omitted_under_standard_exception"}
        or "pollutant_quantity_requires_human_review" in record["quality_flags"]
        for record in records
    ) or len({(item["disclosure_id"], item["datapoint_id"]) for item in records}) < len(DP_LOOKUP))
    status = "invalid_input" if has_errors else (
        "generated_with_warnings" if has_warnings else "generated"
    )
    return _register(
        entity, records, issues, invalid_items, status,
        input_item_count=input_item_count,
    )


def _regulatory_reference(reference_id, location, title):
    return {
        "id": reference_id,
        "instrument": "Commission Delegated Regulation (EU) 2026/1560",
        "celex": "32026R1560",
        "location": location,
        "title": title,
        "url": OFFICIAL_JOURNAL_URL,
    }


def _v2_limitation(
    limitation_id, category, affected_scope, state, user_impact, reference=None
):
    return {
        "id": limitation_id,
        "category": category,
        "affected_scope": affected_scope,
        "state": state,
        "user_impact": user_impact,
        "reference": reference,
    }


def _v2_regulatory_references():
    return {
        "annex_i_voluntary_standard": _regulatory_reference(
            "annex-i",
            "Annex I — Voluntary Standard",
            "Voluntary Standard",
        ),
        "scope_and_employee_threshold": _regulatory_reference(
            "annex-i-paragraph-2",
            "Annex I, paragraph 2",
            "Objective of this Standard and to which undertakings it applies",
        ),
        "modules": _regulatory_reference(
            "annex-i-paragraphs-6-7",
            "Annex I, paragraphs 6–7",
            "Basic and Comprehensive Modules",
        ),
        "module_selection": _regulatory_reference(
            "annex-i-paragraph-27",
            "Annex I, paragraph 27",
            "Selected reporting option",
        ),
        "information_omission": _regulatory_reference(
            "annex-i-paragraph-22",
            "Annex I, paragraph 22",
            "Omission of information",
        ),
        "b1_omission_disclosure": _regulatory_reference(
            "annex-i-paragraph-22-b1",
            "Annex I, paragraph 22",
            "Disclosure of omitted information",
        ),
        "b3_total_energy": _regulatory_reference(
            "annex-i-paragraph-32",
            "Annex I, paragraph 32",
            "B3 — Total energy consumption",
        ),
        "b3_greenhouse_gas": _regulatory_reference(
            "annex-i-paragraph-33",
            "Annex I, paragraph 33",
            "B3 — Greenhouse gas emissions",
        ),
        "b9_fatalities": _regulatory_reference(
            "annex-i-paragraph-41-b",
            "Annex I, paragraph 41(b)",
            "B9 — Fatalities subject to legal restrictions",
        ),
        "appendix_c_financial_market_participants": _regulatory_reference(
            "annex-i-appendix-c",
            "Annex I, Appendix C",
            "Background information for financial market participants",
        ),
        "annex_ii_value_chain_cap": _regulatory_reference(
            "annex-ii",
            "Annex II",
            "List of disclosures covered by the value chain cap",
        ),
    }


def _v2_static_limitations(references):
    return {
        "implementation": [
            _v2_limitation(
                "basic-module-register-only",
                "module_scope",
                ["Basic Module B1–B11", "Comprehensive Module C1–C9"],
                "known_limitation",
                "The component generates the Basic evidence register only; it does not generate Comprehensive Module datapoints.",
                references["modules"],
            ),
            _v2_limitation(
                "catalogue-not-fully-reconciled",
                "catalogue_scope",
                ["Basic Module B1–B11"],
                "known_limitation",
                "The embedded catalogue is not an exhaustive legal applicability catalogue; review the Official Journal text.",
                references["annex_i_voluntary_standard"],
            ),
            _v2_limitation(
                "eligibility-not-determined",
                "eligibility",
                ["entity_context.average_employee_count_preceding_financial_year"],
                "known_limitation",
                "The component reports only a comparison with the stated employee threshold and does not determine overall undertaking eligibility.",
                references["scope_and_employee_threshold"],
            ),
            _v2_limitation(
                "legal-applicability-not-determined",
                "applicability",
                ["evidence_items[].status=not_applicable"],
                "known_limitation",
                "The component validates supplied fields but does not establish substantive legal applicability.",
                references["annex_i_voluntary_standard"],
            ),
            _v2_limitation(
                "energy-not-calculated",
                "calculation_scope",
                ["B3.total_energy_consumption_mwh", "B3.energy_consumption_breakdown"],
                "known_limitation",
                "Supplied energy values are recorded; no conversions or energy totals are calculated.",
                references["b3_total_energy"],
            ),
            _v2_limitation(
                "greenhouse-gas-emissions-not-calculated",
                "calculation_scope",
                [
                    "B3.scope1_gross_ghg_emissions_tco2eq",
                    "B3.scope2_location_based_gross_ghg_emissions_tco2eq",
                ],
                "known_limitation",
                "Supplied emissions values are recorded; no factors or emissions calculations are performed.",
                references["b3_greenhouse_gas"],
            ),
        ],
        "not_assessed": [
            _v2_limitation(
                "disclosure-completeness-not-assessed",
                "completeness",
                ["Basic Module B1–B11", "Comprehensive Module C1–C9"],
                "not_assessed",
                "Generated catalogue records and evidence counts do not establish completeness of an undertaking's reporting.",
                references["modules"],
            ),
            _v2_limitation(
                "as-of-date-consistency-not-assessed",
                "temporal_consistency",
                ["entity_context.reporting_date", "evidence_items[].as_of_date"],
                "not_assessed",
                "A differing evidence as_of_date is shown for review; no universal equality or consistency rule is applied.",
                None,
            ),
            _v2_limitation(
                "b9-legal-restriction-not-assessed",
                "legal_restriction",
                ["B9.fatalities_work_related_accidents_and_ill_health"],
                "not_assessed",
                "The component does not decide whether a legal restriction applies to supplied fatalities information.",
                references["b9_fatalities"],
            ),
            _v2_limitation(
                "value-chain-cap-not-applied",
                "value_chain_cap",
                ["Annex II disclosures"],
                "not_assessed",
                "The component does not determine or enforce value-chain-cap requests.",
                references["annex_ii_value_chain_cap"],
            ),
        ],
        "input_specific": [],
    }


def _v2_employee_scope(entity, data_quality, references):
    employee_average = entity.get("average_employee_count_preceding_financial_year")
    employee_decimal = (
        Decimal(employee_average)
        if isinstance(employee_average, str) and _decimal(employee_average)
        else None
    )
    invalid_count = any(
        issue.get("code") == "invalid_employee_count_context"
        for issue in data_quality.get("issues", [])
    )
    if employee_average is None:
        provenance_status = "not_provided"
        comparison = "not_assessed"
        verification = "not_assessed"
    elif employee_decimal is None or employee_decimal < 0 or invalid_count:
        provenance_status = "invalid_input"
        comparison = "not_assessed"
        verification = "not_assessed"
    else:
        source_references = entity.get("average_employee_count_source_references") or []
        complete_provenance = (
            isinstance(source_references, list)
            and bool(source_references)
            and all(_text(reference) for reference in source_references)
            and _text(entity.get("average_employee_count_confirmation_reference"))
            and _timestamp(entity.get("average_employee_count_confirmed_at"))
        )
        provenance_status = (
            "complete_user_supplied" if complete_provenance
            else "incomplete_user_supplied"
        )
        comparison = (
            "at_or_below_threshold"
            if employee_decimal <= Decimal("1000")
            else "above_threshold"
        )
        verification = "not_independently_verified"
    return {
        "input_field": "average_employee_count_preceding_financial_year",
        "reported_average": employee_average if comparison != "not_assessed" else None,
        "provenance": (
            "user_declared" if comparison != "not_assessed" else "not_assessed"
        ),
        "provenance_status": provenance_status,
        "verification": verification,
        "threshold": "1000",
        "comparison": comparison,
        "overall_eligibility": "not_assessed",
        "reference": references["scope_and_employee_threshold"],
    }


def _v2_evidence_coverage(data, report):
    evidence_items = (
        data.get("evidence_items")
        if isinstance(data, dict) and isinstance(data.get("evidence_items"), list)
        else []
    )
    linked_count = sum(
        isinstance(item, dict)
        and isinstance(item.get("disclosure_id"), str)
        and isinstance(item.get("datapoint_id"), str)
        and (item["disclosure_id"], item["datapoint_id"]) in DP_LOOKUP
        for item in evidence_items
    )
    catalogue_record_count = sum(
        len(datapoint["records"])
        for disclosure in report["disclosures"]
        for datapoint in disclosure["datapoints"]
    )
    records_by_origin = {}
    for disclosure in report["disclosures"]:
        for datapoint in disclosure["datapoints"]:
            for record in datapoint["records"]:
                origin = record.get("origin")
                if (
                    origin is None
                    and record["reporting_treatment"]
                    == "omitted_under_standard_exception"
                ):
                    origin = "evidence_item"
                status_counts = records_by_origin.setdefault(
                    origin, {status: 0 for status in STATUSES}
                )
                status_counts[record["status"]] += 1
    return {
        "catalogue_records_generated": len(DP_LOOKUP),
        "catalogue_record_count_semantics": (
            "One embedded catalogue entry per Basic Module datapoint; this is not a count of supplied evidence."
        ),
        "record_instances_emitted": catalogue_record_count,
        "record_instances_by_status": report["evidence_inventory"]["by_status"],
        "record_instances_by_origin": records_by_origin,
        "record_instances_by_origin_semantics": (
            "Keys are the exact origin values on emitted records: catalogue_default, "
            "entity_context.<field>, and evidence_item."
        ),
        "status_count_scope": (
            "Counts cover emitted generated defaults from the catalogue, entity-context records, and supplied evidence records retained in the register; they do not count every supplied input item or measure evidence completeness."
        ),
        "evidence_records_supplied": report["data_quality"]["input_item_count"],
        "evidence_records_linked_to_disclosures": linked_count,
        "linked_count_semantics": (
            "Input items whose disclosure and datapoint identifiers match the embedded Basic Module catalogue; this is not a validity or completeness result."
        ),
        "disclosure_completeness": {
            "state": "not_assessed",
            "disclosure_ids": list(CATALOGUE),
        },
    }


def _v2_temporal_assessment(data, report, references):
    entity = report["entity_context"]
    period_start = entity.get("reporting_period_start")
    period_end = entity.get("reporting_period_end")
    reporting_date = entity.get("reporting_date")
    dates_valid = all(_iso_date(value) for value in (period_start, period_end))
    period_order_valid = dates_valid and period_start <= period_end
    reporting_date_valid = _iso_date(reporting_date)
    entity_input = data.get("entity_context") if isinstance(data, dict) else None
    entity_date_validation_ran = (
        isinstance(entity_input, dict)
        and not (set(entity_input) - ENTITY_FIELDS)
    )
    evidence_items = data.get("evidence_items") if isinstance(data, dict) else None
    bounded_evidence_items = (
        evidence_items
        if isinstance(evidence_items, list) and len(evidence_items) <= MAX_ITEMS
        else None
    )
    temporal_evidence_items = (
        bounded_evidence_items if bounded_evidence_items is not None else []
    )
    temporal_input_usable = bounded_evidence_items is not None
    evidence_date_validation_ran = (
        bounded_evidence_items is not None
        and any(isinstance(item, dict) for item in bounded_evidence_items)
    )
    checks_performed = []
    checks_not_performed = [
        {
            "id": "as-of-date-consistency",
            "state": "not_assessed",
            "reason": (
                "The component may display differing as-of dates for review but does not apply a universal equality or consistency rule."
            ),
            "affected_scope": [
                "entity_context.reporting_date",
                "evidence_items[].as_of_date",
            ],
        },
        {
            "id": "legal-effect-of-reporting-date-comparison",
            "state": "not_assessed",
            "reason": (
                "The component does not determine the legal effect or validity of a reporting-date comparison."
            ),
            "affected_scope": ["entity_context.reporting_date"],
        },
    ]
    if temporal_input_usable and (
        entity_date_validation_ran or evidence_date_validation_ran
    ):
        checks_performed.append({
            "id": "date-format-validation",
            "state": "performed",
            "result": "see_data_quality",
        })
    else:
        if not isinstance(data, dict):
            reason = "No parsed JSON object was available for date-format validation."
        elif not temporal_input_usable:
            reason = "A bounded evidence_items array was not available; temporal date validation was not run."
        else:
            reason = "No structurally valid entity context or evidence item object was available for date-format validation."
        checks_not_performed.append({
            "id": "date-format-validation",
            "state": "not_assessed",
            "reason": reason,
        })

    has_comparable_evidence_period = (
        bounded_evidence_items is not None
        and period_order_valid
        and any(
            isinstance(item, dict)
            and _iso_date(item.get("period_start"))
            and _iso_date(item.get("period_end"))
            for item in bounded_evidence_items
        )
    )
    if has_comparable_evidence_period:
        checks_performed.append({
            "id": "evidence-period-alignment",
            "state": "performed",
            "result": "see_data_quality",
        })
    else:
        if not isinstance(data, dict):
            reason = "No parsed JSON object was available for evidence-period alignment."
        elif not period_order_valid:
            reason = "A valid, ordered entity reporting period was not available for comparison."
        elif bounded_evidence_items is None:
            reason = "No bounded evidence_items array was available for alignment checks."
        else:
            reason = "No evidence item with a complete, valid period was available for comparison."
        checks_not_performed.append({
            "id": "evidence-period-alignment",
            "state": "not_assessed",
            "reason": reason,
        })
    if temporal_input_usable and reporting_date_valid and period_order_valid:
        in_period = period_start <= reporting_date <= period_end
        checks_performed.append({
            "id": "reporting-date-period-boundary-comparison",
            "state": "performed",
            "result": "within_declared_period" if in_period else "outside_declared_period",
            "legal_determination": "not_assessed",
            "reference": None,
        })
        potential_inconsistencies = [] if in_period else [{
            "id": "reporting-date-outside-declared-period",
            "state": "review_warning",
            "reporting_date": reporting_date,
            "reporting_period_start": period_start,
            "reporting_period_end": period_end,
            "legal_determination": "not_assessed",
        }]
    else:
        potential_inconsistencies = []
        if not temporal_input_usable:
            reason = "A bounded evidence_items array was not available for temporal comparison."
        else:
            reason = "A valid reporting date and ordered reporting-period boundaries are required."
        checks_not_performed.append({
            "id": "reporting-date-period-boundary-comparison",
            "state": "not_assessed",
            "reason": reason,
            "reference": references["annex_i_voluntary_standard"],
        })

    evidence_as_of_date_comparisons = []
    if temporal_input_usable and reporting_date_valid:
        for input_index, item in enumerate(temporal_evidence_items, start=1):
            if (
                not isinstance(item, dict)
                or item.get("reporting_treatment") == "omitted_under_standard_exception"
            ):
                continue
            as_of_date = item.get("as_of_date")
            if _iso_date(as_of_date) and as_of_date != reporting_date:
                evidence_as_of_date_comparisons.append({
                    "input_index": input_index,
                    "disclosure_id": (
                        item.get("disclosure_id")
                        if isinstance(item.get("disclosure_id"), str)
                        else None
                    ),
                    "datapoint_id": (
                        item.get("datapoint_id")
                        if isinstance(item.get("datapoint_id"), str)
                        else None
                    ),
                    "as_of_date": as_of_date,
                    "reporting_date": reporting_date,
                    "comparison": "different",
                    "consistency_assessment": "not_assessed",
                })
    if temporal_input_usable and any(
        isinstance(item, dict)
        and item.get("reporting_treatment") == "omitted_under_standard_exception"
        for item in temporal_evidence_items
    ):
        checks_performed.append({
            "id": "omission-reassessment-date",
            "state": "performed",
            "result": "see_data_quality",
            "reference": references["information_omission"],
        })
    return {
        "checks_performed": checks_performed,
        "checks_not_performed": checks_not_performed,
        "potential_inconsistencies": potential_inconsistencies,
        "evidence_as_of_date_comparisons": evidence_as_of_date_comparisons,
    }


def _v2_add_input_specific_limitations(data, employee_scope, temporal, references):
    limitations = []
    if employee_scope["comparison"] == "above_threshold":
        limitations.append(_v2_limitation(
            "employee-average-exceeds-stated-threshold",
            "employee_scope",
            ["entity_context.average_employee_count_preceding_financial_year"],
            "warning",
            "The supplied average exceeds the Annex I paragraph 2 employee threshold; this is not an overall eligibility determination.",
            references["scope_and_employee_threshold"],
        ))
    if employee_scope["provenance_status"] == "incomplete_user_supplied":
        limitations.append(_v2_limitation(
            "employee-average-provenance-incomplete",
            "provenance",
            ["entity_context.average_employee_count_preceding_financial_year"],
            "warning",
            "The contract field is present but its user-supplied provenance is incomplete; the comparison is not independently verified.",
            references["scope_and_employee_threshold"],
        ))
    if isinstance(data, dict):
        b3_not_applicable_count = sum(
            isinstance(item, dict)
            and item.get("disclosure_id") == "B3"
            and item.get("datapoint_id") == "total_energy_consumption_mwh"
            and item.get("status") == "not_applicable"
            for item in data.get("evidence_items", [])
        ) if isinstance(data.get("evidence_items"), list) else 0
        if b3_not_applicable_count:
            limitations.append(_v2_limitation(
                "b3-total-energy-not-applicable-assertion",
                "applicability",
                ["B3.total_energy_consumption_mwh"],
                "warning",
                "The user-declared not_applicable status does not establish paragraph 32's voluntary treatment for undertakings with 10 employees or fewer.",
                references["b3_total_energy"],
            ))
    if temporal["potential_inconsistencies"]:
        limitations.append(_v2_limitation(
            "reporting-date-outside-period",
            "temporal_consistency",
            ["entity_context.reporting_date", "entity_context.reporting_period_start", "entity_context.reporting_period_end"],
            "warning",
            "The reporting date falls outside the declared reporting period; review the dates. No legal invalidity determination is made.",
            None,
        ))
    return limitations


def _v2_enrich_report(data, report):
    references = _v2_regulatory_references()
    entity = report["entity_context"]
    selected_module = entity.get("selected_module")
    option_valid = selected_module in {
        "option_a_basic_only",
        "option_b_basic_and_comprehensive",
    }
    report["schema_version"] = OUTPUT_SCHEMA_V2
    report["standard"]["regulatory_references"] = references

    report["module_coverage"] = {
        "selection": {
            "value": selected_module if option_valid else None,
            "provenance": "user_declared" if option_valid else "not_provided_or_invalid",
            "verification": (
                "not_independently_verified" if option_valid else "not_assessed"
            ),
            "reference": references["module_selection"],
        },
        "basic_module": {
            "datapoints": "B1–B11",
            "selected_by_option": True if option_valid else None,
            "catalogue_record_generation": "generated",
            "reporting_completeness": "not_assessed",
        },
        "comprehensive_module": {
            "datapoints": "C1–C9",
            "selected_by_option": (
                selected_module == "option_b_basic_and_comprehensive"
                if option_valid else None
            ),
            "catalogue_record_generation": "not_generated",
            "reporting_completeness": "not_assessed",
        },
    }

    for disclosure in report["disclosures"]:
        if disclosure["disclosure_id"] != "B9":
            continue
        for datapoint in disclosure["datapoints"]:
            if datapoint["datapoint_id"] == "fatalities_work_related_accidents_and_ill_health":
                datapoint["legal_qualifier"] = {
                    "text": "Subject to legal restrictions.",
                    "reference": references["b9_fatalities"],
                    "applicability_assessment": "not_assessed",
                }
                break

    for disclosure in report["disclosures"]:
        for datapoint in disclosure["datapoints"]:
            for record in datapoint["records"]:
                if record.get("status") == "not_applicable":
                    record["provenance"] = "user_declared"
                    record["verification"] = "not_independently_verified"

    report["evidence_inventory"] = _v2_evidence_coverage(data, report)
    report["employee_scope"] = _v2_employee_scope(
        entity, report["data_quality"], references
    )
    report["temporal_assessment"] = _v2_temporal_assessment(
        data, report, references
    )
    report["limitations"] = _v2_static_limitations(references)
    if isinstance(data, dict) and isinstance(data.get("evidence_items"), list) and any(
        isinstance(item, dict)
        and item.get("reporting_treatment") == "omitted_under_standard_exception"
        for item in data["evidence_items"]
    ):
        report["limitations"]["not_assessed"].append(_v2_limitation(
            "paragraph-22-omission-legal-grounds-not-assessed",
            "omission_legal_grounds",
            ["evidence_items[].reporting_treatment=omitted_under_standard_exception"],
            "not_assessed",
            "The component records the supplied paragraph 22 omission treatment but does not determine whether its legal grounds are satisfied.",
            references["information_omission"],
        ))
    report["limitations"]["input_specific"] = _v2_add_input_specific_limitations(
        data, report["employee_scope"], report["temporal_assessment"], references
    )
    if report["analysis_status"] == "generated" and report["limitations"]["input_specific"]:
        report["analysis_status"] = "generated_with_warnings"
    return report


def _limited_v2(data, report):
    report = _v2_enrich_report(data, report)
    if len(_serialize(report)) <= MAX_OUTPUT_BYTES:
        return report
    temporal_checks = report["temporal_assessment"]
    fallback = _register(
        report["entity_context"],
        issues=[_issue("output_too_large", "Register output exceeds the configured size limit.")],
        register_status="invalid_input",
        input_item_count=report["data_quality"]["input_item_count"],
    )
    fallback = _v2_enrich_report(None, fallback)
    fallback_temporal = fallback["temporal_assessment"]
    fallback_temporal["checks_performed"] = [
        {
            **check,
            "result": "details_omitted_output_limit",
        }
        for check in temporal_checks["checks_performed"]
    ]
    fallback_temporal["checks_not_performed"] = temporal_checks["checks_not_performed"]
    return fallback


def calculate_register_v2(data):
    return _limited_v2(data, _limited(calculate_register(data)))


def _reject_json_number(_value):
    raise ValueError("JSON numbers must be represented as decimal strings")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _serialize(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _read_file(path):
    source = Path(path)
    try:
        if not source.is_file():
            return None, _issue("unreadable_input", "Input file is unreadable."), 5
        if source.stat().st_size > MAX_FILE_BYTES:
            return None, _issue("file_too_large", "Input file exceeds the size limit."), 4
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return None, _issue("file_too_large", "Input file exceeds the size limit."), 4
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None, _issue("unreadable_input", "Input is not readable UTF-8 JSON."), 5
    try:
        return json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_number,
            parse_float=_reject_json_number,
            parse_int=_reject_json_number,
        ), None, None
    except (RecursionError, ValueError):
        return None, _issue("invalid_json", "Input is malformed JSON or contains duplicate keys or numeric JSON values."), 4


def _limited(report):
    if len(_serialize(report)) <= MAX_OUTPUT_BYTES:
        return report
    return _register(
        report["entity_context"],
        issues=[_issue("output_too_large", "Register output exceeds the configured size limit.")],
        register_status="invalid_input",
        input_item_count=report["data_quality"]["input_item_count"],
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a VSME evidence register from vsme-evidence-input.v1."
    )
    parser.add_argument(
        "--output-version",
        choices=("v1", "v2"),
        default="v1",
        help="Output contract version (default: v1)",
    )
    parser.add_argument("json_file", help="Path to a VSME evidence input JSON package")
    args = parser.parse_args(argv)
    data, read_issue, exit_code = _read_file(args.json_file)
    report = calculate_register(data) if read_issue is None else _register(
        issues=[read_issue], register_status="invalid_input"
    )
    if args.output_version == "v1":
        report = _limited(report)
    else:
        report = _limited_v2(data, _limited(report))
    sys.stdout.write(_serialize(report) + "\n")
    if exit_code is not None:
        return exit_code
    return 4 if report["analysis_status"] == "invalid_input" else 0


if __name__ == "__main__":
    raise SystemExit(main())
