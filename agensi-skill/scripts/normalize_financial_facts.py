#!/usr/bin/env python3
"""Prepare confirmed financial facts without calculating ratios."""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date, datetime
from decimal import (
    Context,
    Decimal,
    DecimalException,
    Inexact,
    Overflow,
    ROUND_HALF_EVEN,
    Underflow,
    localcontext,
)
from pathlib import Path

INPUT_SCHEMA = "financial-facts.v1"
OUTPUT_SCHEMA = "financial-facts-prepared.v1"
STATUS = "preparation_status"
INVALID = "invalid_input"
NEEDS_CONFIRMATION = "needs_user_confirmation"
CANONICAL = "canonical_concept"
FRAMEWORK = "accounting_framework"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_FACTS = 100_000
MAX_TEXT = 2_048
MAX_AMOUNT_TEXT = 128
MAX_DERIVED_TEXT = 256
STATEMENTS = set("income_statement balance_sheet cash_flow_statement".split())
FLOW = set("revenue cost_of_goods_sold operating_income net_income".split())
BALANCE = set("current_assets current_liabilities total_liabilities total_assets".split())
CONCEPTS = FLOW | BALANCE
MAPPING = set("unmapped proposed user_confirmed rejected conflicting".split())
SIGN_TREATMENTS = set("preserve_reported_sign normalize_cogs_to_positive_expense_magnitude".split())
PRESERVE_SIGN = set("revenue current_assets current_liabilities total_liabilities total_assets".split())
FACT_FIELDS = frozenset({
    "fact_id", "entity_id", "reporting_boundary", "statement_type",
    "period_start", "period_end", "reporting_date", "accounting_framework",
    "framework_metadata_status", "framework_version", "original_account_label",
    "canonical_concept", "proposed_concept", "mapping_status",
    "mapping_confirmation", "reported_amount", "currency_code", "unit",
    "scale_multiplier", "scale_source", "scale_confirmation_reference",
    "sign_confirmation", "source_file_reference", "source_row_reference",
    "notes", "source_provenance",
})
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
DECIMAL_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
DECIMAL_CONTEXT.traps[Underflow] = True
DECIMAL_CONTEXT.traps[Inexact] = True


class DuplicateKeyError(ValueError):
    pass


class NonStandardConstantError(ValueError):
    pass


class JSONNumber:
    __slots__ = ("token",)

    def __init__(self, token):
        self.token = token


def _add(record, code, severity, field, target="issues"):
    record[target].append({"code": code, "severity": severity, "field": field})


def _need(record, field, code="missing_required_field"):
    _add(record, code, "confirmation_required", field)


def _error(record, code, field):
    _add(record, code, "error", field)


def _clear_amounts(record):
    record.update(normalized_amount=None, calculation_amount=None, sign_normalization=None)


def _text(record, field, result, *, limit=MAX_TEXT):
    value = record.get(field)
    if value is None or isinstance(value, str) and not value.strip():
        _need(result, field)
        return None
    if not isinstance(value, str):
        _error(result, "invalid_field_type", field)
        return None
    if len(value) > limit or value != value.strip() or any(
        ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value
    ):
        _error(result, "invalid_text", field)
        return None
    return value


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 128 or value[10:11] != "T":
        return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        return True
    except ValueError:
        return False


def _decimal(value, field, record, limit=MAX_AMOUNT_TEXT, missing_code="missing_required_field"):
    if value is None or value == "":
        _need(record, field, missing_code)
        return None
    if not isinstance(value, str) or len(value) > limit or not DECIMAL.fullmatch(value):
        _error(record, "invalid_decimal", field)
        return None
    try:
        parsed = Decimal(value)
    except (DecimalException, ValueError):
        parsed = None
    if parsed is None or not parsed.is_finite():
        _error(record, "invalid_decimal", field)
        return None
    return parsed


def _date_field(fact, field, result):
    value = fact.get(field)
    if value is None or value == "":
        _need(result, field, "missing_temporal_field")
        return None
    if not isinstance(value, str):
        _error(result, "invalid_date", field)
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    _error(result, "invalid_date", field)
    return None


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


