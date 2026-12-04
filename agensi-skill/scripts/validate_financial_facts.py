#!/usr/bin/env python3
import argparse
import json
import re
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCHEMA_VERSION = "financial-facts.v1"
OUTPUT_VERSION = "financial-fact-validation.v1"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FACTS = 100_000
MAX_TEXT = 2_048
MAX_AMOUNT_TEXT = 128
STATEMENTS = set("income_statement balance_sheet cash_flow_statement".split())
FLOW = set("revenue cost_of_goods_sold operating_income net_income".split())
BALANCE = set("current_assets current_liabilities total_liabilities total_assets".split())
CONCEPTS = FLOW | BALANCE
MAPPING = set("unmapped proposed user_confirmed rejected conflicting".split())
SIGN_TREATMENTS = set(
    "preserve_reported_sign normalize_cogs_to_positive_expense_magnitude".split()
)
PRESERVE_SIGN = set(
    "revenue current_assets current_liabilities total_liabilities total_assets".split()
)
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
ISO_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T.+\Z")


class DuplicateKeyError(ValueError):
    pass


class NonStandardConstantError(ValueError):
    pass


def _issue(code, severity, field, message):
    return {"code": code, "severity": severity, "field": field, "message": message}


def _add(result, code, severity, field, message):
    result["issues"].append(_issue(code, severity, field, message))


def _need(result, field, code="missing_required_field"):
    _add(result, code, "confirmation_required", field, "Confirmation required.")


def _error(result, code, field):
    _add(result, code, "error", field, "Invalid value or structure.")


def _report():
    return {
        "schema_version": OUTPUT_VERSION,
        "validation_status": "invalid",
        "input_summary": dict.fromkeys(
            ("fact_count", "valid_fact_count", "needs_confirmation_count", "invalid_fact_count"), 0
        ),
        "fact_results": [],
        "package_issues": [],
    }


def _package_issue(report, code, message, severity="error"):
    report["package_issues"].append(_issue(code, severity, "", message))


def _invalid_text(value, limit):
    return (len(value) > limit or value != value.strip()
            or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value))


def _string(fact, field, result, limit=MAX_TEXT):
    value = fact.get(field)
    if value is None or isinstance(value, str) and not value.strip():
        _need(result, field)
        return None
    if not isinstance(value, str):
        _error(result, "invalid_field_type", field)
        return None
    if _invalid_text(value, limit):
        _error(result, "invalid_text", field)
        return None
    return value


def _date(value):
    if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 128 or not ISO_TIME.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        return True
    except ValueError:
        return False


def _date_field(fact, field, result):
    value = fact.get(field)
    if value is None or value == "":
        _need(result, field, "missing_temporal_field")
        return None
    parsed = _date(value)
    if parsed is None:
        _error(result, "invalid_date", field)
    return parsed


def _temporal(fact, statement, result):
    if statement in {"income_statement", "cash_flow_statement"}:
        start = _date_field(fact, "period_start", result)
        end = _date_field(fact, "period_end", result)
        if fact.get("reporting_date") is not None:
            _error(result, "contradictory_temporal_fields", "reporting_date")
        if start is not None and end is not None and end < start:
            _error(result, "reversed_reporting_period", "period_end")
    elif statement == "balance_sheet":
        for field in ("period_start", "period_end"):
            if fact.get(field) is not None:
                _error(result, "contradictory_temporal_fields", field)
        _date_field(fact, "reporting_date", result)


def _framework(fact, result):
    status = fact.get("framework_metadata_status")
    if status is None:
        _need(result, "framework_metadata_status")
        return
    if not isinstance(status, str) or status not in {"user_declared", "unknown"}:
        _error(result, "invalid_framework_status", "framework_metadata_status")
        return
    framework, version = fact.get("accounting_framework"), fact.get("framework_version")
    if status == "unknown":
        if any(
            field not in fact or fact[field] is not None
            for field in ("accounting_framework", "framework_version")
        ):
            _error(result, "framework_metadata_invalid", "accounting_framework")
        return
    if not isinstance(framework, str) or not framework.strip():
        _error(result, "framework_metadata_invalid", "accounting_framework")
    elif len(framework) > MAX_TEXT or framework != framework.strip():
        _error(result, "invalid_text", "accounting_framework")
    if version is not None and (
        not isinstance(version, str) or not version.strip()
        or len(version) > MAX_TEXT or version != version.strip()
    ):
        _error(result, "invalid_framework_version", "framework_version")


