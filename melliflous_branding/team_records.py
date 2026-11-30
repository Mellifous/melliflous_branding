# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Load the team day, file a task report, and write an Employee Checkin.

Distance, accuracy, and who may see the team are decided in team.py.
"""

from __future__ import annotations

import base64

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from melliflous_branding.daily import (
	OWNER_EMAIL,
	SEED_SITES,
	TEAM_ROLE,
	decide_checkin,
	missing_notice,
	pin_block,
	prepare_daily,
	propose_pin,
	sees_team,
	team_board,
)


def _user(user=None) -> str:
	return user or frappe.session.user


def _roles(user) -> list:
	return frappe.get_roles(user) or []


def _email(user) -> str:
	return frappe.db.get_value("User", user, "email") or ""


def _sees(user=None) -> bool:
	user = _user(user)
	return sees_team(user, _email(user), _roles(user))


def _require_team() -> None:
	if not _sees():
		frappe.throw(_("Only AJ or a Team Manager can open the team."), frappe.PermissionError)


def _employee_of(user) -> str:
	if not frappe.db.table_exists("Employee"):
		return ""
	return frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name") or ""


def _employee_row(name) -> dict:
	if not name or not frappe.db.table_exists("Employee"):
		return {}
	fields = ["name", "employee_name", "user_id", "status"]
	meta = frappe.get_meta("Employee")
	for extra in ("custom_staff_kind", "custom_work_location", "custom_sales_person"):
		if meta.has_field(extra):
			fields.append(extra)
	row = frappe.db.get_value("Employee", name, fields, as_dict=True) or {}
	return _plain_employee(row)


def _plain_employee(row) -> dict:
	return {
		"name": row.get("name"),
		"employee_name": row.get("employee_name"),
		"user_id": row.get("user_id"),
		"status": row.get("status") or "Active",
		"staff_kind": row.get("custom_staff_kind") or "",
		"work_location": row.get("custom_work_location") or "",
		"sales_person": row.get("custom_sales_person") or "",
	}


@frappe.whitelist()
def my_employee() -> dict:
	user = _user()
	row = _employee_row(_employee_of(user))
	return {
		"employee": row.get("name") or "",
		"employee_name": row.get("employee_name") or "",
		"staff_kind": row.get("staff_kind") or "",
		"sees_team": _sees(user),
	}


def prepare_daily_task(doc) -> None:
	viewer = _employee_of(_user())
	kind = doc.staff_kind
	if doc.employee and frappe.db.has_column("Employee", "custom_staff_kind"):
		kind = kind or frappe.db.get_value("Employee", doc.employee, "custom_staff_kind")
		doc.staff_kind = kind
	duplicate = False
	if doc.employee and doc.date and frappe.db.table_exists("Daily Task Report"):
		duplicate = bool(
			frappe.db.exists(
				"Daily Task Report",
				{"employee": doc.employee, "date": doc.date, "name": ["!=", doc.name or ""], "docstatus": ["!=", 2]},
			)
		)
	result = prepare_daily(doc.as_dict(), viewer, _sees(), duplicate)
	if result["errors"]:
		frappe.throw(_(result["errors"][0]))
	doc.strike_rate = result["strike_rate"]
	if doc.employee and not doc.employee_name:
		doc.employee_name = frappe.db.get_value("Employee", doc.employee, "employee_name")


def prepare_place_pin(doc) -> None:
	previous = ""
	if doc.name and not doc.get("__islocal") and frappe.db.exists("Place Pin", doc.name):
		previous = frappe.db.get_value("Place Pin", doc.name, "status") or ""
	block = pin_block(doc.status, previous, _sees())
	if block:
		frappe.throw(_(block))
	if doc.latitude is None or doc.longitude is None:
		frappe.throw(_("A place pin needs a latitude and a longitude."))
	if not doc.proposed_by:
		doc.proposed_by = _user()


def task_permission_query(user=None) -> str:
	user = _user(user)
	if _sees(user):
		return ""
	employee = _employee_of(user)
	if not employee:
		return "1=0"
	return f"`tabDaily Task Report`.employee = {frappe.db.escape(employee)}"


def has_task_permission(doc, ptype="read", user=None) -> bool:
	if _sees(user):
		return True
	return bool(doc.employee) and doc.employee == _employee_of(_user(user))


def pin_permission_query(user=None) -> str:
	user = _user(user)
	if _sees(user):
		return ""
	escaped = frappe.db.escape(user)
	return f"(`tabPlace Pin`.status = 'Approved' or `tabPlace Pin`.owner = {escaped} or `tabPlace Pin`.proposed_by = {escaped})"


def has_pin_permission(doc, ptype="read", user=None) -> bool:
	user = _user(user)
	if _sees(user):
		return True
	if (doc.status or "") == "Approved" and ptype == "read":
		return True
	return (doc.owner or "") == user or (doc.proposed_by or "") == user


def _day_bounds(day):
	start = f"{getdate(day)} 00:00:00"
	end = f"{getdate(day)} 23:59:59"
	return start, end


def _punches(employee, day) -> list:
	if not frappe.db.table_exists("Employee Checkin"):
		return []
	start, end = _day_bounds(day)
	filters = {"time": ["between", [start, end]]}
	if employee:
		filters["employee"] = employee
	fields = ["name", "employee", "log_type", "time"]
	meta = frappe.get_meta("Employee Checkin")
	for extra in ("latitude", "longitude"):
		if meta.has_field(extra):
			fields.append(extra)
	rows = frappe.get_all(
		"Employee Checkin",
		filters=filters,
		fields=fields,
		order_by="time asc",
		limit=0,
	)
	photos = _photos([row.name for row in rows])
	places = {}
	meta = frappe.get_meta("Employee Checkin")
	if meta.has_field("custom_place"):
		for row in rows:
			places[row.name] = frappe.db.get_value("Employee Checkin", row.name, "custom_place")
	found = []
	for row in rows:
		found.append(
			{
				"name": row.name,
				"employee": row.employee,
				"log_type": row.log_type,
				"time": str(row.time),
				"place": places.get(row.name) or "",
				"photo": photos.get(row.name) or "",
			}
		)
	return found


def _photos(names) -> dict:
	if not names or not frappe.db.table_exists("File"):
		return {}
	rows = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Employee Checkin", "attached_to_name": ["in", names]},
		fields=["attached_to_name", "file_url"],
		limit=0,
	)
	return {row.attached_to_name: row.file_url for row in rows if row.file_url}


def _site(name) -> dict:
	if not name or not frappe.db.table_exists("Work Location"):
		return {}
	row = frappe.db.get_value("Work Location", name, ["name", "location_name", "latitude", "longitude"], as_dict=True)
	return dict(row) if row else {}


def _place(name) -> dict:
	if not name or not frappe.db.table_exists("Place Pin"):
		return {}
	row = frappe.db.get_value(
		"Place Pin", name, ["name", "place_name", "latitude", "longitude", "status"], as_dict=True
	)
	return dict(row) if row else {}


@frappe.whitelist()
def my_attendance() -> dict:
	user = _user()
	employee = _employee_row(_employee_of(user))
	day = frappe.utils.today()
	punches = _punches(employee.get("name"), day) if employee else []
	open_in = bool(punches) and (punches[-1].get("log_type") or "").upper() == "IN"
	places = []
	if frappe.db.table_exists("Place Pin"):
		places = frappe.get_all(
			"Place Pin",
			filters={"status": "Approved"},
			fields=["name", "place_name", "latitude", "longitude"],
			order_by="place_name asc",
			limit=0,
		)
	return {
		"employee": employee.get("name") or "",
		"employee_name": employee.get("employee_name") or "",
		"staff_kind": employee.get("staff_kind") or "",
		"work_location": _site(employee.get("work_location")),
		"open_in": open_in,
		"punches": punches,
		"places": places,
	}


@frappe.whitelist()
def team_today() -> dict:
	_require_team()
	day = frappe.utils.today()
	employees = []
	if frappe.db.table_exists("Employee"):
		fields = ["name", "employee_name", "user_id", "status"]
		meta = frappe.get_meta("Employee")
		for extra in ("custom_staff_kind", "custom_work_location", "custom_sales_person"):
			if meta.has_field(extra):
				fields.append(extra)
		employees = [_plain_employee(row) for row in frappe.get_all("Employee", filters={"status": "Active"}, fields=fields, limit=0)]
	tasks = []
	if frappe.db.table_exists("Daily Task Report"):
		tasks = frappe.get_all(
			"Daily Task Report",
			filters={"date": day, "docstatus": ["!=", 2]},
			fields=["name", "employee", "date", "docstatus"],
			limit=0,
		)
	vans = []
	if frappe.db.table_exists("Van Daily Report"):
		vans = frappe.get_all(
			"Van Daily Report",
			filters={"date": day, "docstatus": ["!=", 2]},
			fields=["name", "date", "worked_by", "docstatus"],
			limit=0,
		)
	todos = []
	if frappe.db.table_exists("ToDo"):
		todos = frappe.get_all("ToDo", filters={"status": "Open"}, fields=["name", "allocated_to", "date", "status"], limit=0)
	pending = []
	if frappe.db.table_exists("Place Pin"):
		pending = frappe.get_all(
			"Place Pin",
			filters={"status": "Pending"},
			fields=["name", "place_name", "proposed_by", "latitude", "longitude"],
			limit=0,
		)
	return {"day": str(day), "rows": team_board(employees, tasks, vans, _punches("", day), todos, day), "pending_pins": pending}


@frappe.whitelist()
def approve_pin(name) -> dict:
	_require_team()
	if not name or not frappe.db.exists("Place Pin", name):
		frappe.throw(_("That place pin was not found."))
	doc = frappe.get_doc("Place Pin", name)
	doc.status = "Approved"
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def propose_place(place_name, latitude, longitude, accuracy, customer=None) -> dict:
	employee = _employee_of(_user())
	if not employee:
		frappe.throw(_("Your user is not linked to an Employee."))
	result = propose_pin(place_name, latitude, longitude, accuracy, _sees(), "Pending")
	if not result["ok"]:
		frappe.throw(_(result["message"]))
	payload = {
		"doctype": "Place Pin",
		"place_name": result["place_name"],
		"latitude": result["latitude"],
		"longitude": result["longitude"],
		"status": result["status"],
		"proposed_by": _user(),
	}
	if customer and frappe.db.exists("Customer", customer):
		payload["customer"] = customer
	doc = frappe.get_doc(payload)
	doc.insert(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def punch(log_type, latitude, longitude, accuracy, photo, place_pin=None) -> dict:
	user = _user()
	employee = _employee_row(_employee_of(user))
	if not employee:
		frappe.throw(_("Your user is not linked to an Employee."))
	if not frappe.db.table_exists("Employee Checkin"):
		frappe.throw(_("Attendance is not installed on this site yet."))
	day = frappe.utils.today()
	punches = _punches(employee["name"], day)
	open_in = bool(punches) and (punches[-1].get("log_type") or "").upper() == "IN"
	site = _site(employee.get("work_location"))
	place = _place(place_pin)
	decision = decide_checkin(
		employee.get("staff_kind"),
		log_type,
		latitude,
		longitude,
		accuracy,
		site,
		place,
		open_in,
		photo,
	)
	if not decision["ok"]:
		frappe.throw(_(decision["message"]))
	payload = {
		"doctype": "Employee Checkin",
		"employee": employee["name"],
		"log_type": decision["log_type"],
		"time": now_datetime(),
		"device_id": "melliflous-checkin",
	}
	meta = frappe.get_meta("Employee Checkin")
	if meta.has_field("latitude"):
		payload["latitude"] = float(latitude)
	if meta.has_field("longitude"):
		payload["longitude"] = float(longitude)
	if meta.has_field("custom_accuracy"):
		payload["custom_accuracy"] = float(accuracy)
	if meta.has_field("custom_place"):
		payload["custom_place"] = decision["place"]
	if meta.has_field("custom_place_pin") and place:
		payload["custom_place_pin"] = place.get("name")
	if meta.has_field("custom_work_location") and site:
		payload["custom_work_location"] = site.get("name")
	doc = frappe.get_doc(payload)
	doc.insert(ignore_permissions=True)
	url = _attach_photo(doc.doctype, doc.name, photo)
	if url and meta.has_field("custom_photo"):
		doc.db_set("custom_photo", url)
	return {"name": doc.name, "log_type": doc.log_type, "place": decision["place"], "photo": url}


def _attach_photo(doctype, name, data_url) -> str:
	header, encoded = str(data_url).split(",", 1)
	ext = "png" if "png" in header else "jpg"
	content = base64.b64decode(encoded)
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{name}.{ext}",
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"is_private": 1,
			"content": content,
		}
	)
	file_doc.save(ignore_permissions=True)
	return file_doc.file_url or ""


def remind_missing_reports() -> None:
	"""7 PM desk note to AJ. Staff are not emailed."""
	if not frappe.db.table_exists("Employee"):
		return
	day = frappe.utils.today()
	rows = team_board(
		[_plain_employee(row) for row in _active_employees()],
		_reports("Daily Task Report", ["name", "employee", "date", "docstatus"]),
		_reports("Van Daily Report", ["name", "date", "worked_by", "docstatus"]),
		_punches("", day),
		frappe.get_all("ToDo", filters={"status": "Open"}, fields=["name", "allocated_to", "date", "status"], limit=0)
		if frappe.db.table_exists("ToDo")
		else [],
		day,
	)
	text = missing_notice(rows, day)
	if not text:
		return
	user = aj_user()
	if not user or not frappe.db.table_exists("Notification Log"):
		return
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"subject": text[:140],
			"email_content": text,
			"for_user": user,
			"type": "Alert",
			"document_type": "Daily Task Report",
		}
	).insert(ignore_permissions=True)


def _active_employees():
	fields = ["name", "employee_name", "user_id", "status"]
	meta = frappe.get_meta("Employee")
	for extra in ("custom_staff_kind", "custom_work_location", "custom_sales_person"):
		if meta.has_field(extra):
			fields.append(extra)
	return frappe.get_all("Employee", filters={"status": "Active"}, fields=fields, limit=0)


def _reports(doctype, fields):
	if not frappe.db.table_exists(doctype):
		return []
	return frappe.get_all(
		doctype,
		filters={"date": frappe.utils.today(), "docstatus": ["!=", 2]},
		fields=fields,
		limit=0,
	)


def aj_user() -> str:
	if frappe.db.exists("User", OWNER_EMAIL):
		return OWNER_EMAIL
	return frappe.db.get_value("User", {"email": OWNER_EMAIL}, "name") or ""


def ensure_team_role() -> None:
	if frappe.db.exists("Role", TEAM_ROLE):
		return
	frappe.get_doc({"doctype": "Role", "role_name": TEAM_ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def ensure_team() -> None:
	ensure_team_role()
	_grant_aj()
	_seed_sites()
	_custom_fields()


def _grant_aj() -> None:
	if not frappe.db.table_exists("User"):
		return
	names = {OWNER_EMAIL}
	found = frappe.db.get_value("User", {"email": OWNER_EMAIL}, "name")
	if found:
		names.add(found)
	for name in names:
		if not frappe.db.exists("User", name) or not frappe.db.exists("Role", TEAM_ROLE):
			continue
		if frappe.db.exists("Has Role", {"parent": name, "role": TEAM_ROLE, "parenttype": "User"}):
			continue
		frappe.get_doc("User", name).add_roles(TEAM_ROLE)


def _seed_sites() -> None:
	if not frappe.db.table_exists("Work Location"):
		return
	for name in SEED_SITES:
		if frappe.db.exists("Work Location", name):
			continue
		frappe.get_doc({"doctype": "Work Location", "location_name": name}).insert(ignore_permissions=True)


def _custom_fields() -> None:
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	fields = {}
	if frappe.db.table_exists("Employee"):
		fields["Employee"] = [
			{
				"fieldname": "custom_staff_kind",
				"label": "Staff type",
				"fieldtype": "Select",
				"options": "\nField sales\nOffice\nProduction\nVan",
				"insert_after": "employee_name",
			},
			{
				"fieldname": "custom_work_location",
				"label": "Work location",
				"fieldtype": "Link",
				"options": "Work Location",
				"insert_after": "custom_staff_kind",
				"depends_on": "eval:doc.custom_staff_kind=='Office' || doc.custom_staff_kind=='Production'",
			},
			{
				"fieldname": "custom_sales_person",
				"label": "Sales person",
				"fieldtype": "Link",
				"options": "Sales Person",
				"insert_after": "custom_work_location",
				"depends_on": "eval:doc.custom_staff_kind=='Van' || doc.custom_staff_kind=='Field sales'",
			},
		]
	if frappe.db.table_exists("Employee Checkin"):
		fields["Employee Checkin"] = [
			{"fieldname": "custom_accuracy", "label": "Accuracy (m)", "fieldtype": "Float", "insert_after": "longitude", "read_only": 1},
			{"fieldname": "custom_place", "label": "Place", "fieldtype": "Data", "insert_after": "custom_accuracy", "read_only": 1},
			{"fieldname": "custom_work_location", "label": "Work location", "fieldtype": "Link", "options": "Work Location", "insert_after": "custom_place", "read_only": 1},
			{"fieldname": "custom_place_pin", "label": "Place pin", "fieldtype": "Link", "options": "Place Pin", "insert_after": "custom_work_location", "read_only": 1},
			{"fieldname": "custom_photo", "label": "Photo", "fieldtype": "Attach Image", "insert_after": "custom_place_pin", "read_only": 1},
		]
	if fields:
		create_custom_fields(fields, update=True)
