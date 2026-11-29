# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Who may read an employee activity log, and how the rows are ordered.

No Frappe import. The records module loads the documents and passes them here.
"""

from __future__ import annotations

OWNER_EMAIL = "akash@skgourmetspices.com"


def clean(value) -> str:
	return " ".join(str(value or "").split())


def sees_everyone(user, email, roles) -> bool:
	"""Administrator, System Manager, and AJ. Everyone else sees only themself."""
	name = clean(user)
	if name == "Administrator":
		return True
	if "System Manager" in {clean(role) for role in roles or []}:
		return True
	blob = f"{name} {clean(email)}".casefold()
	return OWNER_EMAIL.casefold() in blob


def same_person(viewer, viewer_email, person, aliases) -> bool:
	"""True when the requested name is this signed-in user or one of their aliases."""
	wanted = {clean(viewer).casefold(), clean(viewer_email).casefold()}
	wanted.discard("")
	asked = clean(person).casefold()
	if asked and asked in wanted:
		return True
	for alias in aliases or []:
		text = clean(alias).casefold()
		if text and (text == asked or text in wanted):
			return True
	return False


def _flag(value) -> bool:
	return value in (1, "1", True, "Yes", "yes")


def people_directory(sales_persons, employees, users) -> list:
	"""Sales people who are not group nodes, plus employees and desk users.

	A user already represented by an employee or the same name is not listed twice.
	"""
	found = []
	seen = set()

	def add(person, label, kind, also=()):
		key = clean(label).casefold()
		extras = [clean(item).casefold() for item in also if clean(item)]
		if not key or key in seen or any(item in seen for item in extras):
			return
		seen.add(key)
		seen.update(extras)
		found.append({"person": clean(person) or clean(label), "label": clean(label), "kind": kind})

	for row in sales_persons or []:
		if not isinstance(row, dict) or _flag(row.get("is_group")):
			continue
		add(row.get("name"), row.get("sales_person_name") or row.get("name"), "Sales Person")
	for row in employees or []:
		if not isinstance(row, dict):
			continue
		add(
			row.get("user_id") or row.get("name"),
			row.get("employee_name") or row.get("name"),
			"Employee",
			(row.get("user_id"), row.get("name")),
		)
	for row in users or []:
		if not isinstance(row, dict):
			continue
		if clean(row.get("name")) in {"Guest", "Administrator"}:
			continue
		if row.get("enabled") in (0, "0", False):
			continue
		if clean(row.get("user_type") or "System User") != "System User":
			continue
		add(row.get("name"), row.get("full_name") or row.get("name"), "User", (row.get("name"), row.get("email")))
	found.sort(key=lambda row: row["label"].casefold())
	return found


def identity_from(person, user=None, employee=None, sales=None, employee_of_sales=None) -> dict:
	"""Map a tapped name through User, Employee, and Sales Person.

	A Sales Person's employee supplies the User who owns and edits documents.
	"""
	aliases = set()
	if clean(person):
		aliases.add(clean(person))
	user_id = ""
	label = clean(person)
	if isinstance(user, dict) and clean(user.get("name")):
		user_id = clean(user.get("name"))
		aliases.update({user_id, clean(user.get("email")), clean(user.get("full_name"))})
		label = clean(user.get("full_name")) or label
	if isinstance(employee, dict):
		aliases.update({clean(employee.get("name")), clean(employee.get("employee_name")), clean(employee.get("user_id"))})
		if clean(employee.get("user_id")):
			user_id = user_id or clean(employee.get("user_id"))
		label = clean(employee.get("employee_name")) or label
	if isinstance(sales, dict):
		aliases.update({clean(sales.get("name")), clean(sales.get("sales_person_name"))})
		label = clean(sales.get("sales_person_name")) or label
	if isinstance(employee_of_sales, dict):
		aliases.update(
			{
				clean(employee_of_sales.get("name")),
				clean(employee_of_sales.get("employee_name")),
				clean(employee_of_sales.get("user_id")),
			}
		)
		if clean(employee_of_sales.get("user_id")):
			user_id = user_id or clean(employee_of_sales.get("user_id"))
	aliases.discard("")
	return {"user": user_id, "label": label, "aliases": aliases}


def timeline(events, limit=200) -> list:
	"""Newest first. Blank times sit at the end."""
	rows = [row for row in events or [] if isinstance(row, dict)]
	rows.sort(key=lambda row: clean(row.get("when")), reverse=True)
	return rows[: int(limit or 200)]