def _confirmation(value, fields, result, field):
    if not isinstance(value, dict):
        _error(result, "invalid_confirmation", field)
        return None
    numeric_field = _number_path(value, field)
    if numeric_field is not None:
        _error(result, "invalid_confirmation", numeric_field)
        return None
    for key in sorted(fields - {"confirmed_at"}):
        item = value.get(key)
        if not isinstance(item, str) or not item.strip() or len(item) > MAX_TEXT:
            _error(result, "invalid_confirmation", f"{field}.{key}")
    if not _timestamp(value.get("confirmed_at")):
        _error(result, "invalid_confirmation_timestamp", f"{field}.confirmed_at")
    return value


def _framework(fact, result):
    status = fact.get("framework_metadata_status")
    if status is None:
        _need(result, "framework_metadata_status")
        return
    if not isinstance(status, str) or status not in {"user_declared", "unknown"}:
        _error(result, "invalid_framework_status", "framework_metadata_status")
        return
    if status == "unknown":
        if any(field not in fact or fact[field] is not None
               for field in (FRAMEWORK, "framework_version")):
            _error(result, "framework_metadata_invalid", FRAMEWORK)
        return
    framework, version = fact.get(FRAMEWORK), fact.get("framework_version")
    if not isinstance(framework, str) or not framework.strip():
        _error(result, "framework_metadata_invalid", FRAMEWORK)
    elif len(framework) > MAX_TEXT or framework != framework.strip():
        _error(result, "invalid_text", FRAMEWORK)
    if version is not None and (
        not isinstance(version, str) or not version.strip()
        or len(version) > MAX_TEXT or version != version.strip()
    ):
        _error(result, "invalid_framework_version", "framework_version")


def _mapping(fact, statement, result):
    status = fact.get("mapping_status")
    if status is None:
        _need(result, "mapping_status")
        return False, None
    if not isinstance(status, str) or status not in MAPPING:
        _error(result, "invalid_mapping_status", "mapping_status")
        return False, None
    canonical, proposed = fact.get(CANONICAL), fact.get("proposed_concept")
    allowed = FLOW if statement == "income_statement" else (
        BALANCE if statement == "balance_sheet" else set()
    )
    for field, value in ((CANONICAL, canonical), ("proposed_concept", proposed)):
        if value is not None and (not isinstance(value, str) or value not in CONCEPTS):
            _error(result, "unsupported_concept", field)
        elif value is not None and value not in allowed:
            _error(result, "concept_statement_mismatch", field)
    confirmation = fact.get("mapping_confirmation")
    if status == "user_confirmed":
        mapped = isinstance(canonical, str) and canonical in CONCEPTS
        if not mapped:
            _error(result, "confirmed_mapping_missing_concept", CANONICAL)
            return False, canonical
        if confirmation is None:
            _error(result, "mapping_confirmation_missing", "mapping_confirmation")
        else:
            _confirmation(confirmation, {"reference", "confirmed_at", "policy_version"},
                          result, "mapping_confirmation")
        return mapped, canonical
    if canonical is not None:
        _error(result, "unconfirmed_canonical_concept", CANONICAL)
    if confirmation is not None:
        _error(result, "unexpected_mapping_confirmation", "mapping_confirmation")
    if status == "proposed" and proposed is None:
        _need(result, "proposed_concept", "proposed_concept_missing")
    _need(result, "mapping_status", "mapping_not_confirmed")
    return False, proposed


def _scale(fact, result):
    multiplier = _decimal(
        fact.get("scale_multiplier"), "scale_multiplier", result,
        MAX_AMOUNT_TEXT, "scale_confirmation_missing",
    )
    if multiplier is not None and (multiplier.is_zero() or multiplier.is_signed()):
        _error(result, "invalid_scale_multiplier", "scale_multiplier")
        multiplier = None
    ready = all(isinstance(fact.get(field), str) and fact[field].strip() for field in (
        "scale_source", "scale_confirmation_reference"
    ))
    return multiplier if multiplier is not None and ready else None


