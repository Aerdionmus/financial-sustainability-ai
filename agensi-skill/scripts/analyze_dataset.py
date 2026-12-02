#!/usr/bin/env python3
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCHEMA_VERSION = "1.0"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DATA_ROWS = 100_000
MAX_COLUMNS = 256
MAX_FIELD_BYTES = 256 * 1024
MAX_ISSUES = 1_000
MAX_SAMPLES = 20

FINANCIAL = "financial_statement_facts"
OPERATIONAL = "operational_transactions"
ENERGY = "energy_emissions_activity"
DISCLOSURE = "sustainability_disclosure_evidence"

_RAW_SCHEMAS = {
    FINANCIAL: """
!entity_id
!statement_type|statement
period_start:date
period_end:date
as_of_date:date
!canonical_metric|metric
account_code
!account_name
!amount:number|value
!currency
!accounting_basis
!consolidation_boundary
!source_reference
""",
    OPERATIONAL: """
!entity_id
!event_id|transaction_id
!event_timestamp:datetime|timestamp
!event_type
!status
quantity:number
quantity_unit|unit
amount:number|value
currency
duration_seconds:number|duration
!source_reference
""",
    ENERGY: """
!entity_id
!activity_id
!period_start:date
!period_end:date
site_id
!activity_type|activity
!quantity:number|activity_quantity
!unit|quantity_unit
!scope
energy_source|fuel_type
renewable_classification
factor_id
factor_value:number|emission_factor
factor_unit
factor_source
factor_geography
gwp_version
!boundary
!source_reference
""",
    DISCLOSURE: """
!entity_id
!framework|framework_id
!disclosure_id|disclosure
metric_id
!status|availability_status
value|reported_value
unit
period_start:date
period_end:date
as_of_date:date
boundary|reporting_boundary
evidence_reference|evidence_ref|source_reference
owner_confirmation
notes
""",
}


def _read_schema(raw_fields):
    required = set()
    fields = {}
    for row in raw_fields.strip().splitlines():
        name, *aliases = row.split("|")
        name, sep, kind = name.partition(":")
        if not sep: kind = "text"
        if name.startswith("!"):
            required.add(name[1:])
            name = name[1:]
        fields[name] = (kind, tuple((name, *aliases)))
    return {"required": required, "fields": fields}


SCHEMAS = {family: _read_schema(rows) for family, rows in _RAW_SCHEMAS.items()}
AGGREGATE_KPI_HEADERS = {
    "txn_volume", "decline_rate", "delay_hours", "carbon_intensity",
    "esg_score", "sustainability_score",
}


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "_", text.strip().casefold()).strip("_")


def _matched_fields(headers, family):
    names = {_norm(header) for header in headers if header.strip()}
    return {
        field for field, (_, aliases) in SCHEMAS[family]["fields"].items()
        if any(_norm(alias) in names for alias in aliases)
    }


def _aggregate_kpi_suspected(headers):
    names = {_norm(header) for header in headers if header.strip()}
    return (
        len(names & AGGREGATE_KPI_HEADERS) >= 2
        and not SCHEMAS[OPERATIONAL]["required"] <= _matched_fields(headers, OPERATIONAL)
    )


def _index_candidates():
    index = {}
    for family, schema in SCHEMAS.items():
        for field, (kind, aliases) in schema["fields"].items():
            for alias in aliases:
                target = {"dataset_family": family, "canonical_field": field}
                choices = index.setdefault(_norm(alias), [])
                if target not in choices:
                    choices.append(target)
    return index


CANDIDATES = _index_candidates()


def _new_report(name):
    return {
        "schema_version": SCHEMA_VERSION,
        "analysis_status": "failed",
        "input_summary": {"file_name": name, "size_bytes": None, "row_count": 0, "column_count": 0},
        "detected_dataset_family": {"candidate": None, "alternatives": [], "status": "unsupported"},
        "proposed_column_mappings": [],
        "mapping_questions": [],
        "data_quality": {
            "missing_value_count": 0, "missing_values_by_column": {}, "zero_values_by_column": {},
            "duplicate_headers": [], "duplicate_candidate_count": 0, "duplicate_candidate_rows": [],
            "unmapped_columns": [], "context_flags": [], "issues": [], "issues_omitted": 0,
            "rows_truncated": False,
        },
        "accepted_rows": 0,
        "rejected_rows": 0,
        "warnings": [],
        "limitations": [
            "Validation only; no ratios, scores, emissions, or recommendations.",
            "Confirm mappings and context before use.",
            "CSV contents are never executed.",
            "accepted_rows are structurally valid rows, not downstream approval.",
        ],
        "source_row_references": {"accepted": [], "rejected": []},
    }


