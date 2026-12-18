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
	clean,
	decide_checkin,
	manual_mark,
	punches_for_team,
	visible_employee_ids,
	missing_notice,
	pin_block,
	prepare_daily,
	propose_pin,
	request_block,
	review_checkin,
	sees_team,
	team_board,
	team_employees,
	team_empty_reason,
	waiting_block,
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
		frappe.throw(_("Only AJ, a Team Manager, or an HR Manager can open the team."), frappe.PermissionError)


def _employee_of(user) -> str:
	if not frappe.db.table_exists("Employee"):
		return ""
	return frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name") or ""


def _employee_row(name) -> dict:
	if not name or not frappe.db.table_exists("Employee"):
		return {}
	fields = ["name", "employee_name", "user_id", "status"]
	meta = frappe.get_meta("Employee")
	for extra in ("custom_staff_kind", "custom_work_location", "custom_sales_person", "image"):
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
		"company": row.get("company") or "",
		"staff_kind": row.get("custom_staff_kind") or "",
		"work_location": row.get("custom_work_location") or "",
		"sales_person": row.get("custom_sales_person") or "",
		"image": row.get("image") or "",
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
		"pending": _open_request(employee.get("name")) if employee else None,
		"reference_photo": employee.get("image") or "",
	}


@frappe.whitelist()
def team_today(company=None) -> dict:
	"""Active employees the viewer may see. Blank company means all of those.

	AJ, Administrator, and System Manager default to every company. The desk
	header company is not applied here. A chosen company hides only employees
	who belong to a different company.
	"""
	_require_team()
	from melliflous_branding.company_records import refuse_company, viewer

	view = viewer()
	chosen = clean(company)
	if chosen.casefold() in {"all", "all companies"}:
		chosen = ""
	if chosen:
		refuse_company(chosen)
	day = frappe.utils.today()
	employees, read_error = _read_employees()
	visible, counts, other = team_employees(employees, chosen, view["companies"], view["all"])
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
	return {
		"day": str(day),
		"company": chosen,
		"companies": _company_choices(view),
		"counts": counts,
		"empty_reason": team_empty_reason(chosen, visible, counts, other, read_error),
		"rows": team_board(visible, tasks, vans, _punches("", day), todos, day),
		"pending_pins": pending,
		"pending_punches": punches_for_team(_pending_punches(), visible_employee_ids(visible), view["all"]),
		"can_mark": bool(view["all"]),
	}


@frappe.whitelist()
def attendance_badge() -> dict:
	"""Checked-in today and weak punches waiting. Empty when the person cannot see the team."""
	if not _sees():
		return {}
	day = frappe.utils.today()
	start, end = f"{day} 00:00:00", f"{day} 23:59:59"
	checked = 0
	if frappe.db.table_exists("Employee Checkin"):
		checked = frappe.db.sql(
			"""select count(distinct employee) from `tabEmployee Checkin`
			where log_type = 'IN' and time between %s and %s""",
			(start, end),
		)[0][0]
	pending = 0
	if frappe.db.table_exists("Checkin Request"):
		pending = frappe.db.sql(
			"select count(*) from `tabCheckin Request` where status = 'Pending Approval'"
		)[0][0]
	return {"checked_in": int(checked or 0), "pending": int(pending or 0)}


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
def punch(log_type, latitude, longitude, accuracy, photo, place_pin=None, face_match_score=None, capture_seconds=None) -> dict:
	user = _user()
	employee = _employee_row(_employee_of(user))
	if not employee:
		frappe.throw(_("Your user is not linked to an Employee."))
	held = waiting_block(_open_request(employee["name"]))
	if held:
		frappe.throw(_(held))
	day = frappe.utils.today()
	punches = _punches(employee["name"], day)
	open_in = bool(punches) and (punches[-1].get("log_type") or "").upper() == "IN"
	site = _site(employee.get("work_location"))
	place = _place(place_pin)
	from melliflous_branding.photo_check import assess_photo

	assessment = assess_photo(photo)
	decision = decide_checkin(
		employee.get("staff_kind"),
		log_type,
		latitude,
		longitude,
		accuracy,
		site or _office_pin(),
		place,
		open_in,
		photo,
		assessment=assessment,
		face_status="Matched",
	)
	decision["capture_seconds"] = _seconds(capture_seconds)
	if not decision["ok"]:
		frappe.throw(_(decision["message"]))
	if decision["status"] == "Pending Approval":
		return _hold_punch(employee, decision, photo, place, site)
	if not frappe.db.table_exists("Employee Checkin"):
		frappe.throw(_("Attendance is not installed on this site yet."))
	doc = _insert_checkin(employee, decision, place, site, now_datetime())
	url = _attach_photo(doc.doctype, doc.name, photo)
	if url and frappe.get_meta("Employee Checkin").has_field("custom_photo"):
		doc.db_set("custom_photo", url)
	return {
		"name": doc.name,
		"log_type": doc.log_type,
		"place": decision["place"],
		"photo": url,
		"status": "Approved",
		"face_match_status": decision.get("face_match_status") or "",
		"face_match_score": decision.get("face_match_score"),
	}


