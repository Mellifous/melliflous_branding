# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.gst_invoice import (
	PRINT_FORMATS,
	PRINT_HTML,
	SALES_PRINT_FORMAT,
	batch_code,
	display_batch,
	short_batch,
	batch_field,
	build_print_context,
	choose_pan,
	line_tax,
	pan_from_gstin,
	pick_bank,
	render_invoice_html,
	resolve_batch_no,
	show_date,
)

PACKAGE = Path(__file__).resolve().parents[1]
GSTIN = "10AALCM4714B1Z3"


def sample(**overrides):
	doc = {
		"doctype": "Sales Invoice",
		"name": "SI-1",
		"posting_date": "2026-12-14",
		"due_date": "2026-12-21",
		"customer": "Anil Traders",
		"customer_name": "Anil Traders",
		"customer_address": "Anil-Billing",
		"shipping_address_name": "Anil-Shop",
		"place_of_supply": "10-Bihar",
		"po_no": "PO-9",
		"vehicle_no": "BR01AB1234",
		"ewaybill": "123456789012",
		"irn": "IRN123",
		"in_words": "INR One Hundred Only",
		"rounding_adjustment": 0.2,
		"grand_total": 100,
		"rounded_total": 100,
		"outstanding_amount": 40,
		"terms": "Goods once sold are not returned.",
		"items": [
			{
				"name": "row-1",
				"item_code": "HALDI",
				"item_name": "Haldi Powder",
				"gst_hsn_code": "091030",
				"qty": 2,
				"uom": "Kg",
				"rate": 40,
				"amount": 80,
				"net_amount": 80,
				"discount_amount": 0,
				"batch_no": "",
				"custom_batch_no": "SK0037",
			}
		],
		"taxes": [
			{
				"account_head": "Output CGST",
				"rate": 2.5,
				"item_wise_tax_detail": {"row-1": [2.5, 2]},
			},
			{
				"account_head": "Output SGST",
				"rate": 2.5,
				"item_wise_tax_detail": {"row-1": [2.5, 2]},
			},
		],
	}
	doc.update(overrides)
	return doc


class BatchNumberTests(unittest.TestCase):
	def test_stock_batch_wins_and_bundles_join(self):
		self.assertEqual(resolve_batch_no({"batch_no": "SK0037"}), "SK0037")
		self.assertEqual(
			resolve_batch_no({"batch_no": ""}, [{"batch_no": "SK0037"}, {"batch_no": "SK0038"}, {"batch_no": "SK0037"}]),
			"SK0037, SK0038",
		)

	def test_custom_field_is_the_fallback_and_blank_is_allowed(self):
		self.assertEqual(resolve_batch_no({"batch_no": None, "custom_batch_no": "SK0037"}), "SK0037")
		self.assertEqual(resolve_batch_no({"batch_no": "None", "custom_batch_code": "SK0037"}), "SK0037")
		self.assertEqual(resolve_batch_no({}), "")
		self.assertEqual(resolve_batch_no({"batch_no": "SK0001", "custom_batch_no": "SK0037"}), "SK0001")

	def test_the_free_text_field_is_optional(self):
		field = batch_field(True)
		self.assertEqual(field["fieldname"], "custom_batch_no")
		self.assertEqual(field["reqd"], 0)
		self.assertEqual(field["insert_after"], "batch_no")
		self.assertEqual(field["in_list_view"], 1)
		self.assertEqual(batch_field(False)["insert_after"], "item_name")


