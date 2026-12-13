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
	bill_profit,
	cash_bank_total,
	inr,
	khata_timeline,
	match_item,
	match_party,
	parse_bill_text,
	party_rows_sql,
	payment_plan,
	receivable_ageing,
	reminder_message,
	sales_chart,
	stock_health,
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
		self.assertIn("Create Sales Invoice", home)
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


if __name__ == "__main__":
	unittest.main()
