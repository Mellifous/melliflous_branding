# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Create the Distributor Editor role before DocType sync. Nobody is given the role."""

import frappe


def execute():
	if frappe.db.exists("Role", "Distributor Editor"):
		return
	frappe.get_doc(
		{"doctype": "Role", "role_name": "Distributor Editor", "desk_access": 1}
	).insert(ignore_permissions=True)
