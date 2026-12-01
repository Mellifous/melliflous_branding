# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""My Desk for the signed-in user. Owners and managers may open one team member."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from melliflous_branding.card_access import can_access, ptype_level, tier_of
from melliflous_branding.card_access_records import _identity, _stored
from melliflous_branding.desk_home import (
	attendance_label,
	may_assign,
	may_view,
	performance,
	profile_view,
	split_tasks,
	upcoming,
)
from melliflous_branding.team_records import _employee_of, _plain_employee, _site


def my_desk(person=None) -> dict:
	viewer = _viewer()
	target = _target(viewer, person)
	employee = _employee_for_user(target)
	today = getdate()
	todos = _todos(target)
	punches = _punches(employee.get("name"), today)
	task_reports, van_reports = _reports(employee)
	return {
		"can_pick": may_assign(viewer["tier"]),
		"can_assign": may_assign(viewer["tier"]),
		"people": _people() if may_assign(viewer["tier"]) else [],
		"person": target,
		"profile": profile_view(employee, _user_row(target), attendance_label(punches, today)),
		"tasks": split_tasks(todos, today),
		"reminders": upcoming(todos, _reminders(target), today),
		"note": _note(target, today),
		"meetings": _meetings(target),
		"emails": _emails(target),
		"performance": performance(employee.get("staff_kind"), task_reports, van_reports, punches, todos, today),
	}


@frappe.whitelist()
def load_desk(person=None) -> dict:
	_require_card("View")
	return my_desk(person)


@frappe.whitelist()
def complete_task(name, person=None) -> dict:
	viewer = _require_card("Create & Edit")
	target = _target(viewer, person)
	if not name or not frappe.db.exists("ToDo", name):
		frappe.throw(_("That task was not found."))
	row = frappe.db.get_value("ToDo", name, ["allocated_to", "status"], as_dict=True)
	if not row or (row.allocated_to or "") != target:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	frappe.db.set_value("ToDo", name, "status", "Closed", update_modified=True)
	return {"name": name, "status": "Closed"}


@frappe.whitelist()
def assign_task(person, description, priority="Medium", due=None) -> dict:
	viewer = _require_card("Create & Edit")
	if not may_assign(viewer["tier"]):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	target = _target(viewer, person)
	text = " ".join(str(description or "").split())
	if not text:
		frappe.throw(_("Write the task."))
	level = priority if priority in {"High", "Medium", "Low"} else "Medium"
	doc = frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": target,
			"assigned_by": viewer["user"],
			"description": text,
			"priority": level,
			"date": due or None,
			"status": "Open",
		}
	)
	doc.insert(ignore_permissions=True)
	return {"name": doc.name}


