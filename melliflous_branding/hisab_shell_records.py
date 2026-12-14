# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Sidebar for the signed-in user, plus list columns and plain field hints."""

from __future__ import annotations

import json

from melliflous_branding.form_simplify import (
	COLLAPSE_LABELS,
	KEEP_OPEN,
	hints_by_doctype,
	list_columns,
	sections_to_collapse,
)
from melliflous_branding.hisab_nav import DOCTYPES, PAGES, REPORTS, build_sidebar


def ensure_hisab_shell() -> None:
	"""List columns, helper text, and collapsible sections. Does not change vouchers."""
	_ensure_lists()
	_ensure_hints()
	_ensure_collapsed()


def sidebar():
	"""Links this user may open. Missing reports stay out of the menu."""
	import frappe

	from melliflous_branding.access import is_system_manager, require_desk_user

	require_desk_user()
	return build_sidebar(
		can_read=_can_read,
		reports=_allowed_reports(),
		doctypes=_present("DocType", DOCTYPES),
		pages=_allowed_pages(),
		is_admin=is_system_manager() or frappe.session.user == "Administrator",
	)


def form_hints():
	import frappe

	from melliflous_branding.access import require_desk_user

	require_desk_user()
	return hints_by_doctype()


def _can_read(doctype) -> bool:
	import frappe

	try:
		return bool(frappe.has_permission(doctype, "read"))
	except Exception:
		return False


def _present(doctype, names) -> set[str]:
	import frappe

	if not frappe.db.exists("DocType", doctype):
		return set()
	return set(frappe.get_all(doctype, filters={"name": ["in", list(names)]}, pluck="name"))


def _allowed_pages() -> set[str]:
	import frappe

	found = _present("Page", PAGES)
	roles = set(frappe.get_roles())
	if "System Manager" in roles or frappe.session.user == "Administrator":
		return found
	if not found or not frappe.db.table_exists("Has Role"):
		return found
	rows = frappe.get_all(
		"Has Role",
		filters={"parent": ["in", list(found)], "parenttype": "Page"},
		fields=["parent", "role"],
	)
	needed: dict[str, set] = {}
	for row in rows:
		needed.setdefault(row.parent, set()).add(row.role)
	return {name for name in found if not needed.get(name) or needed[name].intersection(roles)}


def _allowed_reports() -> set[str]:
	import frappe

	found = _present("Report", REPORTS)
	visible = set()
	for name in found:
		try:
			if frappe.has_permission("Report", "read", name):
				visible.add(name)
		except Exception:
			continue
	return visible


def _ensure_lists() -> None:
	import frappe

	if not frappe.db.exists("DocType", "List View Settings"):
		return
	for doctype, columns in _live_columns():
		payload = json.dumps([{"fieldname": field, "label": label} for field, label in columns])
		if frappe.db.exists("List View Settings", doctype):
			frappe.db.set_value("List View Settings", doctype, "fields", payload, update_modified=False)
			continue
		doc = frappe.new_doc("List View Settings")
		doc.name = doctype
		doc.fields = payload
		doc.insert(ignore_permissions=True)


def _live_columns():
	import frappe

	for doctype in (
		"Sales Invoice",
		"Purchase Invoice",
		"Payment Entry",
		"Customer",
		"Supplier",
		"Item",
		"Journal Entry",
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		names = [field.fieldname for field in frappe.get_meta(doctype).fields]
		columns = list_columns(doctype, names)
		if columns:
			yield doctype, columns


def _ensure_hints() -> None:
	import frappe
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	if not frappe.db.exists("DocType", "Property Setter"):
		return
	for doctype, rows in hints_by_doctype().items():
		if not frappe.db.exists("DocType", doctype):
			continue
		meta = frappe.get_meta(doctype)
		for row in rows:
			if not meta.has_field(row["fieldname"]):
				continue
			make_property_setter(doctype, row["fieldname"], "description", row["description"], "Text")


try:
	import frappe as _frappe

	sidebar = _frappe.whitelist()(sidebar)
	form_hints = _frappe.whitelist()(form_hints)
except ImportError:
	pass


def _ensure_collapsed() -> None:
	import frappe
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	if not frappe.db.exists("DocType", "Property Setter"):
		return
	for doctype, labels in COLLAPSE_LABELS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		fields = [
			{"fieldname": field.fieldname, "fieldtype": field.fieldtype, "label": field.label}
			for field in frappe.get_meta(doctype).fields
		]
		for fieldname in sections_to_collapse(fields, labels, KEEP_OPEN):
			make_property_setter(doctype, fieldname, "collapsible", "1", "Check")
