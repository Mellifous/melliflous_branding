# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.distributor_home import (
	ageing,
	beat_coverage,
	can_settle_claim,
	claim_status_error,
	credit_limit_for,
	credit_position,
	month_growth,
	rating,
	safe_block,
	stock_rotation,
	target_gap,
)
from melliflous_branding.companies import FLOOR_ROLE

PACKAGE = Path(__file__).resolve().parents[1]


class DistributorHomeTests(unittest.TestCase):
	def test_ageing_and_credit(self):
		buckets = ageing(
			[
				{"outstanding": 10, "due_date": "2026-12-01"},
				{"outstanding": 20, "due_date": "2026-11-01"},
				{"outstanding": 5, "due_date": "2026-07-01"},
			],
			"2026-12-10",
		)
		self.assertEqual(buckets["0_30"], 10)
		self.assertEqual(buckets["31_60"], 20)
		self.assertEqual(buckets["90_plus"], 5)
		self.assertTrue(buckets["overdue"] > 0)
		self.assertTrue(credit_position(40, 30)["crossed"])
		self.assertEqual(credit_position(10, 30)["status"], "Within limit")
		self.assertEqual(credit_position(10, 0)["status"], "No limit set")

	def test_credit_limit_comes_from_the_company_row_only(self):
		company = "Melliflous International Multi Trade Pvt Ltd"
		rows = [{"company": company, "credit_limit": 50000}, {"company": "Foods", "credit_limit": 10}]
		self.assertEqual(credit_limit_for(rows, company), 50000)
		self.assertEqual(credit_limit_for(rows, "Melliflous Foods (OPC) Pvt Ltd"), 0)
		self.assertEqual(credit_limit_for([], company), 0)
		self.assertEqual(credit_limit_for([{"company": company, "credit_limit": 0}], company), 0)

		def missing_column():
			raise RuntimeError("Unknown column 'credit_limit'")

		self.assertEqual(safe_block(missing_column, []), [])
		records = (PACKAGE / "distributor_home_records.py").read_text()
		self.assertIn("Customer Credit Limit", records)
		self.assertNotIn('get_value("Customer", customer, "credit_limit")', records)
		self.assertIn("safe_block", records)
		self.assertEqual(target_gap(100, 40), {"target": 100, "achieved": 40, "gap": 60, "percent": 40.0})

	def test_scorecard_bands(self):
		self.assertEqual(month_growth([10, 12]), 20.0)
		self.assertIsNone(month_growth([0, 5]))
		self.assertEqual(stock_rotation(10, 20, 10), 2.0)
		self.assertEqual(rating(20, 10, 2), "A")
		self.assertEqual(rating(1, 30, 1), "B")
		self.assertEqual(rating(-5, 80, 0.2), "C")
		self.assertEqual(rating(None, None, None), "")

	def test_beat_coverage_uses_the_van_count(self):
		covered = beat_coverage(["Shop A", "Shop B", "Shop C"], 1)
		self.assertEqual(covered["retailers"], 3)
		self.assertEqual(covered["visited"], 1)
		self.assertEqual(covered["not_visited"], 2)

	def test_only_accounts_can_move_a_claim_off_draft(self):
		self.assertFalse(can_settle_claim("anu@example.com", [FLOOR_ROLE]))
		self.assertTrue(can_settle_claim("accounts@example.com", ["Accounts User"]))
		self.assertEqual(claim_status_error("anu@example.com", [FLOOR_ROLE], "Draft", "Approved"), "Only Accounts can approve, reject, or settle a claim.")
		self.assertEqual(claim_status_error("accounts@example.com", ["Accounts Manager"], "Draft", "Approved"), "")
		self.assertEqual(claim_status_error("anu@example.com", [FLOOR_ROLE], "Draft", "Draft"), "")

	def test_the_home_is_on_the_page_and_crm_is_not_required(self):
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertLess(page.index("Overview"), page.index("Orders & Dispatch"))
		self.assertLess(page.index("Orders & Dispatch"), page.index("Scorecard"))
		self.assertIn("d360-tabs", page)
		self.assertIn("distributor_home_records.distributor_home", page)
		self.assertIn("Save draft", page)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertNotIn('"CRM Lead"', hooks)
		self.assertNotIn('"CRM Deal"', hooks)
		self.assertIn("v0_29.keep_distributor_home", (PACKAGE / "patches.txt").read_text())
		self.assertIn("Payment Follow-up", (PACKAGE / "companies.py").read_text())
