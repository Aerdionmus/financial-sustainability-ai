#!/usr/bin/env python3
"""Calculate deterministic event counts, decline rate, and optional durations."""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from decimal import (
    Context,
    Decimal,
    DecimalException,
    ROUND_HALF_EVEN,
    localcontext,
)
from pathlib import Path

INPUT_SCHEMA = "operational-events.v1"
OUTPUT_SCHEMA = "operational-metrics.v2"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_EVENTS = 100_000
MAX_TEXT = 2_048
MAX_DECIMAL_TEXT = 128
MAX_RESULT_TEXT = 256
STATUSES = ("approved", "declined", "pending", "reversed", "void", "unknown")
EXCLUDED_STATUSES = ("pending", "reversed", "void", "unknown")
DECIMAL_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z"
)
TIMESTAMP_PATTERN = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
    r"(?:[Zz]|[+-]\d{2}:\d{2})\Z"
)
CURRENCY_PATTERN = re.compile(r"[A-Z]{3}\Z")
DECIMAL_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)
ROOT_REQUIRED = {
    "schema_version", "entity_id", "event_type_mappings", "status_mappings", "events",
}
ROOT_ALLOWED = ROOT_REQUIRED | {"duration_semantics"}
EVENT_REQUIRED = {
    "entity_id", "event_id", "event_timestamp", "source_event_type", "event_type",
    "source_status", "status", "source_reference",
}
EVENT_OPTIONAL = {
    "quantity", "quantity_unit", "amount", "currency", "duration_seconds",
}
MAPPING_FIELDS = {
    "source_value", "canonical_value", "mapping_status", "confirmation_reference",
}
DURATION_FIELDS = {
    "mapping_status", "start_semantics", "end_semantics", "timezone_treatment",
    "confirmation_reference",
}
MAPPING_STATUSES = {"user_confirmed", "unconfirmed"}
RATE_RELEVANT_FIELDS = {
    "", "entity_id", "event_id", "event_timestamp", "source_event_type",
    "event_type", "source_status", "status", "source_reference",
}
DURATION_RELEVANT_FIELDS = {
    "", "entity_id", "event_id", "duration_seconds", "source_reference",
}


def _text(value, limit=MAX_TEXT):
    return (
        isinstance(value, str) and bool(value.strip()) and value == value.strip()
        and len(value) <= limit
        and not any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
    )


def _decimal(value, *, limit=MAX_DECIMAL_TEXT):
    if not isinstance(value, str) or len(value) > limit or not DECIMAL_PATTERN.fullmatch(value):
        return None
    try:
        parsed = Decimal(value)
    except (DecimalException, ValueError):
        return None
    return parsed if parsed.is_finite() else None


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


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 128 or not TIMESTAMP_PATTERN.fullmatch(value):
        return False
    if value.endswith("-00:00"):
        return False
    try:
        parsed = datetime.fromisoformat(
            value[:-1] + "+00:00" if value[-1:].casefold() == "z" else value
        )
        return parsed.tzinfo is not None and parsed.utcoffset() is not None
    except ValueError:
        return False


def _mapping_table(value, field):
    if not isinstance(value, list):
        return None, "Mapping table must be an array."
    table = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != MAPPING_FIELDS:
            return None, "Mapping table entry has an invalid structure."
        source = item.get("source_value")
        canonical = item.get("canonical_value")
        state = item.get("mapping_status")
        reference = item.get("confirmation_reference")
        if (
            not _text(source) or not _text(canonical)
            or not isinstance(state, str) or state not in MAPPING_STATUSES
            or reference is not None and not _text(reference)
            or state == "user_confirmed" and not _text(reference)
            or field == "status" and canonical not in STATUSES
        ):
            return None, "Mapping table entry contains invalid metadata."
        if source in table:
            return None, "Mapping table contains a duplicate source value."
        table[source] = item
    return table, None


