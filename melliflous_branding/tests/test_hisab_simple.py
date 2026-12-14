# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.hisab_nav import build_sidebar
from melliflous_branding.payment_voucher import voucher_download
from melliflous_branding.hisab_simple import (
	BACKDATE_DAYS,
	HOME_BUTTONS,
	HOME_MONEY,
	LAUNCH_CARDS,
	NAV_TOP,
	SELL_MENU,
	post_login_route,
	visible_launch_cards,
	backdate_allowed,
	cancel_plan,
	discount_check,
	duplicate_warning,
	REPORT_GROUPS,
	SETTINGS_TABS,
	cheque_counts_in_bank,
	expense_document,
	fefo_batch,
	find_reports,
	layout_columns,
	split_cheques,
	purchase_checks,
	return_qty,
	return_warehouse,
	sale_taps,
	stock_value_impact,
	update_stock_for,
)

TODAY = date(2026, 12, 14)
PACKAGE = Path(__file__).resolve().parents[1]


def owner_read(_doctype):
	return True


class SimpleNavTests(unittest.TestCase):
	def test_home_and_sell_menu(self):
		self.assertEqual(NAV_TOP[0], "Home")
		self.assertIn("Quotations", SELL_MENU)
		self.assertIn("Sales Orders", SELL_MENU)
		self.assertIn("Delivery Challans", SELL_MENU)
		self.assertEqual(HOME_BUTTONS, ("New Sale", "Payment In", "New Purchase", "Payment Out", "Add Expense", "Add Party"))
		self.assertEqual(len(HOME_MONEY), 4)
		self.assertLessEqual(sale_taps("cash"), 6)
		self.assertLessEqual(sale_taps("credit"), 7)
		self.assertLessEqual(sale_taps("payment"), 5)
		nav = build_sidebar(
			can_read=owner_read,
			reports={"GSTR-1", "Day Book", "Stock Balance"},
			doctypes={"Sales Invoice", "Quotation", "Sales Order", "Delivery Note", "Payment Entry", "Customer", "Item", "Van"},
			pages={"command-home", "parties-khata", "cash-bank", "smart-reports", "distributor-360", "vans-360"},
			is_admin=False,
		)
		labels = [section["label"] for section in nav["sections"]]
		self.assertEqual(labels[0], "Home")
		self.assertIn("Sell", labels)
		sell = next(section for section in nav["sections"] if section["label"] == "Sell")
		names = [link["label"] for link in sell["links"]]
		self.assertEqual(names[:3], ["Sale Invoices", "Payment In", "Sales Return"])
		self.assertIn("Quotations", names)

	def test_card_home_for_a_sales_user_and_an_admin(self):
		"""Sales User, Accountant, Van user, and System Manager. No live login."""

		def sales_read(doctype):
			return doctype in {"Sales Invoice", "Customer", "Item"}

		def sales_create(doctype):
			return doctype == "Sales Invoice"

		sales = [card["label"] for card in visible_launch_cards(sales_read, sales_create, False)]
		self.assertIn("Hisaab 360", sales)
		self.assertIn("New Bill", sales)
		self.assertIn("Distributor 360", sales)
		self.assertIn("Stock", sales)
		self.assertIn("Reports", sales)
		self.assertNotIn("Payment In", sales)
		self.assertNotIn("Purchases", sales)
		self.assertNotIn("Vans 360", sales)
		self.assertNotIn("ERP Access", sales)
		self.assertNotIn("Attendance", sales)

		def accounts_read(doctype):
			return doctype in {"Sales Invoice", "Purchase Invoice", "Customer", "Item", "Employee Checkin"}

		def accounts_create(doctype):
			return doctype in {"Payment Entry", "Sales Invoice"}

		accountant = [card["label"] for card in visible_launch_cards(accounts_read, accounts_create, False)]
		self.assertIn("Payment In", accountant)
		self.assertIn("Payment Out", accountant)
		self.assertIn("Purchases", accountant)
		self.assertIn("Attendance", accountant)
		self.assertNotIn("ERP Access", accountant)

		def van_read(doctype):
			return doctype in {"Sales Invoice", "Customer", "Van"}

		vans = [card["label"] for card in visible_launch_cards(van_read, sales_create, False)]
		self.assertIn("Vans 360", vans)

		admin = [card["label"] for card in visible_launch_cards(lambda _d: True, lambda _d: True, True)]
		self.assertIn("ERP Access", admin)
		self.assertEqual(post_login_route(is_admin=False), "command-home")
		self.assertEqual(post_login_route(is_admin=True, show_desk=False), "command-home")
		self.assertEqual(post_login_route(is_admin=True, show_desk=True), "desktop")
		for card in LAUNCH_CARDS:
			self.assertTrue(card.get("route") or card.get("action"))
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn("mx-launch", home)
		self.assertIn("Hisaab 360", home)
		self.assertIn("canOpenCard", home)
		draft = voucher_download("ACC-PAY-2026-00001", "Anil Traders - 1", "Receive", 0)
		self.assertIsNone(draft)
		filed = voucher_download("ACC-PAY-2026-00001", "Anil Traders - 1", "Pay", 1)
		self.assertEqual(filed["format"], "Payment Voucher")
		self.assertEqual(filed["filename"], "ACC-PAY-2026-00001 Anil Traders - 1.pdf")
		script = (PACKAGE / "public/js/download_pdf.js").read_text()
		self.assertIn("link.download = file", script)
		self.assertIn("Payment Voucher", script)
		self.assertNotIn("printview", script.split("melliflousDownloadVoucher", 1)[1].split("melliflousPrintVoucher", 1)[0])
		self.assertIn("Download voucher", (PACKAGE / "public/js/payment_entry.js").read_text())
		self.assertIn("docstatus) === 1", (PACKAGE / "public/js/payment_entry.js").read_text())


