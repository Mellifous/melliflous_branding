# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hide the seven starter van codes once. A later unhide is left alone."""

import frappe

from melliflous_branding.vans import STARTER_VAN_CODES, starter_hide_plan


def execute():
	if not frappe.db.table_exists("Van"):
		return
	if not frappe.db.has_column("Van", "hidden") or not frappe.db.has_column("Van", "starter_retired"):
		return
	for code in sorted(STARTER_VAN_CODES):
		if not frappe.db.exists("Van", code):
			continue
		row = frappe.db.get_value("Van", code, ["hidden", "starter_retired"], as_dict=True) or {}
		plan = starter_hide_plan(code, row.get("hidden"), row.get("starter_retired"))
		if not plan:
			continue
		frappe.db.set_value("Van", code, plan, update_modified=False)