def _duration_semantics(value):
    if value is None:
        return "unconfirmed", None
    if not isinstance(value, dict) or set(value) != DURATION_FIELDS:
        return "invalid", "Duration-semantics metadata has an invalid structure."
    state = value.get("mapping_status")
    if not isinstance(state, str) or state not in MAPPING_STATUSES:
        return "invalid", "Duration-semantics confirmation status is invalid."
    for field in ("start_semantics", "end_semantics", "timezone_treatment"):
        if value.get(field) is not None and not _text(value.get(field)):
            return "invalid", "Duration-semantics text is invalid."
    reference = value.get("confirmation_reference")
    if reference is not None and not _text(reference):
        return "invalid", "Duration-semantics reference is invalid."
    if state == "user_confirmed" and not all(
        _text(value.get(field))
        for field in ("start_semantics", "end_semantics", "timezone_treatment")
    ):
        return "invalid", "Confirmed duration semantics are incomplete."
    if state == "user_confirmed" and not _text(reference):
        return "invalid", "Confirmed duration semantics lack a reference."
    return state, None


def _mapping_definitions(table, mapping_type):
    definitions = []
    identifiers = {}
    for index, source in enumerate(sorted(table), 1):
        mapping = table[source]
        mapping_id = f"{mapping_type}-{index}"
        identifiers[source] = mapping_id
        definitions.append({
            "mapping_id": mapping_id,
            "source_value": source,
            "canonical_value": mapping["canonical_value"],
            "mapping_status": mapping["mapping_status"],
            "confirmation_reference": mapping["confirmation_reference"],
        })
    return definitions, identifiers


def _provenance_entry(
    record,
    row,
    mapping_ids=None,
    *,
    record_status="excluded",
    reason=None,
    errors=None,
    unresolved=None,
    metric_eligibility=None,
):
    event_id = record.get("event_id")
    event_id = event_id if _text(event_id, 256) else None
    source = record.get("source_reference")
    source = source if _text(source) else None
    timestamp = record.get("event_timestamp")
    timestamp = timestamp if isinstance(timestamp, str) and len(timestamp) <= 128 else None
    event_type = record.get("event_type")
    event_type = event_type if _text(event_type) else None
    status = record.get("status")
    status = status if status in STATUSES else None
    return {
        "provenance_id": f"r{row}",
        "input_row": row,
        "event_id": event_id,
        "source_reference": source,
        "event_timestamp": timestamp,
        "event_type": event_type,
        "status": status,
        "mapping_ids": dict(sorted((mapping_ids or {}).items())),
        "record_status": record_status,
        "metric_eligibility": metric_eligibility or {
            "decline_rate": False,
            "duration_summary": False,
        },
        "exclusion_reason": reason,
        "validation_issues": errors or [],
        "unconfirmed_mappings": unresolved or [],
    }


def _empty_decline(status="not_calculated", code="no_events", message="No valid events are available."):
    return {
        "calculation_status": status,
        "value": None,
        "display_value": None,
        "numerator_count": 0,
        "denominator_count": 0,
        "numerator_status": "declined",
        "denominator_statuses": ["approved", "declined"],
        "excluded_statuses": list(EXCLUDED_STATUSES),
        "formula": "declined_events / (approved_events + declined_events) * 100",
        "display_unit": "%",
        "provenance_ids": [],
        "excluded_provenance_ids": [],
        "reason": {"code": code, "message": message},
    }


