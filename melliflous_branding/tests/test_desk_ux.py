# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import re
import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.desk_ux import (
	account_cards,
	allowed_company,
	GST_REPORT_CANDIDATES,
	bill_profit,
	cash_bank_total,
	effective_total,
	gst_exports,
	inr,
	report_period,
	resolve_unit_cost,
	khata_timeline,
	match_item,
	match_party,
	parse_bill_text,
	party_rows_sql,
	hisab_destination,
	hisab_report,
	payment_plan,
	receivable_ageing,
	record_payment_plan,
	reminder_message,
	sales_chart,
	stock_health,
	tile_or_skip,
	van_transfer,
	whatsapp_link,
)
from melliflous_branding.inline_payment import legs_to_collect, payment_plan as plan_alias
from melliflous_branding.inline_payment import plan_from_invoice

PACKAGE = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 13)


class DeskUxTests(unittest.TestCase):
	def test_indian_currency_and_company_wall(self):
		self.assertEqual(inr(125400), "₹1,25,400")
		self.assertEqual(inr(125400.5), "₹1,25,400.50")
		self.assertEqual(inr(-99), "-₹99")
		self.assertEqual(allowed_company("AJ Enterprises", ["Melliflous Foods (OPC) Pvt Ltd"]), "")
		self.assertEqual(allowed_company("AJ Enterprises", ["AJ Enterprises"]), "AJ Enterprises")

	def test_primary_and_secondary_are_not_added_together(self):
		chart = sales_chart(["2026-12-12", "2026-12-13"], {"2026-12-13": 100}, {"2026-12-13": 80})
		self.assertEqual(chart["primary_total"], 100)
		self.assertEqual(chart["secondary_total"], 80)
		self.assertNotEqual(chart["primary_total"], 180)
		self.assertEqual(chart["points"][1]["primary"], 100)
		self.assertEqual(chart["points"][1]["secondary"], 80)

	def test_khata_running_balance_and_whatsapp(self):
		rows = khata_timeline(
			[
				{"date": "2026-12-01", "name": "SI-1", "doctype": "Sales Invoice", "label": "You Gave", "effect": 1000},
				{"date": "2026-12-02", "name": "PE-1", "doctype": "Payment Entry", "label": "You Got", "effect": -400},
			]
		)
		self.assertEqual([row["balance"] for row in rows], [1000, 600])
		self.assertEqual(rows[-1]["tone"], "collect")
		link = whatsapp_link("9876543210", reminder_message("Anil Traders", 600, [{"name": "SI-1", "amount": 600}]))
		self.assertTrue(link.startswith("https://wa.me/919876543210?text="))
		self.assertIn("Anil", link)

	def test_inline_payment_plan_and_idempotent_legs(self):
		full = payment_plan(1000, 0, "Cash", True)
		self.assertEqual(full["balance"], 0)
		self.assertEqual(full["legs"], [{"mode": "Cash", "amount": 1000}])
		split = payment_plan(1000, 400, "Cash", False, 300, "UPI")
		self.assertEqual(split["received"], 700)
		self.assertEqual(split["balance"], 300)
		self.assertEqual(legs_to_collect(split, 400), [{"mode": "UPI", "amount": 300}])
		self.assertEqual(legs_to_collect(split, 700), [])
		saved = plan_from_invoice(
			{"grand_total": 500, "custom_amount_received": 200, "custom_payment_mode": "UPI", "custom_mark_fully_paid": 0}
		)
		self.assertEqual(saved["balance"], 300)
		self.assertIs(plan_alias, payment_plan)

	def test_submitted_invoice_payment_cannot_overpay(self):
		single = record_payment_plan(107071, 50000, "Cash")
		self.assertTrue(single["ok"])
		self.assertEqual(single["legs"], [{"mode": "Cash", "amount": 50000}])
		self.assertEqual(single["balance"], 57071)
		split = record_payment_plan(107071, 70000, "Cash", False, 37071, "UPI")
		self.assertTrue(split["ok"])
		self.assertEqual(split["legs"], [{"mode": "Cash", "amount": 70000}, {"mode": "UPI", "amount": 37071}])
		self.assertEqual(split["balance"], 0)
		full = record_payment_plan(107071, 0, "Bank", True)
		self.assertEqual(full["legs"], [{"mode": "Bank", "amount": 107071}])
		over = record_payment_plan(107071, 107072, "Cash")
		self.assertFalse(over["ok"])
		self.assertEqual(over["error"], "That is more than the balance due.")
		self.assertEqual(over["legs"], [])
		too_much = record_payment_plan(107071, 60000, "Cash", False, 50000, "UPI")
		self.assertEqual(too_much["error"], "That is more than the balance due.")
		self.assertEqual(record_payment_plan(1, 1, "Cash")["error"], "This invoice is already paid.")
		self.assertEqual(record_payment_plan(0.4, 0.4, "Cash")["error"], "This invoice is already paid.")
		self.assertEqual(record_payment_plan(500, -1, "Cash")["error"], "Amount cannot be negative.")
		self.assertEqual(record_payment_plan(500, 0, "Cash")["error"], "Enter the amount received.")
		self.assertEqual(record_payment_plan(500, 100, "Cash", False, 50, "")["error"], "Choose a split mode.")
		dust = record_payment_plan(1.5, 1.5, "UPI")
		self.assertTrue(dust["ok"])
		self.assertEqual(dust["balance"], 0)

	def test_hisab_links_and_fast_billing_on_a_submitted_invoice(self):
		self.assertEqual(hisab_destination("Sales Invoice", "SI/335")["route"], ["Form", "Sales Invoice", "SI/335"])
		self.assertEqual(hisab_destination("Sales Invoice", "SI/335")["options"]["melliflous_fast"], 1)
		self.assertEqual(hisab_destination("Customer", "Anil Traders")["route"], ["parties-khata"])
		self.assertEqual(hisab_destination("Payment Entry", "PE-1")["route"], ["cash-bank"])
		self.assertEqual(hisab_destination("Sales Order", "SO-1")["route"], ["Form", "Sales Order", "SO-1"])
		self.assertEqual(hisab_report("Accounts Receivable")["route"], ["smart-reports"])
		self.assertEqual(hisab_report("Accounts Receivable")["options"]["tab"], "ageing")
		self.assertEqual(hisab_report("Stock Balance")["options"]["tab"], "stock")
		self.assertEqual(hisab_report("General Ledger")["route"], ["cash-bank"])
		self.assertEqual(hisab_report("GSTR-1")["route"], ["query-report", "GSTR-1"])
		fast = (PACKAGE / "public/js/sales_invoice_fast.js").read_text()
		self.assertIn("Record Payment", fast)
		self.assertIn("Save Payment", fast)
		self.assertIn("Fully Paid", fast)
		self.assertIn("Open classic ERPNext form", fast)
		self.assertIn("Full form", fast)
		self.assertIn("record_invoice_payment", fast)
		self.assertIn("invoice_receipts", fast)
		self.assertIn("melliflous-fast-bill", fast)
		self.assertIn("position:relative !important", fast)
		self.assertIn("control.disabled = false", fast)
		self.assertNotIn("disabled = locked", fast)
		self.assertIn("docstatus) === 1", fast)
		records = (PACKAGE / "inline_payment_records.py").read_text()
		body = records.split("def record_invoice_payment", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("record_payment_plan", body)
		self.assertIn("_build_payment", body)
		self.assertIn("payment.submit()", body)
		self.assertNotIn("invoice.submit()", body)
		routes = (PACKAGE / "public/js/hisab_routes.js").read_text()
		self.assertIn('frappe.set_route("parties-khata")', routes)
		self.assertIn('frappe.set_route("cash-bank")', routes)
		self.assertIn('frappe.set_route("Form", "Sales Invoice", label)', routes)
		self.assertIn('frappe.set_route("smart-reports")', routes)
		self.assertIn("hisab_routes.js", (PACKAGE / "hooks.py").read_text())
		for name in ("vans_360.js", "distributor_360.js", "parties_khata.js", "cash_bank.js", "command_home.js"):
			text = next((PACKAGE / "melliflous_branding/page").rglob(name)).read_text()
			self.assertIn("melliflousOpenDoc", text, name)
		reports = (PACKAGE / "melliflous_branding/page/smart_reports/smart_reports.js").read_text()
		self.assertIn('melliflousOpenDoc("Sales Invoice"', reports)
		self.assertIn("melliflousOpenReport", reports)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn('melliflousOpenReport("General Ledger")', home)

	def test_ageing_profit_stock_and_bill_text(self):
		aged = receivable_ageing(
			[
				{"party": "Anil Traders", "name": "SI-OLD", "due": "2026-08-01", "outstanding": 100, "mobile": "9876543210"},
				{"party": "Anil Traders", "name": "SI-NEW", "due": "2026-12-01", "outstanding": 50, "mobile": ""},
				{"party": "Paid Shop", "name": "SI-PAID", "due": "2026-01-01", "outstanding": 0},
			],
			TODAY,
		)
		self.assertEqual(len(aged), 1)
		self.assertEqual(aged[0]["90_plus"], 100)
		self.assertEqual(aged[0]["0_30"], 50)
		self.assertEqual(aged[0]["overdue"], 150)
		profit = bill_profit([{"name": "SI-1", "party": "Anil", "revenue": 100, "cost": 120}])
		self.assertTrue(profit[0]["low"])
		self.assertEqual(profit[0]["profit"], -20)
		health = stock_health(
			[{"stock_value": 1000, "qty": 2, "reorder_level": 5}, {"stock_value": 50, "qty": 9, "reorder_level": 1}],
			[{"expiry_date": "2027-01-01", "qty": 4}, {"expiry_date": "2027-06-01", "qty": 4}],
			TODAY,
		)
		self.assertEqual(health["stock_value"], 1050)
		self.assertEqual(health["low_stock"], 1)
		self.assertEqual(health["expiring"], 1)
		parsed = parse_bill_text(
			"Bill To: A J Enterprises\nInvoice No: INV-12\nDate: 13/12/2026\nChilli Powder 2 150 300\nGrand Total 300"
		)
		self.assertEqual(parsed["party"], "A J Enterprises")
		self.assertEqual(parsed["invoice_no"], "INV-12")
		self.assertEqual(parsed["date"], "2026-12-13")
		self.assertEqual(parsed["items"][0]["qty"], 2)
		self.assertEqual(parsed["source"], "parser")
		blank = parse_bill_text("")
		self.assertEqual(blank["items"], [])
		self.assertIn("No text", blank["warning"])
		self.assertEqual(match_party("A J Enterprises", [{"name": "CUST-1", "customer_name": "A J Enterprises"}]), "CUST-1")
		self.assertEqual(match_item({"item": "Chilli", "hsn": "0910"}, [{"item_code": "CH", "item_name": "Chilli", "gst_hsn_code": "0910"}]), "CH")

	def test_a_closed_tile_is_skipped_and_the_next_tile_still_loads(self):
		"""Accountant cannot read Van Daily Report or Cash Transfer. Other tiles stay."""

		def can_read(doctype):
			return doctype not in {"Van Daily Report", "Cash Transfer"}

		class PermissionError(Exception):
			pass

		van = tile_or_skip("Van Daily Report", can_read, lambda: (_ for _ in ()).throw(PermissionError("Insufficient Permission")))
		self.assertTrue(van["skipped"])
		self.assertEqual(van["reason"], "no read permission")
		self.assertEqual(van["doctype"], "Van Daily Report")
		cash = tile_or_skip("Cash Transfer", can_read, lambda: 1)
		self.assertTrue(cash["skipped"])
		called = []
		sales = tile_or_skip("Sales Invoice", can_read, lambda: called.append("sales") or 40)
		self.assertFalse(sales["skipped"])
		self.assertEqual(sales["value"], 40)
		self.assertEqual(called, ["sales"])
		raised = tile_or_skip("Account", lambda doctype: True, lambda: (_ for _ in ()).throw(PermissionError("Insufficient Permission")))
		self.assertTrue(raised["skipped"])
		self.assertEqual(raised["reason"], "no read permission")

	def test_a_permission_skip_is_silent_and_a_load_failure_is_logged(self):
		"""No read permission stays quiet. Any other load error is logged once, and the next tile still loads."""
		import sys
		import types

		fake = types.ModuleType("frappe")
		fake.logged = []

		def log_error(title=None, message=None):
			fake.logged.append((title, message))

		fake.log_error = log_error
		fake.get_traceback = lambda: "traceback"
		previous = sys.modules.get("frappe")
		sys.modules["frappe"] = fake
		try:
			class PermissionError(Exception):
				pass

			quiet = tile_or_skip("Van Daily Report", lambda doctype: False, lambda: (_ for _ in ()).throw(RuntimeError("unread")))
			self.assertEqual(quiet["reason"], "no read permission")
			during = tile_or_skip(
				"Cash Transfer",
				lambda doctype: True,
				lambda: (_ for _ in ()).throw(PermissionError("Insufficient Permission")),
			)
			self.assertEqual(during["reason"], "no read permission")
			self.assertEqual(fake.logged, [])
			broken = tile_or_skip("Account", lambda doctype: True, lambda: (_ for _ in ()).throw(RuntimeError("db down")))
			self.assertTrue(broken["skipped"])
			self.assertEqual(broken["reason"], "could not load")
			self.assertEqual(len(fake.logged), 1)
			self.assertEqual(fake.logged[0][0], "Hisab home tile failed: Account")
			self.assertEqual(fake.logged[0][1], "traceback")
			called = []
			sales = tile_or_skip("Sales Invoice", lambda doctype: True, lambda: called.append("sales") or 40)
			self.assertFalse(sales["skipped"])
			self.assertEqual(sales["value"], 40)
			self.assertEqual(called, ["sales"])
			self.assertEqual(len(fake.logged), 1)

			def refuse(title=None, message=None):
				raise RuntimeError("log down")

			fake.log_error = refuse
			still = tile_or_skip("Bin", lambda doctype: True, lambda: (_ for _ in ()).throw(ValueError("x")))
			self.assertEqual(still["reason"], "could not load")
			self.assertTrue(still["skipped"])
		finally:
			if previous is None:
				sys.modules.pop("frappe", None)
			else:
				sys.modules["frappe"] = previous

	def test_cash_book_does_not_fold_van_cash_into_the_bank(self):
		cards = account_cards(
			[{"account": "Cash", "account_type": "Cash", "balance": 500}, {"account": "HDFC", "account_type": "Bank", "balance": 1500}]
		)
		self.assertEqual(cards["total"], 2000)
		self.assertEqual(cash_bank_total(cards["cash"] + cards["bank"]), 2000)
		transfer = van_transfer("AJ Enterprises", "SK Gourmet Spices", "Raju", "HDFC", 500, "2026-12-13", "Deposit")
		self.assertEqual(transfer["doctype"], "Cash Transfer")
		self.assertEqual(transfer["from_holder"], "Raju")
		self.assertNotIn(500, [cards["total"]])

	def test_pages_and_hooks_stay_on_real_documents(self):
		records = (PACKAGE / "desk_ux_records.py").read_text()
		draft = records.split("def create_scanned_draft", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("docstatus = 0", draft)
		self.assertNotIn(".submit(", draft)
		self.assertIn("refuse_company", records)
		self.assertIn("Van Daily Report", records)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("inline_payment_records.settle_on_submit", hooks)
		self.assertIn("public/js/sales_invoice_fast.js", hooks)
		self.assertIn("command_home.js", hooks)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn("load_command_home", home)
		self.assertIn("+ New Invoice", home)
		self.assertNotIn('addEventListener("keyup"', (PACKAGE / "public/js/command_home.js").read_text())
		self.assertIn("ensure_inline_payment", (PACKAGE / "install.py").read_text())
		scanner = (PACKAGE / "desk_ux_records.py").read_text()
		self.assertIn("pypdf", scanner)
		self.assertIn("pdfplumber", scanner)
		self.assertIn("melliflous_bill_vision_key", scanner)

	def test_parties_sql_qualifies_division(self):
		sql = party_rows_sql(
			"Customer",
			"customer_name",
			"Sales Invoice",
			"customer",
			group_field="customer_group",
			mobile=True,
			division=True,
		)
		bare = re.sub(r"\bas\s+[A-Za-z_][A-Za-z0-9_]*", "", sql)
		for column in ("division", "company", "customer", "name"):
			self.assertNotRegex(bare, rf"(?<![\w.`]){column}\b")
		self.assertIn("i.`division` = %s", sql)
		self.assertIn("i.`company` = %s", sql)
		self.assertIn("i.`customer` = p.`name`", sql)
		self.assertIn("from `tabCustomer` p", sql)
		self.assertIn("left join `tabSales Invoice` i", sql)
		records = (PACKAGE / "desk_ux_records.py").read_text()
		party = records.split("def _party_rows", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("party_rows_sql", party)
		self.assertNotIn("and division =", party)
		for filename in ("desk_ux_records.py", "van_records.py", "pipeline_records.py"):
			text = (PACKAGE / filename).read_text()
			for match in re.finditer(r'"""(.*?)"""', text, re.S):
				statement = match.group(1)
				if not re.search(r"\bjoin\b", statement, re.I):
					continue
				stripped = re.sub(r"\bas\s+[A-Za-z_][A-Za-z0-9_]*", "", statement)
				for column in ("division", "company", "customer", "name"):
					self.assertNotRegex(stripped, rf"(?<![\w.`]){column}\b", msg=filename)

	def test_cash_bank_page_uses_the_desk_slug(self):
		page = json.loads((PACKAGE / "melliflous_branding/page/cash_bank/cash_bank.json").read_text())
		self.assertEqual(page["doctype"], "Page")
		self.assertEqual(page["module"], "Melliflous Branding")
		self.assertEqual(page["name"], "cash-bank")
		self.assertEqual(page["page_name"], "cash-bank")
		self.assertEqual(page["standard"], "Yes")
		self.assertFalse((PACKAGE / "melliflous_branding/page/cash_bank_book").exists())
		script = (PACKAGE / "melliflous_branding/page/cash_bank/cash_bank.js").read_text()
		self.assertIn('frappe.pages["cash-bank"]', script)
		self.assertNotIn("cash-bank-book", script)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn('frappe.set_route("cash-bank")', home)
		self.assertNotIn("cash-bank-book", home)
		self.assertIn("v0_31.rename_cash_bank_page", (PACKAGE / "patches.txt").read_text())


class DeskAuditTests(unittest.TestCase):
	def test_effective_total_prefers_a_positive_rounded_total(self):
		self.assertEqual(effective_total(1000, 1000.4), 1000)
		self.assertEqual(effective_total(0, 1000.4), 1000.4)
		self.assertEqual(effective_total(None, 80), 80)

	def test_zero_cost_is_not_a_hundred_percent_margin(self):
		row = bill_profit([{"name": "SI-1", "party": "Anil", "revenue": 500, "cost": 0}])[0]
		self.assertIsNone(row["margin"])
		self.assertEqual(row["cost_label"], "Cost not set")
		self.assertEqual(row["margin_label"], "—")
		self.assertEqual(resolve_unit_cost(0, 0, 12, 10, 9), 12)
		self.assertEqual(resolve_unit_cost(0, 4, 12), 4)
		self.assertEqual(resolve_unit_cost(7, 4), 7)
		self.assertEqual(resolve_unit_cost(0, 0, 0, 0, 3), 3)
		self.assertEqual(resolve_unit_cost(0, 0, 0, 0, 0), 0)

	def test_gst_links_only_include_reports_that_exist(self):
		names = [pair[1] for pair in GST_REPORT_CANDIDATES]
		self.assertIn("GSTR-1", names)
		links = gst_exports(["Sales Register", "Purchase Register", "GST Sales Register"])
		self.assertEqual([row["report"] for row in links], ["GST Sales Register", "Sales Register", "Purchase Register"])
		self.assertEqual(gst_exports([]), [])
		self.assertNotIn("GSTR-1", [row["report"] for row in links])

	def test_periods_and_chart_delta(self):
		window = report_period("this_month", TODAY)
		self.assertEqual(window["start"], "2026-12-01")
		self.assertEqual(window["end"], "2026-12-13")
		self.assertEqual(report_period("7", TODAY)["key"], "7_days")
		self.assertEqual(len(report_period(30, TODAY)["days"]), 30)
		chart = sales_chart(["2026-12-13"], {"2026-12-13": 100}, {"2026-12-13": 40}, {"2026-12-13": 2}, 70, 200)
		self.assertEqual(chart["primary_total"], 100)
		self.assertEqual(chart["secondary_total"], 40)
		self.assertEqual(chart["total"], 140)
		self.assertEqual(chart["invoice_count"], 2)
		self.assertEqual(chart["delta_pct"], 100.0)
		self.assertEqual(chart["target_pct"], 50.0)

	def test_pages_render_tables_routes_and_labels(self):
		reports = (PACKAGE / "melliflous_branding/page/smart_reports/smart_reports.js").read_text()
		self.assertNotIn("JSON.stringify", reports)
		self.assertIn("filter", reports)
		self.assertIn("This Month", reports)
		self.assertIn("Cost not set", reports)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		for path in (
			"/desk/parties-khata?tab=collect",
			"/desk/parties-khata?tab=pay",
			"/desk/cash-bank",
			"/desk/smart-reports?tab=stock",
			"/desk/smart-reports?tab=stock&filter=low",
			"/desk/smart-reports?tab=stock&filter=expiring",
		):
			self.assertIn(path, home)
		self.assertIn("Hide Sales", home)
		self.assertIn("melliflous-hide-sales", home)
		self.assertIn("+ New Invoice", home)
		self.assertIn("Bill Scanner", home)
		self.assertIn("All-time net", home)
		self.assertNotIn("cash-bank-book", home)
		khata = (PACKAGE / "melliflous_branding/page/parties_khata/parties_khata.js").read_text()
		self.assertIn("You Gave", khata)
		self.assertIn("Print / PDF Statement", khata)
		self.assertIn("list.net", khata)
		self.assertNotIn("pair[0] === \"pay\" ? state.list.to_pay : 0", khata)
		self.assertIn('query.get("tab")', khata)
		self.assertIn('asked === "collect"', khata)
		cash = (PACKAGE / "melliflous_branding/page/cash_bank/cash_bank.js").read_text()
		self.assertIn("Record Money In", cash)
		self.assertIn("Record Money Out", cash)
		self.assertIn("Transfer Money", cash)
		self.assertIn("Record Quick Expense", cash)
		self.assertIn("Add Bank / UPI account", cash)
		self.assertIn("This Month Van Cash", cash)
		self.assertIn("All-Time Net Van Cash", cash)
		fast = (PACKAGE / "public/js/sales_invoice_fast.js").read_text()
		self.assertIn("Amount Received", fast)
		self.assertIn("Payment Mode", fast)
		self.assertIn("Split Payment", fast)
		self.assertIn("Balance Due", fast)
		self.assertIn("aria-pressed", fast)
		self.assertIn("custom_amount_received", fast)
		self.assertIn("Grand Total is ₹0", fast)
		blob = "\n".join(path.read_text(errors="ignore") for path in PACKAGE.rglob("*") if path.is_file() and "cash-bank-book" in path.name)
		self.assertEqual(blob, "")
		for path in PACKAGE.rglob("*"):
			if not path.is_file() or path.suffix not in {".py", ".js", ".json", ".md", ".txt", ".html", ".css"}:
				continue
			if path.name in {"rename_cash_bank_page.py", "test_desk_ux.py", "test_desk_audit.py"}:
				continue
			text = path.read_text(errors="ignore")
			if "cash-bank-book" in text and "delete_doc" not in text and "assertNotIn" not in text:
				self.fail(f"stale cash-bank-book reference in {path}")


if __name__ == "__main__":
	unittest.main()
