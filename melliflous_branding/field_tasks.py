# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Field task rules. No Frappe import.

Distributor & Van Manager and a System Manager see every task. Anyone else
sees a task only when it is assigned to them or they created it. The company
on the task is not a permission. Done means 100% and a completion date.
"""

from __future__ import annotations

from datetime import date, datetime

from melliflous_branding.companies import has_floor_role

STATUSES = ("Open", "In Progress", "Done", "Cancelled")
PRIORITIES = ("Low", "Medium", "High", "Urgent")
OPEN_STATUSES = ("Open", "In Progress")
LOCKED_FIELDS = (
	"title",
	"description",
	"assigned_to",
	"assigned_by",
	"priority",
	"due_date",
	"distributor",
	"van",
	"company",
)
PRIORITY_RANK = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}


def clean(value) -> str:
	return " ".join(str(value or "").split())


def clamp_progress(value) -> int:
	try:
		number = int(float(value or 0))
	except (TypeError, ValueError):
		number = 0
	return max(0, min(100, number))


def as_day(value):
	if value is None or value == "":
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	text = str(value).strip()[:10]
	try:
		return datetime.strptime(text, "%Y-%m-%d").date()
	except ValueError:
		return None


def prepare_task(row, today) -> dict:
	"""Status, progress, and completion date kept in step."""
	status = clean(row.get("status")) or "Open"
	if status not in STATUSES:
		status = "Open"
	priority = clean(row.get("priority")) or "Medium"
	if priority not in PRIORITIES:
		priority = "Medium"
	progress = clamp_progress(row.get("progress"))
	completed = as_day(row.get("completed_on"))
	today_d = as_day(today)
	if status == "Done":
		progress = 100
		completed = completed or today_d
	else:
		completed = None
	return {
		"status": status,
		"priority": priority,
		"progress": progress,
		"completed_on": completed.isoformat() if completed else "",
	}


def is_overdue(status, due, today) -> bool:
	if clean(status) not in OPEN_STATUSES:
		return False
	due_d = as_day(due)
	today_d = as_day(today)
	if not due_d or not today_d:
		return False
	return due_d < today_d


def sees_every_task(user, roles) -> bool:
	if clean(user) == "Administrator":
		return True
	if "System Manager" in {clean(role) for role in roles or []}:
		return True
	return has_floor_role(roles)


def can_create_task(user, roles) -> bool:
	return sees_every_task(user, roles)


def can_delete_task(user, roles) -> bool:
	if clean(user) == "Administrator":
		return True
	return "System Manager" in {clean(role) for role in roles or []}


def _same(user, *names) -> bool:
	wanted = clean(user).casefold()
	if not wanted:
		return False
	return wanted in {clean(name).casefold() for name in names if clean(name)}


def can_see_task(user, roles, assigned_to, assigned_by, owner) -> bool:
	if sees_every_task(user, roles):
		return True
	return _same(user, assigned_to, assigned_by, owner)


def can_write_task(user, roles, assigned_to, assigned_by, owner) -> bool:
	return can_see_task(user, roles, assigned_to, assigned_by, owner)


def locked_change(previous, current) -> str:
	"""A field an assignee must not change. Blank when the edit is only progress."""
	before = previous or {}
	after = current or {}
	for field in LOCKED_FIELDS:
		if clean(before.get(field)) != clean(after.get(field)):
			return field
	return ""


def summarise(rows, today) -> dict:
	open_count = in_progress = done = overdue = 0
	for row in rows or []:
		status = clean(row.get("status"))
		if status == "Open":
			open_count += 1
		elif status == "In Progress":
			in_progress += 1
		elif status == "Done":
			done += 1
		if is_overdue(status, row.get("due_date"), today):
			overdue += 1
	base = open_count + in_progress + done
	completion = round(done * 100 / base) if base else 0
	return {
		"open": open_count,
		"in_progress": in_progress,
		"done": done,
		"overdue": overdue,
		"completion": completion,
	}


def present(row, today) -> dict:
	progress = clamp_progress(row.get("progress"))
	status = clean(row.get("status"))
	return {
		"name": clean(row.get("name")),
		"title": clean(row.get("title")),
		"description": clean(row.get("description")),
		"assigned_to": clean(row.get("assigned_to")),
		"assigned_to_name": clean(row.get("assigned_to_name")) or clean(row.get("assigned_to")),
		"assigned_by": clean(row.get("assigned_by")),
		"priority": clean(row.get("priority")) or "Medium",
		"due_date": str(row.get("due_date") or "")[:10],
		"status": status,
		"progress": progress,
		"completed_on": str(row.get("completed_on") or "")[:10],
		"distributor": clean(row.get("distributor")),
		"van": clean(row.get("van")),
		"company": clean(row.get("company")),
		"overdue": is_overdue(status, row.get("due_date"), today),
	}


def board(rows, today, assignee="", priority="", status="", distributor="", van="") -> dict:
	"""Filter, sort, and count. Overdue and urgent tasks come first."""
	assignee = clean(assignee)
	priority = clean(priority)
	status = clean(status)
	distributor = clean(distributor)
	van = clean(van)
	kept = []
	for row in rows or []:
		if assignee and clean(row.get("assigned_to")) != assignee:
			continue
		if priority and clean(row.get("priority")) != priority:
			continue
		if status and clean(row.get("status")) != status:
			continue
		if distributor and clean(row.get("distributor")) != distributor:
			continue
		if van and clean(row.get("van")) != van:
			continue
		kept.append(present(row, today))
	kept.sort(
		key=lambda row: (
			0 if row["overdue"] else 1,
			PRIORITY_RANK.get(row["priority"], 9),
			row["due_date"] or "9999-99-99",
			row["title"].casefold(),
		)
	)
	return {"summary": summarise(kept, today), "tasks": kept}


def open_count(rows, link, field) -> dict:
	"""Open tasks per distributor or van."""
	counts = {}
	wanted = {clean(name) for name in link or [] if clean(name)}
	for row in rows or []:
		if clean(row.get("status")) not in OPEN_STATUSES:
			continue
		name = clean(row.get(field))
		if not name or (wanted and name not in wanted):
			continue
		counts[name] = counts.get(name, 0) + 1
	return counts
