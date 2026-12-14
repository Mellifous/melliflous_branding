# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.hisab_only_desk import (
	VISIBLE_CARDS,
	plan_hide_standard_workspaces,
	redirect_to_hisab,
	visible_apps,
	workspace_is_ours,
)
from melliflous_branding.payment_history import history_sql, party_history
from melliflous_branding.payment_sync import payment_stage_updates
from melliflous_branding.payment_voucher import build_voucher_context, inr_words, render_voucher_html, voucher_title

PACKAGE = Path(__file__).resolve().parents[1]


class HisabOnlyDeskTests(unittest.TestCase):
	def test_standard_workspaces_are_hidden_and_ours_stay(self):
		rows = [
			{"name": "Accounting", "label": "Accounting", "module": "Accounts", "is_hidden": 0},
			{"name": "Selling", "label": "Selling", "module": "Selling", "is_hidden": 0},
			{"name": "Home", "label": "Home", "module": "Setup", "is_hidden": 0},
			{"name": "Recipes", "label": "Recipes", "module": "Melliflous Branding", "is_hidden": 0},
			{"name": "HR", "label": "HR", "module": "HR", "is_hidden": 1},
		]
		updates = plan_hide_standard_workspaces(rows)
		self.assertEqual({row["name"] for row in updates}, {"Accounting", "Selling", "Home"})
		self.assertTrue(workspace_is_ours(rows[3]))
		self.assertIn("Distributor 360 (/desk/distributor-360)", VISIBLE_CARDS)
		self.assertIn("Access (/desk/access)", VISIBLE_CARDS)
		apps = visible_apps(
			[
				{"app_title": "ERPNext"},
				{"app_title": "Hisab 360"},
				{"app_title": "Frappe HR"},
				{"app_title": "Distributor 360"},
				{"app_title": "Vans 360"},
			]
		)
		self.assertEqual([row["app_title"] for row in apps], ["Hisab 360", "Distributor 360", "Vans 360"])

	def test_desk_redirects_to_hisab_and_documents_stay(self):
		self.assertTrue(redirect_to_hisab("/desk"))
		self.assertTrue(redirect_to_hisab("/app"))
		self.assertTrue(redirect_to_hisab("/desk/accounting", ["Workspaces", "Accounting"]))
		self.assertTrue(redirect_to_hisab("/desk/selling"))
		self.assertFalse(redirect_to_hisab("/desk/command-home", ["command-home"]))
		self.assertFalse(redirect_to_hisab("/desk/sales-invoice", ["List", "Sales Invoice"]))
		self.assertFalse(redirect_to_hisab("/desk/query-report/General Ledger", ["query-report", "General Ledger"]))
		self.assertFalse(redirect_to_hisab("/desk/accounting", ["Workspaces", "Accounting"], show_desk=True, is_manager=True))
		self.assertTrue(redirect_to_hisab("/desk/accounting", show_desk=True, is_manager=False))
		script = (PACKAGE / "public/js/command_home.js").read_text()
		self.assertIn("show_desk", script)
		self.assertIn('frappe.set_route("command-home")', script)
		records = (PACKAGE / "hisab_only_desk_records.py").read_text()
		self.assertNotIn("delete_doc", records)
		self.assertIn("is_hidden", records)


