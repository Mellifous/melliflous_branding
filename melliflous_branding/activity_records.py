# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Employee activity. One page, no new DocType.

Documents, comments, assignments, logins, and version rows for one person,
limited to the dates the page asked for.
"""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.activity import clean, same_person, sees_everyone, timeline
from melliflous_branding.vans import period_bounds
from melliflous_branding.van_records import _iso

# doctype, date field, title field, extra person fields
DOCUMENTS = (
	("Sales Invoice", "posting_date", "customer_name", ()),
	("Sales Order", "transaction_date", "customer_name", ()),
	("Quotation", "transaction_date", "party_name", ()),
	("Payment Entry", "posting_date", "party_name", ()),
	("Customer", "creation", "customer_name", ()),
	("Distributor Profile", "modified", "customer", ()),
	("Van Daily Report", "date", "van", ("worked_by",)),
	("Distributor Visit", "visit_date", "distributor", ("salesman", "sales_person")),
	("Distributor Complaint", "complaint_date", "distributor", ("salesman",)),
)


@frappe.whitelist()
def employee_activity(person=None, preset="MTD", start=None, end=None):
	"""People the viewer may open, or one person's timeline for the range."""
	user = frappe.session.user
	email = frappe.db.get_value("User", user, "email") if user else ""
	roles = frappe.get_roles(user) if user else []
	everyone = sees_everyone(user, email, roles)
	people = _people() if everyone else _people_for(user, email)
	if not clean(person):
		return {"people": people, "can_see_all": everyone, "events": []}
	identity = _resolve(person)
	if not everyone and not same_person(user, email, person, identity["aliases"]):
		frappe.throw(_("You can only open your own activity."), frappe.PermissionError)
	start_d, end_d = period_bounds(preset or "MTD", frappe.utils.today(), start, end)
	events = timeline(_events(identity, start_d, end_d))
	return {
		"people": people,
		"can_see_all": everyone,
		"person": identity["label"] or clean(person),
		"start": _iso(start_d),
		"end": _iso(end_d),
		"events": events,
	}


def ensure_activity_link() -> None:
	"""One sidebar link. Safe to run again."""
	if not frappe.db.table_exists("Sidebar Item") or not frappe.db.exists("Sidebar", "Melliflous Branding"):
		return
	if frappe.db.exists("Sidebar Item", {"parent": "Melliflous Branding", "link_to": "employee-activity"}):
		return
	doc = frappe.get_doc("Sidebar", "Melliflous Branding")
	doc.append(
		"items",
		{
			"type": "Link",
			"label": "Employee activity",
			"link_type": "Page",
			"link_to": "employee-activity",
			"icon": "user",
		},
	)
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)


def _people():
	found = []
	seen = set()
	if frappe.db.table_exists("Sales Person"):
		for row in frappe.get_all("Sales Person", fields=["name", "sales_person_name"], limit=300):
			label = clean(row.sales_person_name) or clean(row.name)
			key = label.casefold()
			if not key or key in seen:
				continue
			seen.add(key)
			found.append({"person": row.name, "label": label, "kind": "Sales Person"})
	if frappe.db.table_exists("Employee"):
		employee_filters = {}
		if "status" in set(frappe.db.get_table_columns("Employee") or []):
			employee_filters["status"] = "Active"
		for row in frappe.get_all(
			"Employee",
			filters=employee_filters,
			fields=["name", "employee_name", "user_id"],
			limit=300,
		):
			label = clean(row.employee_name) or clean(row.user_id) or clean(row.name)
			key = label.casefold()
			if not key or key in seen:
				continue
			seen.add(key)
			found.append({"person": row.user_id or row.name, "label": label, "kind": "Employee"})
	found.sort(key=lambda row: row["label"].casefold())
	return found


def _people_for(user, email):
	identity = _resolve(user)
	label = identity["label"] or clean(email) or clean(user)
	return [{"person": user, "label": label, "kind": "You"}]


def _resolve(person) -> dict:
	text = clean(person)
	aliases = {text} if text else set()
	label = text
	user = ""
	if text and frappe.db.exists("User", text):
		user = text
		email = frappe.db.get_value("User", text, "email") or ""
		full = frappe.db.get_value("User", text, "full_name") or ""
		aliases.update({email, full, text})
		label = clean(full) or text
	elif text and frappe.db.table_exists("User"):
		found = frappe.db.get_value("User", {"email": text}, "name")
		if found:
			user = found
			aliases.add(found)
	if frappe.db.table_exists("Employee"):
		employee = frappe.db.get_value("Employee", {"user_id": user or text}, ["name", "employee_name"], as_dict=True)
		if not employee and text:
			employee = frappe.db.get_value("Employee", {"employee_name": text}, ["name", "employee_name", "user_id"], as_dict=True)
		if employee:
			aliases.add(clean(employee.employee_name))
			aliases.add(clean(employee.name))
			if employee.get("user_id"):
				user = user or employee.user_id
				aliases.add(clean(employee.user_id))
			label = clean(employee.employee_name) or label
	if frappe.db.table_exists("Sales Person") and text:
		sales = frappe.db.get_value("Sales Person", text, ["name", "sales_person_name", "employee"], as_dict=True)
		if not sales:
			sales = frappe.db.get_value("Sales Person", {"sales_person_name": text}, ["name", "sales_person_name", "employee"], as_dict=True)
		if sales:
			aliases.add(clean(sales.name))
			aliases.add(clean(sales.sales_person_name))
			label = clean(sales.sales_person_name) or label
	aliases.discard("")
	return {"user": user, "label": label, "aliases": aliases}


