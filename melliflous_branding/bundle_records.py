# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Apply an access bundle: cards, managed roles, companies, and distributors.

System Manager is never added or removed. AJ, Administrator, and anyone who
already sees every company are refused. Company ticks use the same User
Permission rows as Company Access.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from melliflous_branding.bundles import (
	BUNDLES,
	DEFAULT_BUNDLE,
	DEFAULT_SCOPE,
	EDIT,
	MANAGED_ROLES,
	BundleError,
	bundle_plan,
	company_changes,
	role_changes,
)
from melliflous_branding.card_access import CARD_KEYS
from melliflous_branding.card_access_records import _require_owner, _stored, _write_card
from melliflous_branding.companies import account_is_locked, clean


def bundle_payload() -> dict:
	"""What the Access page needs to draw one row per person."""
	return {
		"bundle_choices": list(BUNDLES),
		"people_access": _people(),
		"companies": _company_names(),
		"distributors": _distributor_choices(),
	}


@frappe.whitelist()
def save_access_bundle(user, bundle, sales_level=EDIT, companies=None, distributor_scope=DEFAULT_SCOPE, distributors=None) -> dict:
	actor = _require_owner()
	user = clean(user)
	if not user or not frappe.db.exists("User", user):
		frappe.throw(_("Pick a person."))
	email = frappe.db.get_value("User", user, "email") or ""
	roles = frappe.get_roles(user) or []
	if account_is_locked(user, email, roles):
		frappe.throw(_("This account is not changed from Access."))
	try:
		plan = bundle_plan(bundle, sales_level, _names(companies), distributor_scope, _names(distributors))
	except BundleError as exc:
		frappe.throw(_(str(exc)))
	_known_companies(plan["companies"])
	_known_distributors(plan["distributors"])
	_apply_roles(user, roles, plan["roles"])
	_apply_companies(user, plan["companies"])
	_apply_cards(user, plan["levels"])
	_save_bundle(user, plan)
	_log(actor, user, plan)
	return {"user": user, "bundle": plan["bundle"]}


def assigned_distributors(user) -> list | None:
	"""None when this person is not limited to a named list. A list may be empty."""
	user = clean(user)
	if not user or not frappe.db.table_exists("Access Bundle"):
		return None
	name = user if frappe.db.exists("Access Bundle", user) else frappe.db.get_value("Access Bundle", {"user": user}, "name")
	if not name:
		return None
	scope = frappe.db.get_value("Access Bundle", name, "distributor_scope") or DEFAULT_SCOPE
	if clean(scope) != "Specific":
		return None
	if not frappe.db.table_exists("Access Bundle Distributor"):
		return []
	rows = frappe.get_all("Access Bundle Distributor", filters={"parent": name}, fields=["distributor"], limit=0)
	found = []
	for row in rows or []:
		text = clean(row.get("distributor"))
		if text and text not in found:
			found.append(text)
	return found


def distributor_limit_sql(names) -> str:
	if names is None:
		return ""
	if not names:
		return "1=0"
	quoted = ", ".join(frappe.db.escape(name) for name in names)
	return f"`tabDistributor Profile`.name in ({quoted})"


def _people() -> list:
	if not frappe.db.table_exists("User"):
		return []
	rows = frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Guest", "Administrator"]]},
		fields=["name", "full_name", "email"],
		order_by="full_name asc",
		limit=200,
	)
	saved = _saved_bundles()
	found = []
	for row in rows or []:
		user = row.get("name")
		email = row.get("email") or ""
		roles = []
		try:
			roles = frappe.get_roles(user) or []
		except Exception:
			roles = []
		if account_is_locked(user, email, roles):
			continue
		record = saved.get(user) or {}
		found.append(
			{
				"user": user,
				"label": row.get("full_name") or user,
				"bundle": record.get("bundle") or DEFAULT_BUNDLE,
				"saved": bool(record),
				"sales_level": record.get("sales_level") or EDIT,
				"scope": record.get("scope") or DEFAULT_SCOPE,
				"companies": _companies_for(user),
				"distributors": record.get("distributors") or [],
			}
		)
	return found


def _saved_bundles() -> dict:
	if not frappe.db.table_exists("Access Bundle"):
		return {}
	rows = frappe.get_all(
		"Access Bundle",
		fields=["name", "user", "bundle", "sales_level", "distributor_scope"],
		limit=0,
	)
	children = {}
	if frappe.db.table_exists("Access Bundle Distributor"):
		for row in frappe.get_all("Access Bundle Distributor", fields=["parent", "distributor"], limit=0) or []:
			children.setdefault(row.get("parent"), []).append(row.get("distributor"))
	found = {}
	for row in rows or []:
		user = row.get("user") or row.get("name")
		found[user] = {
			"bundle": row.get("bundle") or DEFAULT_BUNDLE,
			"sales_level": row.get("sales_level") or EDIT,
			"scope": row.get("distributor_scope") or DEFAULT_SCOPE,
			"distributors": [clean(name) for name in children.get(row.get("name")) or [] if clean(name)],
		}
	return found


