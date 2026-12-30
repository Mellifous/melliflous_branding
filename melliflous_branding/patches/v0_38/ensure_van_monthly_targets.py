# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Create the Van Monthly Target table if migrate has not already done so."""

import frappe


def execute():
	if frappe.db.exists("DocType", "Van Monthly Target"):
		frappe.clear_cache(doctype="Van Monthly Target")