def _confirmation(value, fields, result, field):
    if not isinstance(value, dict):
        _error(result, "invalid_confirmation", field)
        return None
    for key in sorted(fields - {"confirmed_at"}):
        item = value.get(key)
        if not isinstance(item, str) or not item.strip() or len(item) > MAX_TEXT:
            _error(result, "invalid_confirmation", f"{field}.{key}")
    if not _timestamp(value.get("confirmed_at")):
        _error(result, "invalid_confirmation_timestamp", f"{field}.confirmed_at")
    return value


def _mapping(fact, statement, result):
    status = fact.get("mapping_status")
    if status is None:
        _need(result, "mapping_status")
        return None
    if not isinstance(status, str) or status not in MAPPING:
        _error(result, "invalid_mapping_status", "mapping_status")
        return None
    canonical, proposed = fact.get("canonical_concept"), fact.get("proposed_concept")
    allowed = FLOW if statement == "income_statement" else BALANCE if statement == "balance_sheet" else set()
    for field, value in (("canonical_concept", canonical), ("proposed_concept", proposed)):
        if value is not None and (not isinstance(value, str) or value not in CONCEPTS):
            _error(result, "unsupported_concept", field)
        elif value is not None and value not in allowed:
            _error(result, "concept_statement_mismatch", field)
    confirmed = fact.get("mapping_confirmation")
    if status == "user_confirmed":
        if not isinstance(canonical, str) or canonical not in CONCEPTS:
            _error(result, "confirmed_mapping_missing_concept", "canonical_concept")
        if confirmed is None:
            _error(result, "mapping_confirmation_missing", "mapping_confirmation")
        else:
            _confirmation(confirmed, {"reference", "confirmed_at", "policy_version"},
                          result, "mapping_confirmation")
        return canonical
    if canonical is not None:
        _error(result, "unconfirmed_canonical_concept", "canonical_concept")
    if confirmed is not None:
        _error(result, "unexpected_mapping_confirmation", "mapping_confirmation")
    if status == "proposed" and proposed is None:
        _need(result, "proposed_concept", "proposed_concept_missing")
    _need(result, "mapping_status", "mapping_not_confirmed")
    return proposed


def _decimal(value, limit=MAX_AMOUNT_TEXT):
    if not isinstance(value, str) or len(value) > limit or not DECIMAL.fullmatch(value):
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def _scale(fact, result):
    value = fact.get("scale_multiplier")
    if value is None or value == "":
        _need(result, "scale_multiplier", "scale_confirmation_missing")
    else:
        parsed = _decimal(value)
        if parsed is None:
            _error(result, "invalid_decimal", "scale_multiplier")
        elif parsed.is_zero() or parsed.is_signed():
            _error(result, "invalid_scale_multiplier", "scale_multiplier")
    for field in ("scale_source", "scale_confirmation_reference"):
        _string(fact, field, result)


def _source(fact, result):
    for field in ("source_file_reference", "source_row_reference"):
        value = _string(fact, field, result)
        path = value.replace("\\", "/") if value is not None else ""
        if field == "source_file_reference" and (
            path.startswith("/") or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/")
        ):
            _error(result, "invalid_source_reference", field)


