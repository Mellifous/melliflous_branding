# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Desk methods on melliflous_branding.api.

This directory is a package, so it is what `import melliflous_branding.api`
loads. A sibling api.py is never reached, and the navbar call
melliflous_branding.api.set_desk_context failed with "has no attribute".
"""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.branding import desk_company_allowed, display_title
from melliflous_branding.companies import get_permitted_companies


@frappe.whitelist(methods=["POST"])
def set_default_company(company: str) -> dict:
	"""Store `company` as this user's default company.

	The allowed names are the same list the navbar was given at boot, including
	every company for Distributor & Van Manager. A company that is not on that
	list is refused.
	"""
	company = (company or "").strip()
	allowed = get_permitted_companies()
	if not desk_company_allowed(company, allowed):
		frappe.throw(
			_("You cannot use company {0}").format(company or _("none")),
			frappe.PermissionError,
		)

	frappe.defaults.set_user_default("company", company)
	# The desk boot cache copies user defaults. Drop it so the next full load
	# reads the value just saved. The open page updates its own boot in the browser.
	frappe.cache.hdel("bootinfo", frappe.session.user)
	return {"company": company, "title": display_title(company)}


@frappe.whitelist(methods=["POST"])
def set_desk_context(company: str, division: str | None = None) -> dict:
	"""Store this user's company and a division of that company. The desk reloads afterwards."""
	from melliflous_branding.division_records import resolve_division

	saved = set_default_company(company)
	try:
		chosen = resolve_division(saved["company"], division)
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not store the division")
		chosen = ""
	frappe.defaults.set_user_default("division", chosen or "")
	frappe.cache.hdel("bootinfo", frappe.session.user)
	return {"company": saved["company"], "division": chosen or None, "title": saved["title"]}