def _insert_checkin(employee, decision, place, site, when):
	payload = {
		"doctype": "Employee Checkin",
		"employee": employee["name"],
		"log_type": decision["log_type"],
		"time": when,
		"device_id": "melliflous-checkin",
	}
	meta = frappe.get_meta("Employee Checkin")
	if meta.has_field("latitude"):
		payload["latitude"] = decision["latitude"]
	if meta.has_field("longitude"):
		payload["longitude"] = decision["longitude"]
	if meta.has_field("custom_accuracy"):
		payload["custom_accuracy"] = decision["accuracy"]
	if meta.has_field("custom_place"):
		payload["custom_place"] = decision["place"]
	if meta.has_field("custom_place_pin") and place:
		payload["custom_place_pin"] = place.get("name")
	if meta.has_field("custom_work_location") and site:
		payload["custom_work_location"] = site.get("name")
	if meta.has_field("photo_quality_ok"):
		payload["photo_quality_ok"] = 1 if decision.get("photo_quality_ok") else 0
	if meta.has_field("face_match_score") and decision.get("face_match_score") is not None:
		payload["face_match_score"] = decision.get("face_match_score")
	if meta.has_field("face_match_status"):
		payload["face_match_status"] = decision.get("face_match_status") or ""
	if meta.has_field("capture_seconds") and decision.get("capture_seconds") is not None:
		payload["capture_seconds"] = decision.get("capture_seconds")
	if meta.has_field("manual_note") and decision.get("manual_note"):
		payload["manual_note"] = decision.get("manual_note")
	if meta.has_field("marked_by") and decision.get("marked_by"):
		payload["marked_by"] = decision.get("marked_by")
	if meta.has_field("custom_employee_photo") and employee.get("image"):
		payload["custom_employee_photo"] = employee.get("image")
	doc = frappe.get_doc(payload)
	doc.insert(ignore_permissions=True)
	return doc


def _copy_face_fields(checkin, request) -> None:
	meta = frappe.get_meta("Employee Checkin")
	if meta.has_field("photo_quality_ok"):
		checkin.db_set("photo_quality_ok", 1)
	if meta.has_field("face_match_score") and request.face_match_score is not None:
		checkin.db_set("face_match_score", request.face_match_score)
	if meta.has_field("face_match_status"):
		checkin.db_set("face_match_status", request.face_match_status or "")
	if meta.has_field("capture_seconds") and request.get("capture_seconds") is not None:
		checkin.db_set("capture_seconds", request.capture_seconds)