def _sign(fact, amount, concept, result):
    confirmation = fact.get("sign_confirmation")
    treatment = None
    if confirmation is not None:
        confirmation = _confirmation(
            confirmation, {"reference", "confirmed_at", "policy_version", "treatment", "reason"},
            result, "sign_confirmation",
        )
        if confirmation is not None:
            treatment = confirmation.get("treatment")
            if not isinstance(treatment, str) or treatment not in SIGN_TREATMENTS:
                _error(result, "invalid_sign_treatment", "sign_confirmation.treatment")
            if treatment == "normalize_cogs_to_positive_expense_magnitude" and concept != "cost_of_goods_sold":
                _need(result, "sign_confirmation.treatment",
                      "sign_confirmation_treatment_mismatch")
    if amount is None or not amount.is_signed() or amount.is_zero():
        return
    required = (
        "normalize_cogs_to_positive_expense_magnitude"
        if concept == "cost_of_goods_sold"
        else "preserve_reported_sign"
        if isinstance(concept, str) and concept in PRESERVE_SIGN
        else None
    )
    if required and confirmation is None:
        _need(result, "sign_confirmation", "sign_confirmation_required")
    elif required and treatment != required:
        _need(result, "sign_confirmation.treatment", "sign_confirmation_treatment_mismatch")


def _validate_fact(fact, duplicate_ids):
    if not isinstance(fact, dict):
        result = {"fact_id": None, "status": "invalid_input",
                  "issues": [_issue("invalid_fact_type", "error", "", "Each fact must be an object.")]}
        return result, None
    raw_id = fact.get("fact_id")
    fact_id = raw_id if isinstance(raw_id, str) and raw_id.strip() else None
    result = {"fact_id": fact_id, "status": "valid", "issues": []}
    if fact_id is None or _invalid_text(fact_id, 256):
        result["fact_id"] = None
        _error(result, "invalid_fact_id", "fact_id")
    elif fact_id in duplicate_ids:
        _error(result, "duplicate_fact_id", "fact_id")

    for field in ("entity_id", "reporting_boundary", "original_account_label"):
        _string(fact, field, result)
    statement = fact.get("statement_type")
    if statement is None:
        _need(result, "statement_type")
    elif not isinstance(statement, str) or statement not in STATEMENTS:
        _error(result, "invalid_statement_type", "statement_type")
        statement = None
    if statement:
        _temporal(fact, statement, result)

    _framework(fact, result)
    concept = _mapping(fact, statement, result)
    amount_value = fact.get("reported_amount")
    amount = _decimal(amount_value)
    if amount_value is None or amount_value == "":
        _need(result, "reported_amount")
    elif amount is None:
        _error(result, "invalid_decimal", "reported_amount")
    currency = _string(fact, "currency_code", result, 64)
    if currency is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", currency):
        _error(result, "invalid_currency_metadata", "currency_code")
    unit = _string(fact, "unit", result, 64)
    if unit is not None and unit != "currency":
        _error(result, "unsupported_unit", "unit")
    _scale(fact, result)
    _source(fact, result)
    _sign(fact, amount, concept, result)

    for field in ("notes", "source_provenance"):
        value = fact.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > MAX_TEXT):
            _error(result, "invalid_optional_metadata", field)
    severities = {item["severity"] for item in result["issues"]}
    if "error" in severities:
        result["status"] = "invalid_input"
    elif "confirmation_required" in severities:
        result["status"] = "needs_user_confirmation"
    return result, fact


def _context(fact):
    if (fact.get("mapping_status") != "user_confirmed"
            or fact.get("framework_metadata_status") not in {"user_declared", "unknown"}):
        return None
    statement = fact.get("statement_type")
    if statement in {"income_statement", "cash_flow_statement"}:
        temporal = (fact.get("period_start"), fact.get("period_end"))
    elif statement == "balance_sheet":
        temporal = (fact.get("reporting_date"),)
    else:
        return None
    entity, boundary = fact.get("entity_id"), fact.get("reporting_boundary")
    currency, unit = fact.get("currency_code"), fact.get("unit")
    scale, concept = fact.get("scale_multiplier"), fact.get("canonical_concept")
    required = (entity, boundary, statement, currency, unit, scale, concept, *temporal)
    if any(not isinstance(value, str) or not value for value in required):
        return None
    return (entity, boundary, statement, *temporal,
            fact.get("accounting_framework"), fact.get("framework_metadata_status"),
            fact.get("framework_version"), currency, unit, scale, concept)


