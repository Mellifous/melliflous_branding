# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.bulk_invoices import (
	BACKGROUND_AFTER,
	TEMPLATE_COLUMNS,
	group_invoices,
	index_customers,
	index_items,
	line_rate,
	package_xlsx,
	progress_label,
	read_csv,
	read_upload,
	read_xlsx,
	run_batch,
	sees_every_company,
	should_queue,
	template_csv,
	template_xlsx,
	validate_batch,
)

PACKAGE = Path(__file__).resolve().parents[1]
COMPANY = "Melliflous Foods (OPC) Pvt Ltd"
OTHER = "AJ Enterprises"


def customers(*rows):
	return index_customers(rows)


def items(*rows):
	return index_items(rows)


def context(**overrides):
	base = {
		"company": COMPANY,
		"posting_date": "2026-11-29",
		"price_list": "Classic Distributor",
		"unrestricted": False,
		"permitted_companies": [COMPANY],
		"customers": customers({"name": "Shop A", "customer_name": "Shop A Traders", "company": COMPANY}),
		"known_customers": {},
		"items": items(
			{"item_code": "ITEM-1", "item_name": "Chilli", "rate": 100, "stock_uom": "Nos"},
			{"item_code": "ITEM-2", "item_name": "Turmeric", "rate": 80, "stock_uom": "Nos"},
		),
		"blocked": {},
		"price_list_found": True,
		"van_found": True,
		"sales_person_found": True,
	}
	base.update(overrides)
	return base


def messages(result):
	return [row["message"] for row in result["errors"]]


class TestBulkAccess(unittest.TestCase):
	def test_owner_and_system_manager_see_every_company(self):
		self.assertTrue(sees_every_company("Administrator", []))
		self.assertTrue(
			sees_every_company("akash@skgourmetspices.com", [], email="akash@skgourmetspices.com")
		)
		self.assertTrue(sees_every_company("aj@example.com", [], full_name="AJ"))
		self.assertTrue(sees_every_company("priya@example.com", ["System Manager", "Sales User"]))
		self.assertFalse(sees_every_company("priya@example.com", ["Sales User"], full_name="Ajay Sharma"))

	def test_background_starts_after_twenty_invoices(self):
		self.assertFalse(should_queue(0))
		self.assertFalse(should_queue(BACKGROUND_AFTER))
		self.assertTrue(should_queue(BACKGROUND_AFTER + 1))
		self.assertEqual(progress_label(3, 40), "3 of 40 invoices")


