#!/usr/bin/env python3
"""Calculate five deterministic financial ratios from prepared facts."""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Context, Decimal, DecimalException, ROUND_HALF_EVEN, Underflow, localcontext
from pathlib import Path

INPUT_SCHEMA = "financial-facts-prepared.v1"
SOURCE_SCHEMA = "financial-facts.v1"
OUTPUT_SCHEMA = "financial-ratio-results.v1"
OUTPUT_SCHEMA_V2 = "financial-ratio-results.v2"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_FACTS = 100_000
MAX_TEXT = 2_048
MAX_AMOUNT_TEXT = 256
MAX_RESULT_TEXT = 256
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
PLAIN_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z")
CURRENCY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
NORMALIZATION_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
NORMALIZATION_CONTEXT.traps[Underflow] = True
ROOT_FIELDS = {
    "schema_version", "input_schema_version", "preparation_status", "facts",
    "package_issues",
}
SIGN_REQUIRED = {
    "revenue", "current_assets", "current_liabilities", "total_liabilities",
    "total_assets",
}
CONCEPTS = {
    "revenue", "cost_of_goods_sold", "operating_income", "net_income",
    "current_assets", "current_liabilities", "total_liabilities", "total_assets",
}
CONFIRMATION_CODES = {
    "mapping_not_confirmed": ("mapping_unconfirmed", "Account mapping requires confirmation."),
    "mapping_confirmation_missing": ("mapping_unconfirmed", "Account mapping confirmation is missing."),
    "unconfirmed_canonical_concept": ("mapping_unconfirmed", "The canonical mapping is not confirmed."),
    "scale_confirmation_missing": ("scale_ambiguous", "Scale confirmation is missing."),
    "sign_confirmation_required": ("sign_confirmation_required", "An unusual sign requires confirmation."),
    "sign_confirmation_treatment_mismatch": (
        "sign_confirmation_required", "The sign treatment requires confirmation."
    ),
    "duplicate_canonical_context": ("conflicting_facts", "Multiple facts require reconciliation."),
    "missing_temporal_field": ("missing_context", "Required reporting dates are missing."),
}
RATIOS = (
    {
        "ratio_id": "gross_profit_margin",
        "ratio_name": "Gross Profit Margin",
        "formula": "(revenue - cost_of_goods_sold) / revenue * 100",
        "formula_version": "gross_profit_margin.v1",
        "concepts": ("revenue", "cost_of_goods_sold"),
        "statement_type": "income_statement",
        "unit": "percent",
        "display_unit": "%",
        "limitation": "COGS classification is entity-specific.",
    },
    {
        "ratio_id": "operating_profit_margin",
        "ratio_name": "Operating Profit Margin",
        "formula": "operating_income / revenue * 100",
        "formula_version": "operating_profit_margin.v1",
        "concepts": ("operating_income", "revenue"),
        "statement_type": "income_statement",
        "unit": "percent",
        "display_unit": "%",
        "limitation": "Operating profit classification and presentation are entity-specific.",
    },
    {
        "ratio_id": "net_profit_margin",
        "ratio_name": "Net Profit Margin",
        "formula": "net_income / revenue * 100",
        "formula_version": "net_profit_margin.v1",
        "concepts": ("net_income", "revenue"),
        "statement_type": "income_statement",
        "unit": "percent",
        "display_unit": "%",
        "limitation": "Net income may reflect financing, tax, and one-off items.",
    },
    {
        "ratio_id": "current_ratio",
        "ratio_name": "Current Ratio",
        "formula": "current_assets / current_liabilities",
        "formula_version": "current_ratio.v1",
        "concepts": ("current_assets", "current_liabilities"),
        "statement_type": "balance_sheet",
        "unit": "multiple",
        "display_unit": "x",
        "limitation": "Current classification, liquidity timing, and asset quality are not evaluated.",
    },
    {
        "ratio_id": "debt_ratio",
        "ratio_name": "Debt Ratio",
        "formula": "total_liabilities / total_assets",
        "formula_version": "debt_ratio.v1",
        "concepts": ("total_liabilities", "total_assets"),
        "statement_type": "balance_sheet",
        "unit": "ratio",
        "display_unit": "%",
        "limitation": "Uses total liabilities, not only interest-bearing debt; it does not assess repayment capacity.",
    },
)


def _text(value, limit=MAX_TEXT):
    return (
        isinstance(value, str) and bool(value.strip()) and value == value.strip()
        and len(value) <= limit
        and not any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
    )


def _text_state(value, limit=MAX_TEXT):
    if value is None or isinstance(value, str) and not value.strip():
        return "missing"
    return "valid" if _text(value, limit) else "invalid"


