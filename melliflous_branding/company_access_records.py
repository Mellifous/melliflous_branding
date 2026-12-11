# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Company Access page. AJ ticks companies and the distributor edit role."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.companies import (
	COMPANY_ACCESS_PAGE,
	PROFILE_EDITOR_ROLE,
	access_grid,
	account_is_locked,
	clean,
	company_names,
	plan_permission_save,
	sees_all_companies,
	tick_action,
)


def ensure_company_access_link() -> None:
	"""One sidebar link. Safe to run again."""
	if not frappe.db.table_exists("Sidebar Item") or not frappe.db.exists("Sidebar", "Melliflous Branding"):
		return
	if frappe.db.exists("Sidebar Item", {"parent": "Melliflous Branding", "link_to": COMPANY_ACCESS_PAGE}):
		return
	doc = frappe.get_doc("Sidebar", "Melliflous Branding")
	doc.append(
		"items",
		{
			"type": "Link",
			"label": "Company Access",
			"link_type": "Page",
			"link_to": COMPANY_ACCESS_PAGE,
			"icon": "shield",
		},
	)
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)


@frappe.whitelist()
def company_access():
	"""Users, companies, and the ticks AJ has already saved."""
	_require_admin()
	return _grid()


@frappe.whitelist()
def save_company_access(ticks=None):
	"""One Save. Each ticked company becomes a User Permission. The first is the default.

	System Manager and Administrator are skipped. A person left with no tick
	loses every Company permission and starts from none.
	"""
	_require_admin()
	wanted = _parse_ticks(ticks)
	current = _grid()
	companies = current["companies"]
	by_user = {row["user"]: row for row in current["rows"]}
	for user, chosen in wanted.items():
		row = by_user.get(user)
		if not row or row.get("locked"):
			continue
		_refuse_locked(user)
		held = [company for company, on in (row.get("ticks") or {}).items() if on]
		_apply_plan(user, plan_permission_save(companies, held, chosen, locked=False))
	return _grid()


@frappe.whitelist()
def set_company_access(user, company, allow=1):
	"""Tick creates a Company user permission. Untick deletes it."""
	_require_admin()
	user = clean(user)
	company = clean(company)
	if not user or not company:
		frappe.throw(_("Pick a user and a company."))
	_refuse_locked(user)
	if not frappe.db.exists("User", user) or not frappe.db.exists("Company", company):
		frappe.throw(_("That user or company is not on this site."))
	already = _permission_names(user, company)
	action = tick_action(False, bool(already), _flag(allow))
	if action == "create":
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Company",
				"for_value": company,
				"apply_to_all_doctypes": 1,
				"is_default": 0,
			}
		).insert(ignore_permissions=True)
	elif action == "delete":
		for name in already:
			frappe.delete_doc("User Permission", name, ignore_permissions=True, force=1)
		if (frappe.defaults.get_defaults(user) or {}).get("company") == company:
			frappe.defaults.set_user_default("company", "", user)
	return _grid()


@frappe.whitelist()
def set_company_default(user, company=None):
	"""Mark one ticked company as that user's default. Blank clears it."""
	_require_admin()
	user = clean(user)
	company = clean(company)
	_refuse_locked(user)
	rows = _company_permissions(user)
	if company and company not in {clean(row.for_value) for row in rows}:
		frappe.throw(_("Tick the company before making it the default."))
	for row in rows:
		frappe.db.set_value(
			"User Permission",
			row.name,
			"is_default",
			1 if company and clean(row.for_value) == company else 0,
			update_modified=False,
		)
	if frappe.db.exists("User", user):
		frappe.defaults.set_user_default("company", company, user)
	return _grid()


@frappe.whitelist()
def set_distributor_editor(user, allow=1):
	"""Add or remove Distributor Editor. Locked accounts are left alone."""
	_require_admin()
	user = clean(user)
	_refuse_locked(user)
	if not frappe.db.exists("User", user) or not frappe.db.exists("Role", PROFILE_EDITOR_ROLE):
		frappe.throw(_("That user is not on this site."))
	doc = frappe.get_doc("User", user)
	has_role = PROFILE_EDITOR_ROLE in set(frappe.get_roles(user))
	action = tick_action(False, has_role, _flag(allow))
	if action == "create":
		doc.add_roles(PROFILE_EDITOR_ROLE)
	elif action == "delete":
		doc.remove_roles(PROFILE_EDITOR_ROLE)
	return _grid()


