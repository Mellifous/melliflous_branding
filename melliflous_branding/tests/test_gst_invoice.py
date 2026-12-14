# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.gst_invoice import (
	PRINT_FORMATS,
	PRINT_HTML,
	SALES_PRINT_FORMAT,
	batch_field,
	build_print_context,
	choose_pan,
	pan_from_gstin,
	render_invoice_html,
	resolve_batch_no,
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
		self.assertIn("Batch No", html)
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
		self.assertIn("Exp 2027-01-01", context["lines"][0]["expiry"])
		html = render_invoice_html(context)
		self.assertIn("SK0037, SK0038", html)
		self.assertIn("Exp 2027-01-01", html)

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