def _sign(fact, amount, concept, mapped, result):
    value = fact.get("sign_confirmation")
    treatment = None
    if value is not None:
        value = _confirmation(
            value, {"reference", "confirmed_at", "policy_version", "treatment", "reason"},
            result, "sign_confirmation",
        )
        if value is not None:
            treatment = value.get("treatment")
            if not isinstance(treatment, str) or treatment not in SIGN_TREATMENTS:
                _error(result, "invalid_sign_treatment", "sign_confirmation.treatment")
            elif treatment == "normalize_cogs_to_positive_expense_magnitude" and concept != "cost_of_goods_sold":
                _need(result, "sign_confirmation.treatment", "sign_confirmation_treatment_mismatch")
    if not mapped or amount is None or amount.is_zero() or not amount.is_signed():
        return False
    required = (
        "normalize_cogs_to_positive_expense_magnitude"
        if concept == "cost_of_goods_sold"
        else "preserve_reported_sign" if concept in PRESERVE_SIGN else None
    )
    if required is None:
        return False
    if treatment != required:
        _need(result, "sign_confirmation", "sign_confirmation_required")
        return False
    return required == "normalize_cogs_to_positive_expense_magnitude"


def _safe_source(fact, result):
    value = fact.get("source_file_reference")
    path = value.replace("\\", "/") if isinstance(value, str) else ""
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
        _error(result, "invalid_source_reference", "source_file_reference")


def _canonical_text(value):
    if value.is_zero():
        return "0"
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
    size += sign
    if size > MAX_DERIVED_TEXT:
        raise OverflowError()
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _context(fact):
    if (fact.get("mapping_status") != "user_confirmed"
            or fact.get("framework_metadata_status") not in {"user_declared", "unknown"}):
        return
    statement = fact.get("statement_type")
    temporal = (
        ("period_start", "period_end") if statement in {"income_statement", "cash_flow_statement"}
        else ("reporting_date",) if statement == "balance_sheet" else ()
    )
    required = ("entity_id", "reporting_boundary", "currency_code", "unit",
                "scale_multiplier", CANONICAL, *temporal)
    if not temporal or any(not fact.get(key) for key in required):
        return
    fields = ("entity_id", "reporting_boundary", "statement_type", *temporal,
              FRAMEWORK, "framework_metadata_status", "framework_version",
              "currency_code", "unit", "scale_multiplier", CANONICAL)
    return tuple(fact.get(key) for key in fields)