def _issue(report, code, message, row=None, column=None):
    item = {"code": code, "message": message}
    if row is not None: item["source_row"] = row
    if column is not None: item["column"] = column
    quality = report["data_quality"]
    if len(quality["issues"]) < MAX_ISSUES: quality["issues"].append(item)
    else: quality["issues_omitted"] += 1


def _family(headers):
    matched = {family: _matched_fields(headers, family) for family in SCHEMAS}
    top = max(map(len, matched.values()), default=0)
    leaders = sorted(family for family, fields in matched.items() if len(fields) == top and top)
    candidate = leaders[0] if len(leaders) == 1 and top >= 2 else None
    if candidate == OPERATIONAL and not SCHEMAS[OPERATIONAL]["required"] <= matched[OPERATIONAL]:
        candidate = None
    return {
        "candidate": candidate,
        "alternatives": leaders if candidate is None and len(leaders) > 1 else [],
        "status": "candidate" if candidate else (
            "ambiguous" if len(leaders) > 1 else "unsupported"
        ),
    }


def _column_candidates(header, family):
    choices = CANDIDATES.get(_norm(header), [])
    return [item for item in choices if family is None or item["dataset_family"] == family]


def _propose_mappings(headers, family, confirmed, duplicate_headers, report):
    mapped = {}
    used_fields = set()
    for index, header in enumerate(headers):
        candidates = _column_candidates(header, family)
        target = confirmed.get(header)
        valid = (
            target is not None and family is not None and header not in duplicate_headers
            and target not in used_fields and any(c["canonical_field"] == target for c in candidates)
        )
        if valid:
            mapped[index] = target
            used_fields.add(target)
        fields = sorted({c["canonical_field"] for c in candidates})
        report["proposed_column_mappings"].append({
            "source_column": header, "column_index": index + 1, "candidates": candidates,
            "status": "confirmed" if valid else "ambiguous" if len(candidates) > 1 or header in duplicate_headers
            else "candidate" if candidates else "unmapped",
            "requires_confirmation": not valid,
        })
        if valid:
            continue
        if candidates:
            question = f"Confirm {header!r} maps to one of: {', '.join(fields)}."
        else:
            report["data_quality"]["unmapped_columns"].append(header)
            question = f"Identify {header!r}, or confirm it is out of scope."
        report["mapping_questions"].append({"source_column": header, "question": question})
        if target is not None:
            report["mapping_questions"].append({
                "source_column": header,
                "question": f"Requested mapping for {header!r} is not a unique candidate.",
            })
    return mapped


def _number(value):
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value.strip()):
        return False
    try:
        return Decimal(value.strip()).is_finite()
    except InvalidOperation:
        return False


def _valid_date(value, kind):
    text = value.strip()
    try:
        if kind == "datetime":
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return parsed.tzinfo is not None and parsed.utcoffset() is not None
        date.fromisoformat(text)
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", text))
    except ValueError:
        return False


