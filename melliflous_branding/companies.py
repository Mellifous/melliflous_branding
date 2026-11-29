# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Which company a person may see. No Frappe import.

Administrator, System Manager, and AJ see every company. Everyone else sees
only the companies named on their User Permission rows. No row means no
company data. A customer is shared only when an extra company is listed on
that customer.
"""

from __future__ import annotations

from melliflous_branding.activity import sees_everyone

PROFILE_EDITOR_ROLE = "Distributor Editor"
COMPANY_FIELDS = {
	"Sales Invoice": "company",
	"Sales Order": "company",
	"Quotation": "company",
	"Payment Entry": "company",
	"Customer": "custom_company",
	"Distributor Profile": "company",
	"Distributor Visit": "company",
	"Distributor Stock Statement": "company",
	"Distributor Complaint": "company",
	"Van": "company",
	"Van Daily Report": "company",
	"Cash Transfer": "company",
	"Van Beat": "company",
}


def clean(value) -> str:
	return " ".join(str(value or "").split())


def sees_all_companies(user, email, roles) -> bool:
	"""Administrator, System Manager, and AJ. A company User Permission does not narrow them."""
	return sees_everyone(user, email, roles)


def can_edit_distributor_profile(user, email, roles) -> bool:
	"""AJ, and anyone he later gives the Distributor Editor role."""
	if sees_all_companies(user, email, roles):
		return True
	return PROFILE_EDITOR_ROLE in {clean(role) for role in roles or []}


def company_names(rows) -> list:
	"""Distinct company names from User Permission rows, in first-seen order."""
	seen = []
	for row in rows or []:
		if isinstance(row, dict):
			name = clean(row.get("for_value") or row.get("company"))
		else:
			name = clean(row)
		if name and name not in seen:
			seen.append(name)
	return seen


def company_allowed(company, companies, sees_all) -> bool:
	if sees_all:
		return True
	wanted = clean(company)
	if not wanted:
		return False
	return wanted in set(company_names(companies))


def customer_visible(home, shared, companies, sees_all) -> bool:
	"""Home company, or a company AJ added under Also visible to."""
	if sees_all:
		return True
	allowed = set(company_names(companies))
	if not allowed:
		return False
	if clean(home) in allowed:
		return True
	for row in shared or []:
		name = clean(row.get("company") if isinstance(row, dict) else row)
		if name in allowed:
			return True
	return False


def choose_customer_company(invoice_companies, profile_companies) -> str:
	"""The one company every invoice and profile agrees on. Blank when they differ or are missing."""
	found = company_names(list(invoice_companies or []) + list(profile_companies or []))
	if len(found) == 1:
		return found[0]
	return ""


def plan_customer_companies(rows) -> dict:
	"""Who gets a home company, and who stays blank.

	A customer already filled in is left alone. One agreed company is filled in.
	Several companies, or none, stay blank so AJ can decide.
	"""
	assigned = {}
	ambiguous = []
	unset = []
	already = []
	for row in rows or []:
		name = clean(row.get("name") or row.get("customer"))
		if not name:
			continue
		current = clean(row.get("current"))
		if current:
			already.append(name)
			continue
		found = company_names(list(row.get("invoice_companies") or []) + list(row.get("profile_companies") or []))
		chosen = choose_customer_company(row.get("invoice_companies"), row.get("profile_companies"))
		if chosen:
			assigned[name] = chosen
		elif found:
			ambiguous.append({"customer": name, "companies": found})
		else:
			unset.append(name)
	return {"set": assigned, "ambiguous": ambiguous, "unset": unset, "already": already}


def get_permitted_companies() -> list[str]:
	"""Companies this user may switch to. No User Permission means none, except AJ."""
	import frappe

	from melliflous_branding.branding import companies_for_user

	user = getattr(frappe.session, "user", None)
	if not user or user == "Guest":
		return []
	if not frappe.db.exists("DocType", "Company"):
		return []
	email = frappe.db.get_value("User", user, "email") or ""
	roles = frappe.get_roles(user) or []
	unrestricted = sees_all_companies(user, email, roles)
	if unrestricted:
		readable = frappe.get_all("Company", pluck="name", order_by="name asc", limit=0)
		return companies_for_user([], list(readable or []), unrestricted=True)

	from frappe.core.doctype.user_permission.user_permission import get_user_permissions

	permission_names = []
	for row in get_user_permissions().get("Company") or []:
		docname = row.get("doc") if isinstance(row, dict) else None
		if docname:
			permission_names.append(docname)
	readable = frappe.get_list("Company", pluck="name", order_by="name asc", limit=0)
	names = companies_for_user(permission_names, list(readable or []))
	if permission_names and not readable and names:
		existing = set(
			frappe.get_all(
				"Company",
				filters={"name": ["in", names]},
				pluck="name",
				limit=0,
			)
		)
		names = [name for name in names if name in existing]
	return names


def active_flag(value, default=1) -> int:
	if value in (None, ""):
		return 1 if default else 0
	text = clean(value).casefold()
	if text in {"inactive", "0", "no", "off"}:
		return 0
	if text in {"active", "1", "yes", "on"}:
		return 1
	try:
		return 1 if int(value) else 0
	except (TypeError, ValueError):
		return 1 if default else 0
