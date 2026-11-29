# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Employee activity. One page, no new DocType.

Documents, comments, assignments, logins, and version rows for one person,
limited to the dates the page asked for.
"""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.activity import clean, identity_from, people_directory, same_person, sees_everyone, timeline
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
	sales = []
	employees = []
	users = []
	if frappe.db.table_exists("Sales Person"):
		fields = ["name", "sales_person_name"]
		columns = set(frappe.db.get_table_columns("Sales Person") or [])
		if "is_group" in columns:
			fields.append("is_group")
		sales = frappe.get_all("Sales Person", fields=fields, limit=300)
	if frappe.db.table_exists("Employee"):
		employee_filters = {}
		if "status" in set(frappe.db.get_table_columns("Employee") or []):
			employee_filters["status"] = "Active"
		employees = frappe.get_all(
			"Employee",
			filters=employee_filters,
			fields=["name", "employee_name", "user_id"],
			limit=300,
		)
	if frappe.db.table_exists("User"):
		users = frappe.get_all(
			"User",
			filters={"enabled": 1, "user_type": "System User"},
			fields=["name", "full_name", "email", "enabled", "user_type"],
			limit=300,
		)
	return people_directory(sales, employees, users)


def _people_for(user, email):
	identity = _resolve(user)
	label = identity["label"] or clean(email) or clean(user)
	return [{"person": user, "label": label, "kind": "You"}]


def _resolve(person) -> dict:
	text = clean(person)
	user = ""
	user_row = None
	employee = None
	sales = None
	employee_of_sales = None
	if text and frappe.db.exists("User", text):
		user = text
	elif text and frappe.db.table_exists("User"):
		found = frappe.db.get_value("User", {"email": text}, "name")
		if found:
			user = found
	if frappe.db.table_exists("Sales Person") and text:
		sales = frappe.db.get_value("Sales Person", text, ["name", "sales_person_name", "employee"], as_dict=True)
		if not sales:
			sales = frappe.db.get_value(
				"Sales Person",
				{"sales_person_name": text},
				["name", "sales_person_name", "employee"],
				as_dict=True,
			)
		if sales and sales.get("employee") and frappe.db.table_exists("Employee"):
			employee_of_sales = frappe.db.get_value(
				"Employee",
				sales.employee,
				["name", "employee_name", "user_id"],
				as_dict=True,
			)
			if employee_of_sales and employee_of_sales.get("user_id"):
				user = user or employee_of_sales.user_id
	if frappe.db.table_exists("Employee"):
		employee = frappe.db.get_value(
			"Employee",
			{"user_id": user or text},
			["name", "employee_name", "user_id"],
			as_dict=True,
		)
		if not employee and text:
			employee = frappe.db.get_value(
				"Employee",
				{"employee_name": text},
				["name", "employee_name", "user_id"],
				as_dict=True,
			)
		if employee and employee.get("user_id"):
			user = user or employee.user_id
	if user and frappe.db.exists("User", user):
		user_row = {
			"name": user,
			"email": frappe.db.get_value("User", user, "email") or "",
			"full_name": frappe.db.get_value("User", user, "full_name") or "",
		}
	return identity_from(text, user_row, employee, sales, employee_of_sales)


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
	events.extend(_sales_team(aliases, start_s, end_s))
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
			_scoped_rows(
				doctype,
				filters={"owner": user, date_field: ["between", [start_s, end_s if date_field != "modified" and date_field != "creation" else end_stamp]]},
				fields=fields,
			)
		)
		rows.extend(
			_scoped_rows(
				doctype,
				filters={"modified_by": user, "modified": ["between", [start_s, end_stamp]]},
				fields=fields,
			)
		)
	for field in person_fields:
		if field not in meta_fields:
			continue
		for alias in aliases:
			rows.extend(
				_scoped_rows(
					doctype,
					filters={field: alias, date_field: ["between", [start_s, end_s]]},
					fields=fields + [field],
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
		if not _reference_visible(row.reference_doctype, row.reference_name):
			continue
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
		if not _reference_visible(row.reference_doctype, row.reference_name):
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
		if _reference_visible(row.reference_type, row.reference_name)
	]


def _sales_team(aliases, start_s, end_s):
	"""Invoices and orders where this person is on the sales team, even if someone else saved them."""
	if not aliases or not start_s or not frappe.db.table_exists("Sales Team"):
		return []
	parents = {}
	for alias in aliases:
		if not alias:
			continue
		try:
			rows = frappe.get_all(
				"Sales Team",
				filters={"sales_person": alias, "parenttype": ["in", ["Sales Invoice", "Sales Order"]]},
				fields=["parent", "parenttype"],
				limit=80,
			)
		except Exception:
			continue
		for row in rows:
			parents.setdefault(row.parenttype, set()).add(row.parent)
	events = []
	for parenttype, names in parents.items():
		if not names or not frappe.db.table_exists(parenttype):
			continue
		date_field = "posting_date" if parenttype == "Sales Invoice" else "transaction_date"
		try:
			docs = _scoped_rows(
				parenttype,
				filters={"name": ["in", list(names)], date_field: ["between", [start_s, end_s]]},
				fields=["name", "customer_name", date_field, "docstatus"],
			)
		except Exception:
			continue
		for doc in docs:
			events.append(
				{
					"when": str(doc.get(date_field) or ""),
					"doctype": parenttype,
					"name": doc.name,
					"title": clean(doc.get("customer_name")) or doc.name,
					"action": "Sales team",
				}
			)
	return events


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
		if _reference_visible(row.ref_doctype, row.docname)
	]


def _scoped_rows(doctype, filters, fields):
	from melliflous_branding.company_records import list_rows

	return list_rows(doctype, filters=filters, fields=fields, limit=40)


def _reference_visible(doctype, name) -> bool:
	from melliflous_branding.companies import COMPANY_FIELDS
	from melliflous_branding.company_records import named_allowed

	if not doctype or doctype not in COMPANY_FIELDS or not name:
		return True
	try:
		return bool(named_allowed(doctype, name))
	except Exception:
		return False
