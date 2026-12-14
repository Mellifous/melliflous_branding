# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.desk_colours import TOKEN_VARS, TONES, css_var, hisab_tone
from melliflous_branding.form_simplify import (
	COLLAPSE_LABELS,
	FORM_HINTS,
	LIST_COLUMNS,
	hints_by_doctype,
	list_columns,
	sections_to_collapse,
)
from melliflous_branding.hisab_nav import (
	ACCOUNTING_SCOPE,
	active_section,
	build_sidebar,
	link_is_active,
	match_sections,
	sections_open,
	shell_for_route,
	visible_sections,
)

PACKAGE = Path(__file__).resolve().parents[1]

DOCTYPES = {
	"Sales Invoice",
	"Purchase Invoice",
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Purchase Order",
	"Purchase Receipt",
	"Payment Entry",
	"Journal Entry",
	"Customer",
	"Supplier",
	"Item",
	"Item Price",
	"Account",
	"Company",
	"User",
	"Print Format",
	"Stock Entry",
	"Batch",
	"Van",
	"Van Daily Report",
	"Employee Checkin",
	"Attendance",
	"e-Waybill Log",
	"e-Invoice Log",
	"GST Settings",
}
REPORTS = {
	"GSTR-1",
	"GSTR-3B",
	"HSN-wise-summary of outward supplies",
	"Sales Register",
	"Purchase Register",
	"Item-wise Sales Register",
	"Sales Analytics",
	"General Ledger",
	"Bank Reconciliation Statement",
	"Trial Balance",
	"Profit and Loss Statement",
	"Balance Sheet",
	"Cash Flow",
	"Stock Balance",
	"Stock Ledger",
	"Customer Credit Balance",
	"Day Book",
}
PAGES = {
	"command-home",
	"parties-khata",
	"cash-bank",
	"smart-reports",
	"bill-scanner",
	"distributor-360",
	"vans-360",
	"check-in",
	"purchase-reconciliation",
}


def labels(nav):
	found = []
	for section in nav["sections"]:
		for link in section["links"]:
			found.append((section["label"], link["label"]))
	return found


def owner_read(_doctype):
	return True