class PartyDetailTests(unittest.TestCase):
	def test_pan_comes_from_the_gstin(self):
		self.assertEqual(pan_from_gstin(GSTIN), "AALCM4714B")
		self.assertEqual(choose_pan("", GSTIN), "AALCM4714B")
		self.assertEqual(choose_pan("ABCDE1234F", GSTIN), "ABCDE1234F")
		self.assertEqual(pan_from_gstin("short"), "")

	def test_missing_party_values_stay_out_of_the_invoice(self):
		context = build_print_context(
			sample(),
			address_for={
				"Anil-Billing": {
					"address_title": "Anil Traders",
					"address_line1": "12 Market Road",
					"city": "Patna",
					"county": "Patna",
					"state": "Bihar",
					"pincode": "800001",
					"gstin": GSTIN,
					"phone": "",
					"email_id": None,
				},
				"Anil-Shop": {
					"address_line1": "Godown 4",
					"city": "Gaya",
					"state": "Bihar",
					"pincode": "823001",
				},
			},
			company={
				"company_name": "Melliflous International Multi Trade Pvt Ltd",
				"tax_id": GSTIN,
				"custom_fssai": "10000000000000",
				"phone_no": "9000000000",
				"email": "accounts@example.com",
				"company_logo": "/files/logo.png",
			},
			company_address={"address_line1": "Factory Lane", "city": "Patna", "state": "Bihar", "pincode": "800001"},
			bank={"bank": "SBI", "account_name": "Melliflous", "bank_account_no": "123", "ifsc": "SBIN0001", "upi": "pay@upi"},
			previous_balance=250,
		)
		self.assertEqual(context["bill"]["pan"], "AALCM4714B")
		self.assertEqual(context["bill"]["phone"], "")
		self.assertEqual(context["bill"]["email"], "")
		self.assertIn("Patna", context["bill"]["lines"][1])
		self.assertEqual(context["bill"]["state_code"], "10")
		self.assertEqual(context["ship"]["lines"][0], "Godown 4")
		self.assertEqual(context["lines"][0]["batch"], "SK0037")
		self.assertEqual(context["seller"]["fssai"], "10000000000000")
		self.assertEqual(context["seller"]["upi"], "pay@upi")
		html = render_invoice_html(context)
		self.assertNotIn("None", html)
		self.assertIn("SK0037", html)
		self.assertIn("Anil Traders", html)
		self.assertIn("12 Market Road", html)
		self.assertIn(GSTIN, html)
		self.assertIn("AALCM4714B", html)
		self.assertIn("Godown 4", html)
		self.assertIn("SBIN0001", html)
		self.assertIn("pay@upi", html)
		self.assertIn("IRN123", html)
		self.assertIn("BR01AB1234", html)
		self.assertIn("INR One Hundred Only", html)
		self.assertIn("Previous balance", html)
		self.assertIn("091030", html)
		self.assertIn("14-12-2026", html)
		self.assertIn("CGST", html)
		self.assertIn("Received", html)
		self.assertIn("Balance due", html)
		self.assertIn("9000000000", html)
		self.assertNotIn("<span>Phone</span></p>", html)
		self.assertNotIn("<span>Email</span></p>", html)

	def test_empty_optional_blocks_are_hidden(self):
		context = build_print_context(
			{
				"doctype": "Sales Invoice",
				"name": "SI-2",
				"customer_name": "Walk-in",
				"grand_total": 10,
				"items": [{"item_name": "Salt", "qty": 1, "uom": "Nos", "rate": 10, "amount": 10}],
			},
			previous_balance=0,
		)
		html = render_invoice_html(context)
		self.assertNotIn("None", html)
		self.assertNotIn("Previous balance", html)
		self.assertNotIn("Ship To", html)
		self.assertNotIn("MRP", html)
		self.assertNotIn("Expiry", html)
		self.assertIn(">Batch<", html)
		self.assertIn("—", html)
		self.assertEqual(context["lines"][0]["batch"], "")

	def test_bundle_batches_and_dates_print(self):
		doc = sample()
		doc["items"][0]["batch_no"] = ""
		doc["items"][0]["custom_batch_no"] = ""
		doc["items"][0]["serial_and_batch_bundle"] = "BUNDLE-1"
		context = build_print_context(
			doc,
			bundles={"BUNDLE-1": [{"batch_no": "SK0037"}, {"batch_no": "SK0038"}]},
			item_extras={"batches": {"SK0037": {"expiry_date": "2027-01-01", "manufacturing_date": "2026-01-01"}}},
		)
		self.assertEqual(context["lines"][0]["batch"], "SK0037, SK0038")
		self.assertIn("Exp 01-01-2027", context["lines"][0]["expiry"])
		html = render_invoice_html(context)
		self.assertIn("SK0037, SK0038", html)
		self.assertIn("Exp 01-01-2027", html)

	def test_formats_share_one_template_and_sales_is_the_default(self):
		self.assertEqual(SALES_PRINT_FORMAT, "GST Tax Invoice")
		self.assertEqual(PRINT_FORMATS["Sales Invoice"], SALES_PRINT_FORMAT)
		for doctype in ("Purchase Invoice", "Sales Order", "Quotation", "Delivery Note"):
			self.assertTrue(PRINT_FORMATS[doctype])
		self.assertEqual(PRINT_HTML, "{{ gst_tax_invoice(doc) }}")
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("melliflous_branding.gst_invoice_records.gst_tax_invoice", hooks)
		self.assertIn("v0_35.ensure_gst_invoice", (PACKAGE / "patches.txt").read_text())
		records = (PACKAGE / "gst_invoice_records.py").read_text()
		self.assertNotIn('set_value("Sales Invoice"', records)
		self.assertIn("custom_batch_no", records)
		fast = (PACKAGE / "public/js/sales_invoice_fast.js").read_text()
		self.assertIn("custom_batch_no", fast)
		self.assertIn("reqd = 0", fast)
		self.assertIn("default_print_format", (PACKAGE / "public/js/download_pdf.js").read_text())
		style = (PACKAGE / "gst_invoice.py").read_text()
		self.assertIn("white-space:nowrap", style)
		self.assertIn("font-size:9px", style)