def _hold_punch(employee, decision, photo, place, site) -> dict:
	"""A weak fix is stored and does not become an Employee Checkin yet."""
	payload = {
		"doctype": "Checkin Request",
		"employee": employee["name"],
		"employee_name": employee.get("employee_name") or "",
		"log_type": decision["log_type"],
		"punch_time": now_datetime(),
		"latitude": decision["latitude"],
		"longitude": decision["longitude"],
		"accuracy": decision["accuracy"],
		"distance": decision["distance"],
		"place": decision["place"],
		"status": "Pending Approval",
		"face_match_status": decision.get("face_match_status") or "",
		"hold_reason": decision.get("hold_reason") or "",
		"reference_photo": employee.get("image") or "",
	}
	if decision.get("face_match_score") is not None:
		payload["face_match_score"] = decision.get("face_match_score")
	if decision.get("capture_seconds") is not None:
		payload["capture_seconds"] = decision.get("capture_seconds")
	if place and place.get("name"):
		payload["place_pin"] = place["name"]
	if site and site.get("name"):
		payload["work_location"] = site["name"]
	doc = frappe.get_doc(payload)
	doc.insert(ignore_permissions=True)
	url = _attach_photo(doc.doctype, doc.name, photo)
	if url:
		doc.db_set("photo", url)
	return {
		"name": doc.name,
		"log_type": doc.log_type,
		"place": decision["place"],
		"photo": url,
		"status": "Pending Approval",
		"distance": decision["distance"],
		"accuracy": decision["accuracy"],
		"hold_reason": decision.get("hold_reason") or "",
		"face_match_status": decision.get("face_match_status") or "",
	}


def _open_request(employee):
	if not employee or not frappe.db.table_exists("Checkin Request"):
		return None
	rows = frappe.get_all(
		"Checkin Request",
		filters={"employee": employee, "status": "Pending Approval"},
		fields=["name", "log_type", "status", "place", "accuracy", "distance", "photo"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def _pending_punches() -> list:
	if not frappe.db.table_exists("Checkin Request"):
		return []
	return frappe.get_all(
		"Checkin Request",
		filters={"status": "Pending Approval"},
		fields=["name", "employee", "employee_name", "log_type", "place", "accuracy", "distance", "photo", "latitude", "longitude", "face_match_score", "face_match_status", "hold_reason", "reference_photo"],
		order_by="creation asc",
		limit=0,
	)


@frappe.whitelist()
def approve_checkin(name) -> dict:
	return _decide_request(name, "Approved")


def _seconds(value):
	try:
		seconds = float(value)
	except (TypeError, ValueError):
		return None
	if seconds < 0 or seconds > 30:
		return None
	return round(seconds, 1)


def _may_review(employee) -> bool:
	from melliflous_branding.company_records import viewer

	view = viewer()
	if view["all"]:
		return True
	employees, _error = _read_employees()
	visible, _counts, _other = team_employees(employees, "", view["companies"], False)
	return clean(employee) in {clean(row.get("name")) for row in visible}


@frappe.whitelist()
def mark_attendance(employee, day, log_type, note) -> dict:
	"""An owner writes a punch by hand. The note says why."""
	from melliflous_branding.company_records import viewer

	view = viewer()
	result = manual_mark(employee, day, log_type, note, view["all"])
	if not result["ok"]:
		frappe.throw(_(result["message"]))
	if not frappe.db.exists("Employee", result["employee"]):
		frappe.throw(_("That employee was not found."))
	if not frappe.db.table_exists("Employee Checkin"):
		frappe.throw(_("Attendance is not installed on this site yet."))
	clock = "09:00:00" if result["log_type"] == "IN" else "18:00:00"
	made = _insert_checkin(
		{"name": result["employee"]},
		{
			"log_type": result["log_type"],
			"latitude": 0,
			"longitude": 0,
			"accuracy": 0,
			"place": "Marked manually",
			"manual_note": result["note"],
			"marked_by": _user(),
		},
		None,
		None,
		f"{result['day']} {clock}",
	)
	return {"name": made.name, "marked_by": _user(), "note": result["note"]}


@frappe.whitelist()
def reject_checkin(name, reason=None) -> dict:
	if not clean(reason):
		frappe.throw(_("Write why you are rejecting this."))
	return _decide_request(name, "Rejected", reason)


def _decide_request(name, decision, reason="") -> dict:
	_require_team()
	if not name or not frappe.db.exists("Checkin Request", name):
		frappe.throw(_("That check-in was not found."))
	doc = frappe.get_doc("Checkin Request", name)
	if not _may_review(doc.employee):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	result = review_checkin(doc.status, decision, True)
	if not result["ok"]:
		frappe.throw(_(result["message"]))
	checkin_name = ""
	if result["status"] == "Approved":
		if not frappe.db.table_exists("Employee Checkin"):
			frappe.throw(_("Attendance is not installed on this site yet."))
		day = frappe.utils.getdate(doc.punch_time)
		punches = _punches(doc.employee, day)
		open_in = bool(punches) and (punches[-1].get("log_type") or "").upper() == "IN"
		if doc.log_type == "OUT" and not open_in:
			frappe.throw(_("Check in before you check out."))
		if doc.log_type == "IN" and open_in:
			frappe.throw(_("Check out before you check in again."))
		made = _insert_checkin(
			{"name": doc.employee},
			{
				"log_type": doc.log_type,
				"latitude": doc.latitude,
				"longitude": doc.longitude,
				"accuracy": doc.accuracy,
				"place": doc.place,
			},
			{"name": doc.place_pin} if doc.place_pin else None,
			{"name": doc.work_location} if doc.work_location else None,
			doc.punch_time,
		)
		checkin_name = made.name
		url = _copy_photo(doc.doctype, doc.name, made.doctype, made.name)
		if url and frappe.get_meta("Employee Checkin").has_field("custom_photo"):
			made.db_set("custom_photo", url)
		_copy_face_fields(made, doc)
	doc.status = result["status"]
	if result["status"] == "Rejected":
		doc.reject_reason = clean(reason)
	doc.approved_by = _user()
	doc.approved_on = now_datetime()
	doc.checkin_name = checkin_name
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status, "approved_by": doc.approved_by, "approved_on": str(doc.approved_on)}


def prepare_checkin_request(doc) -> None:
	previous = ""
	if doc.name and not doc.get("__islocal") and frappe.db.exists("Checkin Request", doc.name):
		previous = frappe.db.get_value("Checkin Request", doc.name, "status") or ""
	block = request_block(doc.status, previous, _sees())
	if block:
		frappe.throw(_(block))
	if doc.employee and not doc.employee_name:
		doc.employee_name = frappe.db.get_value("Employee", doc.employee, "employee_name")


def checkin_permission_query(user=None) -> str:
	user = _user(user)
	if _sees(user):
		return ""
	employee = _employee_of(user)
	if not employee:
		return "1=0"
	return f"`tabCheckin Request`.employee = {frappe.db.escape(employee)}"


def has_checkin_permission(doc, ptype="read", user=None) -> bool:
	if _sees(user):
		return True
	if ptype != "read":
		return False
	return bool(doc.employee) and doc.employee == _employee_of(_user(user))


def _copy_photo(source_doctype, source_name, target_doctype, target_name) -> str:
	file_name = frappe.db.get_value("File", {"attached_to_doctype": source_doctype, "attached_to_name": source_name}, "name")
	if not file_name:
		return ""
	src = frappe.get_doc("File", file_name)
	clone = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": src.file_name,
			"attached_to_doctype": target_doctype,
			"attached_to_name": target_name,
			"is_private": 1,
			"content": src.get_content(),
		}
	)
	clone.save(ignore_permissions=True)
	return clone.file_url or ""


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
		_read_employees()[0],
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