def _fact(fact, duplicate_ids):
    if not isinstance(fact, dict):
        result = {
            "fact_id": None, "reported_amount": None,
            "normalized_amount": None, "sign_normalization": None,
            "calculation_amount": None, STATUS: INVALID, "issues": [],
        }
        _error(result, "invalid_fact_type", "")
        return result
    result = {
        field: None if _number_path(value, field) is not None else value
        for field, value in fact.items()
    }
    reported_amount = fact.get("reported_amount")
    if reported_amount is not None and not isinstance(reported_amount, str):
        reported_amount = None
    result.update({
        "reported_amount": reported_amount, "normalized_amount": None,
        "sign_normalization": None, "calculation_amount": None,
        STATUS: "prepared", "issues": [],
    })
    scale_multiplier = fact.get("scale_multiplier")
    if scale_multiplier is not None and not isinstance(scale_multiplier, str):
        result["scale_multiplier"] = None
    fact_id = fact.get("fact_id")
    if (not isinstance(fact_id, str) or not fact_id.strip() or len(fact_id) > 256
            or fact_id != fact_id.strip() or any(
                ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in fact_id
            )):
        _error(result, "invalid_fact_id", "fact_id")
    elif fact_id in duplicate_ids:
        _error(result, "duplicate_fact_id", "fact_id")
    for field, limit in (
        ("entity_id", MAX_TEXT), ("reporting_boundary", MAX_TEXT),
        ("original_account_label", MAX_TEXT), ("currency_code", 64), ("unit", 64),
        ("scale_source", MAX_TEXT), ("scale_confirmation_reference", MAX_TEXT),
        ("source_file_reference", MAX_TEXT), ("source_row_reference", MAX_TEXT),
    ):
        _text(fact, field, result, limit=limit)
    for field in ("notes", "source_provenance"):
        value = fact.get(field)
        if value is not None and (
            not isinstance(value, str) or len(value) > MAX_TEXT
        ):
            _error(result, "invalid_optional_metadata", field)
    statement = fact.get("statement_type")
    if isinstance(statement, str) and statement in STATEMENTS:
        _temporal(fact, statement, result)
    elif statement is None:
        _need(result, "statement_type")
    else:
        _error(result, "invalid_statement_type", "statement_type")

    _framework(fact, result)
    mapped, concept = _mapping(fact, statement, result)
    amount = _decimal(fact.get("reported_amount"), "reported_amount", result)
    currency = fact.get("currency_code")
    if isinstance(currency, str) and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", currency
    ):
        _error(result, "invalid_currency_metadata", "currency_code")
    unit = fact.get("unit")
    if unit is not None and unit != "currency":
        _error(result, "unsupported_unit", "unit")
    multiplier = _scale(fact, result)
    _safe_source(fact, result)
    sign_action = _sign(fact, amount, concept, mapped, result)

    issues = result["issues"]
    has_error = any(issue["severity"] == "error" for issue in issues)
    needs_confirmation = any(
        issue["severity"] == "confirmation_required" for issue in issues
    )
    if not has_error and amount is not None and multiplier is not None:
        try:
            with localcontext(DECIMAL_CONTEXT) as context:
                normalized = context.multiply(amount, multiplier)
                normalized_text = _canonical_text(normalized)
                result["normalized_amount"] = normalized_text
                if not needs_confirmation:
                    calculation = (
                        context.multiply(normalized, Decimal("-1"))
                        if sign_action else normalized
                    )
                    result["calculation_amount"] = _canonical_text(calculation)
                    if sign_action:
                        confirmation = fact["sign_confirmation"]
                        result["sign_normalization"] = {
                            "factor": "-1",
                            "confirmation_reference": confirmation["reference"],
                        }
        except OverflowError:
            has_error = True
            _error(result, "derived_amount_too_large", "normalized_amount")
        except (Underflow, Overflow):
            has_error = True
            _error(result, "decimal_arithmetic_error", "reported_amount")
        except Inexact:
            has_error = True
            _error(result, "decimal_precision_exceeded", "normalized_amount")
        except DecimalException:
            has_error = True
            _error(result, "decimal_arithmetic_error", "reported_amount")

    if has_error:
        result[STATUS] = INVALID
        _clear_amounts(result)
    elif needs_confirmation:
        result[STATUS] = NEEDS_CONFIRMATION
        result.update(calculation_amount=None, sign_normalization=None)
    return result


def _report():
    return {
        "schema_version": OUTPUT_SCHEMA,
        "input_schema_version": INPUT_SCHEMA,
        STATUS: INVALID,
        "facts": [],
        "package_issues": [],
    }


def _serialize(report):
    return json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _package_issue(report, code, severity="error", field=""):
    _add(report, code, severity, field, "package_issues")


def _limited(report):
    output = _serialize(report)
    if len(output) <= MAX_OUTPUT_BYTES:
        return report
    fallback = _report()
    _package_issue(fallback, "output_too_large")
    return fallback