@frappe.whitelist()
def add_reminder(person, description, due) -> dict:
	viewer = _require_card("Create & Edit")
	target = _target(viewer, person)
	text = " ".join(str(description or "").split())
	if not text or not due:
		frappe.throw(_("Write the reminder and the day."))
	doc = frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": target,
			"assigned_by": viewer["user"],
			"description": text,
			"priority": "Medium",
			"date": due,
			"status": "Open",
		}
	)
	doc.insert(ignore_permissions=True)
	if frappe.db.table_exists("Reminder"):
		try:
			frappe.get_doc(
				{
					"doctype": "Reminder",
					"user": target,
					"description": text,
					"remind_at": f"{due} 09:00:00",
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="My Desk reminder")
	return {"name": doc.name}


@frappe.whitelist()
def save_note(person, note, day=None) -> dict:
	viewer = _require_card("Create & Edit")
	target = _target(viewer, person)
	day = day or frappe.utils.today()
	text = str(note or "").strip()
	existing = frappe.db.get_value("Desk Note", {"user": target, "date": day}, "name") if frappe.db.table_exists("Desk Note") else ""
	if existing:
		frappe.db.set_value("Desk Note", existing, "note", text, update_modified=True)
		return {"name": existing}
	doc = frappe.get_doc({"doctype": "Desk Note", "user": target, "date": day, "note": text})
	doc.insert(ignore_permissions=True)
	return {"name": doc.name}


@frappe.whitelist()
def save_meeting(person, title, meeting_date, attendees="", decisions="", task="", assignee="", priority="Medium", due=None) -> dict:
	"""One meeting. An action line becomes a ToDo for the assignee."""
	viewer = _require_card("Create & Edit")
	target = _target(viewer, person)
	heading = " ".join(str(title or "").split())
	if not heading or not meeting_date:
		frappe.throw(_("Write the meeting and the day."))
	actions = []
	task_text = " ".join(str(task or "").split())
	if task_text:
		who = (assignee or target).strip()
		if not who or not frappe.db.exists("User", who):
			frappe.throw(_("That person was not found."))
		level = priority if priority in {"High", "Medium", "Low"} else "Medium"
		todo = frappe.get_doc(
			{
				"doctype": "ToDo",
				"allocated_to": who,
				"assigned_by": viewer["user"],
				"description": task_text,
				"priority": level,
				"date": due or meeting_date,
				"status": "Open",
			}
		)
		todo.insert(ignore_permissions=True)
		actions.append({"assignee": who, "task": task_text, "priority": level, "due": due or meeting_date, "todo": todo.name})
	doc = frappe.get_doc(
		{
			"doctype": "Meeting Minutes",
			"title": heading,
			"meeting_date": meeting_date,
			"owner_user": target,
			"attendees": str(attendees or "").strip(),
			"decisions": str(decisions or "").strip(),
			"actions": actions,
		}
	)
	doc.insert(ignore_permissions=True)
	return {"name": doc.name}


def has_desk_note_permission(doc=None, ptype="read", user=None):
	return _own_doc("Desk Note", "user", doc, ptype, user)


def desk_note_query(user=None) -> str:
	return _own_query("Desk Note", "user", user)


def has_meeting_permission(doc=None, ptype="read", user=None):
	user = user or frappe.session.user
	if not _card_allows(ptype, user):
		return False
	if _can_pick(user):
		return True
	if not doc:
		return True
	name = doc if isinstance(doc, str) else doc.name
	owner = doc.owner_user if not isinstance(doc, str) else frappe.db.get_value("Meeting Minutes", name, "owner_user")
	if owner == user:
		return True
	if name and frappe.db.exists("Meeting Action", {"parent": name, "assignee": user}):
		return True
	return False


def meeting_query(user=None) -> str:
	user = user or frappe.session.user
	if not _card_allows("read", user):
		return "1=0"
	if _can_pick(user):
		return ""
	escaped = frappe.db.escape(user)
	return (
		f"(`tabMeeting Minutes`.owner_user = {escaped} or `tabMeeting Minutes`.name in "
		f"(select parent from `tabMeeting Action` where assignee = {escaped}))"
	)


def _viewer() -> dict:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	email, roles = _identity(user)
	rules, _people = _stored()
	return {"user": user, "email": email, "roles": roles, "tier": tier_of(user, email, roles), "rules": rules}


def _require_card(level) -> dict:
	viewer = _viewer()
	rules, people = _stored()
	if not can_access("my_desk", level, viewer["user"], viewer["email"], viewer["roles"], rules, people):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	viewer["rules"] = rules
	return viewer


def _target(viewer, person) -> str:
	target = (person or "").strip() or viewer["user"]
	if not may_view(viewer["user"], target, viewer["tier"]):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if target != viewer["user"] and not frappe.db.exists("User", target):
		frappe.throw(_("That person was not found."))
	return target


def _can_pick(user) -> bool:
	email, roles = _identity(user)
	return may_assign(tier_of(user, email, roles))


def _card_allows(ptype, user) -> bool:
	email, roles = _identity(user)
	rules, people = _stored()
	return can_access("my_desk", ptype_level(ptype), user, email, roles, rules, people)


def _own_doc(doctype, field, doc, ptype, user):
	user = user or frappe.session.user
	if not _card_allows(ptype, user):
		return False
	if _can_pick(user) or not doc:
		return True
	owner = doc.get(field) if not isinstance(doc, str) else frappe.db.get_value(doctype, doc, field)
	return owner == user


def _own_query(doctype, field, user) -> str:
	user = user or frappe.session.user
	if not _card_allows("read", user):
		return "1=0"
	if _can_pick(user):
		return ""
	return f"`tab{doctype}`.{field} = {frappe.db.escape(user)}"


def _employee_for_user(user) -> dict:
	name = _employee_of(user)
	if not name or not frappe.db.table_exists("Employee"):
		return {}
	columns = set(frappe.db.get_table_columns("Employee") or [])
	wanted = [
		"name",
		"employee_name",
		"user_id",
		"status",
		"company",
		"designation",
		"reports_to",
		"cell_number",
		"company_email",
		"personal_email",
		"image",
		"custom_staff_kind",
		"custom_work_location",
		"custom_sales_person",
	]
	fields = [field for field in wanted if field in columns]
	row = frappe.db.get_value("Employee", name, fields, as_dict=True) or {}
	plain = _plain_employee(row)
	manager = ""
	if row.get("reports_to"):
		manager = frappe.db.get_value("Employee", row.get("reports_to"), "employee_name") or row.get("reports_to")
	site = _site(plain.get("work_location"))
	plain.update(
		{
			"designation": row.get("designation") or "",
			"manager": manager,
			"phone": row.get("cell_number") or "",
			"email": row.get("company_email") or row.get("personal_email") or "",
			"work_location": (site or {}).get("location_name") or plain.get("work_location") or "",
			"image": row.get("image") or plain.get("image") or "",
		}
	)
	return plain


def _user_row(user) -> dict:
	if not user or not frappe.db.exists("User", user):
		return {"name": user}
	return frappe.db.get_value("User", user, ["name", "full_name", "email", "mobile_no"], as_dict=True) or {"name": user}


def _todos(user) -> list:
	if not frappe.db.table_exists("ToDo"):
		return []
	return frappe.get_all(
		"ToDo",
		filters={"allocated_to": user},
		fields=["name", "description", "status", "priority", "date", "allocated_to"],
		order_by="date asc",
		limit=200,
		ignore_permissions=True,
	)


def _reminders(user) -> list:
	if not frappe.db.table_exists("Reminder"):
		return []
	try:
		return frappe.get_all(
			"Reminder",
			filters={"user": user},
			fields=["name", "description", "remind_at"],
			order_by="remind_at asc",
			limit=50,
			ignore_permissions=True,
		)
	except Exception:
		return []


def _punches(employee, day) -> list:
	if not employee or not frappe.db.table_exists("Employee Checkin"):
		return []
	start, end = f"{day} 00:00:00", f"{day} 23:59:59"
	return frappe.get_all(
		"Employee Checkin",
		filters={"employee": employee, "time": ["between", [start, end]]},
		fields=["name", "log_type", "time"],
		order_by="time asc",
		limit=20,
		ignore_permissions=True,
	)


def _reports(employee) -> tuple[list, list]:
	tasks = []
	vans = []
	if employee.get("name") and frappe.db.table_exists("Daily Task Report"):
		tasks = frappe.get_all(
			"Daily Task Report",
			filters={"employee": employee["name"], "docstatus": ["!=", 2]},
			fields=["name", "date", "docstatus", "order_value", "collections", "counters_visited", "productive_counters", "staff_kind"],
			order_by="date desc",
			limit=60,
			ignore_permissions=True,
		)
		for row in tasks:
			row["doctype"] = "Daily Task Report"
	sales_person = employee.get("sales_person")
	if sales_person and frappe.db.table_exists("Van Daily Report"):
		vans = frappe.get_all(
			"Van Daily Report",
			filters={"worked_by": sales_person, "docstatus": ["!=", 2]},
			fields=["name", "date", "docstatus", "sales", "target", "total_collected", "counters_visited", "productive_counters"],
			order_by="date desc",
			limit=60,
			ignore_permissions=True,
		)
		for row in vans:
			row["doctype"] = "Van Daily Report"
	return tasks, vans


def _note(user, day) -> dict:
	if not frappe.db.table_exists("Desk Note"):
		return {"date": str(day), "note": ""}
	row = frappe.db.get_value("Desk Note", {"user": user, "date": day}, ["name", "note"], as_dict=True)
	return {"name": (row or {}).get("name") or "", "date": str(day), "note": (row or {}).get("note") or ""}


def _meetings(user) -> list:
	if not frappe.db.table_exists("Meeting Minutes"):
		return []
	names = set(
		frappe.get_all("Meeting Minutes", filters={"owner_user": user}, pluck="name", limit=30, ignore_permissions=True)
	)
	if frappe.db.table_exists("Meeting Action"):
		names.update(frappe.get_all("Meeting Action", filters={"assignee": user}, pluck="parent", limit=30, ignore_permissions=True))
	if not names:
		return []
	rows = frappe.get_all(
		"Meeting Minutes",
		filters={"name": ["in", list(names)]},
		fields=["name", "title", "meeting_date", "attendees", "decisions", "owner_user"],
		order_by="meeting_date desc",
		limit=20,
		ignore_permissions=True,
	)
	for row in rows:
		row["actions"] = frappe.get_all(
			"Meeting Action",
			filters={"parent": row["name"]},
			fields=["task", "assignee", "priority", "due", "todo"],
			limit=10,
			ignore_permissions=True,
		)
	return rows


def _emails(user) -> list:
	if not frappe.db.table_exists("Communication"):
		return []
	email = frappe.db.get_value("User", user, "email") or user
	try:
		rows = frappe.db.sql(
			"""select name, subject, sender, recipients, creation, reference_doctype, reference_name, sent_or_received
			from `tabCommunication`
			where communication_medium = 'Email'
			and (owner = %s or sender = %s or recipients like %s)
			order by creation desc
			limit 20""",
			(user, email, f"%{email}%"),
			as_dict=True,
		)
	except Exception:
		return []
	return rows or []


def _people() -> list:
	if not frappe.db.table_exists("Employee"):
		return []
	rows = frappe.get_all(
		"Employee",
		filters={"status": "Active", "user_id": ["!=", ""]},
		fields=["employee_name", "user_id"],
		order_by="employee_name asc",
		limit=200,
		ignore_permissions=True,
	)
	return [{"user": row.user_id, "label": row.employee_name or row.user_id} for row in rows or [] if row.user_id]