def _empty_report(
    entity_id=None,
    row_count=0,
    status="invalid_input",
    code="invalid_input",
    message="Input package is invalid.",
    events=None,
    mapping_definitions=None,
    mapping_ids=None,
):
    mapping_ids = mapping_ids or {"event_type": {}, "status": {}}
    records = []
    for index, supplied_record in enumerate(events or (), 1):
        record = supplied_record if isinstance(supplied_record, dict) else {}
        resolved_ids = {}
        for field, source_field in (
            ("event_type", "source_event_type"),
            ("status", "source_status"),
        ):
            source = record.get(source_field)
            if _text(source) and source in mapping_ids[field]:
                resolved_ids[field] = mapping_ids[field][source]
        records.append(_provenance_entry(
            record,
            index,
            resolved_ids,
            record_status="excluded",
            reason=code,
            errors=[{"code": code, "field": ""}],
        ))
    return {
        "schema_version": OUTPUT_SCHEMA,
        "analysis_status": status,
        "entity_context": {"entity_id": entity_id},
        "input_row_count": row_count,
        "accepted_unique_event_count": 0,
        "excluded_record_count": row_count,
        "missing_event_id_count": 0,
        "duplicate_event_id_group_count": 0,
        "duplicate_event_id_affected_row_count": 0,
        "other_invalid_record_count": row_count,
        "unconfirmed_mapping_record_count": 0,
        "status_counts_scope": "decline_rate_eligible",
        "status_counts": {
            key: {"count": 0, "provenance_ids": []}
            for key in STATUSES
        },
        "decline_rate": _empty_decline("invalid_input", code, message),
        "duration_summary": {
            "calculation_status": "invalid_input",
            "valid_duration_record_count": None,
            "missing_duration_record_count": None,
            "minimum_seconds": None,
            "median_seconds": None,
            "p95_seconds": None,
            "maximum_seconds": None,
            "percentile_method": "nearest_rank",
            "provenance_ids": [],
            "excluded_provenance_ids": [],
            "missing_duration_provenance_ids": [],
            "semantics_confirmation": None,
            "reason": {"code": code, "message": message},
        },
        "data_quality": {
            "missing_event_ids": [],
            "duplicate_event_ids": [],
            "invalid_records": [{"provenance_id": item["provenance_id"]} for item in records],
            "unconfirmed_mappings": [],
            "package_errors": [{"code": code, "message": message}],
        },
        "mapping_definitions": mapping_definitions or {"event_type": [], "status": []},
        "provenance_registry": records,
        "limitations": [
            "Results describe only the supplied records and may not represent complete business coverage.",
            "Event counts are not monetary value, quantity, or business transaction volume.",
            "Amounts and quantities are validated but never aggregated.",
        ],
    }


def _event_errors(
    record,
    entity_id,
    event_type_table,
    status_table,
    event_type_ids,
    status_ids,
):
    errors = []
    unresolved = []

    def invalid(code, field):
        errors.append({"code": code, "field": field})

    if set(record) - EVENT_REQUIRED - EVENT_OPTIONAL:
        invalid("unexpected_event_field", "")
    if EVENT_REQUIRED - set(record):
        for field in sorted(EVENT_REQUIRED - set(record)):
            if field not in {"event_id", "source_event_type", "source_status"}:
                invalid("missing_required_field", field)

    if record.get("event_id") is not None and record.get("event_id") != "":
        if not _text(record.get("event_id"), 256):
            invalid("invalid_event_id", "event_id")
    if not _text(record.get("entity_id")):
        invalid("missing_or_invalid_entity_id", "entity_id")
    elif record.get("entity_id") != entity_id:
        invalid("mixed_entity", "entity_id")
    if not _timestamp(record.get("event_timestamp")):
        invalid("invalid_timestamp", "event_timestamp")
    if not _text(record.get("event_type")):
        invalid("invalid_event_type", "event_type")
    if record.get("status") not in STATUSES:
        invalid("invalid_status", "status")
    if not _text(record.get("source_reference")):
        invalid("missing_or_invalid_source_reference", "source_reference")

    mapping_ids = {}
    for source_field, canonical_field, table, identifiers, name in (
        ("source_event_type", "event_type", event_type_table, event_type_ids, "event_type"),
        ("source_status", "status", status_table, status_ids, "status"),
    ):
        source = record.get(source_field)
        canonical = record.get(canonical_field)
        if source is None or source == "":
            unresolved.append({
                "field": name,
                "code": f"{name}_mapping_unconfirmed",
            })
            continue
        if not _text(source):
            invalid("invalid_mapping_source_value", source_field)
            continue
        mapping = table.get(source)
        if mapping is None:
            unresolved.append({
                "field": name,
                "source_value": source,
                "code": f"{name}_mapping_unconfirmed",
            })
            continue
        mapping_ids[name] = identifiers[source]
        if mapping["canonical_value"] != canonical:
            invalid("mapping_canonical_value_mismatch", canonical_field)
        if mapping["mapping_status"] != "user_confirmed":
            unresolved.append({
                "field": name,
                "source_value": source,
                "code": f"{name}_mapping_unconfirmed",
            })

    quantity = record.get("quantity")
    if quantity is not None and _decimal(quantity) is None:
        invalid("invalid_quantity", "quantity")
    if quantity is not None and not _text(record.get("quantity_unit")):
        invalid("missing_quantity_unit", "quantity_unit")
    elif record.get("quantity_unit") is not None and not _text(record.get("quantity_unit")):
        invalid("invalid_quantity_unit", "quantity_unit")

    amount = record.get("amount")
    if amount is not None and _decimal(amount) is None:
        invalid("invalid_amount", "amount")
    currency = record.get("currency")
    if amount is not None and not _text(currency, 3):
        invalid("missing_currency", "currency")
    elif currency is not None and (
        not _text(currency, 3) or not CURRENCY_PATTERN.fullmatch(currency)
    ):
        invalid("invalid_currency", "currency")

    duration = record.get("duration_seconds")
    if duration is not None:
        parsed_duration = _decimal(duration)
        if parsed_duration is None:
            invalid("invalid_duration", "duration_seconds")
        elif parsed_duration.is_signed() and not parsed_duration.is_zero():
            invalid("negative_duration", "duration_seconds")
    return errors, unresolved, mapping_ids


