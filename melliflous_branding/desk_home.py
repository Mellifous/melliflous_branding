# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""My Desk numbers. No Frappe import.

An employee sees only their own row. An Owner or a Manager may open someone else's.
"""

from __future__ import annotations

from datetime import timedelta

from melliflous_branding.daily import as_date, clean, strike_rate, whole

FIELD_KINDS = frozenset({"Field sales", "Van"})
PRIORITIES = {"High": 0, "Medium": 1, "Low": 2}


def may_view(viewer, target, tier) -> bool:
	"""Employees stay on their own desk. Owners and managers may open another person's."""
	person = clean(target)
	if not person:
		return False
	if person == clean(viewer):
		return True
	return clean(tier) in {"Owner", "Manager"}


def may_assign(tier) -> bool:
	return clean(tier) in {"Owner", "Manager"}


def profile_view(employee, user, attendance) -> dict:
	employee = employee or {}
	user = user or {}
	return {
		"name": clean(employee.get("employee_name") or user.get("full_name") or user.get("name")),
		"image": clean(employee.get("image")),
		"designation": clean(employee.get("designation") or employee.get("staff_kind")),
		"staff_kind": clean(employee.get("staff_kind")),
		"company": clean(employee.get("company")),
		"work_location": clean(employee.get("work_location")),
		"manager": clean(employee.get("manager")),
		"phone": clean(employee.get("phone") or user.get("mobile_no")),
		"email": clean(employee.get("email") or user.get("email")),
		"attendance": clean(attendance) or "Not checked in",
	}


def attendance_label(punches, day) -> str:
	day = as_date(day)
	mine = []
	for row in punches or []:
		if not isinstance(row, dict) or as_date(row.get("time")) != day:
			continue
		mine.append(row)
	if not mine:
		return "Not checked in"
	mine.sort(key=lambda row: str(row.get("time") or ""))
	last = mine[-1]
	kind = clean(last.get("log_type")).upper()
	clock = _clock(last.get("time"))
	if kind == "IN":
		return f"Checked in {clock}".strip()
	if kind == "OUT":
		return f"Checked out {clock}".strip()
	return "Not checked in"


def split_tasks(todos, day) -> dict:
	"""Pending, completed, and overdue. High priority and the nearest due date come first."""
	today = as_date(day)
	pending, completed, overdue = [], [], []
	for row in todos or []:
		if not isinstance(row, dict):
			continue
		status = clean(row.get("status") or "Open")
		if status == "Cancelled":
			continue
		if status == "Closed":
			completed.append(row)
			continue
		due = as_date(row.get("date"))
		if due and today and due < today:
			overdue.append(row)
		else:
			pending.append(row)
	for bucket in (pending, completed, overdue):
		bucket.sort(key=_task_key)
	return {"pending": pending, "completed": completed, "overdue": overdue}


def upcoming(todos, reminders, day, days=14) -> list:
	"""Open tasks due soon, plus saved reminders, nearest first."""
	today = as_date(day)
	if not today:
		return []
	end = today + timedelta(days=days)
	rows = []
	for todo in todos or []:
		if not isinstance(todo, dict) or clean(todo.get("status") or "Open") != "Open":
			continue
		due = as_date(todo.get("date"))
		if due and today <= due <= end:
			rows.append({"kind": "Task", "date": str(due), "text": clean(todo.get("description"))[:180], "name": clean(todo.get("name"))})
	for reminder in reminders or []:
		if not isinstance(reminder, dict):
			continue
		due = as_date(reminder.get("remind_at") or reminder.get("date"))
		if due and today <= due <= end:
			rows.append(
				{
					"kind": "Reminder",
					"date": str(due),
					"text": clean(reminder.get("description"))[:180],
					"name": clean(reminder.get("name")),
				}
			)
	rows.sort(key=lambda row: (row["date"], row["text"]))
	return rows


