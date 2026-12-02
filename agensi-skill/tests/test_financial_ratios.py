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

from calculate_financial_ratios import (  # noqa: E402
    MAX_FILE_BYTES,
    OUTPUT_SCHEMA,
    calculate_file,
    calculate_package,
    main,
)


def mapping_confirmation(fact_id):
    return {
        "reference": f"mapping-{fact_id}",
        "confirmed_at": "2026-04-15T10:00:00Z",
        "policy_version": "mapping-policy.v1",
    }


def fact(fact_id, concept, amount, *, statement="income_statement"):
    flow = statement == "income_statement"
    normalized = amount.rstrip("0").rstrip(".") if "." in amount else amount
    return {
        "fact_id": fact_id,
        "entity_id": "demo-co",
        "reporting_boundary": "demo-co-only",
        "statement_type": statement,
        "period_start": "2026-01-01" if flow else None,
        "period_end": "2026-03-31" if flow else None,
        "reporting_date": None if flow else "2026-03-31",
        "accounting_framework": "IFRS for SMEs",
        "framework_metadata_status": "user_declared",
        "framework_version": None,
        "original_account_label": concept.replace("_", " ").title(),
        "canonical_concept": concept,
        "proposed_concept": None,
        "mapping_status": "user_confirmed",
        "mapping_confirmation": mapping_confirmation(fact_id),
        "reported_amount": amount,
        "currency_code": "EUR",
        "unit": "currency",
        "scale_multiplier": "1",
        "scale_source": "Statement header declares base currency units.",
        "scale_confirmation_reference": f"scale-{fact_id}",
        "sign_confirmation": None,
        "source_file_reference": "upload-1/statement.csv",
        "source_row_reference": f"record-{fact_id}",
        "notes": None,
        "source_provenance": "Q1 2026 statement.",
        "normalized_amount": normalized,
        "sign_normalization": None,
        "calculation_amount": normalized,
        "preparation_status": "prepared",
        "issues": [],
    }


def valid_facts():
    return [
        fact("revenue", "revenue", "100000.00"),
        fact("cogs", "cost_of_goods_sold", "60000"),
        fact("operating", "operating_income", "-8000"),
        fact("net", "net_income", "-12000"),
        fact("current-assets", "current_assets", "150000", statement="balance_sheet"),
        fact("current-liabilities", "current_liabilities", "100000", statement="balance_sheet"),
        fact("liabilities", "total_liabilities", "600000", statement="balance_sheet"),
        fact("assets", "total_assets", "1000000", statement="balance_sheet"),
    ]


def package(facts=None):
    return {
        "schema_version": "financial-facts-prepared.v1",
        "input_schema_version": "financial-facts.v1",
        "preparation_status": "prepared",
        "facts": valid_facts() if facts is None else facts,
        "package_issues": [],
    }


def ratio(report, ratio_id):
    return next(item for item in report["ratios"] if item["ratio_id"] == ratio_id)


def source_by_id(item, fact_id):
    return next(ref for ref in item["source_references"] if ref["fact_id"] == fact_id)


class FinancialRatioTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def test_all_five_ratios_calculate_from_prepared_facts(self):
        report = calculate_package(package())
        self.assertEqual(report["schema_version"], OUTPUT_SCHEMA)
        self.assertEqual(
            [item["ratio_id"] for item in report["ratios"]],
            [
                "gross_profit_margin", "operating_profit_margin", "net_profit_margin",
                "current_ratio", "debt_ratio",
            ],
        )
        self.assertEqual(
            [item["value"] for item in report["ratios"]],
            ["40", "-8", "-12", "1.5", "0.6"],
        )
        self.assertEqual(
            [item["display_value"] for item in report["ratios"]],
            ["40.00", "-8.00", "-12.00", "1.50", "60.00"],
        )
        self.assertTrue(all(item["status"] == "calculated" for item in report["ratios"]))

    def test_gross_margin_uses_revenue_then_cogs_lineage(self):
        item = ratio(calculate_package(package()), "gross_profit_margin")
        self.assertEqual(item["input_fact_ids"], ["revenue", "cogs"])
        self.assertEqual(
            [ref["fact_id"] for ref in item["source_references"]],
            item["input_fact_ids"],
        )
        self.assertEqual(item["formula"], "(revenue - cost_of_goods_sold) / revenue * 100")

    def test_operating_and_net_losses_remain_negative(self):
        report = calculate_package(package())
        for ratio_id, expected in (
            ("operating_profit_margin", "-8"),
            ("net_profit_margin", "-12"),
        ):
            item = ratio(report, ratio_id)
            self.assertEqual(item["value"], expected)
            self.assertFalse(any("unusual negative" in text for text in item["limitations"]))

    def test_positive_operating_margin(self):
        facts = valid_facts()
        facts[2].update({
            "reported_amount": "12000",
            "normalized_amount": "12000",
            "calculation_amount": "12000",
        })
        self.assertEqual(
            ratio(calculate_package(package(facts)), "operating_profit_margin")["value"],
            "12",
        )

    def test_current_ratio_and_debt_fraction_display(self):
        report = calculate_package(package())
        current = ratio(report, "current_ratio")
        debt = ratio(report, "debt_ratio")
        self.assertEqual((current["value"], current["unit"], current["display_unit"]), ("1.5", "multiple", "x"))
        self.assertEqual((debt["value"], debt["display_value"], debt["unit"]), ("0.6", "60.00", "ratio"))

    def test_missing_each_required_concept_is_insufficient_data(self):
        for concept, ratio_id in (
            ("revenue", "gross_profit_margin"),
            ("cost_of_goods_sold", "gross_profit_margin"),
            ("operating_income", "operating_profit_margin"),
            ("net_income", "net_profit_margin"),
            ("current_assets", "current_ratio"),
            ("current_liabilities", "current_ratio"),
            ("total_liabilities", "debt_ratio"),
            ("total_assets", "debt_ratio"),
        ):
            with self.subTest(concept=concept):
                facts = [item for item in valid_facts() if item["canonical_concept"] != concept]
                item = ratio(calculate_package(package(facts)), ratio_id)
                self.assertEqual(item["status"], "insufficient_data")
                self.assertEqual(item["reason"]["code"], "missing_input")

    def test_zero_denominators_are_not_calculated(self):
        cases = (
            ("revenue", "0", "gross_profit_margin"),
            ("current_liabilities", "0", "current_ratio"),
            ("total_assets", "0", "debt_ratio"),
        )
        for concept, amount, ratio_id in cases:
            with self.subTest(concept=concept):
                facts = valid_facts()
                next(f for f in facts if f["canonical_concept"] == concept).update({
                    "reported_amount": amount, "normalized_amount": amount,
                    "calculation_amount": amount,
                })
                item = ratio(calculate_package(package(facts)), ratio_id)
                self.assertEqual(item["status"], "not_calculated")
                self.assertEqual(item["reason"]["code"], "zero_denominator")
                self.assertIsNone(item["value"])

    def test_invalid_decimal_and_null_calculation_amount_are_blocked(self):
        for field, value in (("calculation_amount", "not-a-number"), ("calculation_amount", None)):
            with self.subTest(field=field, value=value):
                facts = valid_facts()
                facts[0][field] = value
                result = ratio(calculate_package(package(facts)), "gross_profit_margin")
                self.assertEqual(result["status"], "invalid_input")
                self.assertIsNone(result["value"])

    def test_proposed_mapping_is_not_promoted(self):
        facts = valid_facts()
        revenue = facts[0]
        revenue.update({
            "canonical_concept": None,
            "proposed_concept": "revenue",
            "mapping_status": "proposed",
            "mapping_confirmation": None,
            "calculation_amount": None,
            "preparation_status": "needs_user_confirmation",
            "issues": [{
                "code": "mapping_not_confirmed",
                "severity": "confirmation_required",
                "field": "mapping_status",
            }],
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "mapping_unconfirmed")
        self.assertIn("revenue", item["input_fact_ids"])

    def test_duplicate_candidates_require_reconciliation(self):
        facts = valid_facts()
        duplicate = dict(facts[0], fact_id="revenue-copy", source_row_reference="record-copy")
        duplicate["source_file_reference"] = "upload-2/statement.csv"
        duplicate["mapping_confirmation"] = mapping_confirmation("revenue-copy")
        facts.append(duplicate)
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "conflicting_facts")
        self.assertEqual(item["input_fact_ids"], ["revenue", "revenue-copy", "cogs"])

    def test_duplicate_ids_are_invalid_and_source_order_is_deterministic(self):
        facts = valid_facts()
        facts.append(dict(facts[0], source_file_reference="upload-2/statement.csv"))
        report = calculate_package(package(facts))
        self.assertEqual(ratio(report, "gross_profit_margin")["status"], "invalid_input")
        self.assertEqual(ratio(report, "gross_profit_margin")["input_fact_ids"][:2], ["revenue", "revenue"])

    def test_entity_and_boundary_mismatches_require_confirmation(self):
        for field, value in (("entity_id", "other-co"), ("reporting_boundary", "consolidated")):
            with self.subTest(field=field):
                facts = valid_facts()
                facts[1][field] = value
                item = ratio(calculate_package(package(facts)), "gross_profit_margin")
                self.assertEqual(item["status"], "needs_user_confirmation")
                self.assertEqual(item["reason"]["code"], "other")

    def test_currency_mismatch_requires_confirmation_without_conversion(self):
        facts = valid_facts()
        facts[1]["currency_code"] = "USD"
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "currency_mismatch")
        self.assertEqual(item["currency_code"], None)

    def test_flow_period_mismatch_requires_confirmation(self):
        facts = valid_facts()
        facts[1]["period_end"] = "2026-06-30"
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "period_mismatch")
        self.assertIsNone(item["period_end"])

    def test_balance_reporting_date_mismatch_requires_confirmation(self):
        facts = valid_facts()
        facts[5]["reporting_date"] = "2026-02-28"
        item = ratio(calculate_package(package(facts)), "current_ratio")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "reporting_date_mismatch")

    def test_framework_and_known_version_mismatches_require_confirmation(self):
        cases = (
            ("accounting_framework", "IFRS"),
            ("framework_version", "2024"),
        )
        for field, value in cases:
            with self.subTest(field=field):
                facts = valid_facts()
                facts[1][field] = value
                if field == "framework_version":
                    facts[0][field] = "2023"
                item = ratio(calculate_package(package(facts)), "gross_profit_margin")
                self.assertEqual(item["status"], "needs_user_confirmation")
                self.assertEqual(item["reason"]["code"], "framework_mismatch")

    def test_one_known_and_one_unknown_framework_version_needs_confirmation(self):
        facts = valid_facts()
        facts[0]["framework_version"] = "2023"
        facts[1]["framework_version"] = None
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "framework_version_unconfirmed")

    def test_both_unknown_versions_can_proceed_with_confirmed_mappings(self):
        facts = valid_facts()
        for item in facts:
            item["framework_version"] = None
        result = calculate_package(package(facts))
        self.assertEqual(ratio(result, "gross_profit_margin")["status"], "calculated")
        self.assertIsNone(ratio(result, "gross_profit_margin")["framework_version"])

    def test_matching_known_framework_versions_are_compatible(self):
        facts = valid_facts()
        for item in facts:
            item["framework_version"] = "2024"
        self.assertEqual(
            ratio(calculate_package(package(facts)), "gross_profit_margin")["status"],
            "calculated",
        )

    def test_unknown_framework_basis_requires_confirmation(self):
        facts = valid_facts()
        for item in facts[:2]:
            item.update({
                "accounting_framework": None,
                "framework_metadata_status": "unknown",
                "framework_version": None,
            })
        result = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertEqual(result["reason"]["code"], "framework_unknown")

    def test_confirmed_negative_cogs_uses_calculation_amount_and_provenance(self):
        facts = valid_facts()
        cogs = facts[1]
        cogs.update({
            "reported_amount": "-60000.00",
            "normalized_amount": "-60000",
            "calculation_amount": "60000",
            "sign_confirmation": {
                "reference": "sign-cogs",
                "confirmed_at": "2026-04-15T10:10:00Z",
                "policy_version": "sign-policy.v1",
                "treatment": "normalize_cogs_to_positive_expense_magnitude",
                "reason": "Source presents expenses as negative.",
            },
            "sign_normalization": {
                "factor": "-1",
                "confirmation_reference": "sign-cogs",
            },
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "calculated")
        self.assertEqual(item["value"], "40")
        self.assertEqual(source_by_id(item, "cogs")["sign_normalization"]["reason"], "Source presents expenses as negative.")

    def test_unconfirmed_negative_cogs_is_not_reversed(self):
        facts = valid_facts()
        cogs = facts[1]
        cogs.update({
            "reported_amount": "-60000",
            "normalized_amount": "-60000",
            "calculation_amount": None,
            "preparation_status": "needs_user_confirmation",
            "issues": [{
                "code": "sign_confirmation_required",
                "severity": "confirmation_required",
                "field": "sign_confirmation",
            }],
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "sign_confirmation_required")

    def test_negative_revenue_requires_confirmation_and_preserves_sign(self):
        facts = valid_facts()
        revenue = facts[0]
        revenue.update({
            "reported_amount": "-100000",
            "normalized_amount": "-100000",
            "calculation_amount": "-100000",
            "sign_confirmation": {
                "reference": "sign-revenue",
                "confirmed_at": "2026-04-15T10:10:00Z",
                "policy_version": "sign-policy.v1",
                "treatment": "preserve_reported_sign",
                "reason": "Credit note reversal confirmed.",
            },
        })
        result = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(result["status"], "calculated")
        self.assertEqual(result["value"], "160")
        self.assertTrue(any("unusual negative" in text for text in result["limitations"]))
        revenue["sign_confirmation"] = None
        revenue["preparation_status"] = "needs_user_confirmation"
        revenue["calculation_amount"] = None
        result = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertEqual(result["reason"]["code"], "sign_confirmation_required")

    def test_negative_balance_value_requires_preserve_sign_confirmation(self):
        facts = valid_facts()
        liabilities = facts[6]
        liabilities.update({
            "reported_amount": "-600000",
            "normalized_amount": "-600000",
            "calculation_amount": "-600000",
            "sign_confirmation": {
                "reference": "sign-liabilities",
                "confirmed_at": "2026-04-15T10:10:00Z",
                "policy_version": "sign-policy.v1",
                "treatment": "preserve_reported_sign",
                "reason": "Reported sign reviewed.",
            },
        })
        self.assertEqual(ratio(calculate_package(package(facts)), "debt_ratio")["value"], "-0.6")
        liabilities["sign_confirmation"] = None
        liabilities["preparation_status"] = "needs_user_confirmation"
        liabilities["calculation_amount"] = None
        result = ratio(calculate_package(package(facts)), "debt_ratio")
        self.assertEqual(result["status"], "needs_user_confirmation")
        self.assertEqual(result["reason"]["code"], "sign_confirmation_required")

    def test_all_unusual_negative_balance_concepts_preserve_sign_when_confirmed(self):
        cases = (
            ("current_assets", "current_ratio", 4, "-10000", "-0.1"),
            ("current_liabilities", "current_ratio", 5, "-20000", "-7.5"),
            ("total_liabilities", "debt_ratio", 6, "-100000", "-0.1"),
            ("total_assets", "debt_ratio", 7, "-1000000", "-0.6"),
        )
        for concept, ratio_id, index, amount, expected in cases:
            with self.subTest(concept=concept):
                facts = valid_facts()
                facts[index].update({
                    "reported_amount": amount,
                    "normalized_amount": amount,
                    "calculation_amount": amount,
                    "sign_confirmation": {
                        "reference": f"sign-{concept}",
                        "confirmed_at": "2026-04-15T10:10:00Z",
                        "policy_version": "sign-policy.v1",
                        "treatment": "preserve_reported_sign",
                        "reason": "Reported sign reviewed.",
                    },
                })
                item = ratio(calculate_package(package(facts)), ratio_id)
                self.assertEqual(item["status"], "calculated")
                self.assertEqual(item["value"], expected)

    def test_scale_normalization_is_consumed_not_recalculated(self):
        facts = valid_facts()
        revenue, cogs = facts[:2]
        revenue.update({
            "reported_amount": "100",
            "scale_multiplier": "1000",
            "scale_source": "Declared in thousands.",
            "scale_confirmation_reference": "scale-revenue",
            "normalized_amount": "100000",
            "calculation_amount": "100000",
        })
        cogs.update({
            "reported_amount": "60000",
            "scale_multiplier": "1",
            "normalized_amount": "60000",
            "calculation_amount": "60000",
        })
        self.assertEqual(ratio(calculate_package(package(facts)), "gross_profit_margin")["value"], "40")

    def test_zero_reported_amount_cannot_have_nonzero_normalized_amount(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "0",
            "normalized_amount": "100000",
            "calculation_amount": "100000",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "invalid_input")
        self.assertEqual(item["reason"]["code"], "normalized_amount_mismatch")

    def test_nonzero_reported_amount_cannot_normalize_to_zero_without_rounding(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "1",
            "normalized_amount": "0",
            "calculation_amount": "0",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "invalid_input")
        self.assertEqual(item["reason"]["code"], "normalized_amount_mismatch")

    def test_normalized_amount_must_match_declared_scale(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "100",
            "scale_multiplier": "1000",
            "normalized_amount": "10000",
            "calculation_amount": "10000",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "invalid_input")
        self.assertEqual(item["reason"]["code"], "normalized_amount_mismatch")

    def test_correctly_scaled_positive_amount_is_accepted(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "100",
            "scale_multiplier": "1000",
            "normalized_amount": "100000",
            "calculation_amount": "100000",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "calculated")
        self.assertEqual(item["value"], "40")

    def test_correctly_scaled_negative_operating_income_is_accepted(self):
        facts = valid_facts()
        facts[2].update({
            "reported_amount": "-8",
            "scale_multiplier": "1000",
            "normalized_amount": "-8000",
            "calculation_amount": "-8000",
        })
        item = ratio(calculate_package(package(facts)), "operating_profit_margin")
        self.assertEqual(item["status"], "calculated")
        self.assertEqual(item["value"], "-8")

    def test_correctly_scaled_negative_cogs_with_confirmation_is_accepted(self):
        facts = valid_facts()
        cogs = facts[1]
        cogs.update({
            "reported_amount": "-60",
            "scale_multiplier": "1000",
            "normalized_amount": "-60000",
            "calculation_amount": "60000",
            "sign_confirmation": {
                "reference": "sign-cogs",
                "confirmed_at": "2026-04-15T10:10:00Z",
                "policy_version": "sign-policy.v1",
                "treatment": "normalize_cogs_to_positive_expense_magnitude",
                "reason": "Source presents expenses as negative.",
            },
            "sign_normalization": {
                "factor": "-1",
                "confirmation_reference": "sign-cogs",
            },
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "calculated")
        self.assertEqual(item["value"], "40")

    def test_negative_cogs_with_inconsistent_normalized_amount_is_invalid(self):
        facts = valid_facts()
        cogs = facts[1]
        cogs.update({
            "reported_amount": "-60",
            "scale_multiplier": "1000",
            "normalized_amount": "-6000",
            "calculation_amount": "6000",
            "sign_confirmation": {
                "reference": "sign-cogs",
                "confirmed_at": "2026-04-15T10:10:00Z",
                "policy_version": "sign-policy.v1",
                "treatment": "normalize_cogs_to_positive_expense_magnitude",
                "reason": "Source presents expenses as negative.",
            },
            "sign_normalization": {
                "factor": "-1",
                "confirmation_reference": "sign-cogs",
            },
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "invalid_input")
        self.assertEqual(item["reason"]["code"], "normalized_amount_mismatch")

    def test_mismatch_is_not_silently_repaired(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "100",
            "scale_multiplier": "1000",
            "normalized_amount": "10000",
            "calculation_amount": "10000",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        revenue = source_by_id(item, "revenue")
        self.assertEqual(item["status"], "invalid_input")
        self.assertIsNone(item["value"])
        self.assertEqual(revenue["normalized_amount"], "10000")
        self.assertEqual(revenue["calculation_amount"], "10000")

    def test_normalized_amount_check_uses_34_digit_half_even_context(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": "12345678901234567890123456789012345",
            "normalized_amount": "12345678901234567890123456789012340",
            "calculation_amount": "12345678901234567890123456789012340",
        })
        facts[1].update({
            "reported_amount": "0",
            "normalized_amount": "0",
            "calculation_amount": "0",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "calculated")
        self.assertEqual(item["value"], "100")

    def test_unconfirmed_scale_blocks_calculation(self):
        facts = valid_facts()
        facts[0].update({
            "scale_confirmation_reference": None,
            "calculation_amount": None,
            "preparation_status": "needs_user_confirmation",
            "issues": [{
                "code": "scale_confirmation_missing",
                "severity": "confirmation_required",
                "field": "scale_multiplier",
            }],
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "needs_user_confirmation")
        self.assertEqual(item["reason"]["code"], "scale_ambiguous")

    def test_invalid_scale_is_not_treated_as_unconfirmed(self):
        for multiplier in ("0", "-1", "not-a-number"):
            with self.subTest(multiplier=multiplier):
                facts = valid_facts()
                facts[0]["scale_multiplier"] = multiplier
                item = ratio(calculate_package(package(facts)), "gross_profit_margin")
                self.assertEqual(item["status"], "invalid_input")
                self.assertEqual(item["reason"]["code"], "invalid_scale")

    def test_missing_amount_is_not_zero(self):
        facts = valid_facts()
        facts[0].update({
            "reported_amount": None,
            "normalized_amount": None,
            "calculation_amount": None,
            "preparation_status": "needs_user_confirmation",
            "issues": [{
                "code": "missing_required_field",
                "severity": "confirmation_required",
                "field": "reported_amount",
            }],
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "insufficient_data")
        self.assertEqual(item["reason"]["code"], "missing_input")

    def test_decimal_precision_half_even_display_and_full_value_separation(self):
        facts = valid_facts()
        facts[1].update({
            "reported_amount": "59995",
            "normalized_amount": "59995",
            "calculation_amount": "59995",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["value"], "40.005")
        self.assertEqual(item["display_value"], "40.00")
        facts[1].update({
            "reported_amount": "59985",
            "normalized_amount": "59985",
            "calculation_amount": "59985",
        })
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["value"], "40.015")
        self.assertEqual(item["display_value"], "40.02")

    def test_decimal_repeating_result_has_34_significant_digits(self):
        facts = valid_facts()
        revenue = facts[0]
        revenue.update({
            "reported_amount": "3",
            "normalized_amount": "3",
            "calculation_amount": "3",
        })
        facts[2].update({
            "reported_amount": "1",
            "normalized_amount": "1",
            "calculation_amount": "1",
        })
        item = ratio(calculate_package(package(facts)), "operating_profit_margin")
        self.assertEqual(item["value"], "33.33333333333333333333333333333333")

    def test_source_provenance_and_metadata_are_preserved(self):
        item = ratio(calculate_package(package()), "gross_profit_margin")
        revenue = source_by_id(item, "revenue")
        self.assertEqual(revenue["source_file_reference"], "upload-1/statement.csv")
        self.assertEqual(revenue["source_row_reference"], "record-revenue")
        self.assertEqual(revenue["reported_amount"], "100000.00")
        self.assertEqual(revenue["currency_code"], "EUR")
        self.assertEqual(revenue["scale_confirmation_reference"], "scale-revenue")
        self.assertEqual(revenue["calculation_amount"], "100000")

    def test_result_is_deterministic_and_contains_no_float_values(self):
        first = calculate_package(package())
        second = calculate_package(package())
        self.assertEqual(first, second)

        def contains_float(value):
            if isinstance(value, float):
                return True
            if isinstance(value, dict):
                return any(contains_float(item) for item in value.values())
            if isinstance(value, list):
                return any(contains_float(item) for item in value)
            return False

        self.assertFalse(contains_float(first))

    def test_invalid_temporal_shape_and_unsafe_source_path_are_rejected(self):
        facts = valid_facts()
        facts[0]["reporting_date"] = "2026-03-31"
        facts[0]["source_file_reference"] = "/etc/passwd"
        item = ratio(calculate_package(package(facts)), "gross_profit_margin")
        self.assertEqual(item["status"], "invalid_input")
        self.assertEqual(item["reason"]["code"], "invalid_temporal_shape")
        self.assertNotIn("/etc/passwd", json.dumps(item))

    def test_missing_provenance_and_malformed_mapping_are_invalid(self):
        for field, value in (
            ("source_file_reference", None),
            ("source_row_reference", ""),
            ("canonical_concept", []),
        ):
            with self.subTest(field=field):
                facts = valid_facts()
                facts[0][field] = value
                if field == "canonical_concept":
                    facts[0]["proposed_concept"] = "revenue"
                item = ratio(calculate_package(package(facts)), "gross_profit_margin")
                self.assertEqual(item["status"], "invalid_input")

    def test_invalid_root_schema_and_non_object_fact_are_blocked(self):
        data = package()
        data["schema_version"] = "financial-facts-prepared.v2"
        self.assertTrue(all(
            item["status"] == "invalid_input"
            for item in calculate_package(data)["ratios"]
        ))
        data = package()
        data["facts"][0] = "not-a-fact"
        self.assertTrue(all(
            item["status"] == "invalid_input"
            for item in calculate_package(data)["ratios"]
        ))

    def test_malformed_duplicate_keys_nonfinite_json_and_oversized_input(self):
        cases = (
            ('{"schema_version":"x","schema_version":"y"}', "invalid_input"),
            ('{"x":NaN}', "invalid_input"),
            ('{"x":Infinity}', "invalid_input"),
            ('{"x":1.5}', "invalid_input"),
            ("{", "invalid_input"),
        )
        for index, (text, _) in enumerate(cases):
            with self.subTest(text=text):
                path = self.root / f"bad-{index}.json"
                path.write_text(text, encoding="utf-8")
                self.assertTrue(all(
                    item["status"] == "invalid_input"
                    for item in calculate_file(path)["ratios"]
                ))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.root / "missing.json")]), 5)
        path = self.root / "large.json"
        path.write_bytes(b" " * (MAX_FILE_BYTES + 1))
        self.assertTrue(all(
            item["status"] == "invalid_input"
            for item in calculate_file(path)["ratios"]
        ))

    def test_oversized_output_is_explicitly_invalid(self):
        with mock.patch("calculate_financial_ratios.MAX_OUTPUT_BYTES", 1):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([
                    str(EXAMPLES_DIR / "financial_ratio_calculation_input.json")
                ]), 4)

    def test_cli_example_matches_expected_output_fixture(self):
        input_path = EXAMPLES_DIR / "financial_ratio_calculation_input.json"
        expected = json.loads(
            (EXAMPLES_DIR / "financial_ratio_calculation_output.json").read_text(
                encoding="utf-8"
            )
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([str(input_path)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue()), expected)

    def test_normalizer_package_has_no_ratios_field(self):
        normalizer_output = json.loads(
            (EXAMPLES_DIR / "financial_facts_normalization_output.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertNotIn("ratios", normalizer_output)


if __name__ == "__main__":
    unittest.main()