def _record_is_missing_id(record):
    value = record.get("event_id")
    return value is None or isinstance(value, str) and not value.strip()


def _valid_event_id(record):
    value = record.get("event_id")
    return _text(value, 256)


def _duration_result(
    eligible,
    semantics_state,
    semantics,
    semantics_error=None,
    excluded_provenance_ids=None,
):
    durations = []
    missing = 0
    provenance_ids = []
    missing_provenance_ids = []
    for item in eligible:
        value = item["record"].get("duration_seconds")
        if value is None:
            missing += 1
            missing_provenance_ids.append(item["provenance_id"])
        else:
            parsed = _decimal(value)
            if parsed is not None and (not parsed.is_signed() or parsed.is_zero()):
                durations.append(parsed)
                provenance_ids.append(item["provenance_id"])
    result = {
        "calculation_status": "not_calculated",
        "valid_duration_record_count": len(durations),
        "missing_duration_record_count": missing,
        "minimum_seconds": None,
        "median_seconds": None,
        "p95_seconds": None,
        "maximum_seconds": None,
        "percentile_method": "nearest_rank",
        "provenance_ids": provenance_ids,
        "excluded_provenance_ids": excluded_provenance_ids or [],
        "missing_duration_provenance_ids": missing_provenance_ids,
        "semantics_confirmation": (
            {
                field: semantics.get(field)
                for field in sorted(DURATION_FIELDS)
            }
            if isinstance(semantics, dict) else None
        ),
        "reason": {
            "code": "duration_semantics_unconfirmed",
            "message": "Duration start/end semantics and timezone treatment are not confirmed.",
        },
    }
    if semantics_state == "invalid":
        result.update(
            calculation_status="invalid_input",
            reason={
                "code": "invalid_duration_semantics",
                "message": semantics_error or "Duration-semantics metadata is invalid.",
            },
        )
        return result
    if semantics_state != "user_confirmed":
        return result
    if not durations:
        result.update(
            calculation_status="insufficient_data",
            reason={"code": "missing_duration_data", "message": "No valid duration values are supplied."},
        )
        return result

    ordered = sorted(durations)
    middle = len(ordered) // 2
    try:
        if len(ordered) % 2:
            median = ordered[middle]
        else:
            with localcontext(DECIMAL_CONTEXT) as context:
                median = context.divide(
                    context.add(ordered[middle - 1], ordered[middle]), Decimal(2)
                )
        rank = (95 * len(ordered) + 99) // 100
        is_partial = bool(excluded_provenance_ids)
        result.update(
            calculation_status="partial" if is_partial else "calculated",
            minimum_seconds=_plain(ordered[0]),
            median_seconds=_plain(median),
            p95_seconds=_plain(ordered[rank - 1]),
            maximum_seconds=_plain(ordered[-1]),
            reason=(
                {
                    "code": "excluded_input_records",
                    "message": "Some records that could contribute to duration were excluded.",
                }
                if is_partial else None
            ),
        )
    except (DecimalException, OverflowError, ValueError):
        result.update(
            calculation_status="invalid_input",
            minimum_seconds=None,
            median_seconds=None,
            p95_seconds=None,
            maximum_seconds=None,
            reason={"code": "invalid_duration_result", "message": "Duration summary exceeds safe decimal bounds."},
        )
    return result