class PaymentSyncTests(unittest.TestCase):
	def test_a_receipt_moves_the_card_and_a_cancel_clears_only_our_stamp(self):
		documents = [
			{
				"doctype": "Sales Invoice",
				"name": "SI/2026/27/336",
				"customer": "SHREE BALAJI ENTERPRISES",
				"pipeline_stage": "dispatched",
			}
		]
		paid = payment_stage_updates(
			documents,
			[
				{
					"party_type": "Customer",
					"party": "SHREE BALAJI ENTERPRISES",
					"docstatus": 1,
					"paid_amount": 28000,
					"unallocated_amount": 0,
					"references": [{"reference_doctype": "Sales Invoice", "reference_name": "SI/2026/27/336", "allocated_amount": 28000}],
				}
			],
			"2026-12-14",
		)
		self.assertEqual(paid[0]["custom_pipeline_stage"], "payment")
		self.assertNotIn("outstanding_amount", paid[0])
		self.assertNotIn("paid_amount", paid[0])
		cleared = payment_stage_updates(
			[{**documents[0], "pipeline_stage": "payment"}],
			[{"party_type": "Customer", "party": "SHREE BALAJI ENTERPRISES", "docstatus": 2, "references": []}],
			"2026-12-14",
		)
		self.assertEqual(cleared[0]["custom_pipeline_stage"], "")
		unallocated = payment_stage_updates(
			documents,
			[
				{
					"party_type": "Customer",
					"party": "SHREE BALAJI ENTERPRISES",
					"docstatus": 1,
					"paid_amount": 500,
					"unallocated_amount": 500,
					"references": [],
				}
			],
			"2026-12-14",
		)
		self.assertEqual(unallocated[0]["custom_pipeline_stage"], "payment")
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("hisab_payment", page)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("payment_sync_records.sync_party_payment", hooks)
		self.assertIn('"Journal Entry"', hooks)
		patch = (PACKAGE / "patches/v0_36/backfill_payment_stages.py").read_text()
		self.assertIn("backfill_payment_stages", patch)
		self.assertNotIn("insert(", patch)
		builder = (PACKAGE / "payment_records.py").read_text()
		self.assertIn('"reference_doctype": reference_doctype', builder)
		self.assertIn('"allocated_amount": row["allocated"]', builder)


class PaymentVoucherTests(unittest.TestCase):
	def test_receive_and_pay_titles_and_the_allocation_table(self):
		self.assertEqual(voucher_title("Receive"), "Payment Receipt")
		self.assertEqual(voucher_title("Pay"), "Payment Voucher")
		self.assertEqual(inr_words(28000), "INR Twenty Eight Thousand only")
		html = render_voucher_html(
			build_voucher_context(
				{
					"name": "PE-1",
					"payment_type": "Receive",
					"posting_date": "2026-12-14",
					"mode_of_payment": "UPI",
					"reference_no": "UTR123",
					"reference_date": "2026-12-14",
					"paid_to": "UPI Account",
					"paid_amount": 28000,
					"remarks": "Collected on the van",
				},
				seller={"name": "AJ Enterprises", "gstin": "10ASUPJ1919K1ZL", "lines": ["Patna"]},
				party={"name": "SHREE BALAJI ENTERPRISES", "gstin": "10AAAAA0000A1Z5", "phone": "9000000000", "lines": ["Shop 1"]},
				lines=[
					{
						"invoice": "SI/2026/27/336",
						"date": "2026-12-01",
						"invoice_amount": 127096,
						"allocated": 28000,
						"balance": 99096,
					}
				],
				balance_after=99096,
			)
		)
		for snippet in (
			"Payment Receipt",
			"AJ Enterprises",
			"10ASUPJ1919K1ZL",
			"PE-1",
			"2026-12-14",
			"SHREE BALAJI ENTERPRISES",
			"UPI",
			"UTR123",
			"UPI Account",
			"SI/2026/27/336",
			"Twenty Eight Thousand",
			"99,096",
			"Collected on the van",
			"Received by",
			"Authorised signatory",
		):
			self.assertIn(snippet, html)
		paid = render_voucher_html(build_voucher_context({"payment_type": "Pay", "paid_amount": 10, "paid_from": "Cash"}))
		self.assertIn("Payment Voucher", paid)
		self.assertIn("default_print_format", (PACKAGE / "payment_history_records.py").read_text())
		dialog = (PACKAGE / "public/js/receive_payment.js").read_text()
		self.assertIn("Download voucher (PDF)", dialog)
		self.assertIn("Print", dialog)