class TaxAndBatchPrintTests(unittest.TestCase):
	def test_item_wise_tax_detail_list_and_dict(self):
		item = {
			"name": "row-1",
			"item_code": "HALDI",
			"item_name": "Haldi Powder",
			"idx": 1,
			"net_amount": 101972.52,
			"gst_hsn_code": "091030",
		}
		listed = line_tax(
			[
				{
					"account_head": "Output CGST - MIMT",
					"item_wise_tax_detail": '{"HALDI": [2.5, 2549.31]}',
				},
				{
					"account_head": "Output SGST - MIMT",
					"item_wise_tax_detail": {"row-1": {"tax_rate": 2.5, "tax_amount": 2549.31}},
				},
			],
			item,
		)
		self.assertEqual(listed["cgst"], 2549.31)
		self.assertEqual(listed["cgst_rate"], 2.5)
		self.assertEqual(listed["sgst"], 2549.31)
		self.assertEqual(listed["gst_rate"], 5.0)
		child = line_tax(
			[
				{
					"description": "IGST",
					"item_wise_tax_detail": [
						{"item_row": "row-1", "item_code": "HALDI", "tax_rate": 5, "tax_amount": 5098.63}
					],
				}
			],
			item,
		)
		self.assertEqual(child["igst"], 5098.63)
		self.assertEqual(child["igst_rate"], 5)
		preferred = line_tax(
			[{"account_head": "Output CGST - MIMT", "item_wise_tax_detail": {"HALDI": [2.5, 999]}}],
			{**item, "cgst_rate": 2.5, "cgst_amount": 10, "sgst_rate": 2.5, "sgst_amount": 10},
		)
		self.assertEqual(preferred["cgst"], 10)
		self.assertEqual(preferred["sgst"], 10)
		doc = sample()
		doc["items"][0]["net_amount"] = 101972.52
		doc["items"][0]["amount"] = 101972.52
		doc["grand_total"] = 107071
		doc["rounded_total"] = 107071
		doc["outstanding_amount"] = 107071
		doc["taxes"] = [
			{"account_head": "Output CGST - MIMT", "item_wise_tax_detail": {"row-1": [2.5, 2549.31]}},
			{"account_head": "Output SGST - MIMT", "item_wise_tax_detail": {"HALDI": {"tax_rate": 2.5, "tax_amount": 2549.31}}},
		]
		context = build_print_context(doc)
		self.assertEqual(context["lines"][0]["gst_amount"], 5098.62)
		self.assertEqual(context["lines"][0]["total"], 107071.14)
		self.assertEqual(context["cgst"], 2549.31)
		self.assertEqual(context["sgst"], 2549.31)
		self.assertGreater(context["hsn"][0]["tax"], 0)
		html = render_invoice_html(context)
		self.assertIn("CGST 2.5%", html)
		self.assertIn("SGST 2.5%", html)
		self.assertNotIn(">₹0<", html.split("Tax summary", 1)[1].split("totals", 1)[0])
		self.assertIn("Received", html)
		self.assertLess(html.index(">CGST<"), html.index(">Round off<") if "Round off" in html else html.index(">Total<"))

	def test_batch_id_is_printed_not_the_document_name(self):
		name = "SK0037-Red Chilli Powder 500g Pouch"
		item = {"item_name": "Red Chilli Powder 500g Pouch", "item_code": "RC-500"}
		self.assertEqual(batch_code(name, item), "SK0037")
		self.assertEqual(batch_code("SK0037-RC-500", {"item_code": "RC-500"}), "SK0037")
		self.assertEqual(
			batch_code(name, item, {name: {"batch_id": "SK0037", "expiry_date": "2027-06-01"}}),
			"SK0037",
		)
		self.assertEqual(batch_code("SK0037", item), "SK0037")
		self.assertEqual(show_date("2026-12-14"), "14-12-2026")
		doc = sample()
		doc["items"][0]["batch_no"] = name
		doc["items"][0]["custom_batch_no"] = "IGNORE"
		doc["items"][0]["item_name"] = "Red Chilli Powder 500g Pouch"
		context = build_print_context(
			doc,
			item_extras={"batches": {name: {"batch_id": "SK0037", "expiry_date": "2027-06-01"}}},
		)
		self.assertEqual(context["lines"][0]["batch"], "SK0037")
		self.assertIn("01-06-2027", context["lines"][0]["expiry"])
		self.assertNotIn(name, render_invoice_html(context))

	def test_a_long_batch_id_still_prints_as_the_code(self):
		"""Live stores batch_id as the full name, and the item name may not match the suffix."""
		red = "SK0037-Red Chilli Powder 500g Pouch"
		black = "SK0037-Black Pepper Powder 500g Pouch"
		self.assertEqual(short_batch(red), "SK0037")
		self.assertEqual(short_batch(black), "SK0037")
		self.assertEqual(short_batch("B-2026-001"), "B-2026-001")
		self.assertEqual(short_batch("SK0037"), "SK0037")
		self.assertEqual(
			short_batch(red, {"item_name": "Red Chilli Powder 500 gm Pouch"}),
			"SK0037",
		)
		self.assertEqual(batch_code(red, {}, {red: {"batch_id": red}}), "SK0037")
		self.assertEqual(batch_code("B-2026-001", {}, {"B-2026-001": {"batch_id": "B-2026-001"}}), "B-2026-001")
		self.assertEqual(
			display_batch(red + ", " + black + ", B-2026-001, SK0037"),
			"SK0037, B-2026-001",
		)
		doc = sample()
		doc["items"][0]["batch_no"] = red
		doc["items"][0]["item_name"] = "Red chilli powder 500g pouch"
		doc["items"][0]["custom_batch_no"] = ""
		context = build_print_context(doc, item_extras={"batches": {red: {"batch_id": red}}})
		self.assertEqual(context["lines"][0]["batch"], "SK0037")
		self.assertNotIn(red, render_invoice_html(context))
		fast = (PACKAGE / "public/js/sales_invoice_fast.js").read_text()
		self.assertIn("function shortBatch", fast)
		self.assertIn("link_formatters.Batch", fast)
		self.assertIn("shortBatchList", fast)

	def test_seller_phone_email_and_default_bank(self):
		bank = pick_bank(
			[
				{"bank": "Other", "bank_account_no": "1", "is_company_account": 0, "is_default": 1, "branch_code": "NOPE"},
				{
					"bank": "SBI",
					"account_name": "Melliflous",
					"bank_account_no": "998877",
					"branch_code": "SBIN0001234",
					"upi": "pay@upi",
					"is_company_account": 1,
					"is_default": 1,
					"account": "SBI - MIMT",
				},
			],
			"SBI - MIMT",
		)
		self.assertEqual(bank["bank_account_no"], "998877")
		context = build_print_context(
			sample(),
			company={"company_name": "Melliflous", "phone_no": "9000000001", "email": "accounts@example.com", "tax_id": GSTIN},
			bank=bank,
		)
		self.assertEqual(context["seller"]["phone"], "9000000001")
		self.assertEqual(context["seller"]["email"], "accounts@example.com")
		self.assertEqual(context["seller"]["ifsc"], "SBIN0001234")
		html = render_invoice_html(context)
		self.assertIn("9000000001", html)
		self.assertIn("accounts@example.com", html)
		self.assertIn("998877", html)
		self.assertIn("SBIN0001234", html)
		self.assertIn("pay@upi", html)
