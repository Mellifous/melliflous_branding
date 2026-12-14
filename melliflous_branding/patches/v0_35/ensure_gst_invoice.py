# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Default GST tax invoice, and a free-text batch on the sales item row."""


def execute():
	from melliflous_branding.gst_invoice_records import ensure_gst_invoice

	ensure_gst_invoice()