class PartyHistoryTests(unittest.TestCase):
	def test_history_is_newest_first_and_one_query(self):
		rows = party_history(
			[
				{"date": "2026-12-01", "doctype": "Sales Invoice", "name": "SI-1", "debit": 1000, "credit": 0, "docstatus": 1},
				{"date": "2026-12-14", "doctype": "Payment Entry", "name": "PE-1", "mode": "Cash", "reference_no": "C1", "debit": 0, "credit": 400, "docstatus": 1},
				{"date": "2026-12-10", "doctype": "Sales Invoice", "name": "CN-1", "is_return": 1, "debit": 0, "credit": 100, "docstatus": 1},
				{"date": "2026-11-01", "doctype": "Journal Entry", "name": "JV-1", "debit": 0, "credit": 50, "docstatus": 1},
				{"date": "2026-12-02", "doctype": "Payment Entry", "name": "PE-DRAFT", "debit": 0, "credit": 5, "docstatus": 0},
			],
			date_from="2026-12-01",
			page_size=2,
		)
		self.assertEqual(rows["opening"], -50)
		self.assertEqual(rows["balance"], 450)
		self.assertEqual([row["name"] for row in rows["rows"]], ["PE-1", "CN-1"])
		self.assertEqual(rows["rows"][0]["type"], "Payment")
		self.assertEqual(rows["rows"][0]["mode"], "Cash")
		self.assertEqual(rows["rows"][0]["reference_no"], "C1")
		full = party_history(
			[
				{"date": "2026-12-15", "doctype": "Payment Entry", "name": "ACC-PAY-2026-00001", "mode_of_payment": "Cash", "debit": 0, "credit": 60000, "docstatus": 1},
				{"date": "2026-12-08", "doctype": "Sales Invoice", "name": "SI/2026/27/335", "debit": 1000, "credit": 0, "docstatus": 1},
			],
			page_size=10,
		)
		by_name = {row["name"]: row for row in full["rows"]}
		self.assertEqual(by_name["ACC-PAY-2026-00001"]["mode"], "Cash")
		self.assertEqual(by_name["ACC-PAY-2026-00001"]["reference_no"], "ACC-PAY-2026-00001")
		blank = party_history(
			[
				{
					"date": "2026-12-15",
					"doctype": "Payment Entry",
					"name": "ACC-PAY-2026-00001",
					"mode_of_payment": "",
					"reference_no": "",
					"account_type": "Cash",
					"debit": 0,
					"credit": 60000,
					"docstatus": 1,
				}
			],
			page_size=5,
		)
		self.assertEqual(blank["rows"][0]["mode"], "Cash")
		self.assertEqual(blank["rows"][0]["reference_no"], "ACC-PAY-2026-00001")
		builder = (PACKAGE / "payment_records.py").read_text()
		self.assertIn('doc.mode_of_payment = mode_name or doc.mode_of_payment or "Cash"', builder)
		self.assertEqual(by_name["SI/2026/27/335"]["mode"], "Credit")
		self.assertEqual(by_name["SI/2026/27/335"]["reference_no"], "SI/2026/27/335")
		self.assertEqual(rows["rows"][1]["type"], "Credit note")
		self.assertEqual(rows["pages"], 2)
		statement = history_sql("Customer")
		self.assertEqual(statement.lower().count("union all"), 2)
		self.assertNotIn("for row in", statement)
		self.assertIn("docstatus = 1", statement)
		script = (PACKAGE / "public/js/payment_history.js").read_text()
		self.assertIn("party_ledger", script)
		self.assertIn("melliflousMountPartyHistory", (PACKAGE / "public/js/payment_allocate.js").read_text())
		self.assertIn("melliflousMountPartyHistory", (PACKAGE / "public/js/receive_payment.js").read_text())
		self.assertIn("melliflousPartyHistory", (PACKAGE / "public/js/payment_entry.js").read_text())