def _companies_for(user) -> list:
	if not frappe.db.table_exists("User Permission"):
		return []
	rows = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["for_value"],
		limit=0,
	)
	return [clean(row.get("for_value")) for row in rows or [] if clean(row.get("for_value"))]


def _company_names() -> list:
	if not frappe.db.table_exists("Company"):
		return []
	return frappe.get_all("Company", pluck="name", order_by="name asc", limit=0) or []


def _distributor_choices() -> list:
	if not frappe.db.table_exists("Distributor Profile"):
		return []
	rows = frappe.get_all(
		"Distributor Profile",
		fields=["name", "customer_name", "company"],
		order_by="customer_name asc",
		limit=500,
	)
	return [
		{
			"name": row.get("name"),
			"label": row.get("customer_name") or row.get("name"),
			"company": row.get("company") or "",
		}
		for row in rows or []
	]


def _apply_roles(user, current, wanted) -> None:
	add, remove = role_changes(current, wanted)
	add = [role for role in add if role in MANAGED_ROLES and role != "System Manager" and frappe.db.exists("Role", role)]
	remove = [role for role in remove if role in MANAGED_ROLES and role != "System Manager"]
	if not add and not remove:
		return
	doc = frappe.get_doc("User", user)
	if add:
		doc.add_roles(*add)
	if remove:
		doc.remove_roles(*remove)


def _apply_companies(user, wanted) -> None:
	current_rows = []
	if frappe.db.table_exists("User Permission"):
		current_rows = frappe.get_all(
			"User Permission",
			filters={"user": user, "allow": "Company"},
			fields=["name", "for_value"],
			limit=0,
		) or []
	current = [clean(row.get("for_value")) for row in current_rows]
	add, remove = company_changes(current, wanted)
	for company in add:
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
	remove_set = set(remove)
	for row in current_rows:
		if clean(row.get("for_value")) in remove_set:
			frappe.delete_doc("User Permission", row.get("name"), ignore_permissions=True, force=1)


def _apply_cards(user, levels) -> None:
	rules, people = _stored()
	for key in CARD_KEYS:
		grants = dict(people.get(key) or {})
		grants[user] = levels.get(key) or ""
		_write_card(key, rules[key].get("Manager") or "", rules[key].get("Employee") or "", grants)


def _save_bundle(user, plan) -> None:
	if frappe.db.exists("Access Bundle", user):
		doc = frappe.get_doc("Access Bundle", user)
	else:
		doc = frappe.get_doc({"doctype": "Access Bundle", "user": user})
	doc.bundle = plan["bundle"]
	doc.sales_level = plan["sales_level"]
	doc.distributor_scope = plan["scope"]
	doc.distributors = []
	for name in plan["distributors"] or []:
		doc.append("distributors", {"distributor": name})
	doc.save(ignore_permissions=True)


def _log(actor, user, plan) -> None:
	if not frappe.db.table_exists("Card Access Log"):
		return
	names = "all in their companies" if plan["distributors"] is None else ", ".join(plan["distributors"]) or "none"
	detail = "{0}: {1}. Companies {2}. Distributors {3}.".format(
		user,
		plan["bundle"],
		", ".join(plan["companies"]) or "none",
		names,
	)
	frappe.get_doc(
		{
			"doctype": "Card Access Log",
			"card": "bundle",
			"actor": actor,
			"detail": detail[:1000],
			"happened": now_datetime(),
		}
	).insert(ignore_permissions=True)


def _known_companies(names) -> None:
	for name in names or []:
		if not frappe.db.exists("Company", name):
			frappe.throw(_("That company is not on this site."))


def _known_distributors(names) -> None:
	if names is None:
		return
	for name in names:
		if not frappe.db.exists("Distributor Profile", name):
			frappe.throw(_("That distributor is not on this site."))


def _names(raw) -> list:
	if isinstance(raw, str) and raw.strip():
		try:
			raw = json.loads(raw)
		except json.JSONDecodeError:
			raw = [part.strip() for part in raw.split(",") if part.strip()]
	if isinstance(raw, str):
		raw = [raw] if raw.strip() else []
	return [clean(name) for name in raw or [] if clean(name)]
