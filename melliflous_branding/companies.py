# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Which company a person may see. No Frappe import.

Administrator, System Manager, and AJ see every company. Everyone else sees
only the companies named on their User Permission rows. No row means no
company data. A customer, item, or supplier is shared only when an extra
company is listed on that record. A blank home company stays with the admins.
"""

from __future__ import annotations

from melliflous_branding.activity import OWNER_EMAIL, sees_everyone

PROFILE_EDITOR_ROLE = "Distributor Editor"
PRITI_EMAIL = "priti@skgourmetspices.com"
# One desk role for Anu and Priti. It is not System Manager and not HR Manager.
FLOOR_ROLE = "Distributor & Van Manager"
FLOOR_EMAILS = (
	"anukumari@skgourmetspices.com",
	"priti@skgourmetspices.com",
)
FLOOR_DOCTYPES = (
	"Customer",
	"Customer Primary Target",
	"Distributor Profile",
	"Distributor KYC",
	"Distributor Visit",
	"Distributor Visit Stock",
	"Distributor Stock Statement",
	"Distributor Stock Statement Item",
	"Distributor Complaint",
	"Distributor Complaint Attachment",
	"Distributor Benefit",
	"Van",
	"Van Cover",
	"Van Daily Report",
	"Van Daily Report Item",
	"Van Beat",
	"Beat Retailer",
	"Cash Transfer",
	"Field Task",
	"Payment Follow-up",
	"Trade Scheme",
	"Scheme Claim",
)
FLOOR_REPORTS = ("Distributor Follow-up", "Van Register")
FLOOR_PAGES = ("distributor-360", "vans-360")
FLOOR_CARDS = ("distributor", "vans")
COMPANY_ACCESS_PAGE = "company-access"
COMPANY_FIELDS = {
	"Sales Invoice": "company",
	"Sales Order": "company",
	"Quotation": "company",
	"Payment Entry": "company",
	"Customer": "custom_company",
	"Item": "custom_company",
	"Supplier": "custom_company",
	"Distributor Profile": "company",
	"Distributor Visit": "company",
	"Distributor Stock Statement": "company",
	"Distributor Complaint": "company",
	"Van": "company",
	"Van Daily Report": "company",
	"Cash Transfer": "company",
	"Van Beat": "company",
}
# Home company plus the child table of extra companies. The same pair on each.
SHARE_CHILDREN = {
	"Customer": "Customer Company",
	"Item": "Item Company",
	"Supplier": "Supplier Company",
}


def clean(value) -> str:
	return " ".join(str(value or "").split())


def has_floor_role(roles) -> bool:
	"""The two 360 managers. Their book is not cut by owner, salesman, or company."""
	return FLOOR_ROLE in {clean(role) for role in roles or []}


FLOOR_DOC_DENY = frozenset({"delete", "cancel"})


def floor_customer_permission(roles, ptype="read", sees_all=False):
	"""How a 360 manager may touch a Customer document. None means use the company rule.

	The list query already skips the company filter for this role. Opening the
	form asks again, per document. With no Company User Permission, that second
	check used to refuse every customer. Delete and cancel stay off. A System
	Manager is left to the normal rules.
	"""
	if sees_all or not has_floor_role(roles):
		return None
	if clean(ptype or "read").casefold() in FLOOR_DOC_DENY:
		return False
	return True


def skips_company_filter(roles, doctype, sees_all=False) -> bool:
	"""Administrator, System Manager, AJ, and the 360 managers are not company-filtered.

	Distributor & Van Manager has no Company User Permission, on purpose, so she
	can switch company. That must not turn the Customer search into an empty list.
	"""
	if sees_all:
		return True
	return has_floor_role(roles) and clean(doctype) in FLOOR_DOCTYPES


def sees_all_companies(user, email, roles) -> bool:
	"""Administrator, System Manager, and AJ. A company User Permission does not narrow them."""
	return sees_everyone(user, email, roles)


def can_edit_distributor_profile(user, email, roles) -> bool:
	"""AJ, and users with Distributor Editor. A System Manager is not enough."""
	if clean(user) == "Administrator":
		return True
	blob = f"{clean(user)} {clean(email)}".casefold()
	if OWNER_EMAIL.casefold() in blob:
		return True
	held = {clean(role) for role in roles or []}
	return PROFILE_EDITOR_ROLE in held or FLOOR_ROLE in held


def account_is_locked(name, email, roles) -> bool:
	"""Administrator, System Manager, and AJ are not given a company User Permission."""
	return sees_all_companies(name, email, roles)


def tick_action(locked, already, want) -> str:
	"""create, delete, keep, or refuse. A locked account is never given a permission."""
	if locked:
		return "refuse"
	if want and not already:
		return "create"
	if already and not want:
		return "delete"
	return "keep"


def access_grid(users, companies, permissions) -> dict:
	"""Rows for the Company Access page, plus the people who will see nothing."""
	companies = company_names(companies)
	held = {}
	defaults = {}
	for row in permissions or []:
		user = clean(row.get("user"))
		company = clean(row.get("for_value") or row.get("company"))
		if not user or not company:
			continue
		held.setdefault(user, set()).add(company)
		if row.get("is_default") in (1, True, "1"):
			defaults[user] = company
	rows = []
	missing = []
	for user in users or []:
		name = clean(user.get("name"))
		if not name:
			continue
		label = clean(user.get("full_name")) or clean(user.get("email")) or name
		locked = account_is_locked(name, user.get("email"), user.get("roles"))
		edit = PROFILE_EDITOR_ROLE in {clean(role) for role in user.get("roles") or []}
		if locked:
			rows.append(
				{
					"user": name,
					"label": label,
					"email": clean(user.get("email")),
					"locked": True,
					"ticks": {},
					"default": "",
					"edit_distributors": False,
					"note": access_note(True, {}),
				}
			)
			continue
		ticks = {company: company in held.get(name, set()) for company in companies}
		chosen = defaults.get(name, "")
		if chosen not in ticks or not ticks.get(chosen):
			chosen = ""
		if not any(ticks.values()):
			missing.append(label)
		rows.append(
			{
				"user": name,
				"label": label,
				"email": clean(user.get("email")),
				"locked": False,
				"ticks": ticks,
				"default": chosen,
				"edit_distributors": edit,
				"note": access_note(False, ticks),
			}
		)
	rows.sort(key=lambda row: (row["locked"], row["label"].casefold()))
	return {"companies": companies, "rows": rows, "missing": missing}


def without_company_access(items, visible) -> list:
	"""Hide the one sidebar link from everyone except AJ."""
	if visible:
		return list(items or [])
	kept = []
	for item in items or []:
		if isinstance(item, dict) and clean(item.get("link_to")) == COMPANY_ACCESS_PAGE:
			continue
		kept.append(item)
	return kept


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


def company_in_sql(companies, sees_all, alias="") -> str:
	"""AND fragment for invoice totals. Empty when the person sees every company."""
	column = f"{alias}.company" if alias else "company"
	if sees_all:
		return ""
	names = company_names(companies)
	if not names:
		return " and 1=0"
	quoted = ", ".join("'" + name.replace("'", "''") + "'" for name in names)
	return f" and {column} in ({quoted})"


def company_allowed(company, companies, sees_all) -> bool:
	if sees_all:
		return True
	wanted = clean(company)
	if not wanted:
		return False
	return wanted in set(company_names(companies))


def access_note(locked, ticks) -> str:
	"""One line under a Company Access row."""
	if locked:
		return "All companies"
	if not any((ticks or {}).values()):
		return "No company yet. This person will see nothing until a company is ticked."
	return "Sees only the ticked companies. The first ticked company is the default."


def plan_permission_save(companies, held, wanted, locked=False) -> dict:
	"""What one Save does for one person.

	The first ticked company, in column order, is the default. A locked account
	is never given a Company User Permission. A company that is not a column is
	ignored. Unticking deletes. A new user with no ticks stays with none.
	"""
	columns = company_names(companies)
	have = company_names(held)
	if locked:
		return {"creates": [], "deletes": [], "kept": [], "default": "", "refused": True}
	chosen = [name for name in columns if name in set(company_names(wanted))]
	chosen_set = set(chosen)
	have_set = set(have)
	default = chosen[0] if chosen else ""
	return {
		"creates": [
			{"company": name, "is_default": 1 if name == default else 0, "apply_to_all_doctypes": 1}
			for name in chosen
			if name not in have_set
		],
		"deletes": [name for name in have if name not in chosen_set],
		"kept": [name for name in chosen if name in have_set],
		"default": default,
		"refused": False,
	}


def plan_blank_companies(rows, company) -> dict:
	"""Fill a blank home company. A company already set is left alone.

	`company` is the MIMT company name. When it is blank, nothing is filled in.
	"""
	company = clean(company)
	assigned = {}
	already = []
	skipped = []
	for row in rows or []:
		if isinstance(row, dict):
			name = clean(row.get("name"))
			current = clean(row.get("current"))
		else:
			name = clean(row)
			current = ""
		if not name:
			continue
		if current:
			already.append(name)
			continue
		if not company:
			skipped.append(name)
			continue
		assigned[name] = company
	return {"set": assigned, "already": already, "skipped": skipped}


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
	"""Companies this user may switch to.

	A Company User Permission narrows the list. With none, every company is
	offered. Distributor & Van Manager always gets every company, so removing
	her User Permissions does not empty the navbar picker.
	"""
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
	floor = has_floor_role(roles)
	permission_names = []
	if not unrestricted and not floor:
		from frappe.core.doctype.user_permission.user_permission import get_user_permissions

		for row in get_user_permissions().get("Company") or []:
			docname = row.get("doc") if isinstance(row, dict) else None
			if docname:
				permission_names.append(docname)
	if unrestricted or floor or not permission_names:
		readable = frappe.get_all("Company", pluck="name", order_by="name asc", limit=0)
		return companies_for_user(
			[],
			list(readable or []),
			unrestricted=True,
			sees_every_company=floor,
		)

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
