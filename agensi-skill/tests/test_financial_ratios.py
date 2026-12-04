import contextlib
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(SCRIPT_DIR))

from calculate_financial_ratios import (  # noqa: E402
    MAX_FILE_BYTES,
    MAX_FACTS,
    MAX_OUTPUT_BYTES,
    OUTPUT_SCHEMA,
    OUTPUT_SCHEMA_V2,
    calculate_file,
    calculate_package,
    calculate_package_v2,
    main,
    _v2_diagnostic,
    _v2_serialized_size,
    _v2_upper_bound_report,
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


def flow_period(prefix, start, end, *, entity="demo-co", boundary="demo-co-only",
                framework="IFRS for SMEs", version=None, currency="EUR", unit="currency",
                amounts=("100000", "60000", "-8000", "-12000")):
    concepts = ("revenue", "cost_of_goods_sold", "operating_income", "net_income")
    result = [
        fact(f"{prefix}-{concept}", concept, amount)
        for concept, amount in zip(concepts, amounts)
    ]
    for item in result:
        item.update({
            "entity_id": entity,
            "reporting_boundary": boundary,
            "period_start": start,
            "period_end": end,
            "accounting_framework": framework,
            "framework_version": version,
            "currency_code": currency,
            "unit": unit,
        })
    return result


def stock_date(prefix, reporting_date, *, entity="demo-co", boundary="demo-co-only",
               framework="IFRS for SMEs", version=None, currency="EUR", unit="currency",
               amounts=("150000", "100000", "600000", "1000000")):
    concepts = ("current_assets", "current_liabilities", "total_liabilities", "total_assets")
    result = [
        fact(f"{prefix}-{concept}", concept, amount, statement="balance_sheet")
        for concept, amount in zip(concepts, amounts)
    ]
    for item in result:
        item.update({
            "entity_id": entity,
            "reporting_boundary": boundary,
            "reporting_date": reporting_date,
            "accounting_framework": framework,
            "framework_version": version,
            "currency_code": currency,
            "unit": unit,
        })
    return result


def package(facts=None):
    return {
        "schema_version": "financial-facts-prepared.v1",
        "input_schema_version": "financial-facts.v1",
        "preparation_status": "prepared",
        "facts": valid_facts() if facts is None else facts,
        "package_issues": [],
    }


def single_revenue_facts(count):
    return [
        flow_period(
            f"boundary-{index}",
            f"{2020 + index}-01-01",
            f"{2020 + index}-12-31",
        )[0]
        for index in range(count)
    ]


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

    def test_v2_single_flow_period_and_approved_group_id(self):
        report = calculate_package_v2(package(flow_period(
            "q1", "2026-01-01", "2026-03-31"
        )))
        self.assertEqual(report["schema_version"], OUTPUT_SCHEMA_V2)
        self.assertEqual(report["package_status"], "calculated")
        self.assertEqual(len(report["calculation_groups"]), 1)
        group = report["calculation_groups"][0]
        self.assertEqual(
            group["group_id"],
            "flow_047e860ac265e722185562cae6d0aa1ac6c302c140a3c69beacfd5af981e3b2a",
        )
        self.assertEqual(group["status"], "calculated")
        self.assertEqual(
            [item["ratio_id"] for item in group["ratios"]],
            ["gross_profit_margin", "operating_profit_margin", "net_profit_margin"],
        )
        self.assertEqual([item["value"] for item in group["ratios"]], ["40", "-8", "-12"])
        self.assertEqual(
            [item["input_fact_ids"] for item in group["ratios"]],
            [
                ["q1-revenue", "q1-cost_of_goods_sold"],
                ["q1-operating_income", "q1-revenue"],
                ["q1-net_income", "q1-revenue"],
            ],
        )
        self.assertEqual(
            [ref["fact_id"] for ref in group["ratios"][2]["source_references"]],
            group["ratios"][2]["input_fact_ids"],
        )
        self.assertEqual(report["coverage"]["income_statement"]["group_count"], 1)
        self.assertEqual(
            set(report),
            {
                "schema_version", "package_status", "coverage", "calculation_groups",
                "unresolved_facts", "package_diagnostics",
            },
        )

    def test_v2_group_ids_match_h8b_report_examples(self):
        periods = [
            flow_period(
                "2025", "2025-01-01", "2025-12-31",
                entity="e", boundary="b", framework="IFRS",
            ),
            flow_period(
                "2026", "2026-01-01", "2026-12-31",
                entity="e", boundary="b", framework="IFRS",
            ),
        ]
        report = calculate_package_v2(package(
            [item for period in periods for item in period]
        ))
        self.assertEqual(
            [group["group_id"] for group in report["calculation_groups"]],
            [
                "flow_b1d1c18dc8ab9188be8631b7f951b144babc8d01ac48f754e8ba8a81877d92f7",
                "flow_a0861df1572853eaad34f1a14c8322604f1d4f1f11c18161b3a2e263fe9f75ea",
            ],
        )

    def test_v2_two_and_three_flow_periods_are_independent_and_ordered(self):
        periods = [
            flow_period("2027", "2027-01-01", "2027-12-31", amounts=("200", "100", "40", "20")),
            flow_period("2025", "2025-01-01", "2025-12-31", amounts=("100", "60", "10", "5")),
            flow_period("2026", "2026-01-01", "2026-12-31", amounts=("150", "90", "15", "6")),
        ]
        two_periods = calculate_package_v2(package(
            [item for period in (periods[1], periods[2]) for item in period]
        ))
        self.assertEqual(len(two_periods["calculation_groups"]), 2)
        self.assertTrue(all(group["status"] == "calculated"
                            for group in two_periods["calculation_groups"]))
        report = calculate_package_v2(package([fact for period in periods for fact in period]))
        groups = report["calculation_groups"]
        self.assertEqual(len(groups), 3)
        self.assertEqual(
            [group["context"]["period_start"] for group in groups],
            ["2025-01-01", "2026-01-01", "2027-01-01"],
        )
        self.assertTrue(all(group["status"] == "calculated" for group in groups))
        self.assertEqual(
            [group["ratios"][0]["input_fact_ids"] for group in groups],
            [
                ["2025-revenue", "2025-cost_of_goods_sold"],
                ["2026-revenue", "2026-cost_of_goods_sold"],
                ["2027-revenue", "2027-cost_of_goods_sold"],
            ],
        )

    def test_v2_overlapping_and_different_length_periods_are_separate(self):
        periods = [
            flow_period("half", "2026-01-01", "2026-06-30"),
            flow_period("year", "2026-01-01", "2026-12-31"),
        ]
        report = calculate_package_v2(package(
            [item for period in periods for item in period]
        ))
        self.assertEqual(len(report["calculation_groups"]), 2)
        self.assertEqual(
            [group["context"]["period_end"] for group in report["calculation_groups"]],
            ["2026-06-30", "2026-12-31"],
        )
        self.assertTrue(all(group["status"] == "calculated"
                            for group in report["calculation_groups"]))

    def test_v2_incomplete_later_period_does_not_invalidate_prior_period(self):
        earlier = flow_period("earlier", "2025-01-01", "2025-12-31")
        later = flow_period("later", "2026-01-01", "2026-12-31")[:-1]
        report = calculate_package_v2(package(earlier + later))
        self.assertEqual([group["status"] for group in report["calculation_groups"]],
                         ["calculated", "partial"])
        self.assertEqual(
            [item["status"] for item in report["calculation_groups"][1]["ratios"]],
            ["calculated", "calculated", "insufficient_data"],
        )
        self.assertEqual(report["package_status"], "partial")

    def test_v2_stock_dates_and_mixed_statement_families_are_separate(self):
        stocks = (
            stock_date("2025", "2025-12-31"),
            stock_date("2026", "2026-12-31", amounts=("180000", "120000", "700000", "1100000")),
        )
        report = calculate_package_v2(package(
            flow_period("flow", "2026-01-01", "2026-12-31")
            + [fact for period in stocks for fact in period]
        ))
        self.assertEqual(
            [group["family"] for group in report["calculation_groups"]],
            ["income_statement", "balance_sheet", "balance_sheet"],
        )
        self.assertEqual(
            [group["context"]["reporting_date"] for group in report["calculation_groups"][1:]],
            ["2025-12-31", "2026-12-31"],
        )
        self.assertEqual(
            report["calculation_groups"][2]["group_id"],
            "stock_7d1fb76e3a3149adf5108c8359469713c101e84f119eaab281ca169653c43665",
        )
        self.assertTrue(all(group["status"] == "calculated"
                            for group in report["calculation_groups"]))
        self.assertEqual(report["coverage"]["income_statement"]["group_count"], 1)
        self.assertEqual(report["coverage"]["balance_sheet"]["group_count"], 2)

    def test_v2_entity_boundary_framework_and_versions_partition_groups(self):
        base = flow_period("base", "2026-01-01", "2026-12-31")
        other_entity = flow_period(
            "entity", "2026-01-01", "2026-12-31", entity="other-co"
        )
        other_boundary = flow_period(
            "boundary", "2026-01-01", "2026-12-31", boundary="consolidated"
        )
        other_framework = flow_period(
            "framework", "2026-01-01", "2026-12-31", framework="GAAP"
        )
        other_version = flow_period(
            "version", "2026-01-01", "2026-12-31", version="2025"
        )
        earlier_version = flow_period(
            "earlier-version", "2026-01-01", "2026-12-31", version="2024"
        )
        report = calculate_package_v2(package(
            base + other_entity + other_boundary + other_framework
            + other_version + earlier_version
        ))
        self.assertEqual(len(report["calculation_groups"]), 6)
        self.assertTrue(all(group["status"] == "calculated"
                            for group in report["calculation_groups"]))
        self.assertEqual(report["package_diagnostics"], [])

    def test_v2_duplicates_currency_and_unit_mismatch_are_not_combined(self):
        facts = flow_period("x", "2026-01-01", "2026-12-31")
        duplicate = dict(facts[0], fact_id="x-revenue-copy",
                         source_row_reference="copy-row")
        duplicate["mapping_confirmation"] = mapping_confirmation("x-revenue-copy")
        duplicated = calculate_package_v2(package(facts + [duplicate]))
        group = duplicated["calculation_groups"][0]
        self.assertEqual(group["ratios"][0]["status"], "needs_user_confirmation")
        self.assertEqual(group["ratios"][0]["reason"]["code"], "conflicting_facts")
        self.assertEqual(group["status"], "not_calculated")

        currency_facts = flow_period("currency", "2026-01-01", "2026-12-31")
        currency_facts[1]["currency_code"] = "USD"
        currency_report = calculate_package_v2(package(currency_facts))
        self.assertEqual(len(currency_report["calculation_groups"]), 2)
        self.assertFalse(any(
            ref["currency_code"] == "USD"
            for group in currency_report["calculation_groups"]
            for item in group["ratios"]
            for ref in item["source_references"]
            if ref["fact_id"].endswith("revenue")
        ))

        unit_facts = flow_period("unit", "2026-01-01", "2026-12-31")
        unit_facts[1]["unit"] = "shares"
        unit_report = calculate_package_v2(package(unit_facts))
        self.assertEqual(len(unit_report["calculation_groups"]), 2)
        self.assertEqual(unit_report["package_status"], "partial")
        self.assertTrue(any(
            item["status"] == "invalid_input"
            for group in unit_report["calculation_groups"]
            for item in group["ratios"]
        ))

    def test_v2_invalid_fact_stays_in_its_group_and_preserves_successful_results(self):
        earlier = flow_period("earlier", "2025-01-01", "2025-12-31")
        later = flow_period("later", "2026-01-01", "2026-12-31")
        invalid_net = later[-1]
        invalid_net.update({
            "reported_amount": "not-a-decimal",
            "normalized_amount": None,
            "calculation_amount": None,
            "preparation_status": "invalid_input",
            "issues": [{
                "code": "invalid_decimal",
                "severity": "error",
                "field": "reported_amount",
            }],
        })
        data = package(earlier + later)
        data["preparation_status"] = "invalid_input"
        report = calculate_package_v2(data)
        self.assertEqual(report["package_status"], "partial")
        self.assertEqual(
            [item["status"] for item in report["calculation_groups"][0]["ratios"]],
            ["calculated", "calculated", "calculated"],
        )
        self.assertEqual(
            [item["status"] for item in report["calculation_groups"][1]["ratios"]],
            ["calculated", "calculated", "invalid_input"],
        )
        self.assertEqual(
            report["calculation_groups"][1]["ratios"][2]["input_fact_ids"],
            ["later-net_income", "later-revenue"],
        )
        diagnostic = next(
            item for item in report["package_diagnostics"]
            if item["code"] == "invalid_fact"
        )
        self.assertEqual(diagnostic["affected_fact_ids"], ["later-net_income"])

    def test_v2_missing_context_and_framework_metadata_are_explicitly_unresolved(self):
        for field in ("entity_id", "reporting_boundary"):
            with self.subTest(field=field):
                facts = flow_period("missing", "2026-01-01", "2026-12-31")
                facts[0][field] = None
                facts[0]["preparation_status"] = "needs_user_confirmation"
                facts[0]["issues"] = [{
                    "code": "missing_required_field",
                    "severity": "confirmation_required",
                    "field": field,
                }]
                report = calculate_package_v2(package(facts))
                unresolved = next(
                    item for item in report["unresolved_facts"]
                    if item["fact_id"] == facts[0]["fact_id"]
                )
                self.assertEqual(unresolved["resolution_status"], "insufficient_data")
                self.assertEqual(unresolved["source_issue_codes"], ["missing_required_field"])
                self.assertEqual(unresolved["unresolved_dimensions"], [field])

        unknown = flow_period("unknown", "2026-01-01", "2026-12-31")
        for item in unknown:
            item.update({
                "accounting_framework": None,
                "framework_metadata_status": "unknown",
                "framework_version": None,
            })
        unknown_report = calculate_package_v2(package(unknown))
        self.assertEqual(unknown_report["calculation_groups"], [])
        self.assertTrue(all(
            item["resolution_status"] == "needs_user_confirmation"
            and item["reason_codes"] == ["framework_unknown"]
            and item["unresolved_dimensions"] == ["framework_metadata_status"]
            for item in unknown_report["unresolved_facts"]
        ))
        self.assertEqual(
            unknown_report["coverage"]["income_statement"]["unresolved_fact_count"], 4
        )
        self.assertEqual(unknown_report["package_status"], "not_calculated")

    def test_v2_missing_framework_status_preserves_both_reason_code_systems(self):
        facts = flow_period("missing-framework", "2026-01-01", "2026-12-31")
        affected = facts[0]
        affected.pop("framework_metadata_status")
        affected["preparation_status"] = "needs_user_confirmation"
        affected["issues"] = [{
            "code": "missing_required_field",
            "severity": "confirmation_required",
            "field": "framework_metadata_status",
        }]
        report = calculate_package_v2(package(facts))
        unresolved = next(
            item for item in report["unresolved_facts"]
            if item["fact_id"] == affected["fact_id"]
        )
        self.assertEqual(unresolved["resolution_status"], "invalid_input")
        self.assertEqual(
            unresolved["reason_codes"], ["invalid_input", "missing_context"]
        )
        self.assertEqual(unresolved["source_issue_codes"], ["missing_required_field"])
        self.assertEqual(
            unresolved["unresolved_dimensions"], ["framework_metadata_status"]
        )
        codes = [item["code"] for item in report["package_diagnostics"]]
        self.assertIn("invalid_fact", codes)
        self.assertIn("unresolved_fact_context", codes)
        invalid_diag = next(
            item for item in report["package_diagnostics"]
            if item["code"] == "invalid_fact"
        )
        self.assertIsNone(invalid_diag["affected_group_id"])
        self.assertIsNone(invalid_diag["affected_ratio_id"])
        self.assertIsNone(invalid_diag["candidate_concept"])
        self.assertEqual(report["package_status"], "not_calculated")

    def test_v2_unresolved_source_reference_contains_no_amounts(self):
        cases = (
            (
                "missing",
                None,
                None,
                {"source_file_reference": None, "source_row_reference": None},
            ),
            (
                "invalid-path",
                "../outside.csv",
                "record-invalid-path-revenue",
                {"source_file_reference": None,
                 "source_row_reference": "record-invalid-path-revenue"},
            ),
            (
                "valid",
                "upload-1/statement.csv",
                "record-valid-revenue",
                {"source_file_reference": "upload-1/statement.csv",
                 "source_row_reference": "record-valid-revenue"},
            ),
        )
        for prefix, source_path, source_row, expected_reference in cases:
            with self.subTest(reference=prefix):
                facts = flow_period(prefix, "2026-01-01", "2026-12-31")
                affected = facts[0]
                affected["entity_id"] = None
                if source_path is None:
                    affected.pop("source_file_reference")
                else:
                    affected["source_file_reference"] = source_path
                if source_row is None:
                    affected.pop("source_row_reference")
                else:
                    affected["source_row_reference"] = source_row
                affected["preparation_status"] = "needs_user_confirmation"
                affected["issues"] = [{
                    "code": "missing_required_field",
                    "severity": "confirmation_required",
                    "field": "entity_id",
                }]
                report = calculate_package_v2(package(facts))
                unresolved = next(
                    item for item in report["unresolved_facts"]
                    if item["fact_id"] == affected["fact_id"]
                )
                self.assertEqual(unresolved["source_reference"], expected_reference)
                self.assertNotIn("reported_amount", unresolved)
                self.assertNotIn("normalized_amount", unresolved)
                self.assertNotIn("calculation_amount", unresolved)
                self.assertEqual(
                    set(unresolved["context"]),
                    {
                        "entity_id", "reporting_boundary", "statement_type",
                        "period_start", "period_end", "reporting_date",
                        "accounting_framework", "framework_metadata_status",
                        "framework_version", "currency_code", "unit",
                    },
                )

    def test_v2_order_is_deterministic_and_scale_is_not_a_group_dimension(self):
        facts = flow_period("stable", "2026-01-01", "2026-12-31")
        facts[0].update({
            "reported_amount": "100",
            "scale_multiplier": "1000",
            "normalized_amount": "100000",
            "calculation_amount": "100000",
        })
        facts[1].update({
            "reported_amount": "60",
            "scale_multiplier": "1000",
            "normalized_amount": "60000",
            "calculation_amount": "60000",
        })
        first = calculate_package_v2(package(facts))
        second = calculate_package_v2(package(list(reversed(facts))))
        self.assertEqual(first, second)
        self.assertEqual(len(first["calculation_groups"]), 1)
        self.assertEqual(first["calculation_groups"][0]["ratios"][0]["value"], "40")

    def test_v2_cross_context_diagnostics_aggregate_candidates(self):
        target = flow_period("target", "2025-01-01", "2025-12-31")[:2]
        candidate_a = flow_period("candidate-a", "2026-01-01", "2026-12-31")[2]
        candidate_b = flow_period("candidate-b", "2027-01-01", "2027-12-31")[2]
        report = calculate_package_v2(package(target + [candidate_a, candidate_b]))
        target_group = next(
            group for group in report["calculation_groups"]
            if group["context"]["period_start"] == "2025-01-01"
        )
        diagnostics = [
            item for item in report["package_diagnostics"]
            if item["code"] == "incompatible_context_candidate"
            and item["affected_group_id"] == target_group["group_id"]
            and item["candidate_concept"] == "operating_income"
        ]
        self.assertEqual(len(diagnostics), 1)
        self.assertEqual(diagnostics[0]["affected_ratio_id"], "operating_profit_margin")
        self.assertEqual(
            diagnostics[0]["candidate_fact_ids"],
            ["candidate-a-operating_income", "candidate-b-operating_income"],
        )
        self.assertEqual(
            diagnostics[0]["affected_fact_ids"], ["target-revenue"]
        )
        self.assertIn("period_start", diagnostics[0]["context_dimensions"])
        self.assertEqual(
            set(diagnostics[0]),
            {
                "code", "severity", "affected_group_id", "affected_ratio_id",
                "candidate_concept", "affected_fact_ids", "candidate_fact_ids",
                "context_dimensions", "message",
            },
        )
        self.assertNotIn("100000", json.dumps(diagnostics[0]))

    def test_v2_cross_context_adversarial_distinct_contexts_benchmark(self):
        context_count = 500
        facts = []
        for index in range(context_count):
            year = 1900 + index
            facts.extend(flow_period(
                f"target-{index:04d}",
                f"{year}-01-01",
                f"{year}-12-31",
            )[:2])
        for index in range(context_count):
            year = 3000 + index
            facts.append(flow_period(
                f"candidate-{index:04d}",
                f"{year}-01-01",
                f"{year}-12-31",
            )[2])

        started = time.perf_counter()
        with mock.patch(
            "calculate_financial_ratios._v2_diagnostic",
            wraps=_v2_diagnostic,
        ) as diagnostic_factory:
            report = calculate_package_v2(package(facts))
        elapsed = time.perf_counter() - started
        generated_cross_diagnostics = sum(
            call.args and call.args[0] == "incompatible_context_candidate"
            for call in diagnostic_factory.call_args_list
        )
        result_size = _v2_serialized_size(report)
        early_rejected = (
            report["package_diagnostics"][0]["code"] == "output_too_large"
        )
        print(
            "V2 cross-context benchmark: "
            f"facts={len(facts)} groups={context_count * 2} "
            f"generated_cross_diagnostics={generated_cross_diagnostics} "
            f"elapsed_seconds={elapsed:.6f} result_size_bytes={result_size} "
            f"early_rejected={early_rejected}"
        )
        self.assertTrue(early_rejected)
        self.assertEqual(report["package_status"], "not_calculated")
        self.assertEqual(report["package_diagnostics"][0]["severity"], "error")
        self.assertEqual(report["package_diagnostics"][0]["code"], "output_too_large")
        self.assertEqual(len(report["package_diagnostics"]), 1)
        self.assertGreater(generated_cross_diagnostics, 0)
        self.assertLessEqual(result_size, MAX_OUTPUT_BYTES)

    def test_v2_group_and_package_status_precedence(self):
        invalid_only = flow_period("invalid-only", "2026-01-01", "2026-12-31")
        invalid_only[0].update({
            "reported_amount": "bad",
            "normalized_amount": None,
            "calculation_amount": None,
            "preparation_status": "invalid_input",
        })
        invalid_report = calculate_package_v2(package(invalid_only))
        self.assertEqual(invalid_report["package_status"], "not_calculated")

        successful = flow_period("success", "2025-01-01", "2025-12-31")
        unresolved = flow_period("unresolved", "2026-01-01", "2026-12-31")
        unresolved[0]["entity_id"] = None
        unresolved[0]["preparation_status"] = "needs_user_confirmation"
        unresolved[0]["issues"] = [{
            "code": "missing_required_field",
            "severity": "confirmation_required",
            "field": "entity_id",
        }]
        partial = calculate_package_v2(package(successful + unresolved))
        self.assertEqual(partial["calculation_groups"][0]["status"], "calculated")
        self.assertEqual(partial["package_status"], "partial")

        only_unresolved = calculate_package_v2(package([unresolved[0]]))
        self.assertEqual(only_unresolved["calculation_groups"], [])
        self.assertEqual(only_unresolved["package_status"], "not_calculated")

    def test_v2_confirmation_group_does_not_block_successful_group(self):
        successful = flow_period("successful", "2025-01-01", "2025-12-31")
        pending = flow_period("pending", "2026-01-01", "2026-12-31")
        pending[0].update({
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
        report = calculate_package_v2(package(successful + pending))
        self.assertEqual(report["calculation_groups"][0]["status"], "calculated")
        self.assertEqual(report["calculation_groups"][1]["status"], "not_calculated")
        self.assertEqual(report["package_status"], "partial")

    def test_v2_zero_denominator_is_isolated_from_second_group(self):
        zero = flow_period(
            "zero", "2025-01-01", "2025-12-31",
            amounts=("0", "0", "1", "2"),
        )
        good = flow_period("good", "2026-01-01", "2026-12-31")
        report = calculate_package_v2(package(zero + good))
        self.assertEqual(report["package_status"], "partial")
        self.assertEqual(report["calculation_groups"][0]["status"], "not_calculated")
        self.assertEqual(report["calculation_groups"][0]["ratios"][0]["reason"]["code"],
                         "zero_denominator")
        self.assertEqual(report["calculation_groups"][1]["status"], "calculated")

    def test_v2_empty_and_package_errors_are_not_calculated(self):
        empty = calculate_package_v2(package([]))
        self.assertEqual(empty["package_status"], "not_calculated")
        self.assertEqual(empty["calculation_groups"], [])
        self.assertEqual(empty["package_diagnostics"][0]["code"], "invalid_package")

        invalid_package = package(flow_period("bad", "2026-01-01", "2026-12-31"))
        invalid_package["package_issues"] = [{
            "code": "empty_facts",
            "field": "facts",
            "severity": "error",
        }]
        rejected = calculate_package_v2(invalid_package)
        self.assertEqual(rejected["package_status"], "not_calculated")
        self.assertEqual(rejected["package_diagnostics"][0]["code"], "invalid_package")

        too_many = package([{}] * (MAX_FACTS + 1))
        too_many_report = calculate_package_v2(too_many)
        self.assertEqual(too_many_report["package_status"], "not_calculated")
        self.assertEqual(
            too_many_report["package_diagnostics"][0]["code"], "fact_limit_exceeded"
        )
        self.assertEqual(too_many_report["package_diagnostics"][0]["severity"], "error")

    def test_v2_output_preflight_uses_upper_bound_and_exact_limit(self):
        data = package(flow_period("bound", "2026-01-01", "2026-12-31"))
        expected = calculate_package_v2(data)
        bound = _v2_serialized_size(_v2_upper_bound_report(expected))
        with mock.patch("calculate_financial_ratios.MAX_OUTPUT_BYTES", bound):
            accepted = calculate_package_v2(data)
        self.assertEqual(accepted["schema_version"], OUTPUT_SCHEMA_V2)

        with mock.patch("calculate_financial_ratios.MAX_OUTPUT_BYTES", bound - 1):
            with mock.patch(
                "calculate_financial_ratios._calculate",
                side_effect=AssertionError("ratio arithmetic ran before preflight"),
            ):
                rejected = calculate_package_v2(data)
        self.assertEqual(rejected["package_diagnostics"][0]["code"], "output_too_large")
        self.assertIsNone(rejected["package_diagnostics"][0]["candidate_concept"])
        self.assertEqual(rejected["package_status"], "not_calculated")

        prefix, suffix = b'{"x":"', b'"}\n'
        exact = {"x": "a" * (MAX_OUTPUT_BYTES - len(prefix) - len(suffix))}
        self.assertEqual(_v2_serialized_size(exact), MAX_OUTPUT_BYTES)

    def test_v2_cli_selection_and_exit_codes_preserve_v1(self):
        input_path = EXAMPLES_DIR / "financial_ratio_calculation_input.json"
        expected_v1 = json.loads(
            (EXAMPLES_DIR / "financial_ratio_calculation_output.json").read_text(
                encoding="utf-8"
            )
        )
        for args in ([str(input_path)], ["--output-version", "v1", str(input_path)]):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(args)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.getvalue()), expected_v1)

        v2_input = self.root / "v2-prepared.json"
        v2_input.write_text(
            json.dumps(package(flow_period("cli", "2026-01-01", "2026-12-31"))),
            encoding="utf-8",
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--output-version", "v2", str(v2_input)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["schema_version"], OUTPUT_SCHEMA_V2)

        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                main(["--output-version", "v3", str(v2_input)])
        self.assertEqual(raised.exception.code, 2)

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--output-version", "v2", str(self.root / "missing")]), 5)

    def test_v2_cli_input_size_boundary_and_diagnostic_code(self):
        input_path = self.root / "exact-input-limit.json"
        payload = json.dumps(package(
            flow_period("file-boundary", "2026-01-01", "2026-12-31")
        )).encode("utf-8")
        self.assertLess(len(payload), MAX_FILE_BYTES)
        input_path.write_bytes(payload + b" " * (MAX_FILE_BYTES - len(payload)))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exact_code = main(["--output-version", "v2", str(input_path)])
        exact_report = json.loads(output.getvalue())
        self.assertEqual(exact_code, 0)
        self.assertEqual(exact_report["package_status"], "calculated")
        self.assertEqual(exact_report["package_diagnostics"], [])

        oversized = self.root / "oversized.json"
        oversized.write_bytes(payload + b" " * (MAX_FILE_BYTES + 1 - len(payload)))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            oversized_code = main(["--output-version", "v2", str(oversized)])
        oversized_report = json.loads(output.getvalue())
        self.assertEqual(oversized.stat().st_size, MAX_FILE_BYTES + 1)
        self.assertEqual(oversized_code, 4)
        self.assertEqual(oversized_report["package_status"], "not_calculated")
        self.assertEqual(
            oversized_report["package_diagnostics"][0]["code"], "input_too_large"
        )
        self.assertEqual(oversized_report["package_diagnostics"][0]["severity"], "error")

        malformed = self.root / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            malformed_code = main(["--output-version", "v2", str(malformed)])
        malformed_report = json.loads(output.getvalue())
        self.assertEqual(malformed_code, 4)
        self.assertEqual(malformed_report["package_status"], "not_calculated")
        self.assertEqual(
            malformed_report["package_diagnostics"][0]["code"], "invalid_package"
        )
        self.assertEqual(malformed_report["package_diagnostics"][0]["severity"], "error")

        invalid_utf8 = self.root / "invalid-utf8.json"
        invalid_utf8.write_bytes(b"\xff")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--output-version", "v2", str(invalid_utf8)]), 5)

    def test_v2_cli_fact_count_boundary_and_diagnostic_code(self):
        max_facts = 4
        exact_path = self.root / "exact-fact-limit.json"
        exact_path.write_text(
            json.dumps(package(single_revenue_facts(max_facts))),
            encoding="utf-8",
        )
        with mock.patch("calculate_financial_ratios.MAX_FACTS", max_facts):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exact_code = main(["--output-version", "v2", str(exact_path)])
        exact_report = json.loads(output.getvalue())
        self.assertEqual(exact_code, 3)
        self.assertEqual(exact_report["package_status"], "not_calculated")
        self.assertFalse(any(
            diagnostic["code"] == "fact_limit_exceeded"
            for diagnostic in exact_report["package_diagnostics"]
        ))

        over_limit_path = self.root / "over-fact-limit.json"
        over_limit_path.write_text(
            json.dumps(package(single_revenue_facts(max_facts + 1))),
            encoding="utf-8",
        )
        with mock.patch("calculate_financial_ratios.MAX_FACTS", max_facts):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                over_limit_code = main([
                    "--output-version", "v2", str(over_limit_path)
                ])
        over_limit_report = json.loads(output.getvalue())
        diagnostic = over_limit_report["package_diagnostics"][0]
        self.assertEqual(over_limit_code, 4)
        self.assertEqual(over_limit_report["package_status"], "not_calculated")
        self.assertEqual(diagnostic["code"], "fact_limit_exceeded")
        self.assertEqual(diagnostic["severity"], "error")

    def test_v2_cli_returns_three_and_four_for_unresolved_and_invalid_results(self):
        incomplete = self.root / "incomplete.json"
        incomplete.write_text(
            json.dumps(package(flow_period("incomplete", "2026-01-01", "2026-12-31")[:-1])),
            encoding="utf-8",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--output-version", "v2", str(incomplete)]), 3)

        invalid = flow_period("invalid", "2026-01-01", "2026-12-31")
        invalid[0].update({
            "reported_amount": "bad",
            "normalized_amount": None,
            "calculation_amount": None,
            "preparation_status": "invalid_input",
        })
        invalid_path = self.root / "invalid-fact.json"
        invalid_path.write_text(json.dumps(package(invalid)), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--output-version", "v2", str(invalid_path)]), 4)

    def test_v2_cli_retains_successful_group_when_another_group_is_invalid(self):
        earlier = flow_period("earlier", "2025-01-01", "2025-12-31")
        later = flow_period("later", "2026-01-01", "2026-12-31")
        later[-1].update({
            "reported_amount": "bad",
            "normalized_amount": None,
            "calculation_amount": None,
            "preparation_status": "invalid_input",
        })
        input_path = self.root / "partial-v2.json"
        input_path.write_text(json.dumps(package(earlier + later)), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["--output-version", "v2", str(input_path)])
        report = json.loads(output.getvalue())
        self.assertEqual(code, 4)
        self.assertEqual(report["package_status"], "partial")
        self.assertEqual(len(report["calculation_groups"]), 2)
        self.assertEqual(report["calculation_groups"][0]["status"], "calculated")

    def test_v2_cli_output_size_failure_returns_bounded_envelope(self):
        input_path = EXAMPLES_DIR / "financial_ratio_calculation_input.json"
        output = io.StringIO()
        with mock.patch("calculate_financial_ratios.MAX_OUTPUT_BYTES", 1):
            with contextlib.redirect_stdout(output):
                code = main(["--output-version", "v2", str(input_path)])
        report = json.loads(output.getvalue())
        self.assertEqual(code, 4)
        self.assertEqual(report["package_status"], "not_calculated")
        self.assertEqual(report["package_diagnostics"][0]["code"], "output_too_large")
        self.assertIsNone(report["package_diagnostics"][0]["candidate_concept"])
        self.assertEqual(
            set(report["package_diagnostics"][0]),
            {
                "code", "severity", "affected_group_id", "affected_ratio_id",
                "candidate_concept", "affected_fact_ids", "candidate_fact_ids",
                "context_dimensions", "message",
            },
        )

    def test_normalizer_package_has_no_ratios_field(self):
        normalizer_output = json.loads(
            (EXAMPLES_DIR / "financial_facts_normalization_output.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertNotIn("ratios", normalizer_output)


if __name__ == "__main__":
    unittest.main()
