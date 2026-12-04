import contextlib
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal, Inexact, Rounded, localcontext
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(SCRIPT_DIR))

from normalize_financial_facts import (  # noqa: E402
    DECIMAL_CONTEXT,
    MAX_FILE_BYTES,
    main,
    prepare_file,
    prepare_package,
)


def mapping_confirmation():
    return {
        "reference": "map-1",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "mapping-policy.v1",
    }


def sign_confirmation(treatment="preserve_reported_sign"):
    return {
        "reference": "sign-1",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "sign-policy.v1",
        "treatment": treatment,
        "reason": "Source sign confirmed.",
    }


def fact(fact_id="revenue", concept="revenue", amount="100.00"):
    return {
        "fact_id": fact_id,
        "entity_id": "demo-co",
        "reporting_boundary": "demo-co-only",
        "statement_type": "income_statement",
        "period_start": "2026-01-01",
        "period_end": "2026-03-31",
        "reporting_date": None,
        "accounting_framework": "IFRS for SMEs",
        "framework_metadata_status": "user_declared",
        "framework_version": None,
        "original_account_label": concept.replace("_", " ").title(),
        "canonical_concept": concept,
        "proposed_concept": None,
        "mapping_status": "user_confirmed",
        "mapping_confirmation": mapping_confirmation(),
        "reported_amount": amount,
        "currency_code": "EUR",
        "unit": "currency",
        "scale_multiplier": "1",
        "scale_source": "Statement header declares base units.",
        "scale_confirmation_reference": "scale-1",
        "sign_confirmation": None,
        "source_file_reference": "upload-1/statement.json",
        "source_row_reference": "record-2",
        "notes": None,
        "source_provenance": "Q1 2026 statement.",
    }


def package(*facts):
    return {"schema_version": "financial-facts.v1", "facts": list(facts)}


def prepared(*facts):
    return prepare_package(package(*facts))


def result(report, index=0):
    return report["facts"][index]


def issue_codes(item):
    return {entry["code"] for entry in item["issues"]}


class FinancialNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def test_scale_one_and_reported_format_are_preserved(self):
        report = prepared(fact(amount="100.00"))
        item = result(report)
        self.assertEqual(report["preparation_status"], "prepared")
        self.assertEqual(item["reported_amount"], "100.00")
        self.assertEqual(item["normalized_amount"], "100")
        self.assertEqual(item["calculation_amount"], "100")
        self.assertEqual(item["scale_confirmation_reference"], "scale-1")

    def test_scale_normalizes_and_preserves_provenance(self):
        source = fact(amount="100.00")
        source["scale_multiplier"] = "1000"
        source["scale_source"] = "Statement reports thousands."
        source["scale_confirmation_reference"] = "scale-confirm-1000"
        item = result(prepared(source))
        self.assertEqual(item["reported_amount"], "100.00")
        self.assertEqual(item["normalized_amount"], "100000")
        self.assertEqual(item["calculation_amount"], "100000")
        self.assertEqual(item["scale_source"], source["scale_source"])
        self.assertEqual(item["scale_confirmation_reference"], "scale-confirm-1000")

    def test_fractional_multiplier_is_applied_exactly(self):
        source = fact(amount="1.5")
        source["scale_multiplier"] = "0.1"
        self.assertEqual(result(prepared(source))["normalized_amount"], "0.15")

    def test_scale_source_text_does_not_override_confirmed_multiplier(self):
        source = fact(amount="100")
        source["scale_multiplier"] = "1"
        source["scale_source"] = "Text mentions thousands; explicit factor remains 1."
        item = result(prepared(source))
        self.assertEqual(item["normalized_amount"], "100")
        self.assertEqual(item["scale_source"], source["scale_source"])

    def test_missing_scale_preserves_reported_value_and_blocks_derived_values(self):
        source = fact(amount="100")
        source["scale_multiplier"] = None
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertEqual(item["reported_amount"], "100")
        self.assertIsNone(item["normalized_amount"])
        self.assertIsNone(item["calculation_amount"])
        self.assertIn("scale_confirmation_missing", issue_codes(item))

    def test_missing_scale_confirmation_reference_blocks_normalization(self):
        source = fact()
        source["scale_confirmation_reference"] = None
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertIsNone(item["normalized_amount"])

    def test_missing_scale_source_blocks_normalization(self):
        source = fact()
        source["scale_source"] = ""
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertIsNone(item["normalized_amount"])

    def test_zero_and_negative_multipliers_are_invalid(self):
        for multiplier in ("0", "-1", "-0.1"):
            with self.subTest(multiplier=multiplier):
                source = fact()
                source["scale_multiplier"] = multiplier
                item = result(prepared(source))
                self.assertEqual(item["preparation_status"], "invalid_input")
                self.assertIn("invalid_scale_multiplier", issue_codes(item))

    def test_scale_string_over_limit_is_invalid(self):
        source = fact()
        source["scale_multiplier"] = "1" * 129
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("invalid_decimal", issue_codes(item))

    def test_maximum_input_length_and_derived_output_length_boundaries(self):
        source = fact(amount="1" + "0" * 127)
        source["scale_multiplier"] = "1" + "0" * 127
        maximum_input = result(prepared(source))
        self.assertEqual(maximum_input["preparation_status"], "prepared")
        self.assertEqual(len(maximum_input["normalized_amount"]), 255)
        allowed = result(prepared(fact(amount="1E+255")))
        blocked = result(prepared(fact(amount="1E+256")))
        self.assertEqual(len(allowed["normalized_amount"]), 256)
        self.assertEqual(allowed["preparation_status"], "prepared")
        self.assertEqual(blocked["preparation_status"], "invalid_input")

    def test_reported_amount_over_limit_is_invalid_and_retained(self):
        amount = "1" * 129
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["reported_amount"], amount)
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("invalid_decimal", issue_codes(item))

    def test_35_significant_digit_amount_is_rejected_without_rounding(self):
        amount = "12345678901234567890123456789012345"
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertEqual(item["reported_amount"], amount)
        self.assertIsNone(item["normalized_amount"])
        self.assertIsNone(item["calculation_amount"])
        self.assertIsNone(item["sign_normalization"])
        self.assertIn("decimal_precision_exceeded", issue_codes(item))
        self.assertIn(
            {
                "code": "decimal_precision_exceeded",
                "severity": "error",
                "field": "normalized_amount",
            },
            item["issues"],
        )

    def test_multiplication_that_discards_nonzero_digits_is_rejected(self):
        source = fact(amount="9" * 34)
        source["scale_multiplier"] = "2"
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("decimal_precision_exceeded", issue_codes(item))
        self.assertIsNone(item["normalized_amount"])
        self.assertIsNone(item["calculation_amount"])

    def test_exact_multiplication_within_34_significant_digits_is_prepared(self):
        amount = "1234567890123456789012345678901234"
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["preparation_status"], "prepared")
        self.assertEqual(item["normalized_amount"], amount)
        self.assertEqual(item["calculation_amount"], amount)

    def test_exact_trailing_zero_rounding_is_not_rejected_as_inexact(self):
        amount = "1.234567890123456789012345678901234000"
        with localcontext(DECIMAL_CONTEXT) as context:
            context.clear_flags()
            context.multiply(Decimal(amount), Decimal("1"))
            self.assertTrue(context.flags[Rounded])
            self.assertFalse(context.flags[Inexact])
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["preparation_status"], "prepared")
        self.assertEqual(
            item["normalized_amount"], "1.234567890123456789012345678901234"
        )
        self.assertEqual(item["calculation_amount"], item["normalized_amount"])

    def test_half_even_tie_with_nonzero_discarded_digit_is_rejected(self):
        amount = "1.0000000000000000000000000000000005"
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("decimal_precision_exceeded", issue_codes(item))

    def test_half_even_tie_with_odd_retained_digit_is_rejected(self):
        amount = "1.2345678901234567890123456789012355"
        item = result(prepared(fact(amount=amount)))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("decimal_precision_exceeded", issue_codes(item))

    def test_large_and_small_scientific_notation_become_plain_decimal(self):
        large = result(prepared(fact(amount="1E+100")))
        small = result(prepared(fact(amount="1E-100")))
        self.assertEqual(large["normalized_amount"], "1" + "0" * 100)
        self.assertEqual(small["normalized_amount"], "0." + "0" * 99 + "1")
        self.assertNotIn("E", large["normalized_amount"])
        self.assertNotIn("E", small["normalized_amount"])

    def test_derived_negative_zero_serializes_as_zero(self):
        source = fact(amount="-0.00")
        item = result(prepared(source))
        self.assertEqual(item["reported_amount"], "-0.00")
        self.assertEqual(item["normalized_amount"], "0")
        self.assertEqual(item["calculation_amount"], "0")

    def test_non_string_amount_types_are_invalid(self):
        for amount in (100, 1.5, True):
            with self.subTest(amount=amount):
                item = result(prepared(fact(amount=amount)))
                self.assertEqual(item["preparation_status"], "invalid_input")
                self.assertIn("invalid_decimal", issue_codes(item))

    def test_nonfinite_amount_text_is_invalid(self):
        for amount in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(amount=amount):
                item = result(prepared(fact(amount=amount)))
                self.assertEqual(item["preparation_status"], "invalid_input")

    def test_negative_cogs_is_normalized_only_in_calculation_amount(self):
        source = fact("cogs", "cost_of_goods_sold", "-60000.00")
        source["sign_confirmation"] = sign_confirmation(
            "normalize_cogs_to_positive_expense_magnitude"
        )
        item = result(prepared(source))
        self.assertEqual(item["reported_amount"], "-60000.00")
        self.assertEqual(item["normalized_amount"], "-60000")
        self.assertEqual(item["calculation_amount"], "60000")
        self.assertEqual(item["sign_normalization"], {
            "factor": "-1",
            "confirmation_reference": "sign-1",
        })

    def test_positive_cogs_needs_no_sign_transformation(self):
        item = result(prepared(fact("cogs", "cost_of_goods_sold", "60")))
        self.assertEqual(item["calculation_amount"], "60")
        self.assertIsNone(item["sign_normalization"])

    def test_negative_cogs_without_confirmation_blocks_calculation_amount(self):
        item = result(prepared(fact("cogs", "cost_of_goods_sold", "-60000")))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertEqual(item["normalized_amount"], "-60000")
        self.assertIsNone(item["calculation_amount"])

    def test_wrong_cogs_treatment_does_not_transform(self):
        source = fact("cogs", "cost_of_goods_sold", "-60000")
        source["sign_confirmation"] = sign_confirmation("preserve_reported_sign")
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertEqual(item["normalized_amount"], "-60000")
        self.assertIsNone(item["calculation_amount"])

    def test_negative_revenue_preserves_sign(self):
        source = fact(amount="-100")
        source["sign_confirmation"] = sign_confirmation()
        item = result(prepared(source))
        self.assertEqual(item["normalized_amount"], "-100")
        self.assertEqual(item["calculation_amount"], "-100")
        self.assertIsNone(item["sign_normalization"])

    def test_negative_liabilities_preserve_sign(self):
        source = fact("liabilities", "total_liabilities", "-20")
        source.update({
            "statement_type": "balance_sheet",
            "period_start": None,
            "period_end": None,
            "reporting_date": "2026-03-31",
        })
        source["sign_confirmation"] = sign_confirmation()
        item = result(prepared(source))
        self.assertEqual(item["normalized_amount"], "-20")
        self.assertEqual(item["calculation_amount"], "-20")

    def test_negative_operating_and_net_income_are_not_sign_normalized(self):
        for concept, amount in (("operating_income", "-8"), ("net_income", "-12")):
            with self.subTest(concept=concept):
                item = result(prepared(fact(concept, concept, amount)))
                self.assertEqual(item["preparation_status"], "prepared")
                self.assertEqual(item["calculation_amount"], amount)
                self.assertIsNone(item["sign_normalization"])

    def test_invalid_temporal_structure_is_rejected(self):
        source = fact()
        source["period_end"] = "2026-02-30"
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIsNone(item["normalized_amount"])
        self.assertIn("invalid_date", issue_codes(item))

    def test_invalid_framework_and_optional_metadata_types_are_rejected(self):
        for field, value in (
            ("framework_metadata_status", "inferred"),
            ("framework_metadata_status", []),
            ("statement_type", []),
            ("notes", {"unexpected": "object"}),
            ("source_provenance", 4),
        ):
            with self.subTest(field=field):
                source = fact()
                source[field] = value
                self.assertEqual(
                    result(prepared(source))["preparation_status"], "invalid_input"
                )

    def test_proposed_mapping_can_normalize_but_not_create_calculation_amount(self):
        source = fact()
        source.update({
            "canonical_concept": None,
            "proposed_concept": "revenue",
            "mapping_status": "proposed",
            "mapping_confirmation": None,
        })
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")
        self.assertEqual(item["normalized_amount"], "100")
        self.assertIsNone(item["calculation_amount"])
        self.assertEqual(item["mapping_status"], "proposed")

    def test_missing_amount_never_becomes_zero(self):
        source = fact()
        source.pop("reported_amount")
        item = result(prepared(source))
        self.assertIsNone(item["reported_amount"])
        self.assertIsNone(item["normalized_amount"])
        self.assertIsNone(item["calculation_amount"])
        self.assertEqual(item["preparation_status"], "needs_user_confirmation")

    def test_context_currency_source_and_confirmation_metadata_are_preserved(self):
        source = fact()
        report = prepared(source)
        item = result(report)
        for key in (
            "entity_id", "reporting_boundary", "statement_type", "period_start",
            "period_end", "accounting_framework", "framework_version",
            "currency_code", "source_file_reference", "source_row_reference",
            "mapping_confirmation", "scale_source", "scale_confirmation_reference",
        ):
            self.assertEqual(item[key], source[key])
        self.assertEqual(item["currency_code"], "EUR")
        self.assertEqual(len(report["facts"]), 1)

    def test_numeric_tokens_in_mapping_or_sign_confirmation_are_invalid(self):
        precise = "0.123456789012345678901234567890123456789"
        sign_fact = fact(amount="-100")
        sign_fact["sign_confirmation"] = sign_confirmation()
        cases = (
            (
                "mapping extra numeric",
                fact(),
                '"policy_version":"mapping-policy.v1"',
                '"policy_version":"mapping-policy.v1","extra_numeric":1.25',
                "mapping_confirmation.extra_numeric",
            ),
            (
                "mapping nested numeric",
                fact(),
                '"policy_version":"mapping-policy.v1"',
                '"policy_version":"mapping-policy.v1","extra":{"nested":['
                + precise + ']}',
                "mapping_confirmation.extra.nested[0]",
            ),
            (
                "sign extra numeric",
                sign_fact,
                '"policy_version":"sign-policy.v1"',
                '"policy_version":"sign-policy.v1","extra_numeric":1.25',
                "sign_confirmation.extra_numeric",
            ),
            (
                "sign nested numeric",
                sign_fact,
                '"policy_version":"sign-policy.v1"',
                '"policy_version":"sign-policy.v1","extra":{"nested":['
                + precise + ']}',
                "sign_confirmation.extra.nested[0]",
            ),
            (
                "mapping required numeric",
                fact(),
                '"reference":"map-1"',
                '"reference":123',
                "mapping_confirmation.reference",
            ),
            (
                "sign required numeric",
                sign_fact,
                '"reference":"sign-1"',
                '"reference":123',
                "sign_confirmation.reference",
            ),
        )
        path = self.root / "numeric-confirmation.json"
        for name, source, needle, replacement, field in cases:
            with self.subTest(case=name):
                raw = json.dumps(package(source), separators=(",", ":"))
                self.assertIn(needle, raw)
                raw = raw.replace(needle, replacement, 1)
                path.write_text(raw, encoding="utf-8")
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    exit_code = main([str(path)])
                report = json.loads(output.getvalue())
                item = report["facts"][0]
                self.assertEqual(exit_code, 4)
                self.assertEqual(report["preparation_status"], "invalid_input")
                self.assertEqual(item["preparation_status"], "invalid_input")
                self.assertIn({
                    "code": "invalid_confirmation",
                    "severity": "error",
                    "field": field,
                }, item["issues"])
                self.assertIsNone(item["normalized_amount"])
                self.assertIsNone(item["calculation_amount"])
                self.assertIsNone(item["sign_normalization"])
                self.assertNotIn("0.12345678901234568", output.getvalue())

    def test_string_extra_confirmation_properties_remain_valid(self):
        source = fact()
        source["mapping_confirmation"]["review_note"] = "Reviewed."
        sign_source = fact(amount="-100")
        sign_source["sign_confirmation"] = sign_confirmation()
        sign_source["sign_confirmation"]["review_note"] = "Reviewed."
        for source_fact, confirmation_field in (
            (source, "mapping_confirmation"),
            (sign_source, "sign_confirmation"),
        ):
            with self.subTest(field=confirmation_field):
                item = result(prepared(source_fact))
                self.assertEqual(item["preparation_status"], "prepared")
                expected_calculation = (
                    "-100" if confirmation_field == "sign_confirmation" else "100"
                )
                self.assertEqual(item["calculation_amount"], expected_calculation)
                self.assertEqual(
                    item[confirmation_field]["review_note"], "Reviewed."
                )

    def test_duplicate_fact_ids_are_blocked(self):
        report = prepared(fact(), fact())
        self.assertEqual(report["preparation_status"], "invalid_input")
        self.assertTrue(all(
            item["preparation_status"] == "invalid_input"
            and "duplicate_fact_id" in issue_codes(item)
            for item in report["facts"]
        ))

    def test_duplicate_canonical_contexts_require_reconciliation(self):
        report = prepared(fact(), fact("revenue-2"))
        self.assertEqual(report["preparation_status"], "needs_user_confirmation")
        self.assertTrue(all(
            item["preparation_status"] == "needs_user_confirmation"
            and item["calculation_amount"] is None
            and "duplicate_canonical_context" in issue_codes(item)
            for item in report["facts"]
        ))

    def test_currency_is_preserved_and_no_cross_fact_aggregation_occurs(self):
        first = fact("revenue-eur", amount="100")
        second = fact("revenue-usd", amount="200")
        second["currency_code"] = "USD"
        report = prepared(first, second)
        self.assertEqual(len(report["facts"]), 2)
        self.assertEqual(
            [item["currency_code"] for item in report["facts"]], ["EUR", "USD"]
        )
        self.assertNotIn("ratios", report)

    def test_unsafe_source_path_is_rejected(self):
        source = fact()
        source["source_file_reference"] = "../../outside.csv"
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("invalid_source_reference", issue_codes(item))

    def test_malformed_json_and_duplicate_keys_are_rejected(self):
        malformed = self.root / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        self.assertEqual(
            prepare_file(malformed)["preparation_status"], "invalid_input"
        )
        duplicate = self.root / "duplicate.json"
        duplicate.write_text(
            '{"schema_version":"financial-facts.v1",'
            '"schema_version":"financial-facts.v1","facts":[]}',
            encoding="utf-8",
        )
        self.assertEqual(
            prepare_file(duplicate)["package_issues"][0]["code"], "duplicate_json_key"
        )

    def test_wrong_root_schema_never_prepares_fact_amounts(self):
        data = package(fact())
        data["schema_version"] = "financial-facts.other"
        report = prepare_package(data)
        self.assertEqual(report["preparation_status"], "invalid_input")
        self.assertEqual(report["facts"], [])

    def test_nan_and_infinity_json_constants_are_rejected(self):
        for number in ("NaN", "Infinity", "-Infinity"):
            path = self.root / "number.json"
            path.write_text(
                '{"schema_version":"financial-facts.v1","facts":[{"reported_amount":'
                + number + '}]}',
                encoding="utf-8",
            )
            report = prepare_file(path)
            self.assertEqual(report["preparation_status"], "invalid_input")
            self.assertEqual(report["package_issues"][0]["code"], "nonstandard_json_constant")

    def test_json_numeric_amounts_and_scales_are_field_level_invalid_decimal(self):
        source = package(fact())
        raw = json.dumps(source, separators=(",", ":"))
        for field, literal in (
            ("reported_amount", "100"),
            ("reported_amount", "100.25"),
            ("reported_amount", "1e2"),
            ("reported_amount", "1e9999"),
            ("reported_amount", "1e-9999"),
            ("reported_amount", '{"extreme":1e9999}'),
            ("scale_multiplier", "1"),
        ):
            with self.subTest(field=field, literal=literal):
                current = raw
                quoted_value = json.dumps(source["facts"][0][field], separators=(",", ":"))
                current = current.replace(
                    f'"{field}":{quoted_value}', f'"{field}":{literal}', 1
                )
                path = self.root / "numeric-field.json"
                path.write_text(current, encoding="utf-8")
                report = prepare_file(path)
                self.assertEqual(report["preparation_status"], "invalid_input")
                self.assertEqual(report["facts"][0]["preparation_status"], "invalid_input")
                self.assertIn("invalid_decimal", issue_codes(report["facts"][0]))
                self.assertIsNone(report["facts"][0][field])
                json.dumps(report, allow_nan=False)

    def test_unknown_root_json_numbers_are_ignored_with_warning(self):
        precise_number = "0.123456789012345678901234567890123456789"
        path = self.root / "root-unknown-number.json"
        path.write_text(
            '{"schema_version":"financial-facts.v1","extra_numeric":'
            + precise_number + ',"facts":['
            + json.dumps(fact(), separators=(",", ":")) + ']}',
            encoding="utf-8",
        )
        report = prepare_file(path)
        self.assertEqual(report["preparation_status"], "prepared_with_warnings")
        self.assertEqual(report["package_issues"][0]["code"], "unknown_root_field")
        self.assertNotIn(precise_number, json.dumps(report))
        self.assertNotIn("extra_numeric", report["facts"][0])

    def test_unknown_fact_json_numbers_are_rejected_without_rounding(self):
        cases = (
            ("1.25", "extra_numeric"),
            ("0.123456789012345678901234567890123456789", "extra_numeric"),
            ("1e9999", "extra_numeric"),
            ('{"nested":[1.25]}', "extra_numeric.nested[0]"),
        )
        path = self.root / "fact-unknown-number.json"
        for token, field in cases:
            with self.subTest(token=token):
                raw = json.dumps(package(fact()), separators=(",", ":")).replace(
                    '"source_provenance":"Q1 2026 statement."',
                    '"source_provenance":"Q1 2026 statement.","extra_numeric":'
                    + token,
                    1,
                )
                path.write_text(raw, encoding="utf-8")
                report = prepare_file(path)
                self.assertEqual(report["preparation_status"], "invalid_input")
                self.assertEqual(report["facts"], [])
                self.assertEqual(
                    report["package_issues"],
                    [{
                        "code": "unsupported_fact_json_number",
                        "severity": "error",
                        "field": f"facts[0].{field}",
                    }],
                )
                self.assertNotIn(token, json.dumps(report))
                json.dumps(report, allow_nan=False)

    def test_oversized_input_is_rejected(self):
        path = self.root / "large.json"
        path.write_bytes(b" " * (MAX_FILE_BYTES + 1))
        report = prepare_file(path)
        self.assertEqual(report["preparation_status"], "invalid_input")
        self.assertEqual(report["package_issues"][0]["code"], "input_too_large")

    def test_derived_amount_limit_and_arithmetic_exceptions_are_safe(self):
        excessive = result(prepared(fact(amount="1E+256")))
        self.assertEqual(excessive["preparation_status"], "invalid_input")
        self.assertIn("derived_amount_too_large", issue_codes(excessive))
        amount = fact(amount="10")
        amount["scale_multiplier"] = "1E+999999"
        overflow = result(prepared(amount))
        self.assertEqual(overflow["preparation_status"], "invalid_input")
        self.assertIn("decimal_arithmetic_error", issue_codes(overflow))
        underflow_amount = fact(amount="1E-128")
        underflow_amount["scale_multiplier"] = "1E-999999"
        underflow = result(prepared(underflow_amount))
        self.assertEqual(underflow["preparation_status"], "invalid_input")
        self.assertIn("decimal_arithmetic_error", issue_codes(underflow))
        self.assertNotIn("decimal_precision_exceeded", issue_codes(underflow))

    def test_precision_failure_overrides_confirmation_and_clears_all_derived_values(self):
        source = fact(amount="-" + "12345678901234567890123456789012345")
        item = result(prepared(source))
        self.assertEqual(item["preparation_status"], "invalid_input")
        self.assertIn("sign_confirmation_required", issue_codes(item))
        self.assertIn("decimal_precision_exceeded", issue_codes(item))
        self.assertIsNone(item["normalized_amount"])
        self.assertIsNone(item["calculation_amount"])
        self.assertIsNone(item["sign_normalization"])

    def test_precision_failure_sets_package_invalid_and_cli_exit_code_four(self):
        source = package(fact(amount="12345678901234567890123456789012345"))
        path = self.root / "precision-loss.json"
        path.write_text(json.dumps(source), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main([str(path)])
        report = json.loads(output.getvalue())
        self.assertEqual(exit_code, 4)
        self.assertEqual(report["preparation_status"], "invalid_input")
        self.assertEqual(result(report)["preparation_status"], "invalid_input")
        self.assertIn("decimal_precision_exceeded", issue_codes(result(report)))

    def test_cli_valid_example_returns_zero_and_emits_prepared_schema(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([str(EXAMPLES_DIR / "financial_facts_normalization_input.json")])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["schema_version"], "financial-facts-prepared.v1")
        self.assertEqual(report["preparation_status"], "prepared")

    def test_output_size_failure_is_explicit(self):
        with mock.patch("normalize_financial_facts.MAX_OUTPUT_BYTES", 10):
            report = prepared(fact())
        self.assertEqual(report["preparation_status"], "invalid_input")
        self.assertEqual(report["package_issues"][0]["code"], "output_too_large")
        self.assertEqual(report["facts"], [])


if __name__ == "__main__":
    unittest.main()