def _read_employees() -> tuple[list, str]:
	"""Read Employee rows with a direct select.

	The desk company, division, user id, and staff type are not filters. get_all
	was still returning no rows on the live desk, so this reads the table itself.
	"""
	if not frappe.db.table_exists("Employee"):
		return [], "The Employee list is not installed on this site."
	columns = set(frappe.db.get_table_columns("Employee") or [])
	wanted = [
		"name",
		"employee_name",
		"user_id",
		"status",
		"company",
		"custom_staff_kind",
		"custom_work_location",
		"custom_sales_person",
		"image",
	]
	fields = [field for field in wanted if field in columns]
	if "name" not in fields:
		return [], "Employee records could not be read."
	quoted = ", ".join(f"`{field}`" for field in fields)
	try:
		rows = frappe.db.sql(f"select {quoted} from `tabEmployee`", as_dict=True)
	except Exception:
		frappe.log_error(title="Team employees")
		return [], "Employee records could not be read."
	return [_plain_employee(row) for row in rows or []], ""


def _company_choices(view) -> list:
	if not frappe.db.table_exists("Company"):
		return []
	try:
		rows = frappe.db.sql("select name from `tabCompany` order by name asc", as_dict=True)
	except Exception:
		return []
	names = [clean(row.get("name")) for row in rows or [] if clean(row.get("name"))]
	if view.get("all"):
		return names
	allowed = {clean(name) for name in view.get("companies") or []}
	return [name for name in names if name in allowed]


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
	from melliflous_branding.migrate_safe import run_migrate_step

	run_migrate_step("Team role", ensure_team_role)
	run_migrate_step("AJ team role", _grant_aj)
	run_migrate_step("Work locations", _seed_sites)
	run_migrate_step("Attendance fields", _custom_fields)
	run_migrate_step("Office pin", _pin_office)
	run_migrate_step("Employee role", _grant_employee_roles)
	run_migrate_step("Employee Checkin permission", _employee_checkin_create)