class SidebarTests(unittest.TestCase):
	def test_owner_sees_the_books_and_hides_a_missing_report(self):
		nav = build_sidebar(
			can_read=owner_read,
			reports=REPORTS - {"GSTR-3B"},
			doctypes=DOCTYPES,
			pages=PAGES - {"purchase-reconciliation"},
			is_admin=True,
		)
		found = labels(nav)
		self.assertIn(("Home", "Home"), found)
		self.assertIn(("Sell", "Sale Invoices"), found)
		self.assertIn(("Sell", "Sales Return"), found)
		self.assertIn(("Sell", "Quotations"), found)
		self.assertIn(("Buy", "Purchase Bills"), found)
		self.assertIn(("Buy", "Purchase Return"), found)
		self.assertIn(("Buy", "Bill Scanner"), found)
		self.assertIn(("Cash & Bank", "Cash & Bank"), found)
		self.assertIn(("Cash & Bank", "Day book"), found)
		self.assertIn(("Parties", "Parties & Khata"), found)
		self.assertIn(("Items & Stock", "Low stock"), found)
		self.assertIn(("Reports", "GSTR-1"), found)
		self.assertIn(("Reports", "Smart Reports"), found)
		self.assertIn(("Reports", "Bill-wise profit"), found)
		self.assertIn(("Distributors & Vans", "Vans 360"), found)
		self.assertNotIn("Attendance", [label for _, label in found])
		self.assertNotIn("Users", [label for _, label in found])
		self.assertNotIn("Settings", [section["label"] for section in nav["sections"]])
		self.assertNotIn("GSTR-3B", [label for _, label in found])
		self.assertNotIn("GSTR-2B", [label for _, label in found])
		flat = [label for _, label in found]
		self.assertEqual(len(flat), len(set(flat)))

	def test_staff_get_a_short_menu(self):
		allowed = {"Sales Invoice", "Customer", "Quotation", "Sales Order", "Delivery Note", "Item"}

		def can_read(doctype):
			return doctype in allowed

		nav = build_sidebar(
			can_read=can_read,
			reports={"GSTR-1", "General Ledger"},
			doctypes=DOCTYPES,
			pages={"command-home", "parties-khata", "bill-scanner", "distributor-360"},
			is_admin=False,
		)
		found = labels(nav)
		names = [label for _, label in found]
		self.assertIn("Sale Invoices", names)
		self.assertIn("Quotations", names)
		self.assertIn("Parties & Khata", names)
		self.assertIn("GSTR-1", names)
		self.assertNotIn("Purchase Bills", names)
		self.assertNotIn("Users", names)
		self.assertNotIn("Settings", [section["label"] for section in nav["sections"]])
		self.assertNotIn("Cash & Bank", names)
		self.assertNotIn("Vans 360", names)
		self.assertNotIn("Day Book", names)
		self.assertNotIn("GSTR-3B", names)
		create = [link["label"] for link in nav["create"]]
		self.assertIn("Sale Invoice", create)
		self.assertNotIn("Purchase Bill", create)
		self.assertNotIn("Expense", create)

	def test_attendance_and_the_apps_landing(self):
		nav = build_sidebar(
			can_read=owner_read,
			reports=set(),
			doctypes=DOCTYPES - {"Employee Checkin"},
			pages=PAGES - {"check-in"},
			is_admin=False,
		)
		names = [label for _, label in labels(nav)]
		self.assertNotIn("Attendance", names)
		self.assertEqual(shell_for_route([]), "")
		self.assertEqual(shell_for_route(["desktop"]), "")
		self.assertEqual(shell_for_route(["Workspaces", "Home"]), "")
		self.assertEqual(shell_for_route(["command-home"]), "hisab")
		self.assertEqual(shell_for_route(["parties-khata"]), "hisab")
		self.assertEqual(shell_for_route(["Form", "Sales Invoice", "SI-1"]), "standard")
		self.assertEqual(shell_for_route(["List", "Sales Invoice"]), "standard")
		self.assertEqual(shell_for_route(["query-report", "GSTR-1"]), "standard")
		invoice = next(link for link in nav["create"] if link["label"] == "Sale Invoice")
		self.assertEqual(invoice["options"]["melliflous_fast"], 1)
		self.assertTrue(link_is_active({"kind": "page", "route": ["command-home"]}, ["command-home"]))
		self.assertFalse(link_is_active({"kind": "page", "route": ["cash-bank"]}, ["command-home"]))
		self.assertTrue(ACCOUNTING_SCOPE["hisab"])
		self.assertTrue(ACCOUNTING_SCOPE["erpnext"])

	def test_the_shell_does_not_take_over_the_desk(self):
		script = (PACKAGE / "public/js/hisab_sidebar.js").read_text()
		self.assertIn("Back to Hisab 360", script)
		self.assertIn("function shellKind", script)
		self.assertIn("get_nav_results", script)
		self.assertIn("+ New", script)
		self.assertIn("hisab-burger", script)
		self.assertNotIn("replace_route", script)
		self.assertIn('parts[0] === "desktop"', script)
		css = (PACKAGE / "public/css/hisab_theme.css").read_text()
		self.assertIn("--hisab-sales", css)
		self.assertIn("--hisab-purchase", css)
		self.assertIn("--hisab-payable", css)
		self.assertIn("text-decoration: line-through", css)
		self.assertIn("left: var(--dock-width)", css)
		self.assertIn("calc(var(--dock-width) + var(--hisab-side))", css)
		self.assertIn("z-index: 2000", css)
		self.assertIn("min-width: 1024px", css)
		self.assertIn("min-width: 1280px", css)
		self.assertIn("text-transform: uppercase", css)
		self.assertIn("function measureDock", script)
		self.assertIn("--dock-width", script)
		self.assertIn("aria-expanded", script)
		self.assertIn("hisab-nav-cache:", script)
		self.assertIn("sessionStorage", script)


class AccordionTests(unittest.TestCase):
	def test_current_section_opens_and_empty_sections_hide(self):
		sections = [
			{"label": "Home", "links": [{"label": "Home", "kind": "page", "route": ["command-home"]}]},
			{"label": "Sales", "links": [{"label": "Sales Invoices", "kind": "list", "doctype": "Sales Invoice", "route": ["List", "Sales Invoice"], "read": "Sales Invoice"}]},
			{"label": "Purchase", "links": [{"label": "Purchase Invoices", "kind": "list", "doctype": "Purchase Invoice", "route": ["List", "Purchase Invoice"], "read": "Purchase Invoice"}]},
			{"label": "GST & Tax", "links": []},
		]
		self.assertEqual(active_section(sections, ["List", "Sales Invoice"]), "Sales")
		self.assertEqual(sections_open(sections, ["List", "Sales Invoice"], {}), ["Sales"])
		self.assertEqual(sections_open(sections, ["command-home"], {"Purchase": 1}), ["Purchase"])
		self.assertEqual(sections_open(sections, ["List", "Sales Invoice"], {"Sales": 0, "Purchase": 1}), ["Sales", "Purchase"])
		shown = visible_sections(sections, lambda doctype: doctype == "Sales Invoice")
		self.assertEqual([row["label"] for row in shown], ["Home", "Sales"])
		matched = match_sections(sections, "purchase")
		self.assertEqual([row["label"] for row in matched], ["Purchase"])
		self.assertTrue(matched[0]["force_open"])
		script = (PACKAGE / "public/js/hisab_sidebar.js").read_text()
		self.assertIn("aria-expanded", script)
		self.assertIn("▾", script)
		self.assertIn("▸", script)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("hisab_sidebar.js", hooks)
		self.assertIn("hisab_theme.css", hooks)
		self.assertIn("v0_35.ensure_hisab_shell", (PACKAGE / "patches.txt").read_text())
		shell = (PACKAGE / "hisab_shell_records.py").read_text()
		self.assertNotIn('set_value("Sales Invoice"', shell)
		self.assertNotIn('set_value("Customer"', shell)


