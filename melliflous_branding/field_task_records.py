# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Save field tasks and tell the assignee on the desk. No email is sent."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import today

from melliflous_branding.access import require_desk_user
from melliflous_branding.field_tasks import (
	LOCKED_FIELDS,
	board,
	can_create_task,
	can_delete_task,
	can_see_task,
	can_write_task,
	locked_change,
	open_count,
	prepare_task,
	sees_every_task,
)

_LIST_FIELDS = [
	"name",
	"title",
	"description",
	"assigned_to",
	"assigned_by",
	"priority",
	"due_date",
	"status",
	"progress",
	"completed_on",
	"distributor",
	"van",
	"company",
	"owner",
]


def has_task_permission(doc, ptype="read", user=None) -> bool:
	"""Company User Permissions are not consulted. The role or the assignee is."""
	user = user or frappe.session.user
	roles = frappe.get_roles(user) if user else []
	ptype = (ptype or "read").strip().lower()
	if ptype == "delete":
		return can_delete_task(user, roles)
	if ptype == "create":
		return can_create_task(user, roles)
	row = _task_row(doc)
	if row is None:
		return ptype != "delete"
	if ptype in {"write", "submit", "import", "amend"}:
		return can_write_task(user, roles, row.get("assigned_to"), row.get("assigned_by"), row.get("owner"))
	return can_see_task(user, roles, row.get("assigned_to"), row.get("assigned_by"), row.get("owner"))


def task_permission_query(user=None) -> str:
	user = user or frappe.session.user
	roles = frappe.get_roles(user) if user else []
	if sees_every_task(user, roles):
		return ""
	escaped = frappe.db.escape(user or "")
	return (
		f"(`tabField Task`.`assigned_to` = {escaped}"
		f" or `tabField Task`.`assigned_by` = {escaped}"
		f" or `tabField Task`.`owner` = {escaped})"
	)


def guard_assignee_edits(doc) -> None:
	"""An assignee may change status, progress, and the note history. Nothing else."""
	if not doc or doc.is_new():
		return
	user = frappe.session.user
	roles = frappe.get_roles(user) if user else []
	if sees_every_task(user, roles):
		return
	previous = frappe.db.get_value("Field Task", doc.name, list(LOCKED_FIELDS), as_dict=True) or {}
	current = {field: doc.get(field) for field in LOCKED_FIELDS}
	field = locked_change(previous, current)
	if field:
		frappe.throw(_("You can update the progress of this task, not {0}.").format(field), frappe.PermissionError)


def apply_task_fields(doc) -> None:
	if not doc.assigned_by:
		doc.assigned_by = frappe.session.user
	today_d = today()
	prepared = prepare_task(
		{
			"status": doc.status,
			"priority": doc.priority,
			"progress": doc.progress,
			"completed_on": doc.completed_on,
		},
		today_d,
	)
	doc.status = prepared["status"]
	doc.priority = prepared["priority"]
	doc.progress = prepared["progress"]
	doc.completed_on = prepared["completed_on"] or None
	for row in doc.get("updates") or []:
		if not row.user:
			row.user = frappe.session.user
		if not row.date:
			row.date = today_d
		if row.progress is not None and row.progress != "":
			row.progress = prepare_task({"progress": row.progress}, today_d)["progress"]


def sync_assignment(doc) -> None:
	"""One open ToDo and a desk notification. Reassigning closes the previous ToDo."""
	if not doc or not doc.assigned_to or not frappe.db.exists("DocType", "ToDo"):
		return
	if doc.flags.get("assigning_task"):
		return
	doc.flags.assigning_task = True
	previous = doc.flags.get("assignee_before")
	creating = bool(doc.flags.get("in_insert"))
	if not creating and previous == doc.assigned_to:
		return
	rows = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Field Task", "reference_name": doc.name, "status": "Open"},
		fields=["name", "allocated_to"],
		limit_page_length=20,
	)
	already = False
	for row in rows:
		if row.allocated_to == doc.assigned_to:
			already = True
			continue
		frappe.db.set_value("ToDo", row.name, "status", "Closed", update_modified=True)
	if already:
		return
	priority = doc.priority if doc.priority in {"Low", "Medium", "High"} else "High"
	frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": doc.assigned_to,
			"assigned_by": doc.assigned_by or frappe.session.user,
			"reference_type": "Field Task",
			"reference_name": doc.name,
			"description": doc.title or doc.name,
			"priority": priority,
			"status": "Open",
			"date": doc.due_date,
		}
	).insert(ignore_permissions=True)
	_desk_notification(doc)