def _events(identity, start, end) -> list:
	user = identity["user"]
	aliases = identity["aliases"]
	start_s, end_s = _iso(start), _iso(end)
	end_stamp = f"{end_s} 23:59:59" if end_s else ""
	events = []
	for doctype, date_field, title_field, person_fields in DOCUMENTS:
		events.extend(_documents(doctype, date_field, title_field, person_fields, user, aliases, start_s, end_s, end_stamp))
	events.extend(_activity_log(user, start_s, end_stamp))
	events.extend(_comments(user, aliases, start_s, end_stamp))
	events.extend(_todos(user, start_s, end_stamp))
	events.extend(_versions(user, start_s, end_stamp))
	return events


def _documents(doctype, date_field, title_field, person_fields, user, aliases, start_s, end_s, end_stamp):
	if not frappe.db.table_exists(doctype) or not start_s:
		return []
	try:
		return _document_rows(doctype, date_field, title_field, person_fields, user, aliases, start_s, end_s, end_stamp)
	except Exception:
		return []


def _document_rows(doctype, date_field, title_field, person_fields, user, aliases, start_s, end_s, end_stamp):
	fields = ["name", "owner", "modified_by", "modified", "creation", date_field]
	if title_field not in fields:
		fields.append(title_field)
	meta_fields = set(frappe.db.get_table_columns(doctype) or [])
	if "docstatus" in meta_fields:
		fields.append("docstatus")
	rows = []
	if user and "owner" in meta_fields:
		rows.extend(
			frappe.get_all(
				doctype,
				filters={"owner": user, date_field: ["between", [start_s, end_s if date_field != "modified" and date_field != "creation" else end_stamp]]},
				fields=fields,
				limit=40,
			)
		)
		rows.extend(
			frappe.get_all(
				doctype,
				filters={"modified_by": user, "modified": ["between", [start_s, end_stamp]]},
				fields=fields,
				limit=40,
			)
		)
	for field in person_fields:
		if field not in meta_fields:
			continue
		for alias in aliases:
			rows.extend(
				frappe.get_all(
					doctype,
					filters={field: alias, date_field: ["between", [start_s, end_s]]},
					fields=fields + [field],
					limit=40,
				)
			)
	seen = set()
	events = []
	for row in rows:
		if row.name in seen:
			continue
		seen.add(row.name)
		when = row.get(date_field) or row.get("modified") or row.get("creation")
		action = "Created"
		if user and clean(row.get("modified_by")) == user and clean(row.get("owner")) != user:
			action = "Modified"
		elif int(row.get("docstatus") or 0) == 1:
			action = "Submitted"
		events.append(
			{
				"when": str(when or ""),
				"doctype": doctype,
				"name": row.name,
				"title": clean(row.get(title_field)) or row.name,
				"action": action,
			}
		)
	return events


def _activity_log(user, start_s, end_stamp):
	if not user or not frappe.db.table_exists("Activity Log"):
		return []
	rows = frappe.get_all(
		"Activity Log",
		filters={"user": user, "creation": ["between", [start_s, end_stamp]]},
		fields=["name", "subject", "operation", "reference_doctype", "reference_name", "creation"],
		limit=40,
	)
	events = []
	for row in rows:
		action = "Logged in" if clean(row.operation).lower() == "login" else (clean(row.operation) or "Activity")
		events.append(
			{
				"when": str(row.creation or ""),
				"doctype": row.reference_doctype or "Activity Log",
				"name": row.reference_name or row.name,
				"title": clean(row.subject) or action,
				"action": action,
			}
		)
	return events


def _comments(user, aliases, start_s, end_stamp):
	if not frappe.db.table_exists("Comment"):
		return []
	rows = []
	if user:
		rows.extend(
			frappe.get_all(
				"Comment",
				filters={"owner": user, "creation": ["between", [start_s, end_stamp]]},
				fields=["name", "content", "reference_doctype", "reference_name", "creation", "comment_type"],
				limit=40,
			)
		)
	events = []
	for row in rows:
		if clean(row.comment_type) not in {"Comment", "Info", "Workflow", ""} and row.comment_type:
			continue
		events.append(
			{
				"when": str(row.creation or ""),
				"doctype": row.reference_doctype or "Comment",
				"name": row.reference_name or row.name,
				"title": clean(row.content)[:120] or "Comment",
				"action": "Comment",
			}
		)
	return events


def _todos(user, start_s, end_stamp):
	if not user or not frappe.db.table_exists("ToDo"):
		return []
	rows = frappe.get_all(
		"ToDo",
		filters={"allocated_to": user, "creation": ["between", [start_s, end_stamp]]},
		fields=["name", "description", "reference_type", "reference_name", "creation"],
		limit=40,
	)
	return [
		{
			"when": str(row.creation or ""),
			"doctype": row.reference_type or "ToDo",
			"name": row.reference_name or row.name,
			"title": clean(row.description)[:120] or "Assignment",
			"action": "Assigned",
		}
		for row in rows
	]


def _versions(user, start_s, end_stamp):
	if not user or not frappe.db.table_exists("Version"):
		return []
	rows = frappe.get_all(
		"Version",
		filters={"owner": user, "creation": ["between", [start_s, end_stamp]]},
		fields=["name", "ref_doctype", "docname", "creation"],
		limit=40,
	)
	return [
		{
			"when": str(row.creation or ""),
			"doctype": row.ref_doctype or "Version",
			"name": row.docname or row.name,
			"title": f"{row.ref_doctype or ''} {row.docname or ''}".strip(),
			"action": "Changed",
		}
		for row in rows
	]