def _parse_decimal(value, *, plain=False, limit=MAX_AMOUNT_TEXT):
    pattern = PLAIN_DECIMAL if plain else DECIMAL
    if not isinstance(value, str) or len(value) > limit or not pattern.fullmatch(value):
        return None
    try:
        parsed = Decimal(value)
    except (DecimalException, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 128 or value[10:11] != "T":
        return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        return True
    except ValueError:
        return False


def _confirmation(value, required):
    if not isinstance(value, dict):
        return False
    return (
        all(_text(value.get(field)) for field in required)
        and _timestamp(value.get("confirmed_at"))
    )


def _date(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
        return parsed if parsed.isoformat() == value else None
    except ValueError:
        return None


def _issue_code(code, field):
    if not isinstance(code, str):
        return "invalid_input", "A prepared fact contains malformed validation metadata."
    if not isinstance(field, str):
        field = ""
    if code in CONFIRMATION_CODES:
        return CONFIRMATION_CODES[code]
    if code == "missing_required_field":
        if field in {"reported_amount", "normalized_amount", "calculation_amount"}:
            return "missing_input", "A required amount is missing."
        if field in {"scale_multiplier", "scale_source", "scale_confirmation_reference"}:
            return "scale_ambiguous", "Scale confirmation is missing."
        if field in {"mapping_status", "canonical_concept", "mapping_confirmation"}:
            return "mapping_unconfirmed", "Account mapping requires confirmation."
        if field == "sign_confirmation":
            return "sign_confirmation_required", "An unusual sign requires confirmation."
        return "missing_context", "Required fact context is missing."
    if code in {"invalid_date", "contradictory_temporal_fields", "reversed_reporting_period"}:
        return "invalid_temporal_shape", "A fact has an invalid or contradictory reporting period."
    if code in {"invalid_decimal", "decimal_arithmetic_error", "derived_amount_too_large"}:
        return "invalid_input", "A prepared amount is invalid."
    if code == "invalid_scale_multiplier":
        return "invalid_scale", "The scale multiplier is invalid."
    if field in {"entity_id", "reporting_boundary", "period_start", "period_end", "reporting_date"}:
        return "missing_context", "Required entity, boundary, or reporting context is missing."
    return "invalid_input", "A prepared fact failed input validation."


def _add_block(blockers, status, code, message):
    item = (status, code, message)
    if item not in blockers:
        blockers.append(item)


def _source_path_valid(value):
    if not _text(value):
        return False
    path = value.replace("\\", "/")
    return not (
        path.startswith("/") or re.match(r"^[A-Za-z]:", path)
        or ".." in path.split("/")
    )


def _source_reference(fact):
    sign = fact.get("sign_confirmation")
    sign_reference = sign.get("reference") if isinstance(sign, dict) else None
    sign_normalization = fact.get("sign_normalization")
    if (
        isinstance(sign_normalization, dict)
        and sign_normalization.get("factor") == "-1"
        and isinstance(sign_normalization.get("confirmation_reference"), str)
        and isinstance(sign, dict)
        and _text(sign.get("reason"))
    ):
        reason = sign.get("reason") if isinstance(sign, dict) else None
        normalized = {
            "factor": sign_normalization.get("factor"),
            "confirmation_reference": sign_normalization.get("confirmation_reference"),
            "reason": reason if _text(reason) else "",
        }
    else:
        normalized = None
    source_path = fact.get("source_file_reference")
    if not _source_path_valid(source_path):
        source_path = ""
    row = fact.get("source_row_reference")
    if not _text(row):
        row = ""
    reported = fact.get("reported_amount")
    if _parse_decimal(reported, limit=128) is None:
        reported = None
    currency = fact.get("currency_code")
    if not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
        currency = None
    framework_status = fact.get("framework_metadata_status")
    if not isinstance(framework_status, str) or framework_status not in {
        "user_declared", "unknown"
    }:
        framework_status = "unknown"
    framework = fact.get("accounting_framework")
    if not _text(framework):
        framework = None
    version = fact.get("framework_version")
    if version is not None and not _text(version):
        version = None
    multiplier = fact.get("scale_multiplier")
    if _parse_decimal(multiplier, limit=128) is None:
        multiplier = None
    scale_source = fact.get("scale_source")
    if not _text(scale_source):
        scale_source = None
    scale_reference = fact.get("scale_confirmation_reference")
    if not _text(scale_reference):
        scale_reference = None
    fact_id = fact.get("fact_id")
    if not _text(fact_id, 256):
        fact_id = ""
    normalized_amount = fact.get("normalized_amount")
    if _parse_decimal(normalized_amount, plain=True) is None:
        normalized_amount = None
    calculation_amount = fact.get("calculation_amount")
    if _parse_decimal(calculation_amount, plain=True) is None:
        calculation_amount = None
    return {
        "fact_id": fact_id,
        "source_file_reference": source_path,
        "source_row_reference": row,
        "reported_amount": reported,
        "currency_code": currency,
        "accounting_framework": framework,
        "framework_metadata_status": framework_status,
        "framework_version": version,
        "scale_source": scale_source,
        "scale_multiplier": multiplier,
        "scale_confirmation_reference": scale_reference,
        "sign_confirmation_reference": sign_reference if _text(sign_reference) else None,
        "normalized_amount": normalized_amount,
        "sign_normalization": normalized,
        "calculation_amount": calculation_amount,
    }


def _validate_candidate(fact, concept, statement, duplicate_ids):
    blockers = []

    def invalid(code="invalid_input", message="A prepared fact failed input validation."):
        _add_block(blockers, "invalid_input", code, message)

    def confirm(code, message):
        _add_block(blockers, "needs_user_confirmation", code, message)

    def insufficient(code, message):
        _add_block(blockers, "insufficient_data", code, message)

    fact_id = fact.get("fact_id")
    if not _text(fact_id, 256):
        invalid()
    elif fact_id in duplicate_ids:
        invalid("invalid_input", "Fact identifiers must be unique.")

    status = fact.get("preparation_status")
    if status == "invalid_input":
        invalid()
    elif not isinstance(status, str) or status not in {
        "prepared", "needs_user_confirmation"
    }:
        invalid()

    issues = fact.get("issues")
    if not isinstance(issues, list):
        invalid()
    else:
        for issue in issues:
            if (
                not isinstance(issue, dict)
                or not _text(issue.get("code"), 256)
                or not isinstance(issue.get("field"), str)
                or not isinstance(issue.get("severity"), str)
            ):
                invalid()
                continue
            severity = issue["severity"]
            if severity == "error":
                code, message = _issue_code(issue.get("code"), issue.get("field"))
                invalid(code, message)
            elif severity == "confirmation_required":
                code, message = _issue_code(issue.get("code"), issue.get("field"))
                if code == "missing_context":
                    insufficient(code, message)
                elif code == "missing_input":
                    insufficient(code, message)
                else:
                    confirm(code, message)
            elif severity != "warning":
                invalid()

    mapping_status = fact.get("mapping_status")
    for field in ("canonical_concept", "proposed_concept"):
        value = fact.get(field)
        if value is not None and (
            not isinstance(value, str) or value not in CONCEPTS
        ):
            invalid("invalid_input", "Canonical mapping metadata is invalid.")
    if not isinstance(mapping_status, str) or mapping_status not in {
        "unmapped", "proposed", "user_confirmed", "rejected", "conflicting"
    }:
        invalid("invalid_input", "Mapping status is invalid.")
    elif mapping_status == "user_confirmed" and fact.get("canonical_concept") is None:
        invalid("invalid_input", "A confirmed mapping must name a canonical concept.")
    elif mapping_status != "user_confirmed" or fact.get("canonical_concept") != concept:
        confirm("mapping_unconfirmed", "The required canonical mapping is not confirmed.")
    elif not _confirmation(fact.get("mapping_confirmation"), ("reference", "policy_version")):
        invalid("invalid_input", "Mapping confirmation metadata is invalid.")

    statement_value = fact.get("statement_type")
    if statement_value is None:
        insufficient("missing_context", "Statement type is missing.")
    elif statement_value != statement:
        invalid("invalid_temporal_shape", "A required concept is attached to the wrong statement type.")

    for field in ("entity_id", "reporting_boundary"):
        text_status = _text_state(fact.get(field))
        if text_status == "missing":
            insufficient("missing_context", "Entity or reporting-boundary context is missing.")
        elif text_status == "invalid":
            invalid("invalid_input", "Entity or reporting-boundary metadata is malformed.")

    metadata_status = fact.get("framework_metadata_status")
    framework = fact.get("accounting_framework")
    version = fact.get("framework_version")
    if metadata_status == "unknown":
        if framework is not None or version is not None:
            invalid("invalid_input", "Unknown framework metadata must not contain declared values.")
        confirm("framework_unknown", "The accounting framework is unknown.")
    elif metadata_status == "user_declared":
        if not _text(framework) or version is not None and not _text(version):
            invalid("invalid_input", "Declared framework metadata is malformed.")
    else:
        invalid("invalid_input", "Framework metadata status is invalid.")

    currency_status = _text_state(fact.get("currency_code"), 64)
    if currency_status == "missing":
        insufficient("missing_context", "Currency metadata is missing.")
    elif currency_status == "invalid" or not CURRENCY.fullmatch(
        fact["currency_code"]
    ):
        invalid("invalid_input", "Currency metadata is invalid.")
    unit_status = _text_state(fact.get("unit"), 64)
    if unit_status == "missing":
        insufficient("missing_context", "Currency unit metadata is missing.")
    elif unit_status == "invalid" or fact.get("unit") != "currency":
        invalid("invalid_input", "Ratio inputs must use currency units.")

    if statement == "income_statement":
        for field in ("period_start", "period_end"):
            if fact.get(field) is None or fact.get(field) == "":
                insufficient("missing_context", "Income-statement period dates are missing.")
            elif _date(fact.get(field)) is None:
                invalid("invalid_temporal_shape", "An income-statement period date is invalid.")
        if fact.get("reporting_date") is not None:
            invalid("invalid_temporal_shape", "Flow facts cannot use a reporting date instead of a period.")
        start, end = _date(fact.get("period_start")), _date(fact.get("period_end"))
        if start is not None and end is not None and end < start:
            invalid("invalid_temporal_shape", "The income-statement period is reversed.")
    elif statement == "balance_sheet":
        if fact.get("reporting_date") is None or fact.get("reporting_date") == "":
            insufficient("missing_context", "Balance-sheet reporting date is missing.")
        elif _date(fact.get("reporting_date")) is None:
            invalid("invalid_temporal_shape", "The balance-sheet reporting date is invalid.")
        if fact.get("period_start") is not None or fact.get("period_end") is not None:
            invalid("invalid_temporal_shape", "Balance facts cannot contain flow-period dates.")

    source_path = fact.get("source_file_reference")
    if _text_state(source_path) == "missing":
        invalid("invalid_input", "Source-file provenance is missing.")
    elif not _source_path_valid(source_path):
        invalid("invalid_input", "Source-file provenance is missing or unsafe.")
    row_status = _text_state(fact.get("source_row_reference"))
    if row_status == "missing":
        invalid("invalid_input", "Source-row provenance is missing.")
    elif row_status == "invalid":
        invalid("invalid_input", "Source-row provenance is malformed.")

    scale_raw = fact.get("scale_multiplier")
    scale = _parse_decimal(scale_raw, limit=128)
    if scale_raw is None or scale_raw == "":
        confirm("scale_ambiguous", "Scale multiplier is missing.")
    elif scale is None:
        invalid("invalid_scale", "The scale multiplier is malformed.")
    elif scale.is_zero() or scale.is_signed():
        invalid("invalid_scale", "The scale multiplier must be positive.")
    scale_confirmed = True
    for field in ("scale_source", "scale_confirmation_reference"):
        text_status = _text_state(fact.get(field))
        scale_confirmed = scale_confirmed and text_status == "valid"
        if text_status == "missing":
            confirm("scale_ambiguous", "Scale source or confirmation is missing.")
        elif text_status == "invalid":
            invalid("invalid_input", "Scale metadata is malformed.")

    reported = fact.get("reported_amount")
    reported_value = _parse_decimal(reported, limit=128)
    if reported is None or reported == "":
        insufficient("missing_input", "The reported amount is missing.")
    elif reported_value is None:
        invalid("invalid_input", "The reported amount is not a finite decimal string.")

    normalized_value = _parse_decimal(fact.get("normalized_amount"), plain=True)
    calculation_value = _parse_decimal(fact.get("calculation_amount"), plain=True)
    if fact.get("normalized_amount") is None or fact.get("calculation_amount") is None:
        if reported is not None and status == "prepared":
            invalid("invalid_input", "A prepared fact is missing a derived amount.")
    elif normalized_value is None or calculation_value is None:
        invalid("invalid_input", "A derived amount is not a finite plain decimal string.")
    if reported is None and status == "prepared":
        invalid("invalid_input", "A prepared fact cannot have a missing reported amount.")
    if reported is None and (
        fact.get("normalized_amount") is not None or fact.get("calculation_amount") is not None
    ):
        invalid("invalid_input", "Derived amounts cannot exist without a reported amount.")
    if fact.get("normalized_amount") is None and fact.get("calculation_amount") is not None:
        invalid("invalid_input", "A calculation amount cannot exist without a normalized amount.")
    if reported_value is not None and normalized_value is not None:
        if not reported_value.is_zero() and not normalized_value.is_zero():
            if reported_value.is_signed() != normalized_value.is_signed():
                invalid("invalid_input", "Scale normalization changed the reported sign.")
    if (
        reported_value is not None and scale is not None and not scale.is_zero()
        and not scale.is_signed() and normalized_value is not None and scale_confirmed
    ):
        try:
            with localcontext(NORMALIZATION_CONTEXT) as context:
                expected_normalized = _plain(context.multiply(reported_value, scale))
            if expected_normalized != fact.get("normalized_amount"):
                invalid(
                    "normalized_amount_mismatch",
                    "Normalized amount does not match reported amount and confirmed scale.",
                )
        except (DecimalException, OverflowError, ValueError):
            invalid(
                "normalized_amount_mismatch",
                "Normalized amount cannot be verified within the supported decimal bounds.",
            )

    sign = fact.get("sign_confirmation")
    treatment = None
    if sign is not None:
        if not _confirmation(sign, ("reference", "policy_version", "treatment", "reason")):
            invalid("invalid_input", "Sign confirmation metadata is invalid.")
        else:
            treatment = sign.get("treatment")
            if treatment not in {
                "preserve_reported_sign",
                "normalize_cogs_to_positive_expense_magnitude",
            }:
                invalid("invalid_input", "Sign confirmation treatment is unsupported.")

    sign_normalization = fact.get("sign_normalization")
    if sign_normalization is not None:
        if (
            concept != "cost_of_goods_sold"
            or not isinstance(sign_normalization, dict)
            or sign_normalization.get("factor") != "-1"
            or not isinstance(sign, dict)
            or sign_normalization.get("confirmation_reference") != sign.get("reference")
        ):
            invalid("invalid_input", "Sign-normalization provenance is invalid.")
    negative = reported_value is not None and reported_value.is_signed() and not reported_value.is_zero()
    if negative and concept == "cost_of_goods_sold":
        if treatment != "normalize_cogs_to_positive_expense_magnitude":
            confirm("sign_confirmation_required", "Negative COGS requires confirmed expense-sign normalization.")
        elif normalized_value is not None and calculation_value is not None:
            if sign_normalization is None:
                invalid("invalid_input", "Confirmed negative COGS lacks transformation provenance.")
            elif calculation_value != normalized_value.copy_negate():
                invalid("invalid_input", "COGS calculation amount does not match its confirmed sign transformation.")
    elif negative and concept in SIGN_REQUIRED:
        if treatment != "preserve_reported_sign":
            confirm("sign_confirmation_required", "The unusual negative sign is not confirmed.")
        elif normalized_value is not None and calculation_value is not None and (
            sign_normalization is not None or calculation_value != normalized_value
        ):
            invalid("invalid_input", "A preserve-sign fact contains an unauthorized sign transformation.")
    elif normalized_value is not None and calculation_value is not None and (
        sign_normalization is not None or calculation_value != normalized_value
    ):
        invalid("invalid_input", "An unsupported sign transformation is present.")

    if status == "needs_user_confirmation" and not any(
        item[0] == "needs_user_confirmation" for item in blockers
    ) and not any(item[0] == "insufficient_data" for item in blockers):
        confirm("other", "The fact is not fully prepared.")

    return blockers, calculation_value


def _source_order(groups):
    ordered = []
    for group in groups:
        ordered.extend(sorted(
            group,
            key=lambda fact: (
                fact.get("fact_id") if isinstance(fact.get("fact_id"), str) else "",
                fact.get("source_file_reference") if isinstance(
                    fact.get("source_file_reference"), str
                ) else "",
                fact.get("source_row_reference") if isinstance(
                    fact.get("source_row_reference"), str
                ) else "",
            ),
        ))
    return ordered


def _common(facts, field):
    values = [fact.get(field) for fact in facts]
    return values[0] if values and values[0] is not None and all(
        value == values[0] for value in values
    ) else None


def _common_text(facts, field, limit=MAX_TEXT):
    value = _common(facts, field)
    return value if _text(value, limit) else None


def _common_date(facts, field):
    value = _common(facts, field)
    return value if _date(value) is not None else None


def _framework_summary(facts):
    statuses = [fact.get("framework_metadata_status") for fact in facts]
    frameworks = [fact.get("accounting_framework") for fact in facts]
    versions = [fact.get("framework_version") for fact in facts]
    if not facts:
        return None, "unknown", None
    declared = [value for value in frameworks if isinstance(value, str)]
    known_versions = {value for value in versions if isinstance(value, str)}
    if len(set(declared)) > 1 or len(known_versions) > 1:
        return None, "incompatible", None
    if any(value != "user_declared" for value in statuses):
        return None, "unknown", None
    if any(value is None for value in versions):
        return _common_text(facts, "accounting_framework"), "user_declared", None
    return (
        _common_text(facts, "accounting_framework"),
        "user_declared",
        _common_text(facts, "framework_version"),
    )


def _base_result(spec, facts):
    framework, framework_status, version = _framework_summary(facts)
    return {
        "ratio_id": spec["ratio_id"],
        "ratio_name": spec["ratio_name"],
        "status": "insufficient_data",
        "value": None,
        "display_value": None,
        "unit": spec["unit"],
        "display_unit": spec["display_unit"],
        "formula": spec["formula"],
        "formula_version": spec["formula_version"],
        "entity_id": _common_text(facts, "entity_id"),
        "reporting_boundary": _common_text(facts, "reporting_boundary"),
        "accounting_framework": framework,
        "framework_metadata_status": framework_status,
        "framework_version": version,
        "period_start": _common_date(facts, "period_start") if spec["statement_type"] == "income_statement" else None,
        "period_end": _common_date(facts, "period_end") if spec["statement_type"] == "income_statement" else None,
        "reporting_date": _common_date(facts, "reporting_date") if spec["statement_type"] == "balance_sheet" else None,
        "currency_code": _common_text(facts, "currency_code", 64),
        "input_fact_ids": [
            fact.get("fact_id") if _text(fact.get("fact_id"), 256) else ""
            for fact in facts
        ],
        "source_references": [_source_reference(fact) for fact in facts],
        "reason": {
            "code": "missing_input",
            "message": "One or more required financial facts are missing.",
        },
        "limitations": [spec["limitation"]],
    }


def _set_result(item, status, code, message):
    item["status"] = status
    item["value"] = None
    item["display_value"] = None
    item["reason"] = {"code": code, "message": message}


def _projected_length(value):
    if value.is_zero():
        return 1
    sign, digits, exponent = value.as_tuple()
    digits = list(digits)
    while digits and digits[-1] == 0:
        digits.pop()
        exponent += 1
    count = len(digits)
    if exponent >= 0:
        size = count + exponent
    elif count + exponent > 0:
        size = count + 1
    else:
        size = 2 - exponent
    return size + sign


def _plain(value, limit=MAX_RESULT_TEXT):
    if _projected_length(value) > limit:
        raise OverflowError()
    if value.is_zero():
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _display(value):
    integer_digits = max(1, value.adjusted() + 1) if not value.is_zero() else 1
    if integer_digits + 3 + int(value.is_signed()) > MAX_RESULT_TEXT:
        raise OverflowError()
    with localcontext(Context(
        prec=max(36, integer_digits + 3), rounding=ROUND_HALF_EVEN
    )):
        rounded = value.quantize(Decimal("0.01"))
    if rounded.is_zero():
        rounded = rounded.copy_abs()
    return format(rounded, "f")


def _compatibility(facts, spec):
    fields = ("entity_id", "reporting_boundary")
    for field in fields:
        if len({fact.get(field) for fact in facts}) > 1:
            return "needs_user_confirmation", "other", (
                "Required facts do not share the same entity and reporting boundary."
            )
    statuses = {fact.get("framework_metadata_status") for fact in facts}
    if statuses != {"user_declared"}:
        return "needs_user_confirmation", "framework_unknown", (
            "A declared accounting framework is required for ratio compatibility."
        )
    if len({fact.get("accounting_framework") for fact in facts}) > 1:
        return "needs_user_confirmation", "framework_mismatch", (
            "Required facts declare different accounting frameworks or bases."
        )
    versions = [fact.get("framework_version") for fact in facts]
    known = {version for version in versions if version is not None}
    if len(known) > 1:
        return "needs_user_confirmation", "framework_mismatch", (
            "Required facts declare different framework versions."
        )
    if known and any(version is None for version in versions):
        return "needs_user_confirmation", "framework_version_unconfirmed", (
            "One framework version is known and another is unknown."
        )
    if spec["statement_type"] == "income_statement":
        if len({(fact.get("period_start"), fact.get("period_end")) for fact in facts}) > 1:
            return "needs_user_confirmation", "period_mismatch", (
                "Income-statement facts must cover the exact same reporting period."
            )
    elif len({fact.get("reporting_date") for fact in facts}) > 1:
        return "needs_user_confirmation", "reporting_date_mismatch", (
            "Balance-sheet facts must share the exact same reporting date."
        )
    if len({fact.get("currency_code") for fact in facts}) > 1:
        return "needs_user_confirmation", "currency_mismatch", (
            "Required facts use different currencies; no conversion is performed."
        )
    return None


def _calculate(spec, amounts):
    with localcontext(CONTEXT) as context:
        if spec["ratio_id"] == "gross_profit_margin":
            numerator = context.subtract(amounts[0], amounts[1])
            value = context.multiply(context.divide(numerator, amounts[0]), Decimal(100))
        elif spec["ratio_id"] in {"operating_profit_margin", "net_profit_margin"}:
            value = context.multiply(context.divide(amounts[0], amounts[1]), Decimal(100))
        else:
            value = context.divide(amounts[0], amounts[1])
        display_value = context.multiply(value, Decimal(100)) if spec["ratio_id"] == "debt_ratio" else value
    return value, display_value


def _evaluate(spec, groups, duplicate_ids):
    ordered = _source_order(groups)
    item = _base_result(spec, ordered)
    blockers = []
    amounts = []
    assessments = []
    for group, concept in zip(groups, spec["concepts"]):
        for fact in group:
            fact_blockers, amount = _validate_candidate(
                fact, concept, spec["statement_type"], duplicate_ids
            )
            blockers.extend(fact_blockers)
            assessments.append((fact, amount))
        if len(group) > 1:
            _add_block(
                blockers, "needs_user_confirmation", "conflicting_facts",
                "Multiple candidate facts exist for one required concept; select or reconcile them explicitly.",
            )
    if any(status == "invalid_input" for status, _, _ in blockers):
        reason = next(b for b in blockers if b[0] == "invalid_input")
        _set_result(item, *reason)
        return item
    if any(status == "needs_user_confirmation" for status, _, _ in blockers):
        reason = next(b for b in blockers if b[0] == "needs_user_confirmation")
        _set_result(item, *reason)
        return item
    if any(status == "insufficient_data" for status, _, _ in blockers):
        reason = next(b for b in blockers if b[0] == "insufficient_data")
        _set_result(item, *reason)
        return item
    if any(not group for group in groups):
        _set_result(item, "insufficient_data", "missing_input", "One or more required financial facts are missing.")
        return item
    facts = [fact for group in groups for fact in group]
    compatible = _compatibility(facts, spec)
    if compatible:
        _set_result(item, *compatible)
        return item
    amounts = [amount for _, amount in assessments]
    denominator = amounts[0] if spec["ratio_id"] == "gross_profit_margin" else amounts[1]
    if denominator is None:
        _set_result(item, "insufficient_data", "missing_input", "A required calculation amount is missing.")
        return item
    if denominator.is_zero():
        _set_result(item, "not_calculated", "zero_denominator", "The ratio denominator is zero.")
        return item
    try:
        value, display = _calculate(spec, amounts)
        item["value"] = _plain(value)
        item["display_value"] = _display(display)
    except (DecimalException, OverflowError, ValueError):
        _set_result(item, "invalid_input", "invalid_input", "The ratio result exceeds safe decimal bounds.")
        return item
    item["status"] = "calculated"
    item["reason"] = None
    if any(
        (parsed := _parse_decimal(fact.get("reported_amount"), limit=128)) is not None
        and parsed.is_signed() and not parsed.is_zero()
        and (
            fact.get("canonical_concept") in SIGN_REQUIRED
            or fact.get("canonical_concept") == "cost_of_goods_sold"
            and fact.get("sign_normalization") is not None
        )
        for fact in facts
    ):
        item["limitations"].append(
            "A confirmed unusual negative input sign is preserved or explicitly normalized; interpretation may be unusual."
        )
    return item


def _invalid_items():
    return [
        _base_result(spec, [])
        for spec in RATIOS
    ]


def _invalid_package(code, message):
    result = {"schema_version": OUTPUT_SCHEMA, "ratios": _invalid_items()}
    for item in result["ratios"]:
        _set_result(item, "invalid_input", code, message)
    return result


def calculate_package(data):
    if not isinstance(data, dict) or set(data) != ROOT_FIELDS:
        return _invalid_package("invalid_input", "Prepared-facts package structure is invalid.")
    if data.get("schema_version") != INPUT_SCHEMA or data.get("input_schema_version") != SOURCE_SCHEMA:
        return _invalid_package("invalid_input", "Unsupported prepared-facts schema version.")
    if data.get("preparation_status") not in {
        "prepared", "prepared_with_warnings", "needs_user_confirmation"
    }:
        return _invalid_package("invalid_input", "Prepared-facts package is not usable.")
    facts = data.get("facts")
    package_issues = data.get("package_issues")
    if not isinstance(facts, list) or not facts or len(facts) > MAX_FACTS:
        return _invalid_package("invalid_input", "Prepared facts must be a non-empty bounded array.")
    if not isinstance(package_issues, list):
        return _invalid_package("invalid_input", "Package issue metadata is malformed.")
    if any(not isinstance(fact, dict) for fact in facts):
        return _invalid_package("invalid_input", "Every prepared fact must be an object.")
    for issue in package_issues:
        if (
            not isinstance(issue, dict)
            or not _text(issue.get("code"), 256)
            or not isinstance(issue.get("field"), str)
            or not isinstance(issue.get("severity"), str)
            or issue.get("severity") not in {"error", "warning"}
        ):
            return _invalid_package("invalid_input", "Package issue metadata is malformed.")
        if issue["severity"] == "error":
            return _invalid_package("invalid_input", "The prepared package contains an error.")
    identifiers = [
        fact.get("fact_id") for fact in facts
        if isinstance(fact.get("fact_id"), str) and fact.get("fact_id").strip()
    ]
    duplicate_ids = {
        identifier for identifier, count in Counter(identifiers).items() if count > 1
    }
    results = []
    for spec in RATIOS:
        groups = [
            [
                fact for fact in facts
                if fact.get("canonical_concept") == concept
                or fact.get("proposed_concept") == concept
            ]
            for concept in spec["concepts"]
        ]
        results.append(_evaluate(spec, groups, duplicate_ids))
    return {"schema_version": OUTPUT_SCHEMA, "ratios": results}


V2_CONTEXT_FIELDS = (
    "entity_id",
    "reporting_boundary",
    "statement_type",
    "period_start",
    "period_end",
    "reporting_date",
    "accounting_framework",
    "framework_metadata_status",
    "framework_version",
    "currency_code",
    "unit",
)
V2_FAMILIES = {
    "income_statement": RATIOS[:3],
    "balance_sheet": RATIOS[3:],
}
V2_FAMILY_BY_CONCEPT = {
    concept: family
    for family, specs in V2_FAMILIES.items()
    for spec in specs
    for concept in spec["concepts"]
}
V2_UNUSUAL_SIGN_LIMITATION = (
    "A confirmed unusual negative input sign is preserved or explicitly normalized; "
    "interpretation may be unusual."
)
V2_CROSS_CONTEXT_MESSAGE = (
    "A candidate fact for a missing ratio concept exists in a different context; "
    "it was not combined."
)
V2_INVALID_FACT_MESSAGE = (
    "An invalid fact was retained in its identifiable calculation group."
)
V2_UNRESOLVED_MESSAGE = (
    "A ratio-relevant fact cannot be assigned to a calculation group."
)
V2_PACKAGE_WARNING_MESSAGE = "A package warning was supplied by the normalizer."


def _v2_coverage():
    return {
        "income_statement": {"group_count": 0, "unresolved_fact_count": 0},
        "balance_sheet": {"group_count": 0, "unresolved_fact_count": 0},
        "unclassified_unresolved_fact_count": 0,
    }


def _v2_diagnostic(
    code,
    severity,
    *,
    affected_group_id=None,
    affected_ratio_id=None,
    candidate_concept=None,
    affected_fact_ids=(),
    candidate_fact_ids=(),
    context_dimensions=(),
    message,
):
    return {
        "code": code,
        "severity": severity,
        "affected_group_id": affected_group_id,
        "affected_ratio_id": affected_ratio_id,
        "candidate_concept": candidate_concept,
        "affected_fact_ids": sorted(set(affected_fact_ids)),
        "candidate_fact_ids": sorted(set(candidate_fact_ids)),
        "context_dimensions": sorted(set(context_dimensions)),
        "message": message,
    }


def _v2_package_failure(message, code="invalid_package"):
    return {
        "schema_version": OUTPUT_SCHEMA_V2,
        "package_status": "not_calculated",
        "coverage": _v2_coverage(),
        "calculation_groups": [],
        "unresolved_facts": [],
        "package_diagnostics": [
            _v2_diagnostic(
                code,
                "error",
                message=message,
            )
        ],
    }


def _v2_output_too_large():
    return _v2_package_failure(
        "V2 output preflight exceeded the 10 MiB limit; ratio evaluation was not started.",
        code="output_too_large",
    )


def _v2_has_concept(fact, concept):
    return (
        fact.get("canonical_concept") == concept
        or fact.get("proposed_concept") == concept
    )


def _v2_fact_concepts(fact):
    return sorted({
        value for value in (
            fact.get("canonical_concept"),
            fact.get("proposed_concept"),
        )
        if isinstance(value, str) and value in V2_FAMILY_BY_CONCEPT
    })


def _v2_context_value(value):
    if value is None:
        return None
    return value if isinstance(value, str) else None


def _v2_context(fact):
    return {
        field: _v2_context_value(fact.get(field))
        for field in V2_CONTEXT_FIELDS
    }


def _v2_context_defects(fact, family):
    defects = set()

    def text_dimension(field, *, required=True, limit=MAX_TEXT):
        state = _text_state(fact.get(field), limit)
        if state == "missing" and required:
            defects.add(field)
        elif state == "invalid":
            defects.add(field)

    text_dimension("entity_id")
    text_dimension("reporting_boundary")

    statement = "income_statement" if family == "income_statement" else "balance_sheet"
    if fact.get("statement_type") != statement:
        defects.add("statement_type")
    if family == "income_statement":
        for field in ("period_start", "period_end"):
            if _date(fact.get(field)) is None:
                defects.add(field)
        if fact.get("reporting_date") is not None:
            defects.add("reporting_date")
    else:
        if _date(fact.get("reporting_date")) is None:
            defects.add("reporting_date")
        if fact.get("period_start") is not None:
            defects.add("period_start")
        if fact.get("period_end") is not None:
            defects.add("period_end")

    metadata_status = fact.get("framework_metadata_status")
    framework = fact.get("accounting_framework")
    version = fact.get("framework_version")
    if metadata_status is None:
        defects.add("framework_metadata_status")
    elif metadata_status == "unknown":
        defects.add("framework_metadata_status")
        if framework is not None or version is not None:
            defects.add("accounting_framework")
            defects.add("framework_version")
    elif metadata_status == "user_declared":
        if not _text(framework):
            defects.add("accounting_framework")
        if version is not None and not _text(version):
            defects.add("framework_version")
    else:
        defects.add("framework_metadata_status")

    currency_state = _text_state(fact.get("currency_code"), 64)
    if currency_state != "valid" or not CURRENCY.fullmatch(fact["currency_code"]):
        defects.add("currency_code")
    text_dimension("unit", limit=64)
    return defects


def _v2_source_issue_codes(fact):
    issues = fact.get("issues")
    if not isinstance(issues, list):
        return []
    return sorted({
        issue["code"]
        for issue in issues
        if isinstance(issue, dict)
        and isinstance(issue.get("code"), str)
        and issue["code"]
    })


def _v2_blockers(fact, concept, family, duplicate_ids):
    statement = "income_statement" if family == "income_statement" else "balance_sheet"
    blockers, _ = _validate_candidate(fact, concept, statement, duplicate_ids)
    return blockers


def _v2_unresolved_fact(
    fact,
    concept,
    family,
    dimensions,
    duplicate_ids,
    *,
    extra_blockers=(),
    related_concepts=(),
):
    blockers = list(extra_blockers)
    concepts_to_validate = related_concepts or (
        (concept,) if concept is not None and family is not None else ()
    )
    for related_concept in concepts_to_validate:
        related_family = V2_FAMILY_BY_CONCEPT[related_concept]
        blockers.extend(_v2_blockers(fact, related_concept, related_family, duplicate_ids))
    codes = sorted({blocker[1] for blocker in blockers})
    statuses = {blocker[0] for blocker in blockers}
    if "invalid_input" in statuses:
        resolution_status = "invalid_input"
    elif "needs_user_confirmation" in statuses:
        resolution_status = "needs_user_confirmation"
    else:
        resolution_status = "insufficient_data"

    source_path = fact.get("source_file_reference")
    if not _source_path_valid(source_path):
        source_path = None
    source_row = fact.get("source_row_reference")
    if not _text(source_row):
        source_row = None
    fact_id = fact.get("fact_id")
    if not _text(fact_id, 256):
        fact_id = None
    return {
        "fact_id": fact_id,
        "concept": concept,
        "family": family,
        "resolution_status": resolution_status,
        "reason_codes": codes,
        "source_issue_codes": _v2_source_issue_codes(fact),
        "unresolved_dimensions": sorted(set(dimensions)),
        "context": _v2_context(fact),
        "source_reference": {
            "source_file_reference": source_path,
            "source_row_reference": source_row,
        },
    }


def _v2_key(family, fact):
    return (family, *(fact.get(field) for field in V2_CONTEXT_FIELDS))


def _v2_group_id(key):
    encoded = json.dumps(key, ensure_ascii=True, separators=(",", ":"))
    prefix = "flow_" if key[0] == "income_statement" else "stock_"
    return prefix + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _v2_group_sort_key(group):
    context = group["context"]
    family_rank = 0 if group["family"] == "income_statement" else 1
    period = (
        context["period_start"],
        context["period_end"],
    ) if group["family"] == "income_statement" else (context["reporting_date"],)
    version = context["framework_version"]
    return (
        family_rank,
        context["entity_id"],
        context["reporting_boundary"],
        period,
        context["accounting_framework"],
        context["framework_metadata_status"],
        version is not None,
        version or "",
        context["currency_code"],
        context["unit"],
        group["group_id"],
    )


def _v2_fact_sort_key(fact):
    return (
        fact.get("fact_id") if isinstance(fact.get("fact_id"), str) else "",
        fact.get("source_file_reference")
        if isinstance(fact.get("source_file_reference"), str) else "",
        fact.get("source_row_reference")
        if isinstance(fact.get("source_row_reference"), str) else "",
        json.dumps(fact, ensure_ascii=True, separators=(",", ":"), sort_keys=True),
    )


def _v2_group_ratio_candidates(facts, spec):
    return [
        sorted(
            (fact for fact in facts if _v2_has_concept(fact, concept)),
            key=_v2_fact_sort_key,
        )
        for concept in spec["concepts"]
    ]


def _v2_make_group(family, key, facts):
    context = dict(zip(V2_CONTEXT_FIELDS, key[1:]))
    ratios = []
    for spec in V2_FAMILIES[family]:
        candidates = _v2_group_ratio_candidates(facts, spec)
        ordered = [fact for concept_facts in candidates for fact in concept_facts]
        ratios.append(_base_result(spec, ordered))
    return {
        "group_id": _v2_group_id(key),
        "family": family,
        "status": "not_calculated",
        "context": context,
        "ratios": ratios,
        "_key": key,
        "_facts": facts,
    }


def _v2_cross_context_diagnostics(groups, grouped_facts):
    def array_expansion_bytes(values, existing_count=0):
        encoded_lengths = [
            len(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8"))
            for value in values
        ]
        if not encoded_lengths:
            return 0
        separator_count = (
            len(encoded_lengths) if existing_count else len(encoded_lengths) - 1
        )
        return sum(encoded_lengths) + separator_count

    candidates_by_concept = {}
    for key, facts in grouped_facts.items():
        for fact in facts:
            for concept in _v2_fact_concepts(fact):
                index = candidates_by_concept.setdefault(concept, {
                    "context_keys": set(),
                    "dimension_counts": [Counter() for _ in range(len(key))],
                    "fact_ids": set(),
                })
                if key not in index["context_keys"]:
                    index["context_keys"].add(key)
                    for dimension_index, value in enumerate(key):
                        index["dimension_counts"][dimension_index][value] += 1
                fact_id = fact.get("fact_id")
                if _text(fact_id, 256):
                    index["fact_ids"].add(fact_id)
    for index in candidates_by_concept.values():
        index["fact_ids"] = sorted(index["fact_ids"])
        index["candidate_reference_bytes"] = array_expansion_bytes(
            index["fact_ids"]
        )

    diagnostics = {}
    diagnostic_lower_bound = 0
    for group in groups:
        family = group["family"]
        group_facts = group["_facts"]
        group_key = group["_key"]
        for spec in V2_FAMILIES[family]:
            ratio_candidates = _v2_group_ratio_candidates(group_facts, spec)
            for index, concept in enumerate(spec["concepts"]):
                if ratio_candidates[index]:
                    continue
                candidate_index = candidates_by_concept.get(concept)
                if candidate_index is None:
                    continue
                dimension_fields = ("family", *V2_CONTEXT_FIELDS)
                context_count = len(candidate_index["context_keys"])
                dimensions = {
                    field
                    for dimension_index, (field, own_value) in enumerate(
                        zip(dimension_fields, group_key)
                    )
                    if candidate_index["dimension_counts"][dimension_index][own_value]
                    < context_count
                }
                affected_ids = {
                    fact.get("fact_id")
                    for other_index, candidates in enumerate(ratio_candidates)
                    if other_index != index
                    for fact in candidates
                    if _text(fact.get("fact_id"), 256)
                }
                key = (group["group_id"], spec["ratio_id"], concept)
                is_new_diagnostic = key not in diagnostics
                if is_new_diagnostic:
                    empty_diagnostic = _v2_diagnostic(
                        "incompatible_context_candidate",
                        "warning",
                        affected_group_id=group["group_id"],
                        affected_ratio_id=spec["ratio_id"],
                        candidate_concept=concept,
                        message=V2_CROSS_CONTEXT_MESSAGE,
                    )
                    diagnostic_lower_bound += len(json.dumps(
                        empty_diagnostic,
                        ensure_ascii=True,
                        separators=(",", ":"),
                    ).encode("utf-8"))
                    diagnostics[key] = {
                        "affected_fact_ids": set(),
                        "candidate_index": candidate_index,
                        "context_dimensions": set(),
                    }
                new_affected = affected_ids - diagnostics[key]["affected_fact_ids"]
                new_dimensions = dimensions - diagnostics[key]["context_dimensions"]
                diagnostic_lower_bound += array_expansion_bytes(
                    new_affected,
                    len(diagnostics[key]["affected_fact_ids"]),
                )
                if is_new_diagnostic:
                    diagnostic_lower_bound += candidate_index["candidate_reference_bytes"]
                diagnostics[key]["affected_fact_ids"].update(affected_ids)
                diagnostics[key]["context_dimensions"].update(dimensions)
                diagnostic_lower_bound += array_expansion_bytes(
                    new_dimensions,
                    len(diagnostics[key]["context_dimensions"]) - len(new_dimensions),
                )
                if diagnostic_lower_bound > MAX_OUTPUT_BYTES:
                    return None
    return [
        _v2_diagnostic(
            "incompatible_context_candidate",
            "warning",
            affected_group_id=group_id,
            affected_ratio_id=ratio_id,
            candidate_concept=concept,
            affected_fact_ids=data["affected_fact_ids"],
            candidate_fact_ids=data["candidate_index"]["fact_ids"],
            context_dimensions=data["context_dimensions"],
            message=V2_CROSS_CONTEXT_MESSAGE,
        )
        for (group_id, ratio_id, concept), data in sorted(diagnostics.items())
    ]


def _v2_unresolved_diagnostics(unresolved):
    grouped = {}
    for item in unresolved:
        key = (
            item["resolution_status"],
            item["family"] or "",
            tuple(item["reason_codes"]),
            tuple(item["unresolved_dimensions"]),
        )
        grouped.setdefault(key, set())
        if item["fact_id"] is not None:
            grouped[key].add(item["fact_id"])
    diagnostics = []
    for (status, _family, _reasons, dimensions), fact_ids in sorted(grouped.items()):
        severity = "error" if status == "invalid_input" else "warning"
        diagnostics.append(_v2_diagnostic(
            "unresolved_fact_context",
            severity,
            affected_fact_ids=fact_ids,
            context_dimensions=dimensions,
            message=V2_UNRESOLVED_MESSAGE,
        ))
    return diagnostics


def _v2_invalid_fact_diagnostics(groups, duplicate_ids):
    diagnostics = []
    for group in groups:
        for spec, item in zip(V2_FAMILIES[group["family"]], group["ratios"]):
            invalid_ids = set()
            for concept in spec["concepts"]:
                for fact in group["_facts"]:
                    if not _v2_has_concept(fact, concept):
                        continue
                    blockers = _v2_blockers(
                        fact, concept, group["family"], duplicate_ids
                    )
                    if any(blocker[0] == "invalid_input" for blocker in blockers):
                        fact_id = fact.get("fact_id")
                        if _text(fact_id, 256):
                            invalid_ids.add(fact_id)
            if invalid_ids:
                diagnostics.append(_v2_diagnostic(
                    "invalid_fact",
                    "error",
                    affected_group_id=group["group_id"],
                    affected_ratio_id=item["ratio_id"],
                    affected_fact_ids=invalid_ids,
                    message=V2_INVALID_FACT_MESSAGE,
                ))
    return diagnostics


def _v2_package_warning_diagnostics(package_issues):
    return [
        _v2_diagnostic(
            issue["code"],
            "warning",
            context_dimensions=[issue["field"]] if issue["field"] else [],
            message=V2_PACKAGE_WARNING_MESSAGE,
        )
        for issue in package_issues
        if issue["severity"] == "warning"
    ]


def _v2_report_diagnostics(groups, grouped_facts, unresolved, package_issues, duplicate_ids):
    cross_context = _v2_cross_context_diagnostics(groups, grouped_facts)
    if cross_context is None:
        return None
    diagnostics = (
        cross_context
        + _v2_unresolved_diagnostics(unresolved)
        + _v2_invalid_fact_diagnostics(groups, duplicate_ids)
        + _v2_package_warning_diagnostics(package_issues)
    )
    unique = {
        json.dumps(item, ensure_ascii=True, separators=(",", ":"), sort_keys=True): item
        for item in diagnostics
    }
    return sorted(
        unique.values(),
        key=lambda item: (
            item["code"],
            item["affected_group_id"] or "",
            item["affected_ratio_id"] or "",
            item["candidate_concept"] or "",
            tuple(item["context_dimensions"]),
            tuple(item["affected_fact_ids"]),
            tuple(item["candidate_fact_ids"]),
        ),
    )


def _v2_unresolved_sort_key(item):
    context = item["context"]
    return (
        item["family"] or "",
        context["entity_id"] or "",
        context["reporting_boundary"] or "",
        context["period_start"] or "",
        context["period_end"] or "",
        context["reporting_date"] or "",
        context["accounting_framework"] or "",
        context["framework_metadata_status"] or "",
        context["framework_version"] or "",
        context["currency_code"] or "",
        context["unit"] or "",
        item["fact_id"] or "",
        item["concept"] or "",
        tuple(item["reason_codes"]),
        tuple(item["source_issue_codes"]),
        item["source_reference"]["source_file_reference"],
        item["source_reference"]["source_row_reference"],
    )


def _v2_upper_bound_report(report):
    upper = json.loads(json.dumps(report))
    for group in upper["calculation_groups"]:
        group["status"] = "not_calculated"
        for item in group["ratios"]:
            item["status"] = "needs_user_confirmation"
            item["value"] = "9" * MAX_RESULT_TEXT
            item["display_value"] = "9" * MAX_RESULT_TEXT
            item["reason"] = {
                "code": "x" * MAX_RESULT_TEXT,
                "message": "x" * MAX_RESULT_TEXT,
            }
            if V2_UNUSUAL_SIGN_LIMITATION not in item["limitations"]:
                item["limitations"].append(V2_UNUSUAL_SIGN_LIMITATION)
    report_status = "not_calculated"
    upper["package_status"] = report_status
    return upper


def _v2_serialized_size(report):
    return len((_serialize(report) + "\n").encode("utf-8"))


def _v2_preflight_passes(report):
    return _v2_serialized_size(_v2_upper_bound_report(report)) <= MAX_OUTPUT_BYTES


def _v2_prepare_structure(data):
    if not isinstance(data, dict) or set(data) != ROOT_FIELDS:
        return None, _v2_package_failure("Prepared-facts package structure is invalid.")
    if data.get("schema_version") != INPUT_SCHEMA or data.get("input_schema_version") != SOURCE_SCHEMA:
        return None, _v2_package_failure("Unsupported prepared-facts schema version.")
    if data.get("preparation_status") not in {
        "prepared", "prepared_with_warnings", "needs_user_confirmation", "invalid_input"
    }:
        return None, _v2_package_failure("Prepared-facts package has an unsupported status.")
    facts = data.get("facts")
    package_issues = data.get("package_issues")
    if not isinstance(facts, list) or not facts:
        return None, _v2_package_failure(
            "Prepared facts must be a non-empty array."
        )
    if len(facts) > MAX_FACTS:
        return None, _v2_package_failure(
            "Prepared facts exceed the 100,000-fact limit.",
            code="fact_limit_exceeded",
        )
    if not isinstance(package_issues, list):
        return None, _v2_package_failure("Package issue metadata is malformed.")
    for issue in package_issues:
        if (
            not isinstance(issue, dict)
            or not _text(issue.get("code"), 256)
            or not isinstance(issue.get("field"), str)
            or not isinstance(issue.get("severity"), str)
            or issue.get("severity") not in {"error", "warning"}
        ):
            return None, _v2_package_failure("Package issue metadata is malformed.")
        if issue["severity"] == "error":
            return None, _v2_package_failure("The prepared package contains a package-level error.")
    if any(not isinstance(fact, dict) for fact in facts):
        return None, _v2_package_failure("Every prepared fact must be an object.")
    return (facts, package_issues), None


def calculate_package_v2(data):
    prepared, failure = _v2_prepare_structure(data)
    if failure is not None:
        return failure
    facts, package_issues = prepared
    identifiers = [
        fact.get("fact_id") for fact in facts
        if isinstance(fact.get("fact_id"), str) and fact.get("fact_id").strip()
    ]
    duplicate_ids = {
        identifier for identifier, count in Counter(identifiers).items() if count > 1
    }
    grouped_facts = {}
    unresolved = []
    for fact in facts:
        concepts = _v2_fact_concepts(fact)
        if not concepts:
            continue
        if len(concepts) > 1:
            families = {V2_FAMILY_BY_CONCEPT[concept] for concept in concepts}
            family = next(iter(families)) if len(families) == 1 else None
            primary_concept = None
            dimensions = {"canonical_concept", "proposed_concept"}
            for related_concept in concepts:
                dimensions.update(
                    _v2_context_defects(
                        fact, V2_FAMILY_BY_CONCEPT[related_concept]
                    )
                )
            extra = [("needs_user_confirmation", "mapping_unconfirmed", "Account mapping requires confirmation.")]
            unresolved.append(_v2_unresolved_fact(
                fact,
                primary_concept,
                family,
                dimensions,
                duplicate_ids,
                extra_blockers=extra,
                related_concepts=concepts,
            ))
            continue
        concept = concepts[0]
        family = V2_FAMILY_BY_CONCEPT[concept]
        defects = _v2_context_defects(fact, family)
        if defects or fact.get("framework_metadata_status") == "unknown":
            unresolved.append(_v2_unresolved_fact(
                fact, concept, family, defects, duplicate_ids
            ))
            continue
        key = _v2_key(family, fact)
        grouped_facts.setdefault(key, []).append(fact)

    groups = []
    for key, group_facts in grouped_facts.items():
        family = key[0]
        ordered_facts = sorted(group_facts, key=_v2_fact_sort_key)
        groups.append(_v2_make_group(family, key, ordered_facts))
    groups.sort(key=_v2_group_sort_key)
    unresolved.sort(key=_v2_unresolved_sort_key)

    coverage = _v2_coverage()
    for group in groups:
        coverage[group["family"]]["group_count"] += 1
    for item in unresolved:
        if item["family"] in V2_FAMILIES:
            coverage[item["family"]]["unresolved_fact_count"] += 1
        else:
            coverage["unclassified_unresolved_fact_count"] += 1

    diagnostics = _v2_report_diagnostics(
        groups, grouped_facts, unresolved, package_issues, duplicate_ids
    )
    if diagnostics is None:
        return _v2_output_too_large()
    for item in unresolved:
        if item["resolution_status"] == "invalid_input":
            diagnostics.append(_v2_diagnostic(
                "invalid_fact",
                "error",
                affected_fact_ids=[item["fact_id"]] if item["fact_id"] else [],
                message="An invalid fact cannot be assigned to a calculation group.",
            ))
    diagnostics = list({
        json.dumps(item, ensure_ascii=True, separators=(",", ":"), sort_keys=True): item
        for item in diagnostics
    }.values())
    diagnostics.sort(key=lambda item: (
        item["code"],
        item["affected_group_id"] or "",
        item["affected_ratio_id"] or "",
        item["candidate_concept"] or "",
        tuple(item["context_dimensions"]),
        tuple(item["affected_fact_ids"]),
        tuple(item["candidate_fact_ids"]),
    ))

    report = {
        "schema_version": OUTPUT_SCHEMA_V2,
        "package_status": "not_calculated",
        "coverage": coverage,
        "calculation_groups": [
            {key: value for key, value in group.items() if not key.startswith("_")}
            for group in groups
        ],
        "unresolved_facts": unresolved,
        "package_diagnostics": diagnostics,
    }
    if not _v2_preflight_passes(report):
        return _v2_output_too_large()

    all_results = []
    for group in groups:
        results = []
        for spec in V2_FAMILIES[group["family"]]:
            candidates = _v2_group_ratio_candidates(group["_facts"], spec)
            results.append(_evaluate(spec, candidates, duplicate_ids))
        group["ratios"] = results
        statuses = [item["status"] for item in results]
        calculated_count = statuses.count("calculated")
        if calculated_count == len(statuses):
            group["status"] = "calculated"
        elif calculated_count:
            group["status"] = "partial"
        else:
            group["status"] = "not_calculated"
        all_results.extend(results)

    invalid_condition = (
        any(item["status"] == "invalid_input" for item in all_results)
        or any(item["resolution_status"] == "invalid_input" for item in unresolved)
    )
    unresolved_condition = bool(unresolved)
    calculated_count = sum(item["status"] == "calculated" for item in all_results)
    if calculated_count == 0:
        package_status = "not_calculated"
    elif (
        calculated_count != len(all_results)
        or unresolved_condition
        or invalid_condition
    ):
        package_status = "partial"
    else:
        package_status = "calculated"
    report["package_status"] = package_status
    for output_group, group in zip(report["calculation_groups"], groups):
        output_group["status"] = group["status"]
        output_group["ratios"] = group["ratios"]
    return report


def _serialize(report):
    return json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _reject_number(_value):
    raise ValueError()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _input_error(code, message):
    return _invalid_package(code, message)


def _calculate_file(path):
    source = Path(path)
    try:
        if not source.is_file():
            return _input_error("invalid_input", "Input file is unreadable."), 5
        if source.stat().st_size > MAX_FILE_BYTES:
            return _input_error("invalid_input", "Input file exceeds the size limit."), 4
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return _input_error("invalid_input", "Input file exceeds the size limit."), 4
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return _input_error("invalid_input", "Input file could not be read as UTF-8 JSON."), 5
    try:
        data = json.loads(
            text, object_pairs_hook=_unique_object, parse_constant=_reject_number,
            parse_float=_reject_number, parse_int=_reject_number,
        )
    except (RecursionError, ValueError):
        return _input_error(
            "invalid_input", "Input is malformed JSON or contains duplicate keys."
        ), 4
    return calculate_package(data), None


def calculate_file(path):
    return _calculate_file(path)[0]


def _calculate_file_v2(path):
    source = Path(path)
    try:
        if not source.is_file():
            return _v2_package_failure("Input file is unreadable."), 5
        if source.stat().st_size > MAX_FILE_BYTES:
            return _v2_package_failure(
                "Input file exceeds the 5 MiB limit.",
                code="input_too_large",
            ), 4
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return _v2_package_failure(
                "Input file exceeds the 5 MiB limit.",
                code="input_too_large",
            ), 4
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return _v2_package_failure("Input file could not be read as UTF-8 JSON."), 5
    try:
        data = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_number,
            parse_float=_reject_number,
            parse_int=_reject_number,
        )
    except (RecursionError, ValueError):
        return _v2_package_failure(
            "Input is malformed JSON or contains duplicate keys."
        ), 4
    return calculate_package_v2(data), None


def _limited(report):
    if len(_serialize(report)) <= MAX_OUTPUT_BYTES:
        return report
    return _invalid_package("invalid_input", "Ratio output exceeds the size limit.")


def _v2_exit_code(report):
    if report["schema_version"] != OUTPUT_SCHEMA_V2:
        return 4
    if any(
        diagnostic["severity"] == "error"
        and diagnostic["code"] in {
            "invalid_package",
            "input_too_large",
            "fact_limit_exceeded",
            "output_too_large",
            "invalid_fact",
        }
        for diagnostic in report["package_diagnostics"]
    ):
        return 4
    if any(
        ratio_item["status"] == "invalid_input"
        for group in report["calculation_groups"]
        for ratio_item in group["ratios"]
    ):
        return 4
    if any(
        item["resolution_status"] == "invalid_input"
        for item in report["unresolved_facts"]
    ):
        return 4
    return 0 if report["package_status"] == "calculated" else 3


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Calculate five financial ratios from financial-facts-prepared.v1."
    )
    parser.add_argument(
        "--output-version", choices=("v1", "v2"), default="v1",
        help="Output schema version (default: v1)",
    )
    parser.add_argument("json_file", help="Path to a prepared financial facts JSON package")
    args = parser.parse_args(argv)
    if args.output_version == "v2":
        report, input_exit = _calculate_file_v2(args.json_file)
        sys.stdout.write(_serialize(report) + "\n")
        if input_exit is not None:
            return input_exit
        return _v2_exit_code(report)
    report, input_exit = _calculate_file(args.json_file)
    report = _limited(report)
    sys.stdout.write(_serialize(report) + "\n")
    if input_exit is not None:
        return input_exit
    statuses = {item["status"] for item in report["ratios"]}
    if statuses == {"calculated"}:
        return 0
    if "invalid_input" in statuses:
        return 4
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
