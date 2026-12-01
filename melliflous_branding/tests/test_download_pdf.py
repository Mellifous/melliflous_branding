# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding import hooks

PACKAGE = Path(__file__).resolve().parents[1]
DOCTYPES = (
	"Sales Invoice",
	"Purchase Order",
	"Sales Order",
	"Quotation",
	"Delivery Note",
	"Purchase Invoice",
	"Purchase Receipt",
	"Payment Entry",
	"Supplier Quotation",
)


class TestDownloadPdf(unittest.TestCase):
	def test_the_button_uses_the_standard_pdf_download(self):
		script = (PACKAGE / "public/js/download_pdf.js").read_text()
		joined = "\n".join(hooks.app_include_js)
		self.assertIn("download_pdf.js", joined)
		self.assertIn("frappe.utils.print_format.download_pdf", script)
		self.assertIn("frappe.utils.print_format.download_multi_pdf", script)
		self.assertIn("no_letterhead", script)
		self.assertIn("letter_head", script)
		self.assertIn("Download PDF", script)
		self.assertIn("add_actions_menu_item", script)
		self.assertIn("Share", script)
		self.assertIn("melliflous-share-pdf", script)
		self.assertIn("add_custom_button", script)
		self.assertIn("wa.me", script)
		self.assertIn("navigator.share", script)
		self.assertIn("20261201g", joined)
		for doctype in DOCTYPES:
			self.assertIn(doctype, script)
		self.assertNotIn("ignore_permissions", script)
		self.assertNotIn("docstatus", script)

	def test_bulk_invoice_and_receive_payment_can_download(self):
		bulk = (PACKAGE / "melliflous_branding/page/bulk_invoice/bulk_invoice.js").read_text()
		payment = (PACKAGE / "public/js/receive_payment.js").read_text()
		self.assertIn("melliflousDownloadPdf", bulk)
		self.assertIn("Download PDF", bulk)
		self.assertIn("melliflousDownloadPdf", payment)
		self.assertIn("Download PDF", payment)
		self.assertIn("Save draft", payment)