def report_streak(dates, day) -> int:
	"""Days in a row with a report, ending today, or yesterday if today is not in yet."""
	today = as_date(day)
	have = {as_date(value) for value in dates or []}
	have.discard(None)
	if not today:
		return 0
	cursor = today if today in have else today - timedelta(days=1)
	if cursor not in have:
		return 0
	count = 0
	while cursor in have:
		count += 1
		cursor -= timedelta(days=1)
	return count


def performance(kind, task_reports, van_reports, punches, todos, day) -> dict:
	today = as_date(day)
	if not today:
		return {"mode": "desk", "week": {}, "month": {}, "streak": 0, "reports": []}
	mode = "field" if clean(kind) in FIELD_KINDS else "desk"
	week_start = today - timedelta(days=6)
	month_start = today.replace(day=1)
	dates = []
	for row in list(task_reports or []) + list(van_reports or []):
		if whole(row.get("docstatus")) == 2:
			continue
		filed = as_date(row.get("date"))
		if filed:
			dates.append(filed)

	def pack(start):
		tasks = [row for row in task_reports or [] if _open_in(row, start, today)]
		vans = [row for row in van_reports or [] if _open_in(row, start, today)]
		if mode == "field":
			sales = _sum(tasks, "order_value") + _sum(vans, "sales")
			target = _sum(vans, "target")
			collected = _sum(tasks, "collections") + _sum(vans, "total_collected")
			visits = _sum(tasks, "counters_visited") + _sum(vans, "counters_visited")
			productive = _sum(tasks, "productive_counters") + _sum(vans, "productive_counters")
			return {
				"sales": sales,
				"target": target,
				"collections": collected,
				"visits": int(visits),
				"strike_rate": strike_rate(productive, visits),
				"reports": len(tasks) + len(vans),
				"attendance_days": _attendance_days(punches, start, today),
			}
		assigned = [
			row
			for row in todos or []
			if isinstance(row, dict) and clean(row.get("status")) != "Cancelled" and _in_span(row.get("date"), start, today)
		]
		done = [row for row in assigned if clean(row.get("status")) == "Closed"]
		on_time = 0
		for row in assigned:
			due = as_date(row.get("date"))
			if clean(row.get("status")) == "Closed" or not due or due >= today:
				on_time += 1
		return {
			"completed": len(done),
			"assigned": len(assigned),
			"on_time": round(100 * on_time / len(assigned)) if assigned else 0,
			"attendance_days": _attendance_days(punches, start, today),
			"reports": len(tasks) + len(vans),
		}

	return {
		"mode": mode,
		"week": pack(week_start),
		"month": pack(month_start),
		"streak": report_streak(dates, today),
		"reports": recent_reports(list(task_reports or []) + list(van_reports or [])),
	}


def recent_reports(rows, limit=12) -> list:
	kept = [row for row in rows or [] if isinstance(row, dict) and whole(row.get("docstatus")) != 2 and as_date(row.get("date"))]
	kept.sort(key=lambda row: as_date(row.get("date")), reverse=True)
	return kept[:limit]


def _task_key(row):
	due = as_date(row.get("date"))
	return (PRIORITIES.get(clean(row.get("priority")), 3), due.isoformat() if due else "9999-99-99", clean(row.get("description")))


def _open_in(row, start, end) -> bool:
	return isinstance(row, dict) and whole(row.get("docstatus")) != 2 and _in_span(row.get("date"), start, end)


def _in_span(value, start, end) -> bool:
	day = as_date(value)
	return bool(day and start <= day <= end)


def _attendance_days(punches, start, end) -> int:
	days = set()
	for row in punches or []:
		if not isinstance(row, dict) or clean(row.get("log_type")).upper() != "IN":
			continue
		day = as_date(row.get("time"))
		if day and start <= day <= end:
			days.add(day)
	return len(days)


def _sum(rows, field) -> float:
	total = 0.0
	for row in rows:
		try:
			total += float(row.get(field) or 0)
		except (TypeError, ValueError):
			continue
	return round(total, 2)


def _clock(value) -> str:
	text = str(value or "").strip()
	if len(text) >= 16 and text[10] in {" ", "T"}:
		return text[11:16]
	return ""
