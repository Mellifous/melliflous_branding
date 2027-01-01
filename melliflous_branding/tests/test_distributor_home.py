# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.distributors import choose_month_target, month_target_progress, primary_for_month, target_history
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

	def test_overview_and_the_targets_tab_pick_the_same_month(self):
		company = "Melliflous International Multi Trade Pvt Ltd"
		rows = [
			{
				"name": "CPT-1",
				"customer": "A J Enterprises",
				"company": company,
				"period_type": "Monthly",
				"target_month": "2026-12-15",
				"from_date": "2026-12-01",
				"to_date": "2026-12-31",
				"target_amount": 200000,
				"target_source": "Manual",
				"item_group": "",
				"brand": "",
			},
			{
				"name": "CPT-filtered",
				"period_type": "Monthly",
				"from_date": "2026-12-01",
				"target_month": "2026-12-01",
				"target_amount": 1,
				"item_group": "Spices",
				"brand": "",
			},
		]
		chosen = choose_month_target(rows, "2026-12-10")
		self.assertEqual(chosen["name"], "CPT-1")
		self.assertEqual(float(chosen["target_amount"]), 200000)
		invoices = [
			{"posting_date": "2026-12-02", "docstatus": 1, "base_net_total": 100, "is_return": 0},
			{"posting_date": "2026-12-03", "docstatus": 1, "base_net_total": 40, "is_return": 1},
			{"posting_date": "2026-11-30", "docstatus": 1, "amount": 999, "is_return": 0},
		]
		self.assertEqual(primary_for_month(invoices, "2026-12-01"), 60)
		history = target_history(rows, invoices, "2026-12-10")
		self.assertEqual(history[0]["name"], "CPT-1")
		self.assertEqual(history[0]["achieved"], 60)
		self.assertEqual(history[0]["target_amount"], 200000)
		self.assertEqual(history[0]["tone"], "red")
		overview = month_target_progress(primary_for_month(invoices, "2026-12-01"), chosen)
		self.assertEqual(overview["target_amount"], history[0]["target_amount"])
		self.assertEqual(overview["achieved"], history[0]["achieved"])
		self.assertEqual(overview["achievement_pct"], history[0]["achievement_pct"])
		records = (PACKAGE / "distributor_records.py").read_text()
		home = (PACKAGE / "distributor_home_records.py").read_text()
		self.assertIn("choose_month_target", records)
		self.assertIn("target_history", home)
		self.assertNotIn('"target_month": month', home)

	def test_cards_and_lists_open_the_record(self):
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("openForm(card.order_doctype, card.order_no)", page)
		self.assertIn("openStageList", page)
		self.assertIn("column.list", page)
		self.assertNotIn('transaction_date: ["Between", month]', page)
		self.assertIn("openDistributorLedger", page)
		self.assertIn("No ledger entries or outstanding invoices", page)
		self.assertIn('openList("Customer Primary Target"', page)
		self.assertIn("is-clickable", page)
		self.assertIn('__("+ New")', page)
		self.assertIn("melliflousDistributor360Reload", page)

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
		self.assertNotIn("CRM Lead", (PACKAGE / "divisions.py").read_text())
		self.assertNotIn('doctype == "CRM Lead"', (PACKAGE / "leads.py").read_text())
		self.assertIn("v0_29.keep_distributor_home", (PACKAGE / "patches.txt").read_text())
		self.assertIn("Payment Follow-up", (PACKAGE / "companies.py").read_text())


class TargetShowsInMtdTests(unittest.TestCase):
	def test_a_target_saved_on_any_day_of_the_month_is_the_mtd_figure(self):
		try:
			import frappe
		except Exception:
			self.skipTest("frappe is not installed")
		if not getattr(getattr(frappe, "local", None), "site", None):
			self.skipTest("no site")
		if not frappe.db.exists("DocType", "Customer Primary Target"):
			self.skipTest("Customer Primary Target is not installed")
		from frappe.utils import getdate, today

		from melliflous_branding.distributor_home_records import _target_history
		from melliflous_branding.distributor_records import _current_month_target

		company = frappe.db.get_value("Company", {}, "name")
		if not company:
			self.skipTest("no company")
		customer = "MTD Click Shop"
		if not frappe.db.exists("Customer", customer):
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": customer, "customer_type": "Company", "customer_group": frappe.db.get_value("Customer Group", {}, "name") or "All Customer Groups", "territory": frappe.db.get_value("Territory", {}, "name") or "All Territories"}
			).insert(ignore_permissions=True)
		day = getdate(today())
		for name in frappe.get_all("Customer Primary Target", filters={"customer": customer, "company": company}, pluck="name"):
			frappe.delete_doc("Customer Primary Target", name, force=1, ignore_permissions=True)
		doc = frappe.get_doc(
			{
				"doctype": "Customer Primary Target",
				"customer": customer,
				"company": company,
				"period_type": "Monthly",
				"target_month": day,
				"target_amount": 200000,
				"target_source": "Manual",
			}
		)
		doc.insert(ignore_permissions=True)
		self.assertEqual(str(doc.from_date)[:7], day.isoformat()[:7])
		overview = _current_month_target(customer, company, day.replace(day=1))
		history = _target_history(customer, company, [], day)
		self.assertIsNotNone(overview)
		self.assertEqual(overview["name"], doc.name)
		self.assertEqual(float(overview["target_amount"]), 200000.0)
		match = next(row for row in history if row["name"] == doc.name)
		self.assertEqual(match["target_amount"], 200000.0)
		self.assertEqual(match["doctype"], "Customer Primary Target")
