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


def timeline(events, limit=200) -> list:
	"""Newest first. Blank times sit at the end."""
	rows = [row for row in events or [] if isinstance(row, dict)]
	rows.sort(key=lambda row: clean(row.get("when")), reverse=True)
	return rows[: int(limit or 200)]
