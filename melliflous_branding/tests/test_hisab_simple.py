# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from datetime import date

from melliflous_branding.hisab_nav import build_sidebar
from melliflous_branding.hisab_simple import (
	BACKDATE_DAYS,
	HOME_BUTTONS,
	HOME_MONEY,
	NAV_TOP,
	SELL_MENU,
	backdate_allowed,
	cancel_plan,
	discount_check,
	duplicate_warning,
	fefo_batch,
	sale_taps,
	update_stock_for,
)

TODAY = date(2026, 12, 14)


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