class TestBulkValidation(unittest.TestCase):
	def test_rows_for_one_customer_become_one_invoice(self):
		result = validate_batch(
			[
				{"row": 2, "customer": "Shop A", "item_code": "ITEM-1", "qty": 2},
				{"row": 3, "customer": "shop a traders", "item_code": "Turmeric", "qty": "1"},
			],
			context(),
		)
		self.assertTrue(result["ok"])
		self.assertEqual(result["planned"], 1)
		invoice = result["invoices"][0]
		self.assertEqual(invoice["customer"], "Shop A")
		self.assertEqual(invoice["posting_date"], "2026-11-29")
		self.assertEqual([row["item_code"] for row in invoice["items"]], ["ITEM-1", "ITEM-2"])
		self.assertEqual([row["qty"] for row in invoice["items"]], [2, 1])

	def test_customers_and_dates_split_invoices(self):
		found = customers(
			{"name": "Shop A", "company": COMPANY},
			{"name": "Shop B", "company": COMPANY},
		)
		result = validate_batch(
			[
				{"row": 2, "customer": "Shop B", "item_code": "ITEM-1", "qty": 1},
				{
					"row": 3,
					"customer": "Shop A",
					"item_code": "ITEM-1",
					"qty": 1,
					"invoice_date": "2026-11-01",
				},
				{"row": 4, "customer": "Shop A", "item_code": "ITEM-2", "qty": 4},
				{
					"row": 5,
					"customer": "Shop A",
					"item_code": "ITEM-2",
					"qty": 1,
					"invoice_date": "01/11/2026",
				},
			],
			context(customers=found),
		)
		self.assertTrue(result["ok"], messages(result))
		self.assertEqual(result["planned"], 3)
		groups = [(row["customer"], row["posting_date"], len(row["items"])) for row in result["invoices"]]
		self.assertEqual(
			groups,
			[("Shop B", "2026-11-29", 1), ("Shop A", "2026-11-01", 2), ("Shop A", "2026-11-29", 1)],
		)

	def test_errors_are_per_row_and_block_creation(self):
		known = customers({"name": "Other Shop", "company": OTHER})
		result = validate_batch(
			[
				{"row": 2, "customer": "Missing Shop", "item_code": "ITEM-1", "qty": 1},
				{"row": 3, "customer": "Other Shop", "item_code": "ITEM-1", "qty": 1},
				{"row": 4, "customer": "Shop A", "item_code": "NO-SUCH", "qty": 1},
				{"row": 5, "customer": "Shop A", "item_code": "ITEM-2", "qty": 1},
			],
			context(
				items=items({"item_code": "ITEM-1", "rate": 10}, {"item_code": "ITEM-2", "rate": 0}),
				known_customers=known,
			),
		)
		self.assertFalse(result["ok"])
		self.assertEqual(result["invoices"], [])
		text = " ".join(messages(result))
		self.assertIn("Customer Missing Shop is not on this site.", text)
		self.assertIn("You cannot bill this customer.", text)
		self.assertNotIn("Other Shop", text)
		self.assertNotIn(OTHER, text)
		self.assertIn("Item NO-SUCH is not on this site.", text)
		self.assertIn("Item ITEM-2 has no price on Classic Distributor. Enter a rate.", text)
		self.assertEqual(result["planned"], 0)

	def test_a_typed_rate_covers_a_missing_price(self):
		result = validate_batch(
			[
				{
					"row": 2,
					"customer": "Shop A",
					"item_code": "ITEM-1",
					"qty": 3,
					"rate": "12.5",
					"discount": "10",
				}
			],
			context(items=items({"item_code": "ITEM-1", "rate": 0})),
		)
		self.assertTrue(result["ok"], messages(result))
		line = result["invoices"][0]["items"][0]
		self.assertEqual(line["rate"], 12.5)
		self.assertEqual(line["discount"], 10)
		self.assertEqual(line_rate(12.5, 10), 11.25)

	def test_wrong_company_user_van_and_bad_numbers(self):
		result = validate_batch(
			[
				{"row": 2, "customer": "Shop A", "item_code": "ITEM-1", "qty": 0},
				{"row": 3, "customer": "Shop A", "item_code": "ITEM-1", "qty": "abc", "discount": 150},
			],
			context(
				company=OTHER,
				van="V01",
				van_company=COMPANY,
				sales_person="Missing Person",
				sales_person_found=False,
			),
		)
		text = " ".join(messages(result))
		self.assertIn(f"You cannot bill for {OTHER}.", text)
		self.assertIn(f"Van V01 belongs to {COMPANY}, not {OTHER}.", text)
		self.assertIn("Sales Person Missing Person is not on this site.", text)
		self.assertIn("enter a quantity greater than zero", text)
		self.assertIn("quantity for ITEM-1 has to be a number.", text)
		self.assertIn("Discount has to be between 0 and 100.", text)
		self.assertEqual(result["invoices"], [])

	def test_blocked_customer_and_disabled_item(self):
		result = validate_batch(
			[{"row": 2, "customer": "Shop A", "item_code": "ITEM-1", "qty": 1}],
			context(
				blocked={"shop a": "Shop A is blocked."},
				items=items({"item_code": "ITEM-1", "disabled": 1, "rate": 10}),
			),
		)
		text = " ".join(messages(result))
		self.assertIn("Shop A is blocked.", text)
		self.assertIn("Item ITEM-1 is disabled.", text)

	def test_header_is_required_and_an_unknown_company_is_named(self):
		empty = validate_batch([], context(company="", posting_date="", price_list=""))
		text = " ".join(messages(empty))
		self.assertIn("Choose a company.", text)
		self.assertIn("Choose a price list.", text)
		self.assertIn("Enter a posting date.", text)
		self.assertIn("Add at least one item.", text)
		self.assertEqual(text.count("Enter a posting date."), 1)
		missing = validate_batch(
			[{"row": 2, "customer": "Shop A", "item_code": "ITEM-1", "qty": 1}],
			context(company_found=False, unrestricted=True),
		)
		self.assertIn(f"Company {COMPANY} is not on this site.", " ".join(messages(missing)))

	def test_customer_specific_price_is_accepted(self):
		result = validate_batch(
			[{"row": 2, "customer": "Shop A", "item_code": "ITEM-1", "qty": 1}],
			context(
				items=items({"item_code": "ITEM-1", "rate": None}),
				prices={("item-1", "shop a"): 55},
			),
		)
		self.assertTrue(result["ok"], messages(result))


class TestBulkFiles(unittest.TestCase):
	def test_template_and_csv_round_trip(self):
		self.assertEqual(template_csv().splitlines()[0].split(","), list(TEMPLATE_COLUMNS))
		sheet = (
			"customer;item_code;qty;rate;discount;invoice_date\n"
			"Shop A;ITEM-1;2;;;\n"
			"Shop A;ITEM-2;1;15;5;28-11-2026\n"
		)
		parsed = read_csv(sheet)
		self.assertEqual(parsed["errors"], [])
		result = validate_batch(parsed["rows"], context())
		self.assertTrue(result["ok"], messages(result))
		self.assertEqual(len(result["invoices"]), 2)
		self.assertEqual(result["invoices"][1]["posting_date"], "2026-11-28")

	def test_xlsx_template_and_a_numeric_sheet(self):
		parsed = read_xlsx(template_xlsx())
		self.assertEqual(parsed["rows"], [])
		self.assertIn("Add at least one item.", " ".join(messages(validate_batch(parsed["rows"], context()))))
		sheet = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