def _decline_rate(
    eligible,
    unresolved_status,
    unresolved_any,
    excluded_provenance_ids=None,
):
    approved = [item for item in eligible if item["record"]["status"] == "approved"]
    declined = [item for item in eligible if item["record"]["status"] == "declined"]
    denominator = len(approved) + len(declined)
    result = _empty_decline()
    result.update(
        numerator_count=len(declined),
        denominator_count=denominator,
        provenance_ids=[
            item["provenance_id"] for item in approved + declined
        ],
        excluded_provenance_ids=excluded_provenance_ids or [],
        reason=None,
    )
    if unresolved_status:
        result.update(
            calculation_status="needs_user_confirmation",
            reason={
                "code": "status_mapping_unconfirmed",
                "message": "A source status mapping is unconfirmed; decline rate is unavailable.",
            },
        )
        return result
    if unresolved_any:
        result.update(
            calculation_status="needs_user_confirmation",
            reason={
                "code": "mapping_unconfirmed",
                "message": "An event mapping is unconfirmed; decline rate is unavailable.",
            },
        )
        return result
    if denominator == 0:
        result.update(
            calculation_status="not_calculated",
            reason={
                "code": "zero_denominator",
                "message": "No approved or declined valid unique events are available.",
            },
        )
        return result
    try:
        with localcontext(DECIMAL_CONTEXT) as context:
            value = context.multiply(
                context.divide(Decimal(len(declined)), Decimal(denominator)),
                Decimal(100),
            )
            display = format(context.quantize(value, Decimal("0.01")), "f")
        is_partial = bool(excluded_provenance_ids)
        result.update(
            calculation_status="partial" if is_partial else "calculated",
            value=_plain(value),
            display_value=display,
            reason=(
                {
                    "code": "excluded_input_records",
                    "message": "Some records that could contribute to decline rate were excluded.",
                }
                if is_partial else None
            ),
        )
    except (DecimalException, OverflowError, ValueError):
        result.update(
            calculation_status="invalid_input",
            reason={"code": "invalid_decline_rate", "message": "Decline rate exceeds safe decimal bounds."},
        )
    return result


def _has_relevant_errors(item, relevant_fields):
    return any(issue["field"] in relevant_fields for issue in item["errors"])


def _could_affect_decline_rate(item, status_table):
    record = item["record"]
    source_status = record.get("source_status")
    mapped = status_table.get(source_status) if _text(source_status) else None
    mapped_status = mapped.get("canonical_value") if mapped else None
    status = record.get("status")
    if (
        isinstance(status, str) and status in {"approved", "declined"}
        or mapped_status in {"approved", "declined"}
    ):
        return True
    if isinstance(status, str) and status in STATUSES and mapped_status in STATUSES:
        return False
    return True