def analyze_csv(
    input_path: str | Path,
    declared_family: str | None = None,
    confirmed_mappings: dict[str, str] | None = None,
) -> dict:
    path = Path(input_path)
    report = _new_report(path.name)
    def fail(code, message):
        _issue(report, code, message)
        return report

    if declared_family is not None and declared_family not in SCHEMAS:
        return fail("unsupported_declared_family", "Unsupported dataset family.")
    try:
        size = path.stat().st_size
        report["input_summary"]["size_bytes"] = size
        if not path.is_file():
            return fail("not_a_file", "Input is not a regular file.")
        if size > MAX_FILE_BYTES:
            return fail("file_too_large", f"Input exceeds {MAX_FILE_BYTES} bytes.")
        with path.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return fail("file_too_large", f"Input exceeds {MAX_FILE_BYTES} bytes.")
        if not raw:
            return fail("empty_file", "Input file contains no bytes.")
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return fail("input_read_error", f"UTF-8 input read failed ({type(exc).__name__}).")

    csv.field_size_limit(MAX_FIELD_BYTES)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers = next(reader)
    except StopIteration:
        return fail("missing_headers", "No header row.")
    except csv.Error:
        return fail("malformed_header", "Malformed header.")
    report["input_summary"].update(column_count=len(headers), columns=headers)
    if not headers or not any(header.strip() for header in headers):
        return fail("missing_headers", "Empty header row.")
    if any(not header.strip() for header in headers):
        return fail("empty_header", "Blank column header.")
    if len(headers) > MAX_COLUMNS:
        return fail("too_many_columns", f"Input exceeds {MAX_COLUMNS} columns.")

    normalized = [_norm(header) for header in headers]
    duplicate_headers = {
        header for header in headers if normalized.count(_norm(header)) > 1
    }
    report["data_quality"]["duplicate_headers"] = sorted(duplicate_headers)
    for header in sorted(duplicate_headers):
        _issue(report, "duplicate_header", "Repeated header.", column=header)

    detected = _family(headers)
    report["detected_dataset_family"] = detected
    family = declared_family or detected["candidate"]
    if declared_family:
        report["detected_dataset_family"]["user_declared"] = declared_family
    elif family:
        report["mapping_questions"].append({
            "question": f"Confirm candidate family {family!r}; headers alone are not definitive.",
        })
    elif _aggregate_kpi_suspected(headers):
        report["mapping_questions"].append({
            "question": (
                "Aggregate KPI-style metrics suspected; event-level fields are missing. "
                "Confirm family and column meanings."
            ),
        })
    elif detected["status"] == "ambiguous":
        report["mapping_questions"].append({
            "question": "Select a supported family; headers are ambiguous.",
        })
    else:
        report["mapping_questions"].append({
            "question": "No supported family; confirm family and column meanings.",
        })

    mapped = _propose_mappings(
        headers, family, confirmed_mappings or {}, duplicate_headers, report
    )
    schema = SCHEMAS.get(family) if family else None
    if schema:
        present = {
            item["canonical_field"]
            for header in headers
            for item in _column_candidates(header, family)
        }
        for required in sorted(schema["required"] - present):
            report["mapping_questions"].append({
                "canonical_field": required,
                "question": f"No source column candidate for required field {required!r}.",
            })

    typed = {}
    if schema:
        for index, header in enumerate(headers):
            if index in mapped:
                typed[index] = schema["fields"][mapped[index]][0]
            else:
                choices = {item["canonical_field"] for item in _column_candidates(header, family)}
                if len(choices) == 1 and header not in duplicate_headers:
                    typed[index] = schema["fields"][next(iter(choices))][0]
    else:
        report["warnings"].append("No unique family; structural checks only.")
    if duplicate_headers:
        report["warnings"].append("Duplicate headers block unambiguous mapping.")

    row_limit = False
    previous_line = reader.line_num
    fingerprints: set[str] = set()
    row_count = 0
    context_values = {}
    mixed_context = set()
    try:
        while True:
            start_line = previous_line + 1
            try:
                row = next(reader)
            except StopIteration:
                break
            except csv.Error:
                row_count += 1
                report["rejected_rows"] += 1
                report["source_row_references"]["rejected"].append(start_line)
                _issue(report, "malformed_csv_row", "Malformed CSV record.", start_line)
                row_limit = True
                break
            previous_line = reader.line_num
            row_count += 1
            if row_count > MAX_DATA_ROWS:
                report["data_quality"]["rows_truncated"] = True
                report["rejected_rows"] += 1
                report["source_row_references"]["rejected"].append(start_line)
                _issue(report, "row_limit_exceeded", f"Input exceeds {MAX_DATA_ROWS} rows.", start_line)
                row_limit = True
                break

            bad = len(row) != len(headers)
            if bad:
                _issue(report, "malformed_row_width", f"Expected {len(headers)} columns; found {len(row)}.", start_line)
            cells = [row[i] if i < len(row) else "" for i in range(len(headers))]
            if not any(cell.strip() for cell in cells) and len(row) <= len(headers):
                bad = True
                _issue(report, "blank_record", "Empty record.", start_line)
            for index, (header, value) in enumerate(zip(headers, cells)):
                if not value.strip():
                    quality = report["data_quality"]
                    quality["missing_value_count"] += 1
                    missing = quality["missing_values_by_column"].setdefault(
                        header, {"count": 0, "source_rows": []}
                    )
                    missing["count"] += 1
                    if len(missing["source_rows"]) < MAX_SAMPLES:
                        missing["source_rows"].append(start_line)
                    if schema and index in mapped and mapped[index] in schema["required"]:
                        bad = True
                        _issue(report, "missing_required_value", "Required value is blank.", start_line, header)
                    continue
                kind = typed.get(index)
                field = mapped.get(index)
                context = "unit" if field in ("unit", "quantity_unit") else field
                if context in ("currency", "unit", "accounting_basis", "scope", "boundary",
                               "consolidation_boundary", "period_start", "period_end", "as_of_date"):
                    if context in context_values and context_values[context] != value.strip():
                        mixed_context.add(context)
                    context_values.setdefault(context, value.strip())
                elif field == "event_timestamp" and _valid_date(value, "datetime"):
                    day = value[:10]
                    if "event_date" in context_values and context_values["event_date"] != day:
                        mixed_context.add("reporting_period")
                    context_values.setdefault("event_date", day)
                if kind == "number":
                    if not _number(value):
                        bad = True
                        _issue(report, "invalid_numeric", "Not a finite decimal.", start_line, header)
                    elif Decimal(value.strip()) == 0:
                        zeroes = report["data_quality"]["zero_values_by_column"]
                        zeroes[header] = zeroes.get(header, 0) + 1
                elif kind in ("date", "datetime") and not _valid_date(value, kind):
                    bad = True
                    _issue(report, "invalid_date", f"Invalid ISO {kind}.", start_line, header)

            if len(row) == len(headers):
                digest = hashlib.sha256("\x1f".join(row).encode("utf-8")).digest()
                if digest in fingerprints:
                    quality = report["data_quality"]
                    quality["duplicate_candidate_count"] += 1
                    if len(quality["duplicate_candidate_rows"]) < MAX_SAMPLES:
                        quality["duplicate_candidate_rows"].append(start_line)
                    _issue(report, "duplicate_candidate", "Exact duplicate candidate retained.", start_line)
                else:
                    fingerprints.add(digest)
            state = "rejected" if bad else "accepted"
            report[f"{state}_rows"] += 1
            report["source_row_references"][state].append(start_line)
    except (csv.Error, MemoryError) as exc:
        _issue(report, "csv_processing_error", f"CSV processing stopped ({type(exc).__name__}).")
        row_limit = True

    report["input_summary"]["row_count"] = row_count
    if row_count == 0:
        _issue(report, "empty_dataset", "CSV has a header but no data records.")
        row_limit = True
    quality = report["data_quality"]
    if quality["missing_value_count"]:
        report["warnings"].append("Blank cells are missing, not zero.")
    if quality["duplicate_candidate_count"]:
        report["warnings"].append("Duplicate candidates retained.")
    if quality["unmapped_columns"]:
        report["warnings"].append("Unmapped columns need review.")
    for field in sorted(mixed_context):
        quality["context_flags"].append(field)
        report["mapping_questions"].append({
            "canonical_field": field,
            "question": f"Confirm handling of mixed values in {field}.",
        })
    if report["rejected_rows"]:
        report["warnings"].append("Rejected rows have source lines; raw values are omitted.")
    report["analysis_status"] = (
        "failed" if row_limit else "needs_user_input" if report["mapping_questions"]
        else "complete_with_warnings" if report["warnings"] or quality["issues"]
        else "complete"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and classify one UTF-8 CSV.")
    parser.add_argument("csv_file")
    parser.add_argument("--family", choices=tuple(SCHEMAS))
    parser.add_argument("--map", action="append", default=[], metavar="SOURCE=FIELD")
    args = parser.parse_args(argv)
    mappings = {}
    for pair in args.map:
        if "=" not in pair:
            parser.error("--map must use SOURCE=FIELD syntax")
        source, target = pair.split("=", 1)
        if not source or not target or source in mappings:
            parser.error("--map requires unique, non-empty source headers and fields")
        mappings[source] = target
    report = analyze_csv(args.csv_file, args.family, mappings)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 2 if report["analysis_status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