def prepare_package(data):
    report = _report()
    if not isinstance(data, dict):
        _package_issue(report, "invalid_root_type")
        return report
    if data.get("schema_version") != INPUT_SCHEMA:
        _package_issue(report, "unsupported_schema_version")
        return report
    if any(key not in {"schema_version", "facts"} for key in data):
        _package_issue(report, "unknown_root_field", "warning")
    facts = data.get("facts")
    if not isinstance(facts, list):
        _package_issue(report, "invalid_facts_array")
        return report
    unsupported_number_field = _unsupported_fact_number_field(facts)
    if unsupported_number_field is not None:
        _package_issue(
            report, "unsupported_fact_json_number", field=unsupported_number_field
        )
        return report
    if not facts:
        _package_issue(report, "empty_facts")
        return report
    if len(facts) > MAX_FACTS:
        _package_issue(report, "fact_limit_exceeded")
        return report

    counts = Counter(
        fact["fact_id"] for fact in facts
        if isinstance(fact, dict) and isinstance(fact.get("fact_id"), str)
        and fact["fact_id"].strip()
    )
    duplicates = {value for value, count in counts.items() if count > 1}
    prepared = []
    context_keys = []
    contexts = Counter()
    for fact in facts:
        output = _fact(fact, duplicates)
        key = (
            _context(fact) if isinstance(fact, dict)
            and output[STATUS] != INVALID else None
        )
        prepared.append(output)
        context_keys.append(key)
        if key is not None:
            contexts[key] += 1
    for key, output in zip(context_keys, prepared):
        if key is not None and contexts[key] > 1:
            _need(output, CANONICAL, "duplicate_canonical_context")
            output.update({
                STATUS: NEEDS_CONFIRMATION,
                "calculation_amount": None,
                "sign_normalization": None,
            })

    report["facts"] = prepared
    statuses = {fact[STATUS] for fact in prepared}
    severities = {issue["severity"] for issue in report["package_issues"]}
    if INVALID in statuses or "error" in severities:
        report[STATUS] = INVALID
    elif NEEDS_CONFIRMATION in statuses:
        report[STATUS] = NEEDS_CONFIRMATION
    elif "warning" in severities:
        report[STATUS] = "prepared_with_warnings"
    else:
        report[STATUS] = "prepared"
    return _limited(report)


def _constant(_value):
    raise NonStandardConstantError()


def _number_path(value, path):
    pending = [(value, path)]
    while pending:
        current, current_path = pending.pop()
        if isinstance(current, JSONNumber) or type(current) in {int, float}:
            return current_path
        if isinstance(current, dict):
            pending.extend(
                (item, f"{current_path}.{key}") for key, item in current.items()
            )
        elif isinstance(current, list):
            pending.extend(
                (item, f"{current_path}[{index}]")
                for index, item in enumerate(current)
            )
    return None


def _unsupported_fact_number_field(facts):
    for index, fact in enumerate(facts):
        if not isinstance(fact, dict):
            continue
        for field, value in fact.items():
            if field in FACT_FIELDS:
                continue
            path = _number_path(value, f"facts[{index}].{field}")
            if path is not None:
                return path
    return None


def _json_number(token):
    return JSONNumber(token)


def _input_error(code):
    report = _report()
    _package_issue(report, code)
    return report


def prepare_file(path):
    source = Path(path)
    try:
        if not source.is_file():
            return _input_error("input_unreadable")
        if source.stat().st_size > MAX_FILE_BYTES:
            return _input_error("input_too_large")
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return _input_error("input_too_large")
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return _input_error("input_unreadable")
    try:
        data = json.loads(
            text, object_pairs_hook=_unique_object, parse_constant=_constant,
            parse_int=_json_number, parse_float=_json_number,
        )
    except DuplicateKeyError:
        return _input_error("duplicate_json_key")
    except NonStandardConstantError:
        return _input_error("nonstandard_json_constant")
    except (RecursionError, ValueError):
        return _input_error("malformed_json")
    return prepare_package(data)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError()
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Normalize a financial-facts.v1 package; no ratios are calculated."
    )
    parser.add_argument("json_file", help="Path to a financial-facts.v1 JSON package")
    args = parser.parse_args(argv)
    report = prepare_file(args.json_file)
    sys.stdout.write(_serialize(report) + "\n")
    if any(issue["code"] == "input_unreadable" for issue in report["package_issues"]):
        return 5
    if report[STATUS] in {"prepared", "prepared_with_warnings"}:
        return 0
    if report[STATUS] == NEEDS_CONFIRMATION:
        return 3
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