class ColourTests(unittest.TestCase):
	def test_status_amount_stock_and_section_tones(self):
		self.assertEqual(hisab_tone("status", "Paid"), "paid")
		self.assertEqual(hisab_tone("status", "  Unpaid "), "unpaid")
		self.assertEqual(hisab_tone("status", "Due"), "unpaid")
		self.assertEqual(hisab_tone("status", "Overdue"), "overdue")
		self.assertEqual(hisab_tone("status", "Draft"), "draft")
		self.assertEqual(hisab_tone("status", "Cancelled"), "cancelled")
		self.assertEqual(hisab_tone("status", "Credit Note Issued"), "return")
		self.assertEqual(hisab_tone("status", "Partly Paid"), "partial")
		self.assertEqual(hisab_tone("amount", "receivable"), "receivable")
		self.assertEqual(hisab_tone("amount", "Money Out"), "payable")
		self.assertEqual(hisab_tone("stock", "low stock"), "low")
		self.assertEqual(hisab_tone("stock", "expired"), "out")
		self.assertEqual(hisab_tone("stock", "near-expiry"), "expiry")
		self.assertEqual(hisab_tone("section", "GST & Tax"), "gst")
		self.assertEqual(hisab_tone("status", "Mystery"), "")
		self.assertEqual(hisab_tone("status", None), "")
		self.assertEqual(css_var("paid"), "--hisab-paid")
		self.assertEqual(css_var("nope"), "")
		for table in TONES.values():
			for token in table.values():
				self.assertIn(token, TOKEN_VARS)

	def test_the_js_helper_uses_the_same_map(self):
		script = (PACKAGE / "public/js/hisab_colours.js").read_text()
		blob = script.split("window.HISAB_TONES = ", 1)[1].split(";\n", 1)[0]
		self.assertEqual(json.loads(blob), TONES)
		self.assertIn("window.melliflousTone", script)


class FormSimplifyTests(unittest.TestCase):
	def test_lists_keep_only_columns_that_exist(self):
		self.assertEqual(
			[name for name, _label in list_columns("Sales Invoice", ["customer", "posting_date", "grand_total", "outstanding_amount", "status", "remarks"])],
			["customer", "posting_date", "grand_total", "outstanding_amount", "status"],
		)
		self.assertEqual(
			[name for name, _label in list_columns("Item", ["item_name", "item_group", "stock_uom"])],
			["item_name", "item_group", "stock_uom"],
		)
		for doctype in ("Sales Invoice", "Purchase Invoice", "Payment Entry", "Customer", "Supplier", "Item", "Journal Entry"):
			self.assertIn(doctype, LIST_COLUMNS)

	def test_rare_sections_collapse_and_hints_stay_plain(self):
		fields = [
			{"fieldname": "items_section", "fieldtype": "Section Break", "label": "Items"},
			{"fieldname": "more_info", "fieldtype": "Section Break", "label": "More Information"},
			{"fieldname": "gst_section", "fieldtype": "Section Break", "label": "GST Details"},
			{"fieldname": "terms", "fieldtype": "Tab Break", "label": "More Information"},
		]
		self.assertEqual(sections_to_collapse(fields, COLLAPSE_LABELS["Sales Invoice"]), ["more_info"])
		hints = hints_by_doctype()
		self.assertIn("credit", hints["Customer"][0]["description"].casefold())
		for _doctype, _field, text in FORM_HINTS:
			self.assertNotIn("None", text)
			self.assertNotIn("docstatus", text.casefold())
		theme = (PACKAGE / "public/js/desk_theme.js").read_text()
		for doctype in ("Purchase Invoice", "Customer", "Supplier", "Item", "Journal Entry"):
			self.assertIn(doctype, theme)
		self.assertIn("custom_batch_no", theme)
