# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Let Distributor & Van Manager read, edit, and create the distributor book.

No delete and no cancel. No new role, and no Company User Permission on
Administrator, System Manager, or AJ.
"""

import frappe


def execute():
	from melliflous_branding.company_records import ensure_floor_access

	ensure_floor_access()
	frappe.clear_cache()