def ensure_staff_checkin() -> None:
	"""Employee role for linked staff, the office pin, and check-in create. Safe to repeat."""
	ensure_team()


def _office_pin() -> dict:
	from melliflous_branding.daily import office_site

	return office_site()


def _pin_office() -> None:
	"""Set the Office row on our Work Location doctype. It has latitude and longitude."""
	from melliflous_branding.daily import OFFICE_LAT, OFFICE_LNG

	if not frappe.db.table_exists("Work Location"):
		return
	if not frappe.db.has_column("Work Location", "latitude") or not frappe.db.has_column("Work Location", "longitude"):
		return
	if not frappe.db.exists("Work Location", "Office"):
		frappe.get_doc(
			{
				"doctype": "Work Location",
				"location_name": "Office",
				"latitude": OFFICE_LAT,
				"longitude": OFFICE_LNG,
			}
		).insert(ignore_permissions=True)
		return
	current = frappe.db.get_value("Work Location", "Office", ["latitude", "longitude"], as_dict=True) or {}
	if current.get("latitude") == OFFICE_LAT and current.get("longitude") == OFFICE_LNG:
		return
	frappe.db.set_value(
		"Work Location",
		"Office",
		{"latitude": OFFICE_LAT, "longitude": OFFICE_LNG},
		update_modified=False,
	)


def _grant_employee_roles() -> None:
	from melliflous_branding.daily import staff_checkin_plan

	if not frappe.db.table_exists("User") or not frappe.db.table_exists("Employee"):
		return
	if not frappe.db.exists("Role", "Employee"):
		return
	users = frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User"},
		fields=["name", "email", "full_name", "enabled", "user_type"],
		limit=0,
	)
	roles = {}
	if frappe.db.table_exists("Has Role"):
		for row in frappe.get_all("Has Role", filters={"parenttype": "User"}, fields=["parent", "role"], limit=0) or []:
			roles.setdefault(row.parent, []).append(row.role)
	for user in users or []:
		user["roles"] = roles.get(user.name, [])
	employees = frappe.get_all("Employee", fields=["name", "employee_name", "user_id", "status"], limit=0)
	from melliflous_branding.migrate_safe import note_migrate_failure

	plan = staff_checkin_plan(users, employees)
	for name in plan["grant"]:
		try:
			_give_employee_role(name)
		except Exception:
			note_migrate_failure(f"Employee role {name}")
	if plan["missing"] or plan["unlinked_employees"]:
		from melliflous_branding.migrate_safe import note_migrate_failure

		# Recorded for AJ. A failure here must not abort migrate.
		try:
			frappe.log_error(title="Staff without an Employee", message=frappe.as_json(plan))
		except Exception:
			note_migrate_failure("Staff without an Employee")


def _give_employee_role(name: str) -> None:
	"""Add Employee without saving the User.

	On v16 the roles come from the role_profiles child table. User.save()
	rebuilds the role list from those profiles and drops Employee. It also
	raises when a profile row points at a missing Role Profile. Clearing the
	profile rows directly leaves the other Has Role rows in place.
	"""
	if "System Manager" in set(frappe.get_roles(name) or []):
		return
	if frappe.db.has_column("User", "role_profile_name"):
		frappe.db.set_value("User", name, "role_profile_name", None, update_modified=False)
	if frappe.db.table_exists("User Role Profile"):
		frappe.db.delete("User Role Profile", {"parent": name, "parenttype": "User"})
	if frappe.db.exists("Has Role", {"parent": name, "parenttype": "User", "role": "Employee"}):
		return
	frappe.get_doc(
		{
			"doctype": "Has Role",
			"parent": name,
			"parenttype": "User",
			"parentfield": "roles",
			"role": "Employee",
		}
	).insert(ignore_permissions=True)