def _analyze(data):
    events = data["events"]
    entity_id = data["entity_id"]
    event_type_table, event_type_error = _mapping_table(
        data["event_type_mappings"], "event_type"
    )
    status_table, status_error = _mapping_table(data["status_mappings"], "status")
    event_type_definitions, event_type_ids = (
        _mapping_definitions(event_type_table, "event_type")
        if event_type_table is not None else ([], {})
    )
    status_definitions, status_ids = (
        _mapping_definitions(status_table, "status")
        if status_table is not None else ([], {})
    )
    mapping_definitions = {
        "event_type": event_type_definitions,
        "status": status_definitions,
    }
    mapping_ids = {"event_type": event_type_ids, "status": status_ids}
    if event_type_error or status_error:
        error = event_type_error or status_error
        return _empty_report(
            entity_id,
            len(events),
            code="invalid_mapping_table",
            message=error,
            events=events,
            mapping_definitions=mapping_definitions,
            mapping_ids=mapping_ids,
        )
    duration_semantics = data.get("duration_semantics")
    semantics_state, semantics_error = _duration_semantics(duration_semantics)
    if semantics_error:
        semantics_state = "invalid"

    records = []
    id_rows = {}
    for row, record in enumerate(events, 1):
        record_is_object = isinstance(record, dict)
        if not record_is_object:
            record = {}
            errors = [{"code": "record_not_object", "field": ""}]
            unresolved, resolved_mapping_ids = [], {}
        else:
            errors, unresolved, resolved_mapping_ids = _event_errors(
                record,
                entity_id,
                event_type_table,
                status_table,
                event_type_ids,
                status_ids,
            )
        missing_id = _record_is_missing_id(record)
        if not record_is_object:
            missing_id = False
        valid_id = _valid_event_id(record)
        if valid_id:
            id_rows.setdefault(record["event_id"], []).append(row)
        records.append({
            "row": row,
            "provenance_id": f"r{row}",
            "record": record,
            "errors": errors,
            "unresolved": unresolved,
            "mapping_ids": resolved_mapping_ids,
            "missing_id": missing_id,
            "valid_id": valid_id,
        })

    duplicates = {event_id for event_id, rows in id_rows.items() if len(rows) > 1}
    grouped = {event_id: [] for event_id in sorted(duplicates)}
    for item in records:
        event_id = item["record"].get("event_id")
        if item["valid_id"] and event_id in grouped:
            grouped[event_id].append(item)

    accepted = []
    missing_items = []
    invalid_items = []
    unconfirmed_items = []
    excluded_items = []
    primary_invalid_count = 0
    rate_blocked_by_unconfirmed_mapping = False
    for item in records:
        record = item["record"]
        event_id = record.get("event_id")
        reason = None
        is_duplicate = item["valid_id"] and event_id in duplicates
        item["is_duplicate"] = is_duplicate
        if item["errors"]:
            invalid_items.append(item)
        if item["unresolved"]:
            unconfirmed_items.append(item)
            if (
                not _has_relevant_errors(item, RATE_RELEVANT_FIELDS)
                and not item["missing_id"] and not is_duplicate
            ):
                rate_blocked_by_unconfirmed_mapping = True
        if item["missing_id"]:
            reason = "missing_event_id"
            missing_items.append(item)
        elif is_duplicate:
            reason = "duplicate_event_id"
        elif item["errors"]:
            reason = item["errors"][0]["code"]
            primary_invalid_count += 1
        elif item["unresolved"]:
            reason = item["unresolved"][0]["code"]
        else:
            accepted.append(item)
        item["exclusion_reason"] = reason
        item["record_status"] = "accepted" if reason is None else "excluded"
        if reason is not None:
            excluded_items.append(item)

    duplicate_groups = []
    for event_id, items in grouped.items():
        duplicate_groups.append({
            "event_id": event_id,
            "affected_row_count": len(items),
            "provenance_ids": [item["provenance_id"] for item in items],
        })

    rate_eligible = [
        item for item in records
        if (
            not item["missing_id"]
            and not item["is_duplicate"]
            and not _has_relevant_errors(item, RATE_RELEVANT_FIELDS)
            and not item["unresolved"]
        )
    ]
    rate_eligible_ids = {item["provenance_id"] for item in rate_eligible}
    for item in records:
        item["rate_eligible"] = item["provenance_id"] in rate_eligible_ids
    duration_eligible = [
        item for item in records
        if (
            not item["missing_id"]
            and not item["is_duplicate"]
            and not _has_relevant_errors(item, DURATION_RELEVANT_FIELDS)
        )
    ]
    duration_eligible_ids = {item["provenance_id"] for item in duration_eligible}
    for item in records:
        item["duration_eligible"] = item["provenance_id"] in duration_eligible_ids
    partial_rate_ids = [
        item["provenance_id"]
        for item in records
        if (
            not item["rate_eligible"]
            and not item["unresolved"]
            and _could_affect_decline_rate(item, status_table)
        )
    ]
    partial_duration_ids = [
        item["provenance_id"]
        for item in records
        if (
            not item["duration_eligible"]
            and item["record"].get("duration_seconds") is not None
        )
    ]

    status_counts = {}
    for status in STATUSES:
        matching = [
            item for item in rate_eligible if item["record"]["status"] == status
        ]
        status_counts[status] = {
            "count": len(matching),
            "provenance_ids": [item["provenance_id"] for item in matching],
        }

    unresolved_status = any(
        any(mapping["field"] == "status" for mapping in item["unresolved"])
        for item in records
    )
    unresolved_any = rate_blocked_by_unconfirmed_mapping
    decline_rate = _decline_rate(
        rate_eligible,
        unresolved_status,
        unresolved_any,
        excluded_provenance_ids=partial_rate_ids,
    )
    duration = _duration_result(
        duration_eligible,
        semantics_state,
        duration_semantics,
        semantics_error,
        excluded_provenance_ids=partial_duration_ids,
    )
    provenance_registry = [
        _provenance_entry(
            item["record"],
            item["row"],
            item["mapping_ids"],
            record_status=item["record_status"],
            reason=item["exclusion_reason"],
            errors=item["errors"],
            unresolved=item["unresolved"],
            metric_eligibility={
                "decline_rate": item["rate_eligible"],
                "duration_summary": item["duration_eligible"],
            },
        )
        for item in records
    ]
    missing_count = len(missing_items)
    duplicate_rows = sum(len(items) for items in grouped.values())
    invalid_count = primary_invalid_count
    unconfirmed_count = len(unconfirmed_items)
    excluded_count = len(excluded_items)

    if (
        invalid_count or semantics_state == "invalid"
        or decline_rate["calculation_status"] == "invalid_input"
        or duration["calculation_status"] == "invalid_input"
    ):
        analysis_status = "invalid_input"
    elif unresolved_any or decline_rate["calculation_status"] == "needs_user_confirmation":
        analysis_status = "needs_user_confirmation"
    elif not accepted:
        analysis_status = "insufficient_data"
    elif (
        missing_count or duplicate_rows
        or decline_rate["calculation_status"] != "calculated"
        or duration["calculation_status"] != "calculated"
    ):
        analysis_status = "calculated_with_warnings"
    else:
        analysis_status = "calculated"

    return {
        "schema_version": OUTPUT_SCHEMA,
        "analysis_status": analysis_status,
        "entity_context": {"entity_id": entity_id},
        "input_row_count": len(events),
        "accepted_unique_event_count": len(accepted),
        "excluded_record_count": excluded_count,
        "missing_event_id_count": missing_count,
        "duplicate_event_id_group_count": len(duplicate_groups),
        "duplicate_event_id_affected_row_count": duplicate_rows,
        "other_invalid_record_count": invalid_count,
        "unconfirmed_mapping_record_count": unconfirmed_count,
        "status_counts_scope": "decline_rate_eligible",
        "status_counts": status_counts,
        "decline_rate": decline_rate,
        "duration_summary": duration,
        "data_quality": {
            "missing_event_ids": [
                {"provenance_id": item["provenance_id"]} for item in missing_items
            ],
            "duplicate_event_ids": duplicate_groups,
            "invalid_records": [
                {"provenance_id": item["provenance_id"]} for item in invalid_items
            ],
            "unconfirmed_mappings": [
                {"provenance_id": item["provenance_id"]}
                for item in unconfirmed_items
            ],
            "package_errors": (
                [{"code": "invalid_duration_semantics", "message": semantics_error}]
                if semantics_error else []
            ),
        },
        "mapping_definitions": mapping_definitions,
        "provenance_registry": provenance_registry,
        "limitations": [
            "Results describe only the supplied records and may not represent complete business coverage.",
            "Event counts are not monetary value, quantity, or business transaction volume.",
            "Amounts and quantities are validated but never aggregated.",
            "Decline rate includes eligible unique approved and declined events.",
            "Duration summaries use supplied duration_seconds only; timestamps are not interpreted as start/end times.",
        ],
    }


