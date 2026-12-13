# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Drop the misnamed cash-bank-book page so /desk/cash-bank is the only slug."""

import frappe


def execute():
	if not frappe.db.exists("DocType", "Page"):
		return
	if frappe.db.exists("Page", "cash-bank-book"):
		frappe.delete_doc("Page", "cash-bank-book", force=1, ignore_permissions=True)