def validate_package(data):
    report = _report()
    if not isinstance(data, dict):
        _package_issue(report, "invalid_root_type", "Package root must be a JSON object.")
        return report
    if data.get("schema_version") != SCHEMA_VERSION:
        _package_issue(report, "unsupported_schema_version",
                       "Expected schema_version financial-facts.v1.")
    if any(key not in {"schema_version", "facts"} for key in data):
        _package_issue(report, "unknown_root_field", "Unknown package property ignored.",
                       "warning")
    facts = data.get("facts")
    if not isinstance(facts, list):
        _package_issue(report, "invalid_facts_array", "facts must be an array.")
        return report
    report["input_summary"]["fact_count"] = len(facts)
    if not facts:
        _package_issue(report, "empty_facts", "At least one fact is required.")
        return report
    if len(facts) > MAX_FACTS:
        _package_issue(report, "fact_limit_exceeded", f"Package exceeds {MAX_FACTS} facts.")
        report["input_summary"]["invalid_fact_count"] = len(facts)
        return report

    duplicates = {
        value for value, count in Counter(
            fact.get("fact_id") for fact in facts
            if isinstance(fact, dict) and isinstance(fact.get("fact_id"), str)
            and fact["fact_id"].strip()
        ).items() if count > 1
    }
    pairs = [_validate_fact(fact, duplicates) for fact in facts]
    contexts = {}
    for index, (result, fact) in enumerate(pairs):
        if fact is not None and result["status"] != "invalid_input":
            key = _context(fact)
            if key is not None:
                contexts.setdefault(key, []).append(index)
    results = [pair[0] for pair in pairs]
    for indexes in contexts.values():
        if len(indexes) > 1:
            for index in indexes:
                result = results[index]
                _add(result, "duplicate_canonical_context", "confirmation_required",
                     "canonical_concept",
                     "Duplicate canonical context; reconcile facts.")
                result["status"] = "needs_user_confirmation"
    summary = report["input_summary"]
    summary["valid_fact_count"], summary["needs_confirmation_count"], summary["invalid_fact_count"] = (
        sum(r["status"] == "valid" for r in results),
        sum(r["status"] == "needs_user_confirmation" for r in results),
        sum(r["status"] == "invalid_input" for r in results),
    )
    report["fact_results"] = results
    if summary["invalid_fact_count"] or any(
        item["severity"] == "error" for item in report["package_issues"]
    ):
        report["validation_status"] = "invalid"
    elif summary["needs_confirmation_count"]:
        report["validation_status"] = "needs_user_confirmation"
    elif any(item["severity"] == "warning" for item in report["package_issues"]) or any(
        item["severity"] == "warning" for result in results for item in result["issues"]
    ):
        report["validation_status"] = "valid_with_warnings"
    else:
        report["validation_status"] = "valid"
    return report


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise DuplicateKeyError()
        value[key] = item
    return value


def _reject_constant(_value):
    raise NonStandardConstantError()


def _input_error(code, message):
    report = _report()
    _package_issue(report, code, message)
    return report


def validate_file(path):
    source = Path(path)
    too_large = f"Input exceeds {MAX_FILE_BYTES} bytes."
    try:
        if not source.is_file():
            return _input_error("input_unreadable", "Input is not a readable regular file.")
        if source.stat().st_size > MAX_FILE_BYTES:
            return _input_error("input_too_large", too_large)
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return _input_error("input_too_large", too_large)
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return _input_error("input_unreadable", "Input could not be read as UTF-8 JSON.")
    try:
        data = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except DuplicateKeyError:
        return _input_error("duplicate_json_key", "JSON object contains a duplicate key.")
    except NonStandardConstantError:
        return _input_error("nonstandard_json_constant", "JSON contains a non-standard number.")
    except (RecursionError, ValueError):
        return _input_error("malformed_json", "Input is not valid JSON.")
    return validate_package(data)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a financial-facts.v1 JSON package; no ratios are calculated."
    )
    parser.add_argument("json_file", help="Path to a financial-facts.v1 JSON package")
    args = parser.parse_args(argv)
    report = validate_file(args.json_file)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    if any(item["code"] == "input_unreadable" for item in report["package_issues"]):
        return 5
    if report["validation_status"] in {"valid", "valid_with_warnings"}:
        return 0
    if report["validation_status"] == "needs_user_confirmation":
        return 3
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
