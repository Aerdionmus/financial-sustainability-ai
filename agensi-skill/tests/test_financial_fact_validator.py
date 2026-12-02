import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(SCRIPT_DIR))

from validate_financial_facts import (  # noqa: E402
    MAX_FILE_BYTES,
    OUTPUT_VERSION,
    main,
    validate_file,
    validate_package,
)


def mapping_confirmation():
    return {
        "reference": "map-confirm-1",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "mapping-policy.v1",
    }


def sign_confirmation(treatment="preserve_reported_sign"):
    return {
        "reference": "sign-confirm-1",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "sign-policy.v1",
        "treatment": treatment,
        "reason": "User reviewed the source statement sign.",
    }


def income_fact(fact_id="fact-revenue", concept="revenue", amount="100000"):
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
        "scale_confirmation_reference": "scale-confirm-1",
        "sign_confirmation": None,
        "source_file_reference": "upload-1/income.csv",
        "source_row_reference": "record-2",
        "notes": None,
        "source_provenance": "Income statement Q1 2026.",
    }


def balance_fact(fact_id="fact-assets", concept="total_assets", amount="100000"):
    fact = income_fact(fact_id, concept, amount)
    fact.update({
        "statement_type": "balance_sheet",
        "period_start": None,
        "period_end": None,
        "reporting_date": "2026-03-31",
    })
    return fact


def package(*facts):
    return {"schema_version": "financial-facts.v1", "facts": list(facts)}


def codes(result):
    return {issue["code"] for issue in result["issues"]}


class FinancialFactValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def test_valid_confirmed_financial_fact_package(self):
        report = validate_package(package(
            income_fact(), income_fact("fact-cogs", "cost_of_goods_sold", "60000")
        ))
        self.assertEqual(report["schema_version"], OUTPUT_VERSION)
        self.assertEqual(report["validation_status"], "valid")
        self.assertEqual(report["input_summary"]["valid_fact_count"], 2)

    def test_valid_example_matches_its_validation_output(self):
        actual = validate_file(EXAMPLES_DIR / "financial_facts_valid.json")
        expected = json.loads(
            (EXAMPLES_DIR / "financial_fact_validation_output.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(actual, expected)

    def test_invalid_root_schema_version(self):
        data = package(income_fact())
        data["schema_version"] = "financial-facts.v2"
        report = validate_package(data)
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("unsupported_schema_version", {i["code"] for i in report["package_issues"]})

    def test_empty_facts_array_is_invalid_not_successful_empty_analysis(self):
        report = validate_package(package())
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("empty_facts", {i["code"] for i in report["package_issues"]})

    def test_duplicate_fact_ids_invalidate_all_occurrences(self):
        report = validate_package(package(income_fact(), income_fact()))
        self.assertEqual(report["validation_status"], "invalid")
        self.assertEqual(report["input_summary"]["invalid_fact_count"], 2)
        self.assertTrue(all("duplicate_fact_id" in codes(r) for r in report["fact_results"]))

    def test_missing_fact_id_is_invalid_and_entity_boundary_need_confirmation(self):
        fact = income_fact()
        del fact["fact_id"]
        fact.pop("entity_id")
        fact["reporting_boundary"] = ""
        report = validate_package(package(fact))
        self.assertEqual(report["validation_status"], "invalid")
        self.assertEqual(report["fact_results"][0]["status"], "invalid_input")
        self.assertIn("invalid_fact_id", codes(report["fact_results"][0]))
        self.assertIn("missing_required_field", codes(report["fact_results"][0]))

    def test_missing_entity_and_boundary_are_incomplete_staged_fields(self):
        fact = income_fact()
        fact.pop("entity_id")
        fact.pop("reporting_boundary")
        report = validate_package(package(fact))
        result = report["fact_results"][0]
        self.assertEqual(report["validation_status"], "needs_user_confirmation")
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("missing_required_field", codes(result))

    def test_invalid_statement_type(self):
        fact = income_fact()
        fact["statement_type"] = "cash"
        report = validate_package(package(fact))
        self.assertEqual(report["fact_results"][0]["status"], "invalid_input")
        self.assertIn("invalid_statement_type", codes(report["fact_results"][0]))

    def test_valid_income_statement_temporal_structure(self):
        report = validate_package(package(income_fact()))
        self.assertEqual(report["fact_results"][0]["status"], "valid")

    def test_reversed_reporting_period_is_invalid(self):
        fact = income_fact()
        fact["period_start"], fact["period_end"] = "2026-04-01", "2026-03-31"
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("reversed_reporting_period", codes(result))

    def test_missing_flow_dates_need_confirmation(self):
        fact = income_fact()
        fact["period_start"] = None
        fact.pop("period_end")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("missing_temporal_field", codes(result))

    def test_invalid_balance_sheet_reporting_date(self):
        fact = balance_fact()
        fact["reporting_date"] = "2026-02-30"
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("invalid_date", codes(result))

    def test_contradictory_temporal_fields_are_invalid(self):
        fact = balance_fact()
        fact["period_start"] = "2026-01-01"
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("contradictory_temporal_fields", codes(result))

    def test_valid_user_declared_framework(self):
        result = validate_package(package(income_fact()))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_explicit_unknown_framework_and_version_are_valid(self):
        fact = income_fact()
        fact["accounting_framework"] = None
        fact["framework_version"] = None
        fact["framework_metadata_status"] = "unknown"
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_invalid_framework_metadata_combinations(self):
        cases = []
        declared_missing = income_fact()
        declared_missing["accounting_framework"] = None
        cases.append((declared_missing, "framework_metadata_invalid"))
        unknown_declared = income_fact()
        unknown_declared["framework_metadata_status"] = "unknown"
        unknown_declared["accounting_framework"] = "IFRS"
        cases.append((unknown_declared, "framework_metadata_invalid"))
        unknown_missing_key = income_fact()
        unknown_missing_key["framework_metadata_status"] = "unknown"
        unknown_missing_key.pop("framework_version")
        unknown_missing_key["accounting_framework"] = None
        cases.append((unknown_missing_key, "framework_metadata_invalid"))
        for fact, expected in cases:
            with self.subTest(fact=fact):
                result = validate_package(package(fact))["fact_results"][0]
                self.assertEqual(result["status"], "invalid_input")
                self.assertIn(expected, codes(result))

    def test_confirmed_canonical_mapping(self):
        report = validate_package(package(income_fact()))
        self.assertEqual(report["fact_results"][0]["status"], "valid")

    def test_proposed_mapping_requires_confirmation(self):
        fact = income_fact()
        fact["canonical_concept"] = None
        fact["proposed_concept"] = "revenue"
        fact["mapping_status"] = "proposed"
        fact["mapping_confirmation"] = None
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("mapping_not_confirmed", codes(result))

    def test_confirmed_mapping_without_confirmation_metadata_is_invalid(self):
        fact = income_fact()
        fact["mapping_confirmation"] = None
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("mapping_confirmation_missing", codes(result))

    def test_concept_statement_type_mismatch_is_invalid(self):
        fact = balance_fact(concept="revenue")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("concept_statement_mismatch", codes(result))

    def test_valid_decimal_string_amount(self):
        result = validate_package(package(income_fact(amount="123.4500")))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_json_numeric_amount_is_rejected(self):
        fact = income_fact()
        fact["reported_amount"] = 123.45
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "invalid_input")
        self.assertIn("invalid_decimal", codes(result))

    def test_nan_and_infinity_constants_are_rejected(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            path = self.root / "constant.json"
            path.write_text(
                '{"schema_version":"financial-facts.v1","facts":['
                '{"reported_amount":' + constant + '}]}',
                encoding="utf-8",
            )
            report = validate_file(path)
            self.assertEqual(report["validation_status"], "invalid")
            self.assertIn(
                "nonstandard_json_constant",
                {issue["code"] for issue in report["package_issues"]},
            )

    def test_missing_amount_requires_confirmation_and_is_not_zero(self):
        fact = income_fact()
        fact.pop("reported_amount")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("missing_required_field", codes(result))

    def test_positive_scale_multiplier_is_valid(self):
        fact = income_fact()
        fact["scale_multiplier"] = "1000"
        fact["scale_source"] = "Statement declares amounts in thousands."
        fact["scale_confirmation_reference"] = "scale-confirmation-1000"
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_zero_and_negative_scale_multipliers_are_invalid(self):
        for value in ("0", "-1", "-0.5"):
            fact = income_fact()
            fact["scale_multiplier"] = value
            result = validate_package(package(fact))["fact_results"][0]
            self.assertEqual(result["status"], "invalid_input")
            self.assertIn("invalid_scale_multiplier", codes(result))

    def test_missing_scale_confirmation_requires_confirmation(self):
        for field in ("scale_source", "scale_confirmation_reference"):
            with self.subTest(field=field):
                fact = income_fact()
                fact[field] = None
                result = validate_package(package(fact))["fact_results"][0]
                self.assertEqual(result["status"], "needs_user_confirmation")
                self.assertIn("missing_required_field", codes(result))

    def test_negative_operating_income_is_valid_without_sign_normalization(self):
        fact = income_fact(concept="operating_income", amount="-8000")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")
        self.assertNotIn("sign_confirmation_required", codes(result))

    def test_negative_net_income_is_valid_without_sign_normalization(self):
        fact = income_fact(concept="net_income", amount="-12000")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")
        self.assertNotIn("sign_confirmation_required", codes(result))

    def test_negative_revenue_without_sign_confirmation_is_blocked(self):
        fact = income_fact(amount="-100000")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("sign_confirmation_required", codes(result))

    def test_negative_revenue_with_preserve_confirmation_is_valid(self):
        fact = income_fact(amount="-100000")
        fact["sign_confirmation"] = sign_confirmation()
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_negative_cogs_without_normalization_confirmation_is_blocked(self):
        fact = income_fact(concept="cost_of_goods_sold", amount="-60000")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("sign_confirmation_required", codes(result))

    def test_negative_cogs_with_correct_confirmation_is_valid_without_mutation(self):
        fact = income_fact(concept="cost_of_goods_sold", amount="-60000")
        fact["sign_confirmation"] = sign_confirmation(
            "normalize_cogs_to_positive_expense_magnitude"
        )
        report = validate_package(package(fact))
        self.assertEqual(report["fact_results"][0]["status"], "valid")
        self.assertEqual(fact["reported_amount"], "-60000")
        self.assertNotIn("normalized_amount", report)

    def test_negative_total_liabilities_without_confirmation_is_blocked(self):
        fact = balance_fact(concept="total_liabilities", amount="-100000")
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("sign_confirmation_required", codes(result))

    def test_negative_total_liabilities_with_preserve_confirmation_is_valid(self):
        fact = balance_fact(concept="total_liabilities", amount="-100000")
        fact["sign_confirmation"] = sign_confirmation()
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "valid")

    def test_all_other_unusual_negative_balances_require_preserve_confirmation(self):
        for concept in ("current_assets", "current_liabilities", "total_assets"):
            with self.subTest(concept=concept):
                fact = balance_fact(concept=concept, amount="-100")
                without = validate_package(package(fact))["fact_results"][0]
                self.assertEqual(without["status"], "needs_user_confirmation")
                fact["sign_confirmation"] = sign_confirmation()
                with_confirmation = validate_package(package(fact))["fact_results"][0]
                self.assertEqual(with_confirmation["status"], "valid")

    def test_wrong_sign_confirmation_treatment_requires_confirmation(self):
        fact = income_fact(amount="-100")
        fact["sign_confirmation"] = sign_confirmation(
            "normalize_cogs_to_positive_expense_magnitude"
        )
        result = validate_package(package(fact))["fact_results"][0]
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertIn("sign_confirmation_treatment_mismatch", codes(result))

    def test_duplicate_canonical_facts_require_reconciliation(self):
        first = income_fact()
        second = income_fact("fact-revenue-2")
        report = validate_package(package(first, second))
        self.assertEqual(report["validation_status"], "needs_user_confirmation")
        self.assertTrue(all(
            result["status"] == "needs_user_confirmation"
            and "duplicate_canonical_context" in codes(result)
            for result in report["fact_results"]
        ))

    def test_different_entities_are_not_duplicate_canonical_facts(self):
        first = income_fact()
        second = income_fact("fact-other-entity")
        second["entity_id"] = "other-co"
        report = validate_package(package(first, second))
        self.assertEqual(report["validation_status"], "valid")
        self.assertFalse(any(
            "duplicate_canonical_context" in codes(result)
            for result in report["fact_results"]
        ))

    def test_duplicate_json_object_keys_are_rejected(self):
        path = self.root / "duplicate-key.json"
        path.write_text(
            '{"schema_version":"financial-facts.v1",'
            '"schema_version":"financial-facts.v1","facts":[]}',
            encoding="utf-8",
        )
        report = validate_file(path)
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("duplicate_json_key", {i["code"] for i in report["package_issues"]})

    def test_oversized_input_is_rejected(self):
        path = self.root / "oversized.json"
        path.write_bytes(b" " * (MAX_FILE_BYTES + 1))
        report = validate_file(path)
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("input_too_large", {i["code"] for i in report["package_issues"]})

    def test_malformed_json_is_handled_without_echoing_input(self):
        path = self.root / "malformed.json"
        path.write_text('{"private-value": "do-not-echo"', encoding="utf-8")
        report = validate_file(path)
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("malformed_json", {i["code"] for i in report["package_issues"]})
        self.assertNotIn("do-not-echo", json.dumps(report))

    def test_unreadable_input_has_distinct_status_code(self):
        report = validate_file(self.root / "does-not-exist.json")
        self.assertEqual(report["validation_status"], "invalid")
        self.assertIn("input_unreadable", {i["code"] for i in report["package_issues"]})

    def test_cli_valid_confirmation_and_invalid_exit_codes(self):
        cases = [
            (package(income_fact()), 0),
            (package({**income_fact(), "mapping_status": "unmapped",
                      "canonical_concept": None, "mapping_confirmation": None}), 3),
            ({"schema_version": "wrong", "facts": []}, 4),
        ]
        for index, (data, expected) in enumerate(cases):
            path = self.root / f"cli-{index}.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main([str(path)])
            self.assertEqual(code, expected)
            self.assertEqual(json.loads(stdout.getvalue())["schema_version"], OUTPUT_VERSION)

    def test_cli_help_succeeds(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                main(["--help"])
        self.assertEqual(raised.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
