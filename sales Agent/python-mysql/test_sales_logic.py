"""Unit tests for Indian B2B sales logic helpers (stdlib unittest)."""

from __future__ import annotations

import unittest

from sales_logic import (
    calculate_gst_breakdown,
    clamp_probability,
    compute_pipeline_summary,
    format_inr,
    is_valid_email,
    is_valid_iso_date,
)


class TestSalesLogic(unittest.TestCase):
    def test_format_inr_grouping_and_compact(self) -> None:
        self.assertEqual(format_inr(95000), "₹95,000")
        self.assertEqual(format_inr(680000), "₹6,80,000")
        self.assertEqual(format_inr(12500000), "₹1,25,00,000")
        self.assertEqual(format_inr(2715000, compact=True), "₹27.15 L")
        self.assertEqual(format_inr(12500000, compact=True), "₹1.25 Cr")
        self.assertEqual(format_inr(-150000), "-₹1,50,000")

    def test_calculate_gst_breakdown(self) -> None:
        quote = calculate_gst_breakdown(775000, 18)
        self.assertEqual(quote["subtotal"], 775000)
        self.assertEqual(quote["gst_amount"], 139500)
        self.assertEqual(quote["total_payable"], 914500)
        self.assertEqual(quote["formatted"]["total_payable"], "₹9,14,500")

    def test_clamp_probability(self) -> None:
        self.assertEqual(clamp_probability("Closed Won", 10), 100)
        self.assertEqual(clamp_probability("Closed Lost", 90), 0)
        self.assertEqual(clamp_probability("Proposal", 150), 100)
        self.assertEqual(clamp_probability("Lead", -5), 0)
        self.assertEqual(clamp_probability("Negotiation", None), 80)

    def test_compute_pipeline_summary_matches_seed_totals(self) -> None:
        deals = [
            {"stage": "Negotiation", "amount": 680000, "probability": 80},
            {"stage": "Proposal", "amount": 920000, "probability": 60},
            {"stage": "Proposal", "amount": 335000, "probability": 60},
            {"stage": "Qualified", "amount": 240000, "probability": 35},
            {"stage": "Lead", "amount": 540000, "probability": 15},
            {"stage": "Closed Won", "amount": 264000, "probability": 100},
            {"stage": "Closed Won", "amount": 65000, "probability": 100},
        ]
        summary = compute_pipeline_summary(deals)
        self.assertEqual(summary["open_value"], 2715000)
        self.assertEqual(summary["weighted_forecast"], 1462000)
        self.assertEqual(summary["won_value"], 329000)
        self.assertEqual(summary["open_formatted"], "₹27.15 L")
        self.assertEqual(summary["forecast_formatted"], "₹14.62 L")
        self.assertEqual(summary["won_formatted"], "₹3.29 L")

    def test_date_and_email_validation(self) -> None:
        self.assertTrue(is_valid_iso_date("2027-01-20"))
        self.assertFalse(is_valid_iso_date("2027-02-30"))
        self.assertFalse(is_valid_iso_date("20-01-2027"))
        self.assertTrue(is_valid_email("rohan@deccanfreight.in"))
        self.assertTrue(is_valid_email(""))
        self.assertFalse(is_valid_email("not-an-email"))


if __name__ == "__main__":
    unittest.main()
