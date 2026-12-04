import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(SCRIPT_DIR))

from calculate_operational_metrics import (  # noqa: E402
    MAX_EVENTS,
    MAX_FILE_BYTES,
    MAX_OUTPUT_BYTES,
    OUTPUT_SCHEMA,
    _serialize,
    calculate_package,
    main,
)


STATUSES = ("approved", "declined", "pending", "reversed", "void", "unknown")


def event(event_id="evt-1", status="approved", **updates):
    item = {
        "entity_id": "demo-co",
        "event_id": event_id,
        "event_timestamp": "2026-03-01T10:00:00+00:00",
        "source_event_type": "card",
        "event_type": "payment",
        "source_status": status,
        "status": status,
        "quantity": "1",
        "quantity_unit": "event",
        "amount": "12.50",
        "currency": "EUR",
        "duration_seconds": "10",
        "source_reference": f"transactions.csv:{event_id or 'missing'}",
    }
    item.update(updates)
    return item


def package(events=None):
    return {
        "schema_version": "operational-events.v1",
        "entity_id": "demo-co",
        "event_type_mappings": [{
            "source_value": "card",
            "canonical_value": "payment",
            "mapping_status": "user_confirmed",
            "confirmation_reference": "event-type-map-1",
        }],
        "status_mappings": [
            {
                "source_value": status,
                "canonical_value": status,
                "mapping_status": "user_confirmed",
                "confirmation_reference": f"status-map-{status}",
            }
            for status in STATUSES
        ],
        "duration_semantics": {
            "mapping_status": "user_confirmed",
            "start_semantics": "authorization request received",
            "end_semantics": "authorization result recorded",
            "timezone_treatment": "source timestamps include explicit UTC offsets",
            "confirmation_reference": "duration-definition-1",
        },
        "events": [event()] if events is None else events,
    }


def ratio(report):
    return report["decline_rate"]


def registry_entry(report, provenance_id):
    return next(
        item for item in report["provenance_registry"]
        if item["provenance_id"] == provenance_id
    )


def diagnostic_entries(report, section):
    return [
        registry_entry(report, item["provenance_id"])
        for item in report["data_quality"][section]
    ]


def invalid_record(report, index=0):
    item = diagnostic_entries(report, "invalid_records")[index]
    return {**item, "issues": item["validation_issues"]}


def excluded_record(report, index=0):
    return [
        item for item in report["provenance_registry"]
        if item["record_status"] == "excluded"
    ][index]


class OperationalMetricsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def assert_provenance_references_resolve(self, report):
        registry = report["provenance_registry"]
        identifiers = {item["provenance_id"] for item in registry}
        self.assertEqual(len(identifiers), len(registry))
        mapping_ids = {
            field: {item["mapping_id"] for item in definitions}
            for field, definitions in report["mapping_definitions"].items()
        }

        def verify(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key == "provenance_id":
                        self.assertIn(item, identifiers)
                    elif key in {
                        "provenance_ids",
                        "excluded_provenance_ids",
                        "missing_duration_provenance_ids",
                    }:
                        self.assertTrue(set(item) <= identifiers)
                    elif key == "mapping_ids":
                        for field, mapping_id in item.items():
                            self.assertIn(mapping_id, mapping_ids[field])
                    else:
                        verify(item)
            elif isinstance(value, list):
                for item in value:
                    verify(item)

        verify(report)

    def test_valid_unique_event_count(self):
        report = calculate_package(package([event("one"), event("two", "declined")]))
        self.assertEqual(report["input_row_count"], 2)
        self.assertEqual(report["accepted_unique_event_count"], 2)
        self.assertEqual(report["excluded_record_count"], 0)
        self.assertEqual(report["analysis_status"], "calculated")
        item = report["provenance_registry"][0]
        mapping = item["mapping_ids"]
        event_type_mapping = next(
            mapping for mapping in report["mapping_definitions"]["event_type"]
            if mapping["mapping_id"] == item["mapping_ids"]["event_type"]
        )
        self.assertEqual(
            event_type_mapping["confirmation_reference"], "event-type-map-1"
        )
        self.assertEqual(set(mapping), {"event_type", "status"})

    def test_counts_all_six_canonical_statuses(self):
        report = calculate_package(package([
            event(f"event-{status}", status) for status in STATUSES
        ]))
        self.assertEqual(set(report["status_counts"]), set(STATUSES))
        self.assertEqual(
            {key: value["count"] for key, value in report["status_counts"].items()},
            {status: 1 for status in STATUSES},
        )

    def test_decline_rate_has_exact_numerator_denominator_and_formula(self):
        report = calculate_package(package([
            event("a1", "approved"), event("a2", "approved"),
            event("d1", "declined"), event("d2", "declined"),
            event("d3", "declined"),
        ]))
        result = ratio(report)
        self.assertEqual(result["calculation_status"], "calculated")
        self.assertEqual(result["numerator_count"], 3)
        self.assertEqual(result["denominator_count"], 5)
        self.assertEqual(result["value"], "60")
        self.assertEqual(result["display_value"], "60.00")
        self.assertEqual(result["numerator_status"], "declined")
        self.assertEqual(result["denominator_statuses"], ["approved", "declined"])
        self.assertEqual(
            result["formula"],
            "declined_events / (approved_events + declined_events) * 100",
        )
        self.assertEqual(result["display_unit"], "%")
        self.assertEqual(len(result["provenance_ids"]), 5)

    def test_pending_reversed_void_and_unknown_are_excluded_from_rate(self):
        report = calculate_package(package([
            event("a", "approved"), event("d", "declined"),
            event("p", "pending"), event("r", "reversed"),
            event("v", "void"), event("u", "unknown"),
        ]))
        result = ratio(report)
        self.assertEqual(result["numerator_count"], 1)
        self.assertEqual(result["denominator_count"], 2)
        self.assertEqual(result["excluded_statuses"], ["pending", "reversed", "void", "unknown"])
        self.assertEqual(len(result["provenance_ids"]), 2)

    def test_zero_decline_denominator_is_not_calculated(self):
        result = ratio(calculate_package(package([
            event("p", "pending"), event("u", "unknown")
        ])))
        self.assertEqual(result["calculation_status"], "not_calculated")
        self.assertEqual(result["reason"]["code"], "zero_denominator")
        self.assertIsNone(result["value"])
        self.assertIsNone(result["display_value"])

    def test_missing_event_ids_are_reported_and_excluded(self):
        report = calculate_package(package([
            event(None, "approved", source_reference="input.csv:row2"),
            event("valid", "declined"),
        ]))
        self.assertEqual(report["missing_event_id_count"], 1)
        self.assertEqual(report["accepted_unique_event_count"], 1)
        self.assertEqual(report["excluded_record_count"], 1)
        missing = report["data_quality"]["missing_event_ids"][0]
        self.assertEqual(
            registry_entry(report, missing["provenance_id"])["source_reference"],
            "input.csv:row2",
        )

    def test_duplicate_event_id_is_reported_as_a_group(self):
        report = calculate_package(package([event("same"), event("same")]))
        self.assertEqual(report["duplicate_event_id_group_count"], 1)
        self.assertEqual(report["duplicate_event_id_affected_row_count"], 2)
        self.assertEqual(report["accepted_unique_event_count"], 0)

    def test_all_records_with_duplicate_ids_are_quarantined(self):
        report = calculate_package(package([
            event("same", "approved"), event("other", "declined"),
            event("same", "declined"),
        ]))
        self.assertEqual(report["accepted_unique_event_count"], 1)
        self.assertEqual(report["status_counts"]["approved"]["count"], 0)
        self.assertEqual(report["status_counts"]["declined"]["count"], 1)
        group = report["data_quality"]["duplicate_event_ids"][0]
        self.assertEqual(group["event_id"], "same")
        self.assertEqual(group["affected_row_count"], 2)
        self.assertEqual(
            [registry_entry(report, x)["input_row"] for x in group["provenance_ids"]],
            [1, 3],
        )
        self.assert_provenance_references_resolve(report)

    def test_duplicate_ids_preserve_different_source_references(self):
        report = calculate_package(package([
            event("duplicate", source_reference="upload-a.csv:row2"),
            event("duplicate", source_reference="upload-b.csv:row8"),
        ]))
        group = report["data_quality"]["duplicate_event_ids"][0]
        refs = [registry_entry(report, item) for item in group["provenance_ids"]]
        self.assertEqual(
            [ref["source_reference"] for ref in refs],
            ["upload-a.csv:row2", "upload-b.csv:row8"],
        )

    def test_missing_id_and_unconfirmed_event_type_are_both_reported(self):
        data = package([event(None, source_reference="input.csv:row2")])
        data["event_type_mappings"][0].update(
            mapping_status="unconfirmed", confirmation_reference=None
        )
        report = calculate_package(data)
        self.assertEqual(report["missing_event_id_count"], 1)
        self.assertEqual(report["unconfirmed_mapping_record_count"], 1)
        self.assertEqual(report["excluded_record_count"], 1)
        unresolved = diagnostic_entries(report, "unconfirmed_mappings")[0]
        self.assertEqual(unresolved["event_id"], None)
        self.assertEqual(unresolved["input_row"], 1)
        self.assertEqual(unresolved["source_reference"], "input.csv:row2")
        self.assertEqual(
            unresolved["unconfirmed_mappings"][0]["field"], "event_type"
        )

    def test_missing_id_and_unconfirmed_status_still_block_decline_rate(self):
        data = package([
            event(None, "approved"),
            event("approved", "approved"),
            event("declined", "declined"),
        ])
        mapping = next(x for x in data["status_mappings"] if x["source_value"] == "approved")
        mapping.update(mapping_status="unconfirmed", confirmation_reference=None)
        report = calculate_package(data)
        self.assertEqual(report["unconfirmed_mapping_record_count"], 2)
        self.assertEqual(ratio(report)["calculation_status"], "needs_user_confirmation")
        self.assertEqual(ratio(report)["reason"]["code"], "status_mapping_unconfirmed")

    def test_duplicate_record_validation_issues_are_preserved_per_row(self):
        first = event(
            "duplicate",
            event_timestamp="not-a-timestamp",
            source_reference="upload-a.csv:row2",
        )
        second = event("duplicate", source_reference=None)
        report = calculate_package(package([first, second]))

        group = report["data_quality"]["duplicate_event_ids"][0]
        refs = [registry_entry(report, item) for item in group["provenance_ids"]]
        self.assertEqual([ref["input_row"] for ref in refs], [1, 2])
        self.assertEqual([ref["event_id"] for ref in refs], ["duplicate", "duplicate"])
        self.assertEqual(
            [ref["source_reference"] for ref in refs],
            ["upload-a.csv:row2", None],
        )
        self.assertEqual(
            [ref["validation_issues"][0]["code"] for ref in refs],
            ["invalid_timestamp", "missing_or_invalid_source_reference"],
        )
        self.assertEqual(
            {
                issue["code"]
                for invalid in diagnostic_entries(report, "invalid_records")
                for issue in invalid["validation_issues"]
            },
            {"invalid_timestamp", "missing_or_invalid_source_reference"},
        )
        self.assertEqual(report["duplicate_event_id_affected_row_count"], 2)
        self.assertEqual(report["other_invalid_record_count"], 0)
        self.assertEqual(report["excluded_record_count"], 2)

    def test_unconfirmed_mapping_and_other_validation_error_are_both_reported(self):
        data = package([
            event("bad", event_timestamp="not-a-timestamp")
        ])
        data["event_type_mappings"][0].update(
            mapping_status="unconfirmed", confirmation_reference=None
        )
        report = calculate_package(data)
        self.assertEqual(report["unconfirmed_mapping_record_count"], 1)
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertEqual(report["excluded_record_count"], 1)
        unresolved = diagnostic_entries(report, "unconfirmed_mappings")[0]
        self.assertEqual(
            unresolved["unconfirmed_mappings"][0]["code"],
            "event_type_mapping_unconfirmed",
        )
        self.assertEqual(unresolved["validation_issues"][0]["code"], "invalid_timestamp")

    def test_overlapping_diagnostics_do_not_double_count_excluded_rows(self):
        missing = event(None, "approved")
        missing["event_timestamp"] = "invalid"
        missing["source_status"] = "unmapped"
        data = package([
            missing,
            event("duplicate", event_timestamp="invalid"),
            event("duplicate", source_reference=None),
            event("valid", "declined"),
        ])
        data["status_mappings"] = [
            item for item in data["status_mappings"]
            if item["source_value"] != "unmapped"
        ]
        report = calculate_package(data)

        self.assertEqual(report["missing_event_id_count"], 1)
        self.assertEqual(report["duplicate_event_id_affected_row_count"], 2)
        self.assertEqual(report["other_invalid_record_count"], 0)
        self.assertEqual(report["unconfirmed_mapping_record_count"], 1)
        self.assertEqual(report["excluded_record_count"], 3)
        self.assertEqual(
            ratio(report)["calculation_status"], "needs_user_confirmation"
        )
        self.assert_provenance_references_resolve(report)

    def test_invalid_timestamp_is_excluded(self):
        report = calculate_package(package([event("bad", event_timestamp="yesterday")]))
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertEqual(invalid_record(report)["issues"][0]["code"], "invalid_timestamp")

    def test_invalid_timestamp_keeps_partial_decline_rate_value(self):
        report = calculate_package(package([
            event("approved", "approved"),
            event("declined", "declined"),
            event("bad-time", "approved", event_timestamp="yesterday"),
        ]))
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(ratio(report)["calculation_status"], "partial")
        self.assertEqual(ratio(report)["value"], "50")
        self.assertEqual(ratio(report)["numerator_count"], 1)
        self.assertEqual(ratio(report)["denominator_count"], 2)
        self.assertEqual(ratio(report)["reason"]["code"], "excluded_input_records")
        self.assertEqual(ratio(report)["excluded_provenance_ids"], ["r3"])
        self.assertEqual(report["duration_summary"]["calculation_status"], "calculated")
        self.assertEqual(
            report["provenance_registry"][2]["metric_eligibility"],
            {"decline_rate": False, "duration_summary": True},
        )
        self.assert_provenance_references_resolve(report)

    def test_invalid_duration_does_not_make_decline_rate_partial(self):
        report = calculate_package(package([
            event("approved", "approved"),
            event("declined", "declined"),
            event("bad-duration", "pending", duration_seconds="-1"),
        ]))
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(ratio(report)["calculation_status"], "calculated")
        self.assertEqual(ratio(report)["value"], "50")
        self.assertEqual(report["duration_summary"]["calculation_status"], "partial")
        self.assertEqual(
            report["duration_summary"]["reason"]["code"], "excluded_input_records"
        )
        self.assertEqual(
            report["duration_summary"]["excluded_provenance_ids"], ["r3"]
        )

    def test_invalid_status_does_not_make_duration_partial(self):
        report = calculate_package(package([
            event("one", "approved"),
            event("bad-status", "settled", source_status="unmapped"),
        ]))
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(report["duration_summary"]["calculation_status"], "calculated")
        self.assertEqual(report["duration_summary"]["valid_duration_record_count"], 2)

    def test_timestamp_without_timezone_is_invalid(self):
        report = calculate_package(package([event("naive", event_timestamp="2026-03-01T10:00:00")]))
        self.assertEqual(invalid_record(report)["issues"][0]["code"], "invalid_timestamp")

    def test_unknown_zero_offset_timestamp_is_not_treated_as_utc(self):
        report = calculate_package(package([
            event("unknown-offset", event_timestamp="2026-03-01T10:00:00-00:00")
        ]))
        self.assertEqual(
            invalid_record(report)["issues"][0]["code"],
            "invalid_timestamp",
        )

    def test_unknown_status_is_invalid(self):
        report = calculate_package(package([event("bad", status="settled")]))
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertIn(
            "invalid_status",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_missing_entity_id_is_invalid(self):
        report = calculate_package(package([event("bad", entity_id=None)]))
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(report["other_invalid_record_count"], 1)

    def test_mixed_entities_are_not_aggregated(self):
        report = calculate_package(package([
            event("one", entity_id="demo-co"), event("two", entity_id="other-co")
        ]))
        self.assertEqual(report["entity_context"]["entity_id"], "demo-co")
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertEqual(report["accepted_unique_event_count"], 1)
        self.assertEqual(report["analysis_status"], "invalid_input")

    def test_missing_source_reference_is_invalid_and_reported(self):
        report = calculate_package(package([event("bad", source_reference=None)]))
        invalid = invalid_record(report)
        self.assertEqual(invalid["issues"][0]["code"], "missing_or_invalid_source_reference")
        self.assertIsNone(invalid["source_reference"])

    def test_invalid_quantity_is_rejected(self):
        report = calculate_package(package([event("bad", quantity="NaN")]))
        self.assertIn(
            "invalid_quantity",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_quantity_requires_unit(self):
        report = calculate_package(package([event("bad", quantity_unit=None)]))
        self.assertIn(
            "missing_quantity_unit",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_invalid_amount_is_rejected(self):
        report = calculate_package(package([event("bad", amount="Infinity")]))
        self.assertIn(
            "invalid_amount",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )
        self.assertEqual(
            invalid_record(report)["metric_eligibility"],
            {"decline_rate": True, "duration_summary": True},
        )
        self.assertEqual(ratio(report)["calculation_status"], "calculated")

    def test_amount_requires_currency(self):
        report = calculate_package(package([event("bad", currency=None)]))
        self.assertIn(
            "missing_currency",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_amount_and_quantity_are_not_aggregated(self):
        report = calculate_package(package([event("one"), event("two")]))
        self.assertNotIn("total_amount", report)
        self.assertNotIn("total_quantity", report)
        self.assertEqual(report["accepted_unique_event_count"], 2)

    def test_missing_durations_are_counted_not_zeroed(self):
        report = calculate_package(package([
            event("with-duration", duration_seconds="3.5"),
            event("missing-duration", duration_seconds=None),
        ]))
        summary = report["duration_summary"]
        self.assertEqual(summary["valid_duration_record_count"], 1)
        self.assertEqual(summary["missing_duration_record_count"], 1)
        self.assertEqual(summary["minimum_seconds"], "3.5")
        self.assertEqual(summary["missing_duration_provenance_ids"], ["r2"])
        self.assert_provenance_references_resolve(report)

    def test_negative_duration_is_invalid(self):
        report = calculate_package(package([event("bad", duration_seconds="-0.1")]))
        self.assertIn(
            "negative_duration",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_duration_semantics_unconfirmed_makes_summary_unavailable(self):
        data = package([event("one", duration_seconds="12")])
        data.pop("duration_semantics")
        summary = calculate_package(data)["duration_summary"]
        self.assertEqual(summary["calculation_status"], "not_calculated")
        self.assertEqual(summary["reason"]["code"], "duration_semantics_unconfirmed")
        self.assertIsNone(summary["median_seconds"])

    def test_explicitly_unconfirmed_duration_semantics_are_unavailable(self):
        data = package([event("one", duration_seconds="12")])
        data["duration_semantics"]["mapping_status"] = "unconfirmed"
        data["duration_semantics"]["confirmation_reference"] = None
        summary = calculate_package(data)["duration_summary"]
        self.assertEqual(summary["calculation_status"], "not_calculated")
        self.assertEqual(summary["reason"]["code"], "duration_semantics_unconfirmed")

    def test_duration_median_and_nearest_rank_p95(self):
        report = calculate_package(package([
            event(f"duration-{value}", duration_seconds=value)
            for value in ("12.5", "8.5", "30", "0", "5")
        ]))
        summary = report["duration_summary"]
        self.assertEqual(summary["calculation_status"], "calculated")
        self.assertEqual(summary["valid_duration_record_count"], 5)
        self.assertEqual(summary["minimum_seconds"], "0")
        self.assertEqual(summary["median_seconds"], "8.5")
        self.assertEqual(summary["p95_seconds"], "30")
        self.assertEqual(summary["maximum_seconds"], "30")
        self.assertEqual(summary["percentile_method"], "nearest_rank")

    def test_duration_median_uses_decimal_precision(self):
        report = calculate_package(package([
            event("d1", duration_seconds="12345678901234567890123456789012340"),
            event("d2", duration_seconds="12345678901234567890123456789012350"),
        ]))
        self.assertEqual(
            report["duration_summary"]["median_seconds"],
            "12345678901234567890123456789012340",
        )

    def test_unconfirmed_status_mapping_blocks_decline_rate(self):
        data = package([event("a", "approved"), event("d", "declined")])
        mapping = next(x for x in data["status_mappings"] if x["source_value"] == "approved")
        mapping.update(mapping_status="unconfirmed", confirmation_reference=None)
        report = calculate_package(data)
        self.assertEqual(ratio(report)["calculation_status"], "needs_user_confirmation")
        self.assertEqual(ratio(report)["reason"]["code"], "status_mapping_unconfirmed")
        self.assertEqual(report["unconfirmed_mapping_record_count"], 1)

    def test_unconfirmed_status_mapping_on_missing_id_still_blocks_rate(self):
        data = package([
            event(None, "approved"), event("a", "approved"), event("d", "declined")
        ])
        mapping = next(x for x in data["status_mappings"] if x["source_value"] == "approved")
        mapping.update(mapping_status="unconfirmed", confirmation_reference=None)
        report = calculate_package(data)
        self.assertEqual(ratio(report)["calculation_status"], "needs_user_confirmation")
        self.assertEqual(report["analysis_status"], "needs_user_confirmation")

    def test_unconfirmed_event_type_mapping_excludes_event(self):
        data = package([event("a", "approved"), event("d", "declined")])
        data["event_type_mappings"][0].update(
            mapping_status="unconfirmed", confirmation_reference=None
        )
        report = calculate_package(data)
        self.assertEqual(report["accepted_unique_event_count"], 0)
        self.assertEqual(ratio(report)["calculation_status"], "needs_user_confirmation")

    def test_mapping_canonical_mismatch_is_invalid(self):
        data = package([event("one", "approved")])
        data["status_mappings"][0]["canonical_value"] = "declined"
        report = calculate_package(data)
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertIn(
            "mapping_canonical_value_mismatch",
            [issue["code"] for issue in invalid_record(report)["issues"]],
        )

    def test_duplicate_mapping_source_values_are_invalid(self):
        data = package([event("one")])
        data["status_mappings"].append(dict(data["status_mappings"][0]))
        report = calculate_package(data)
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(report["data_quality"]["package_errors"][0]["code"], "invalid_mapping_table")

    def test_non_object_event_is_invalid_not_a_missing_id(self):
        report = calculate_package(package(["not-an-event"]))
        self.assertEqual(report["missing_event_id_count"], 0)
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertEqual(
            invalid_record(report)["issues"][0]["code"],
            "record_not_object",
        )

    def test_unhashable_event_id_is_invalid_without_crashing(self):
        report = calculate_package(package([event([])]))
        self.assertEqual(report["other_invalid_record_count"], 1)
        self.assertEqual(report["accepted_unique_event_count"], 0)
        self.assertEqual(
            invalid_record(report)["issues"][0]["code"],
            "invalid_event_id",
        )

    def test_mapping_status_with_invalid_type_is_rejected(self):
        data = package([event("one")])
        data["status_mappings"][0]["mapping_status"] = []
        report = calculate_package(data)
        self.assertEqual(report["analysis_status"], "invalid_input")

    def test_invalid_mapping_table_preserves_event_source_reference(self):
        data = package([event("one", source_reference="input.csv:row4")])
        data["status_mappings"][0]["mapping_status"] = "invalid"
        report = calculate_package(data)
        self.assertEqual(
            excluded_record(report)["source_reference"],
            "input.csv:row4",
        )
        self.assertEqual(report["input_row_count"], 1)

    def test_malformed_root_preserves_available_event_references(self):
        data = package([event("one", source_reference="input.csv:row4")])
        data.pop("entity_id")
        report = calculate_package(data)
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(report["input_row_count"], 1)
        self.assertEqual(
            excluded_record(report)["source_reference"],
            "input.csv:row4",
        )

    def test_zero_values_remain_distinct_from_missing_values(self):
        report = calculate_package(package([
            event("zero", quantity="0", amount="0", duration_seconds="0"),
            event("missing", quantity=None, amount=None, duration_seconds=None),
        ]))
        self.assertEqual(report["accepted_unique_event_count"], 2)
        self.assertEqual(report["duration_summary"]["valid_duration_record_count"], 1)
        self.assertEqual(report["duration_summary"]["missing_duration_record_count"], 1)
        self.assertEqual(report["duration_summary"]["minimum_seconds"], "0")

    def test_output_is_deterministic_and_contains_no_floats(self):
        data = package([
            event("a", "approved"), event("d", "declined"),
            event("p", "pending", duration_seconds="4.25"),
        ])
        first = calculate_package(data)
        second = calculate_package(data)
        self.assertEqual(first, second)
        self.assertEqual(_serialize(first).encode(), _serialize(second).encode())
        self.assertEqual(
            [item["provenance_id"] for item in first["provenance_registry"]],
            ["r1", "r2", "r3"],
        )

        def contains_float(value):
            if isinstance(value, float):
                return True
            if isinstance(value, dict):
                return any(contains_float(item) for item in value.values())
            if isinstance(value, list):
                return any(contains_float(item) for item in value)
            return False

        self.assertFalse(contains_float(first))

    def test_ten_thousand_events_fit_output_limit_with_single_provenance_entry(self):
        data = {
            "schema_version": "operational-events.v1",
            "entity_id": "e",
            "event_type_mappings": [{
                "source_value": "c",
                "canonical_value": "p",
                "mapping_status": "user_confirmed",
                "confirmation_reference": "m",
            }],
            "status_mappings": [{
                "source_value": "a",
                "canonical_value": "approved",
                "mapping_status": "user_confirmed",
                "confirmation_reference": "s",
            }],
            "events": [{
                "entity_id": "e",
                "event_id": f"x{index}",
                "event_timestamp": "2026-03-01T10:00Z",
                "source_event_type": "c",
                "event_type": "p",
                "source_status": "a",
                "status": "approved",
                "source_reference": "x",
            } for index in range(10_000)],
        }
        input_path = self.root / "ten-thousand-events.json"
        input_path.write_text(
            json.dumps(data, ensure_ascii=True, separators=(",", ":")),
            encoding="utf-8",
        )
        self.assertLessEqual(input_path.stat().st_size, MAX_FILE_BYTES)

        outputs = []
        statuses = []
        for _ in range(2):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                statuses.append(main([str(input_path)]))
            outputs.append(output.getvalue())

        self.assertEqual(statuses, [0, 0])
        self.assertEqual(outputs[0], outputs[1])
        output_bytes = len(outputs[0].encode("utf-8"))
        self.assertLess(output_bytes, MAX_OUTPUT_BYTES)

        def reject_float(value):
            self.fail(f"Output contains a JSON floating-point value: {value}")

        report = json.loads(outputs[0], parse_float=reject_float)
        self.assertEqual(report["schema_version"], OUTPUT_SCHEMA)
        self.assertEqual(report["analysis_status"], "calculated_with_warnings")
        self.assertEqual(report["decline_rate"]["calculation_status"], "calculated")
        self.assertEqual(len(report["provenance_registry"]), 10_000)
        self.assertEqual(
            [item["input_row"] for item in report["provenance_registry"]],
            list(range(1, 10_001)),
        )
        self.assertEqual(
            len({item["provenance_id"] for item in report["provenance_registry"]}),
            10_000,
        )
        self.assertEqual(
            report["status_counts"]["approved"]["count"], 10_000
        )
        self.assertEqual(report["status_counts_scope"], "decline_rate_eligible")
        self.assertNotIn("mapping_confirmation_references", outputs[0])
        self.assertTrue(all(
            set(item["mapping_ids"]) <= {"event_type", "status"}
            for item in report["provenance_registry"]
        ))
        self.assertEqual(len(report["mapping_definitions"]["event_type"]), 1)
        self.assertEqual(len(report["mapping_definitions"]["status"]), 1)
        self.assert_provenance_references_resolve(report)

    def test_output_limit_returns_explicit_error_envelope_and_exit_code(self):
        input_path = self.root / "output-too-large.json"
        input_path.write_text(
            json.dumps(package([event("one")]), separators=(",", ":")),
            encoding="utf-8",
        )
        output = io.StringIO()
        with mock.patch("calculate_operational_metrics.MAX_OUTPUT_BYTES", 512):
            with contextlib.redirect_stdout(output):
                exit_code = main([str(input_path)])
        report = json.loads(output.getvalue())
        self.assertEqual(exit_code, 4)
        self.assertEqual(report["analysis_status"], "output_too_large")
        self.assertEqual(report["error"]["code"], "output_too_large")
        self.assertEqual(
            set(report), {"schema_version", "analysis_status", "error"}
        )
        self.assertLessEqual(len(output.getvalue().encode("utf-8")), 512)
        self.assertNotIn("provenance_registry", report)
        self.assertNotIn("decline_rate", report)

    def test_malformed_json_duplicate_keys_and_nonfinite_values_are_rejected(self):
        cases = (
            ('{"schema_version":"x","schema_version":"y"}', 4),
            ('{"value":NaN}', 4),
            ('{"value":Infinity}', 4),
            ('{"value":1.25}', 4),
            ("{", 4),
        )
        for index, (text, expected) in enumerate(cases):
            with self.subTest(text=text):
                path = self.root / f"malformed-{index}.json"
                path.write_text(text, encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main([str(path)]), expected)

    def test_unsupported_schema_is_invalid(self):
        data = package()
        data["schema_version"] = "operational-events.v2"
        self.assertEqual(calculate_package(data)["analysis_status"], "invalid_input")

    def test_file_size_and_record_count_limits(self):
        large = self.root / "large.json"
        large.write_bytes(b" " * (MAX_FILE_BYTES + 1))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(large)]), 4)
        data = package([{}] * (MAX_EVENTS + 1))
        report = calculate_package(data)
        self.assertEqual(report["analysis_status"], "invalid_input")
        self.assertEqual(report["input_row_count"], MAX_EVENTS + 1)

    def test_cli_example_matches_expected_fixture(self):
        input_path = EXAMPLES_DIR / "operational_events_input.json"
        expected = json.loads(
            (EXAMPLES_DIR / "operational_metrics_output.json").read_text(encoding="utf-8")
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([str(input_path)])
        self.assertEqual(status, 0)
        actual = json.loads(output.getvalue())
        self.assertEqual(actual, expected)
        self.assertNotIn("ratios", actual)
        self.assertNotIn("sustainability_score", actual)


if __name__ == "__main__":
    unittest.main()
