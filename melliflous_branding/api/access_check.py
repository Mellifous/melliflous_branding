# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Run Distributor 360 and Vans 360 as another user. Administrator or System Manager only."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.companies import FLOOR_DOCTYPES

_PAGES = (
	{
		"page": "Distributor 360",
		"doctype": "Distributor Profile",
		"method": "melliflous_branding.pipeline_records.distributor_pipeline",
	},
	{
		"page": "Vans 360",
		"doctype": "Van",
		"method": "melliflous_branding.van_records.vans_dashboard",
	},
)
_PTYPES = ("read", "create", "write", "delete", "cancel")


@frappe.whitelist()
def check_user_access(user) -> dict:
	"""Compare one person's 360 rows with the unfiltered counts. Restores the caller."""
	_require_checker()
	target = (user or "").strip()
	if not target or not frappe.db.exists("User", target):
		found = frappe.db.get_value("User", {"email": target}, "name") if target else ""
		target = found or target
	if not target or not frappe.db.exists("User", target):
		return {"user": user, "error": "User was not found.", "pages": []}
	previous = frappe.session.user
	pages = []
	try:
		for spec in _PAGES:
			pages.append(_page(spec, target))
	finally:
		frappe.set_user(previous)
	return {"user": target, "pages": pages, "customers": _customer_documents(target)}


def _require_checker() -> None:
	user = frappe.session.user
	if user == "Administrator":
		return
	if "System Manager" not in set(frappe.get_roles(user) or []):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _page(spec, user) -> dict:
	doctype = spec["doctype"]
	admin_rows = _count(doctype, ignore=True)
	exception = ""
	method_rows = None
	try:
		frappe.set_user(user)
		user_rows = _count(doctype, ignore=False)
		method_rows, exception = _call_method(spec["method"])
	except Exception as exc:
		user_rows = None
		exception = f"{type(exc).__name__}: {exc}"
	permissions = {}
	for name in FLOOR_DOCTYPES:
		if not frappe.db.exists("DocType", name):
			continue
		permissions[name] = {ptype: bool(frappe.has_permission(name, ptype, user=user)) for ptype in _PTYPES}
	return {
		"page": spec["page"],
		"doctype": doctype,
		"method": spec["method"],
		"user_rows": user_rows,
		"admin_rows": admin_rows,
		"same_as_admin": user_rows == admin_rows,
		"method_rows": method_rows,
		"exception": exception,
		"permissions": permissions,
	}


def _customer_documents(user) -> list:
	"""Doc-level read, write, and delete for customers in different home companies.

	The list query can pass while getdoc still refuses. One customer per home
	company is enough to see that.
	"""
	if not frappe.db.table_exists("Customer"):
		return []
	fields = ["name"]
	if frappe.db.has_column("Customer", "custom_company"):
		fields.append("custom_company")
	rows = frappe.get_all("Customer", fields=fields, limit_page_length=500, ignore_permissions=True) or []
	seen = set()
	sample = []
	for row in rows:
		home = (row.get("custom_company") or "").strip()
		if home in seen:
			continue
		seen.add(home)
		sample.append(row)
		if len(sample) >= 8:
			break
	checked = []
	for row in sample:
		name = row.get("name")
		checked.append(
			{
				"name": name,
				"company": row.get("custom_company") or "",
				"read": bool(frappe.has_permission("Customer", "read", doc=name, user=user)),
				"write": bool(frappe.has_permission("Customer", "write", doc=name, user=user)),
				"delete": bool(frappe.has_permission("Customer", "delete", doc=name, user=user)),
				"cancel": bool(frappe.has_permission("Customer", "cancel", doc=name, user=user)),
			}
		)
	return checked


def _count(doctype, ignore) -> int:
	if not frappe.db.table_exists(doctype):
		return 0
	if ignore:
		return len(frappe.get_all(doctype, pluck="name", limit=0) or [])
	return len(frappe.get_list(doctype, pluck="name", limit=0) or [])


def _call_method(method) -> tuple:
	try:
		if method.endswith("distributor_pipeline"):
			from melliflous_branding.pipeline_records import distributor_pipeline

			total = 0
			errors = []
			companies = frappe.get_all("Company", pluck="name", limit=0) or []
			if not companies:
				payload = distributor_pipeline()
				return int(payload.get("profile_count") or 0), ""
			for company in companies:
				try:
					payload = distributor_pipeline(company=company)
					total += int(payload.get("profile_count") or 0)
				except Exception as exc:
					errors.append(f"{company}: {type(exc).__name__}: {exc}")
			return total, "; ".join(errors)
		from melliflous_branding.van_records import vans_dashboard

		payload = vans_dashboard()
		return len(payload.get("vans") or []), ""
	except Exception as exc:
		return None, f"{type(exc).__name__}: {exc}"