def hide_company_access_link(bootinfo, user) -> None:
	"""Drop the sidebar link unless this person may open the page."""
	email = frappe.db.get_value("User", user, "email") if user else ""
	try:
		roles = frappe.get_roles(user) if user else []
	except Exception:
		roles = []
	if sees_all_companies(user, email, roles):
		return
	sidebars = getattr(bootinfo, "module_sidebars", None)
	if not isinstance(sidebars, dict):
		return
	for sidebar in sidebars.values():
		if isinstance(sidebar, dict) and isinstance(sidebar.get("items"), list):
			from melliflous_branding.companies import without_company_access

			sidebar["items"] = without_company_access(sidebar["items"], False)


def _require_admin() -> str:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in."), frappe.PermissionError)
	email = frappe.db.get_value("User", user, "email") or ""
	roles = frappe.get_roles(user) or []
	if not sees_all_companies(user, email, roles):
		frappe.throw(_("You cannot open Company Access."), frappe.PermissionError)
	return user


def _refuse_locked(user) -> None:
	email = frappe.db.get_value("User", user, "email") or ""
	roles = frappe.get_roles(user) or []
	if account_is_locked(user, email, roles):
		frappe.throw(_("This person already sees every company."), frappe.PermissionError)


def _grid() -> dict:
	users = []
	if frappe.db.table_exists("User"):
		users = frappe.get_all(
			"User",
			filters={"enabled": 1, "user_type": "System User"},
			fields=["name", "full_name", "email"],
			limit=0,
		)
	names = [row.name for row in users]
	roles = {name: [] for name in names}
	if names and frappe.db.table_exists("Has Role"):
		for row in frappe.get_all(
			"Has Role",
			filters={"parent": ["in", names], "parenttype": "User"},
			fields=["parent", "role"],
			limit=0,
			ignore_permissions=True,
		):
			roles.setdefault(row.parent, []).append(row.role)
	companies = []
	if frappe.db.table_exists("Company"):
		companies = frappe.get_all("Company", pluck="name", order_by="name asc", limit=0)
	permissions = []
	if frappe.db.table_exists("User Permission"):
		permissions = frappe.get_all(
			"User Permission",
			filters={"allow": "Company"},
			fields=["user", "for_value", "is_default"],
			limit=0,
			ignore_permissions=True,
		)
	grid = access_grid(
		[{"name": row.name, "full_name": row.full_name, "email": row.email, "roles": roles.get(row.name, [])} for row in users],
		companies,
		permissions,
	)
	return grid


def _permission_names(user, company) -> list:
	if not frappe.db.table_exists("User Permission"):
		return []
	return frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company", "for_value": company},
		pluck="name",
		limit=0,
		ignore_permissions=True,
	)


def _company_permissions(user):
	if not frappe.db.table_exists("User Permission"):
		return []
	return frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["name", "for_value", "is_default"],
		limit=0,
		ignore_permissions=True,
	)


def _flag(value) -> bool:
	return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _parse_ticks(ticks) -> dict:
	data = frappe.parse_json(ticks) if isinstance(ticks, str) else ticks
	found = {}
	if isinstance(data, dict):
		pairs = data.items()
	elif isinstance(data, list):
		pairs = []
		for row in data:
			if isinstance(row, dict):
				pairs.append((row.get("user"), row.get("companies") or row.get("ticks")))
	else:
		return found
	for user, companies in pairs:
		name = clean(user)
		if not name:
			continue
		if isinstance(companies, dict):
			companies = [company for company, on in companies.items() if _flag(on)]
		found[name] = company_names(companies)
	return found


def _apply_plan(user, plan) -> None:
	if plan.get("refused"):
		return
	for company in plan["deletes"]:
		for name in _permission_names(user, company):
			frappe.delete_doc("User Permission", name, ignore_permissions=True, force=1)
	existing = {clean(row.for_value) for row in _company_permissions(user)}
	for spec in plan["creates"]:
		if spec["company"] in existing:
			continue
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Company",
				"for_value": spec["company"],
				"apply_to_all_doctypes": 1,
				"is_default": spec["is_default"],
			}
		).insert(ignore_permissions=True)
	default = plan["default"]
	for row in _company_permissions(user):
		frappe.db.set_value(
			"User Permission",
			row.name,
			"is_default",
			1 if clean(row.for_value) == default else 0,
			update_modified=False,
		)
		frappe.db.set_value("User Permission", row.name, "apply_to_all_doctypes", 1, update_modified=False)
	if frappe.db.exists("User", user):
		frappe.defaults.set_user_default("company", default or "", user)
