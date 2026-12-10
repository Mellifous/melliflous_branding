# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Keep Customer Primary Target in this app. The rows stay where they are.

The DocType module is Melliflous Branding. This does not rename the table and
does not read the Frappe CRM app.
"""

import frappe


def execute():
	if frappe.db.exists("DocType", "Customer Primary Target"):
		frappe.db.set_value("DocType", "Customer Primary Target", "module", "Melliflous Branding", update_modified=False)
	if frappe.db.exists("Report", "Customer Target vs Achievement"):
		frappe.db.set_value("Report", "Customer Target vs Achievement", "module", "Melliflous Branding", update_modified=False)