def calculate_package(data):
    if not isinstance(data, dict):
        return _empty_report()
    if not ROOT_REQUIRED <= set(data) or set(data) - ROOT_ALLOWED:
        events = data.get("events")
        bounded_events = events if isinstance(events, list) and len(events) <= MAX_EVENTS else None
        return _empty_report(
            data.get("entity_id") if _text(data.get("entity_id")) else None,
            len(events) if isinstance(events, list) else 0,
            code="invalid_root",
            message="Root object has missing or unexpected fields.",
            events=bounded_events,
        )
    if data.get("schema_version") != INPUT_SCHEMA:
        supplied_events = data.get("events") if isinstance(data.get("events"), list) else None
        return _empty_report(
            row_count=len(supplied_events) if supplied_events is not None else 0,
            code="unsupported_schema",
            message="Unsupported operational-events schema.",
            events=supplied_events,
        )
    entity_id = data.get("entity_id")
    events = data.get("events")
    if not _text(entity_id) or not isinstance(events, list) or len(events) > MAX_EVENTS:
        return _empty_report(
            entity_id if _text(entity_id) else None,
            len(events) if isinstance(events, list) else 0,
            code="invalid_root",
            message="Root entity or bounded events array is invalid.",
            events=events if isinstance(events, list) and len(events) <= MAX_EVENTS else None,
        )
    return _analyze(data)


