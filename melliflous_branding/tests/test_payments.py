# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.payments import (
	allocate_oldest,
	apply_payment_accounts,
	auto_allocate,
	check_allocations,
	keep_cash_movement,
	match_mode,
	payment_accounts,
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
		self.assertNotIn("doc.party_account", records)
		self.assertIn("get_party_account", records)
		self.assertIn("paid_from", records)
		self.assertIn("paid_to", records)
		self.assertIn("before_validate", (PACKAGE / "hooks.py").read_text())

	def test_hrms_receive_uses_paid_from_not_party_account(self):
		class EmployeePaymentEntry:
			"""Stand-in for the HRMS override, which has no party_account field."""

			def __init__(self):
				object.__setattr__(self, "payment_type", "Receive")
				object.__setattr__(self, "party_type", "Customer")
				object.__setattr__(self, "party", "Anil Traders")
				object.__setattr__(self, "company", "Melliflous")
				object.__setattr__(self, "paid_from", "")
				object.__setattr__(self, "paid_to", "")
				object.__setattr__(self, "doctype", "Payment Entry")

			def __getattribute__(self, name):
				if name == "party_account" and "party_account" not in object.__getattribute__(self, "__dict__"):
					raise AttributeError("'EmployeePaymentEntry' object has no attribute 'party_account'")
				return object.__getattribute__(self, name)

		doc = EmployeePaymentEntry()
		with self.assertRaises(AttributeError):
			doc.party_account
		accounts = apply_payment_accounts(doc, "Debtors - MIMT", "Cash - MIMT")
		self.assertEqual(accounts["paid_from"], "Debtors - MIMT")
		self.assertEqual(accounts["paid_to"], "Cash - MIMT")
		self.assertEqual(doc.paid_from, "Debtors - MIMT")
		self.assertEqual(doc.paid_to, "Cash - MIMT")
		self.assertEqual(doc.party_account, "Debtors - MIMT")
		pay = EmployeePaymentEntry()
		pay.payment_type = "Pay"
		self.assertEqual(payment_accounts("Pay", "Creditors - MIMT", "Bank - MIMT"), {"paid_from": "Bank - MIMT", "paid_to": "Creditors - MIMT"})
		apply_payment_accounts(pay, "Creditors - MIMT", "Bank - MIMT")
		self.assertEqual(pay.paid_from, "Bank - MIMT")
		self.assertEqual(pay.paid_to, "Creditors - MIMT")

	def test_allocations_oldest_first_and_references(self):
		invoices = [
			{"name": "SI-NEW", "doctype": "Sales Invoice", "date": "2026-12-02", "outstanding": 100},
			{"name": "SI-OLD", "doctype": "Sales Invoice", "date": "2026-11-01", "outstanding": 40},
			{"name": "CN-1", "doctype": "Sales Invoice", "date": "2026-10-01", "outstanding": -10},
		]
		chosen = auto_allocate(50, invoices)
		by_name = {row["name"]: row["allocated"] for row in chosen}
		self.assertEqual(by_name["CN-1"], -10)
		self.assertEqual(by_name["SI-OLD"], 40)
		self.assertEqual(by_name["SI-NEW"], 20)
		checked = check_allocations(50, invoices, chosen)
		self.assertTrue(checked["ok"])
		self.assertEqual(checked["allocated"], 50)
		self.assertEqual(checked["unallocated"], 0)
		self.assertEqual(checked["references"][0]["reference_doctype"], "Sales Invoice")
		over = check_allocations(10, invoices, [{"name": "SI-OLD", "allocated": 40}])
		self.assertFalse(over["ok"])
		self.assertFalse(keep_cash_movement({"doctype": "Quotation", "name": "QTN-1"}))
		self.assertFalse(keep_cash_movement({"doctype": "Sales Invoice", "name": "SI-1", "is_pos": 0, "is_paid": 0}))
		self.assertTrue(keep_cash_movement({"doctype": "Sales Invoice", "name": "SI-POS", "is_pos": 1}))
		self.assertTrue(keep_cash_movement({"doctype": "Payment Entry", "name": "PE-1"}))
		self.assertTrue(keep_cash_movement({"doctype": "Journal Entry", "name": "JE-1"}))
		self.assertTrue(keep_cash_movement({"doctype": "Cash Transfer", "name": "CT-1"}))
		money_rows = (PACKAGE / "desk_ux_records.py").read_text().split("def _money_rows", 1)[1].split("\ndef ", 1)[0]
		self.assertNotIn("Quotation", money_rows)
		self.assertIn("is_pos", money_rows)
		self.assertIn("Journal Entry", money_rows)
