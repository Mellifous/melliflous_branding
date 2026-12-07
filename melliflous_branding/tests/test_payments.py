# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.payments import (
	allocate_oldest,
	match_mode,
	resolve_payment_company,
	validate_receipt,
)

PACKAGE = Path(__file__).resolve().parents[1]


def invoice(name, posting_date, outstanding, due_date=""):
	return {"name": name, "posting_date": posting_date, "due_date": due_date, "outstanding": outstanding}


class TestReceivePayment(unittest.TestCase):
	def test_oldest_invoice_is_paid_first(self):
		plan = allocate_oldest(
			[
				invoice("NEW", "2026-11-20", 100),
				invoice("OLD", "2026-11-01", 40),
				invoice("MID", "2026-11-10", 30),
			],
			50,
		)
		self.assertEqual(
			[(row["invoice"], row["allocated"], row["left"]) for row in plan["rows"]],
			[
				("OLD", 40.0, 0.0),
				("MID", 10.0, 20.0),
				("NEW", 0.0, 100.0),
			],
		)
		self.assertEqual(plan["allocated"], 50.0)
		self.assertEqual(plan["unallocated"], 0.0)
		self.assertEqual(plan["outstanding_before"], 170.0)
		self.assertEqual(plan["outstanding_after"], 120.0)

	def test_extra_cash_stays_unallocated_and_clears_the_book(self):
		plan = allocate_oldest([invoice("OLD", "2026-11-01", 25)], 40)
		self.assertEqual(plan["allocated"], 25.0)
		self.assertEqual(plan["unallocated"], 15.0)
		self.assertEqual(plan["outstanding_after"], 0.0)

	def test_company_wall_and_mode(self):
		allowed = ["Melliflous Foods (OPC) Pvt Ltd"]
		self.assertEqual(
			resolve_payment_company("Melliflous Foods (OPC) Pvt Ltd", "", allowed),
			"Melliflous Foods (OPC) Pvt Ltd",
		)
		self.assertEqual(
			resolve_payment_company("AJ Enterprises", "Melliflous Foods (OPC) Pvt Ltd", allowed),
			"Melliflous Foods (OPC) Pvt Ltd",
		)
		self.assertEqual(resolve_payment_company("AJ Enterprises", "AJ Enterprises", allowed), "")
		self.assertEqual(match_mode("UPI", ["Cash", "Wire Transfer"]), "Wire Transfer")
		self.assertIsNone(match_mode("Cheque", ["Cash"]))
		self.assertIn(
			"reference number",
			" ".join(
				validate_receipt(
					{
						"customer": "Shop A",
						"company": "Melliflous Foods (OPC) Pvt Ltd",
						"amount": 10,
						"mode": "UPI",
					}
				)
			),
		)

	def test_pages_use_the_permission_checked_payment(self):
		records = (PACKAGE / "payment_records.py").read_text()
		self.assertIn("frappe.get_list", records)
		self.assertIn("doc.insert()", records)
		self.assertIn("get_permitted_companies", records)
		self.assertNotIn("ignore_permissions", records)
		card = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		vans = (PACKAGE / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		report = (PACKAGE / "public/js/van_daily_report.js").read_text()
		dialog = (PACKAGE / "public/js/receive_payment.js").read_text()
		for script in (card, vans, report, dialog):
			self.assertIn("Receive payment", script)
			self.assertIn('can_create("Payment Entry")', script)
		self.assertLess(vans.index("canReceivePayment"), vans.index("Receive payment"))
		self.assertLess(card.index("canReceivePayment"), card.index("Receive payment"))
		self.assertIn("bulk-invoice", card)
		self.assertIn("bulk-invoice", vans)
		self.assertIn("min-height: 44px", card)
		self.assertIn('minHeight: "44px"', dialog)
		self.assertIn('dialog.set_value(pair[0], pair[1])', dialog)
		self.assertIn("Cancel", dialog)
		self.assertIn("btn-modal-close", dialog)
		self.assertIn("state.customer", card)
		self.assertIn("frappe.confirm", dialog)
		self.assertIn("custom_van", records)