class SimpleSaleTests(unittest.TestCase):
	def test_fefo_skips_expired_and_splits(self):
		batches = [
			{"name": "TUR-OLD", "expiry": "2026-12-13", "qty": 10},
			{"name": "TUR-001", "expiry": "2027-07-02", "qty": 100},
			{"name": "TUR-002", "expiry": "2028-01-18", "qty": 100},
		]
		one = fefo_batch(batches, TODAY, 10)
		self.assertEqual(one["picks"][0]["name"], "TUR-001")
		wide = fefo_batch(batches, TODAY, 130)
		self.assertEqual([(row["name"], row["qty"]) for row in wide["picks"]], [("TUR-001", 100), ("TUR-002", 30)])
		blocked = fefo_batch([{"name": "TUR-OLD", "expiry": "2026-12-13", "qty": 10}], TODAY, 1)
		self.assertFalse(blocked["ok"])
		near = fefo_batch([{"name": "TUR-SOON", "expiry": "2027-01-01", "qty": 5}], TODAY, 1)
		self.assertTrue(near["warn"])

	def test_backdate_discount_and_stock_flag(self):
		self.assertFalse(backdate_allowed("Sales", "2026-12-01", TODAY)["ok"])
		self.assertTrue(backdate_allowed("Sales", "2026-12-12", TODAY)["ok"])
		self.assertTrue(backdate_allowed("Owner", "2026-01-01", TODAY)["ok"])
		self.assertFalse(backdate_allowed("Owner", "2026-12-01", TODAY, frozen="2026-12-10")["ok"])
		self.assertEqual(BACKDATE_DAYS, 3)
		self.assertIn("20", discount_check(25)["warn"])
		self.assertEqual(discount_check(10)["warn"], "")
		self.assertEqual(update_stock_for(True), 0)
		self.assertEqual(update_stock_for(False), 1)
		self.assertIn("just saved", duplicate_warning({"party": "D1", "items": ["T"], "total": 420}, {"party": "D1", "items": ["T"], "total": 420}, 5))

	def test_guided_cancel(self):
		plan = cancel_plan({"paid": 1500, "eway_bill": "123", "goods_ready": 1}, TODAY)
		self.assertEqual(plan["steps"], ["e-way bill", "payment", "invoice"])
		self.assertEqual(plan["card_stage"], "goods_ready")
		blocked = cancel_plan({"irn": "IRN", "irn_date": "2026-12-10"}, TODAY)
		self.assertFalse(blocked["ok"])
		self.assertTrue(blocked["offer_return"])
		self.assertEqual(blocked["steps"], [])

	def test_returns_purchase_expense_and_stock(self):
		self.assertFalse(return_qty(50, 5, 50)["ok"])
		self.assertTrue(return_qty(50, 5, 5)["ok"])
		self.assertEqual(return_warehouse("Damaged"), "Damaged")
		self.assertEqual(return_warehouse("Wrong item"), "")
		self.assertFalse(purchase_checks("", True, "TUR-003", "2027-10-01")["ok"])
		self.assertTrue(purchase_checks("S1-100", True, "TUR-003", "2027-10-01")["ok"])
		self.assertEqual(expense_document(False), "Journal Entry")
		self.assertEqual(expense_document(True), "Purchase Invoice")
		self.assertEqual(stock_value_impact("reduce", 3, 40), -120)
		self.assertEqual(stock_value_impact("add", 3, 40), 120)

	def test_cheques_reports_and_phone_layout(self):
		rows = split_cheques(
			[
				{"name": "R1", "mode": "Cheque", "payment_type": "Receive", "status": "Pending"},
				{"name": "R2", "mode": "Cheque", "payment_type": "Receive", "status": "Cleared"},
				{"name": "I1", "mode": "Cheque", "payment_type": "Pay", "status": "Pending"},
				{"name": "C1", "mode": "Cash", "payment_type": "Receive"},
			]
		)
		self.assertEqual([row["name"] for row in rows["received"]], ["R1", "R2"])
		self.assertEqual([row["name"] for row in rows["issued"]], ["I1"])
		self.assertFalse(cheque_counts_in_bank("Pending"))
		self.assertTrue(cheque_counts_in_bank("Cleared"))
		self.assertEqual([row["name"] for row in find_reports("gstr")], ["GSTR-1", "GSTR-3B"])
		self.assertEqual(len(REPORT_GROUPS), 6)
		self.assertEqual(SETTINGS_TABS[-1], "Users")
		self.assertEqual(layout_columns(390), 1)
		self.assertEqual(layout_columns(700), 2)
		self.assertEqual(layout_columns(1200), 3)
		cash = (PACKAGE / "melliflous_branding/page/cash_bank/cash_bank.js").read_text()
		self.assertIn("Day book", cash)
		self.assertIn("Cheques", cash)
		reports = (PACKAGE / "melliflous_branding/page/smart_reports/smart_reports.js").read_text()
		self.assertIn("Find a report", reports)
		css = (PACKAGE / "public/css/hisab_theme.css").read_text()
		self.assertIn("safe-area-inset-bottom", css)
		self.assertIn("font-size: 16px", css)