def _reject_json_value(_value):
    raise ValueError()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _serialize(report):
    return json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _calculate_file(path):
    source = Path(path)
    try:
        if not source.is_file():
            return _empty_report(code="unreadable_input", message="Input file is unreadable."), 5
        if source.stat().st_size > MAX_FILE_BYTES:
            return _empty_report(code="file_too_large", message="Input file exceeds the size limit."), 4
        with source.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return _empty_report(code="file_too_large", message="Input file exceeds the size limit."), 4
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return _empty_report(code="unreadable_input", message="Input could not be read as UTF-8 JSON."), 5
    try:
        data = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_value,
            parse_float=_reject_json_value,
            parse_int=_reject_json_value,
        )
    except (RecursionError, ValueError):
        return _empty_report(code="invalid_json", message="Input is malformed JSON or contains duplicate keys."), 4
    return calculate_package(data), None


def calculate_file(path):
    return _calculate_file(path)[0]


def _output_too_large():
    return {
        "schema_version": OUTPUT_SCHEMA,
        "analysis_status": "output_too_large",
        "error": {
            "code": "output_too_large",
            "message": "Operational metrics output exceeds the size limit.",
        },
    }


def _limited(report):
    if len((_serialize(report) + "\n").encode("utf-8")) <= MAX_OUTPUT_BYTES:
        return report
    return _output_too_large()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Calculate operational metrics from operational-events.v1."
    )
    parser.add_argument("json_file", help="Path to a canonical operational events JSON package")
    args = parser.parse_args(argv)
    report, input_exit = _calculate_file(args.json_file)
    report = _limited(report)
    sys.stdout.write(_serialize(report) + "\n")
    if input_exit is not None:
        return input_exit
    if report["analysis_status"] in {"invalid_input", "output_too_large"}:
        return 4
    if report["analysis_status"] in {"needs_user_confirmation", "insufficient_data"}:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