<row r="1">
<c r="A1" t="inlineStr"><is><t>customer</t></is></c>
<c r="B1" t="inlineStr"><is><t>item_code</t></is></c>
<c r="C1" t="inlineStr"><is><t>qty</t></is></c>
</row>
<row r="2">
<c r="A2" t="inlineStr"><is><t>Shop A</t></is></c>
<c r="B2" t="inlineStr"><is><t>ITEM-1</t></is></c>
<c r="C2"><v>4</v></c>
</row>
</sheetData></worksheet>"""
		loaded = read_upload("round.xlsx", package_xlsx(sheet))
		self.assertEqual(loaded["rows"][0]["qty"], "4")
		checked = validate_batch(loaded["rows"], context())
		self.assertTrue(checked["ok"], messages(checked))
		self.assertEqual(checked["invoices"][0]["items"][0]["qty"], 4)

	def test_bad_files_are_explained(self):
		self.assertIn("template needs", read_csv("name,qty\nA,1\n")["errors"][0]["message"])
		self.assertIn("empty", read_csv("")["errors"][0]["message"])
		self.assertIn(".xlsx or .csv", read_upload("notes.xls", b"nope")["errors"][0]["message"])
		self.assertIn("too large", read_upload("big.csv", b"a" * 2_000_001)["errors"][0]["message"])


class TestBulkRun(unittest.TestCase):
	def test_one_failure_does_not_stop_the_rest(self):
		invoices = group_invoices(
			[
				{"customer": "Shop A", "item_code": "ITEM-1", "qty": 1, "invoice_date": "2026-11-29"},
				{"customer": "Shop B", "item_code": "ITEM-1", "qty": 1, "invoice_date": "2026-11-29"},
				{"customer": "Shop C", "item_code": "ITEM-1", "qty": 1, "invoice_date": "2026-11-29"},
			],
			"2026-11-29",
		)
		steps = []

		def create_one(invoice):
			if invoice["customer"] == "Shop B":
				raise RuntimeError("Shop B has no address.")
			return "INV-" + invoice["customer"][-1]

		result = run_batch(invoices, create_one, on_step=steps.append)
		self.assertEqual([row["name"] for row in result["created"]], ["INV-A", "INV-C"])
		self.assertEqual(result["failed"][0]["customer"], "Shop B")
		self.assertIn("no address", result["failed"][0]["error"])
		self.assertEqual(result["done"], 3)
		self.assertEqual(steps[-1]["done"], 3)


class TestBulkPage(unittest.TestCase):
	def test_one_sidebar_entry_and_no_new_module(self):
		modules = (PACKAGE / "modules.txt").read_text().strip().splitlines()
		self.assertEqual(modules, ["Melliflous Branding"])
		sidebar = json.loads(
			(PACKAGE / "melliflous_branding/sidebar/melliflous_branding/melliflous_branding.json").read_text()
		)
		bulk = [row for row in sidebar["items"] if row.get("label") == "Bulk Invoice"]
		self.assertEqual(len(bulk), 1)
		self.assertEqual(bulk[0]["link_to"], "bulk-invoice")
		self.assertEqual(bulk[0]["link_type"], "Page")
		self.assertEqual(sidebar["module"], "Melliflous Branding")
		page = json.loads((PACKAGE / "melliflous_branding/page/bulk_invoice/bulk_invoice.json").read_text())
		self.assertEqual(page["name"], "bulk-invoice")
		self.assertEqual(page["module"], "Melliflous Branding")
		script = (PACKAGE / "melliflous_branding/page/bulk_invoice/bulk_invoice.js").read_text()
		self.assertIn('frappe.pages["bulk-invoice"].on_page_load', script)
		self.assertIn("Create drafts", script)
		self.assertIn("Submit selected", script)
		self.assertIn("frappe.confirm", script)
		self.assertIn("Copy items from last invoice", script)
		self.assertIn("min-height: 44px", script)
		self.assertIn("Add customers", script)
		self.assertIn("job_status", script)

	def test_records_use_permissions_and_the_existing_number_series(self):
		records = (PACKAGE / "bulk_invoice_records.py").read_text()
		self.assertIn("frappe.get_list", records)
		self.assertIn("doc.insert()", records)
		self.assertIn("doc.submit()", records)
		self.assertIn("frappe.set_user(owner)", records)
		self.assertIn("exclusive_rate", records)
		self.assertIn("should_queue", records)
		self.assertNotIn("custom_invoice_no", records)
		insert = _slice(records, "def _insert_invoice")
		submit = _slice(records, "def _submit_one")
		listing = _slice(records, "def _permitted_list")
		for body in (insert, submit, listing):
			self.assertNotIn("ignore_permissions=", body)
		self.assertIn("assign_invoice_number", insert)
		self.assertIn('kwargs.pop("ignore_permissions", None)', listing)
		self.assertIn("ensure_bulk_invoice_link", (PACKAGE / "install.py").read_text())
		self.assertIn(
			"melliflous_branding.patches.v0_20.ensure_bulk_invoice", (PACKAGE / "patches.txt").read_text()
		)


def _slice(source, signature):
	start = source.index(signature)
	rest = source[start + len(signature) :]
	nxt = rest.find("\ndef ")
	return rest if nxt < 0 else rest[:nxt]