def _employee_checkin_create() -> None:
	"""The Employee role can create a check-in. Other roles are left as they are."""
	doctype = "Employee Checkin"
	if not frappe.db.exists("DocType", doctype):
		return
	custom = frappe.db.table_exists("Custom DocPerm") and frappe.db.exists("Custom DocPerm", {"parent": doctype})
	table = "Custom DocPerm" if custom else "DocPerm"
	if not frappe.db.table_exists(table):
		return
	name = frappe.db.get_value(table, {"parent": doctype, "role": "Employee", "permlevel": 0}, "name")
	if name:
		frappe.db.set_value(table, name, {"read": 1, "write": 1, "create": 1}, update_modified=False)
	else:
		frappe.get_doc(
			{
				"doctype": table,
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": "Employee",
				"permlevel": 0,
				"read": 1,
				"write": 1,
				"create": 1,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)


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
	# The DocType row is the check. A cached table list can miss a table that exists.
	if frappe.db.exists("DocType", "Employee Checkin"):
		fields["Employee Checkin"] = [
			{"fieldname": "custom_accuracy", "label": "Accuracy (m)", "fieldtype": "Float", "insert_after": "longitude", "read_only": 1},
			{"fieldname": "custom_place", "label": "Place", "fieldtype": "Data", "insert_after": "custom_accuracy", "read_only": 1},
			{"fieldname": "custom_work_location", "label": "Work location", "fieldtype": "Link", "options": "Work Location", "insert_after": "custom_place", "read_only": 1},
			{"fieldname": "custom_place_pin", "label": "Place pin", "fieldtype": "Link", "options": "Place Pin", "insert_after": "custom_work_location", "read_only": 1},
			{
				"fieldname": "custom_checkin_section",
				"label": "Check-in Photo",
				"fieldtype": "Section Break",
				"insert_after": "skip_auto_attendance",
			},
			{
				"fieldname": "custom_photo",
				"label": "Check-in Photo",
				"fieldtype": "Attach Image",
				"insert_after": "custom_checkin_section",
				"read_only": 0,
			},
			{
				"fieldname": "custom_employee_photo",
				"label": "Employee photo",
				"fieldtype": "Attach Image",
				"insert_after": "custom_photo",
				"read_only": 0,
			},
			{"fieldname": "photo_quality_ok", "label": "Photo quality ok", "fieldtype": "Check", "insert_after": "custom_photo", "read_only": 1},
			{"fieldname": "face_match_score", "label": "Face match distance", "fieldtype": "Float", "precision": "3", "insert_after": "photo_quality_ok", "read_only": 1},
			{
				"fieldname": "face_match_status",
				"label": "Face match",
				"fieldtype": "Select",
				"options": "\nMatched\nNot matched\nNo reference photo",
				"insert_after": "face_match_score",
				"read_only": 1,
			},
			{"fieldname": "capture_seconds", "label": "Capture (s)", "fieldtype": "Float", "precision": "1", "insert_after": "face_match_status", "read_only": 1},
			{"fieldname": "manual_note", "label": "Manual note", "fieldtype": "Small Text", "insert_after": "capture_seconds", "read_only": 1},
			{"fieldname": "marked_by", "label": "Marked by", "fieldtype": "Link", "options": "User", "insert_after": "manual_note", "read_only": 1},
		]
	if fields:
		create_custom_fields(fields, update=True, ignore_validate=True)
	if frappe.db.exists("DocType", "Employee Checkin"):
		if not frappe.db.exists("Custom Field", {"dt": "Employee Checkin", "fieldname": "custom_photo"}):
			frappe.throw(_("Check-in Photo was not added to Employee Checkin."))
		frappe.clear_cache(doctype="Employee Checkin")