@frappe.whitelist()
def task_board(assignee=None, priority=None, status=None, distributor=None, van=None) -> dict:
	require_desk_user()
	rows = frappe.get_list(
		"Field Task",
		fields=_LIST_FIELDS,
		order_by="modified desc",
		limit_page_length=200,
	)
	_attach_names(rows)
	return board(rows, today(), assignee or "", priority or "", status or "", distributor or "", van or "")


@frappe.whitelist(methods=["POST"])
def create_task(
	title,
	assigned_to,
	description=None,
	priority=None,
	due_date=None,
	distributor=None,
	van=None,
	company=None,
) -> dict:
	user = require_desk_user()
	roles = frappe.get_roles(user)
	if not can_create_task(user, roles):
		frappe.throw(_("You cannot create a task."), frappe.PermissionError)
	doc = frappe.get_doc(
		{
			"doctype": "Field Task",
			"title": title,
			"description": description or "",
			"assigned_to": assigned_to,
			"priority": priority or "Medium",
			"due_date": due_date or None,
			"distributor": distributor or "",
			"van": van or "",
			"company": company or "",
			"status": "Open",
			"progress": 0,
		}
	)
	doc.insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def update_task(name, status=None, progress=None, note=None) -> dict:
	require_desk_user()
	doc = frappe.get_doc("Field Task", name)
	if status:
		doc.status = status
	if progress not in (None, ""):
		doc.progress = progress
	if (note or "").strip():
		doc.append(
			"updates",
			{
				"date": today(),
				"user": frappe.session.user,
				"note": note.strip(),
				"progress": doc.progress,
			},
		)
	doc.save()
	return {"name": doc.name, "status": doc.status, "progress": doc.progress, "completed_on": doc.completed_on}


@frappe.whitelist()
def open_counts(distributors=None, vans=None) -> dict:
	require_desk_user()
	distributors = _names(distributors)
	vans = _names(vans)
	rows = frappe.get_list(
		"Field Task",
		filters={"status": ["in", ["Open", "In Progress"]]},
		fields=["distributor", "van", "status"],
		limit_page_length=500,
	)
	return {"distributors": open_count(rows, distributors, "distributor"), "vans": open_count(rows, vans, "van")}


def _task_row(doc):
	if not doc:
		return None
	if isinstance(doc, str):
		return frappe.db.get_value("Field Task", doc, ["assigned_to", "assigned_by", "owner"], as_dict=True)
	if hasattr(doc, "get"):
		doctype = doc.get("doctype")
		if doctype and doctype != "Field Task":
			return None
		if not doc.get("name") and not doc.get("assigned_to") and not doc.get("title"):
			return None
		return {
			"assigned_to": doc.get("assigned_to"),
			"assigned_by": doc.get("assigned_by"),
			"owner": doc.get("owner") or frappe.session.user,
		}
	return None


def _names(value) -> list:
	if not value:
		return []
	if isinstance(value, str):
		value = frappe.parse_json(value)
	if isinstance(value, str):
		return [value]
	return list(value or [])


def _attach_names(rows) -> None:
	users = sorted({row.get("assigned_to") for row in rows or [] if row.get("assigned_to")})
	if not users or not frappe.db.exists("DocType", "User"):
		return
	found = frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"], limit_page_length=0)
	labels = {row.name: row.full_name or row.name for row in found}
	for row in rows:
		row["assigned_to_name"] = labels.get(row.get("assigned_to")) or row.get("assigned_to")


def _desk_notification(doc) -> None:
	if not frappe.db.exists("DocType", "Notification Log"):
		return
	try:
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": doc.assigned_to,
				"from_user": frappe.session.user,
				"type": "Assignment",
				"document_type": "Field Task",
				"document_name": doc.name,
				"subject": _("Task: {0}").format(doc.title or doc.name)[:140],
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not notify the task assignee")
