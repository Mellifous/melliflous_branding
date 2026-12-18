# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Daily task reports, the team board, and the 50 m attendance check.

No Frappe import. The records module loads employees and punches and passes
them here. The allowed radius is never widened by GPS accuracy.
"""

from __future__ import annotations

import math
from datetime import date, datetime

OWNER_EMAIL = "akash@skgourmetspices.com"
TEAM_ROLE = "Team Manager"
HR_ROLE = "HR Manager"
RADIUS_M = 50
ACCURACY_M = 40
OFFICE_LAT = 26.649149
OFFICE_LNG = 84.924559
PHOTO_LIMIT = 5_000_000
MATCH_MAX = 0.6
FIELD_KINDS = frozenset({"Field sales", "Van"})
SITE_KINDS = frozenset({"Office", "Production"})
STAFF_KINDS = ("Field sales", "Office", "Production", "Van")
SEED_SITES = ("Office", "Bathna Plant")


def clean(value) -> str:
	return " ".join(str(value or "").split())


def sees_team(user, email, roles) -> bool:
	"""Administrator, System Manager, Team Manager, HR Manager, and AJ."""
	name = clean(user)
	if name == "Administrator":
		return True
	held = {clean(role) for role in roles or []}
	if "System Manager" in held or TEAM_ROLE in held or HR_ROLE in held:
		return True
	blob = f"{name} {clean(email)}".casefold()
	return OWNER_EMAIL.casefold() in blob


def as_date(value):
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	text = clean(value)
	if len(text) >= 10:
		try:
			return date.fromisoformat(text[:10])
		except ValueError:
			return None
	return None


def whole(value) -> int:
	try:
		return int(float(value or 0))
	except (TypeError, ValueError):
		return 0


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def _coord(value):
	if value is None or clean(value) == "":
		return None
	try:
		return float(value)
	except (TypeError, ValueError):
		return None


def haversine_m(lat1, lon1, lat2, lon2) -> float:
	"""Metres between two WGS84 points."""
	radius = 6_371_000
	phi1, phi2 = math.radians(lat1), math.radians(lat2)
	dphi = math.radians(lat2 - lat1)
	dlambda = math.radians(lon2 - lon1)
	arc = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
	return 2 * radius * math.asin(math.sqrt(arc))


def strike_rate(productive, visited) -> float:
	visited_n = whole(visited)
	if not visited_n:
		return 0.0
	return round(whole(productive) / visited_n * 100, 2)


def prepare_daily(row, viewer_employee, sees_all, duplicate) -> dict:
	"""Rules for one Daily Task Report. Van staff stay on the Van Daily Report."""
	errors = []
	kind = clean(row.get("staff_kind"))
	if kind == "Van":
		errors.append("Van staff file a Van Daily Report, not this form.")
	elif kind not in STAFF_KINDS:
		errors.append("Pick a staff type.")
	if not clean(row.get("employee")):
		errors.append("Pick the employee.")
	if not as_date(row.get("date")):
		errors.append("Pick the date.")
	if not sees_all and clean(row.get("employee")) != clean(viewer_employee):
		errors.append("You can file only your own day.")
	if duplicate:
		errors.append("This employee already has a report for that day.")
	return {"errors": errors, "strike_rate": strike_rate(row.get("productive_counters"), row.get("counters_visited"))}


def photo_error(data_url) -> str:
	raw = str(data_url or "").strip()
	if not raw.startswith("data:image/jpeg") and not raw.startswith("data:image/png"):
		return "Take a live photo. A saved picture is not accepted."
	if "," not in raw or len(raw.split(",", 1)[1]) < 32:
		return "Take a live photo. A saved picture is not accepted."
	if len(raw) > PHOTO_LIMIT:
		return "That photo is too large. Take it again."
	return ""


def _no(message) -> dict:
	return {"ok": False, "message": message}


def face_verdict(has_reference, score) -> dict:
	"""Match status from the browser distance. Lower distance is a closer face.

	face-api.js treats a Euclidean distance at or under 0.6 as the same person.
	No reference photo cannot match, so the punch waits for a person to decide.
	"""
	if not has_reference:
		return {"status": "No reference photo", "score": None}
	try:
		distance = float(score)
	except (TypeError, ValueError):
		return {"status": "Not matched", "score": None}
	if distance < 0 or distance > 2:
		return {"status": "Not matched", "score": None}
	distance = round(distance, 3)
	if distance <= MATCH_MAX:
		return {"status": "Matched", "score": distance}
	return {"status": "Not matched", "score": distance}


def office_site() -> dict:
	"""The office fence. Used when a person has no site pin of their own."""
	return {"name": "Office", "location_name": "Office", "latitude": OFFICE_LAT, "longitude": OFFICE_LNG}


def checkin_target(staff_kind, site, place) -> tuple:
	"""Where this punch is measured from. An approved shop pin wins. Otherwise the office."""
	kind = clean(staff_kind)
	if kind in FIELD_KINDS and isinstance(place, dict) and clean(place.get("status")) == "Approved":
		lat, lng = _coord(place.get("latitude")), _coord(place.get("longitude"))
		if lat is not None and lng is not None:
			return lat, lng, clean(place.get("place_name") or place.get("name")) or "Shop"
	if isinstance(site, dict):
		lat, lng = _coord(site.get("latitude")), _coord(site.get("longitude"))
		if lat is not None and lng is not None:
			return lat, lng, clean(site.get("location_name") or site.get("name")) or "Office"
	return OFFICE_LAT, OFFICE_LNG, "Office"


def staff_checkin_plan(users, employees) -> dict:
	"""Who gets the Employee role, and which desk users have no Employee record.

	Only an enabled System User with Employee.user_id set is granted Employee.
	Administrator, Guest, and anyone who already has System Manager are skipped.
	HR Manager is never granted. Employees are not created here.
	"""
	linked = set()
	unlinked_employees = []
	for row in employees or []:
		if not isinstance(row, dict):
			continue
		status = clean(row.get("status") or "Active")
		user_id = clean(row.get("user_id"))
		if user_id:
			linked.add(user_id.casefold())
		elif status in {"", "Active"}:
			unlinked_employees.append(
				{
					"employee": clean(row.get("name")),
					"employee_name": clean(row.get("employee_name")),
				}
			)
	grant = []
	missing = []
	for user in users or []:
		if not isinstance(user, dict) or not user.get("enabled"):
			continue
		name = clean(user.get("name"))
		if not name or name.casefold() in {"administrator", "guest"}:
			continue
		if clean(user.get("user_type") or "System User") != "System User":
			continue
		roles = {clean(role) for role in user.get("roles") or []}
		if "System Manager" in roles:
			continue
		email = clean(user.get("email"))
		keys = {name.casefold()}
		if email:
			keys.add(email.casefold())
		if keys & linked:
			if "Employee" not in roles:
				grant.append(name)
			continue
		missing.append({"user": name, "full_name": clean(user.get("full_name")), "email": email})
	return {"grant": grant, "missing": missing, "unlinked_employees": unlinked_employees}


def gps_problem(lat, lng, accuracy) -> bool:
	"""No fix, a denied or timed-out read, or a 0,0 coordinate."""
	acc = _coord(accuracy)
	here_lat, here_lng = _coord(lat), _coord(lng)
	if acc is None or acc <= 0:
		return True
	if here_lat is None or here_lng is None:
		return True
	if not (-90 <= here_lat <= 90) or not (-180 <= here_lng <= 180):
		return True
	return here_lat == 0 and here_lng == 0


def decide_checkin(
	staff_kind,
	log_type,
	lat,
	lng,
	accuracy,
	site,
	place,
	open_in,
	photo,
	assessment=None,
	face_status="Matched",
	face_score=None,
) -> dict:
	"""A sharp fix inside 50 m counts at once. A weak fix waits for approval.

	Accuracy never widens the radius. A sharp fix outside 50 m is refused.
	A fix worse than 40 m, or no fix at all, is saved as Pending Approval, with
	its photo, and does not count until an owner or a team manager approves it.
	A photo that is not the employee's picture, or an employee with no picture,
	waits the same way. A blurry, dark, bright, or faceless photo is refused.
	"""
	failed = photo_error(photo)
	if failed:
		return _no(failed)
	if assessment is None:
		from melliflous_branding.photo_check import assess_photo

		assessment = assess_photo(photo)
	if not assessment.get("ok"):
		return _no(assessment.get("error") or "Take it again.")
	failed_fix = gps_problem(lat, lng, accuracy)
	acc = _coord(accuracy)
	here_lat, here_lng = _coord(lat), _coord(lng)
	if failed_fix:
		if acc is None or acc < 0:
			acc = 0
		if here_lat is None or not (-90 <= here_lat <= 90):
			here_lat = 0
		if here_lng is None or not (-180 <= here_lng <= 180):
			here_lng = 0
	target_lat, target_lng, label = checkin_target(staff_kind, site, place)
	action = clean(log_type).upper()
	if action not in {"IN", "OUT"}:
		return _no("Choose check in or check out.")
	if action == "OUT" and not open_in:
		return _no("Check in before you check out.")
	if action == "IN" and open_in:
		return _no("Check out before you check in again.")
	if failed_fix:
		distance = 0
		weak = False
	else:
		distance = haversine_m(here_lat, here_lng, target_lat, target_lng)
		weak = acc > ACCURACY_M
		if not weak and distance > RADIUS_M:
			return _no(f"You are {math.ceil(distance)} m away. Check in only works within 50 m.")
	reasons = []
	if failed_fix:
		reasons.append("GPS failed")
	elif weak:
		reasons.append("Weak GPS")
	return {
		"ok": True,
		"distance": round(distance, 1),
		"place": label,
		"log_type": action,
		"status": "Pending Approval" if reasons else "Approved",
		"hold_reason": ". ".join(reasons),
		"face_match_status": face_status,
		"face_match_score": face_score,
		"photo_quality_ok": True,
		"accuracy": acc,
		"latitude": here_lat,
		"longitude": here_lng,
	}


def waiting_block(pending) -> str:
	"""One weak punch at a time. It does not count while it is waiting."""
	if pending:
		return "A check-in is already waiting for approval."
	return ""


def visible_employee_ids(rows) -> list:
	"""Ids for the people on the team list. Those rows are keyed by name."""
	found = []
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		name = clean(row.get("name") or row.get("employee"))
		if name and name not in found:
			found.append(name)
	return found


def punches_for_team(punches, employee_ids, sees_all) -> list:
	"""Owners see every waiting punch. A manager sees only their own team."""
	if sees_all:
		return [row for row in punches or [] if isinstance(row, dict)]
	allowed = {clean(name) for name in employee_ids or [] if clean(name)}
	return [row for row in punches or [] if isinstance(row, dict) and clean(row.get("employee")) in allowed]


def manual_mark(employee, day, log_type, note, is_owner) -> dict:
	"""An owner can write a punch by hand. The note is required."""
	if not is_owner:
		return _no("Only AJ or a System Manager can mark attendance.")
	if not clean(employee):
		return _no("Pick the employee.")
	if not as_date(day):
		return _no("Pick the date.")
	action = clean(log_type).upper()
	if action not in {"IN", "OUT"}:
		return _no("Choose check in or check out.")
	if not clean(note):
		return _no("Write why you are marking this attendance.")
	return {"ok": True, "employee": clean(employee), "day": str(as_date(day)), "log_type": action, "note": clean(note)}


def review_checkin(current, decision, sees_all) -> dict:
	"""Approve or reject a weak punch. AJ, a Team Manager, or an HR Manager may decide."""
	if not sees_all:
		return _no("Only AJ, a Team Manager, or an HR Manager can approve a check-in.")
	if clean(current) != "Pending Approval":
		return _no("That check-in is no longer waiting.")
	wanted = clean(decision)
	if wanted not in {"Approved", "Rejected"}:
		return _no("Choose approve or reject.")
	return {"ok": True, "status": wanted}


def request_block(status, previous, sees_all) -> str:
	"""An employee cannot mark their own weak punch approved."""
	allowed = {"Pending Approval", "Approved", "Rejected"}
	wanted = clean(status) or "Pending Approval"
	before = clean(previous) or "Pending Approval"
	if wanted not in allowed:
		return "Status must be Pending Approval, Approved, or Rejected."
	if before in {"Approved", "Rejected"} and wanted != before:
		return "That check-in is no longer waiting."
	if wanted != before and not sees_all:
		return "Only AJ, a Team Manager, or an HR Manager can approve a check-in."
	return ""


def propose_pin(place_name, lat, lng, accuracy, sees_all, status="Pending") -> dict:
	"""A new pin is Pending unless AJ, a Team Manager, or an HR Manager saves it as Approved."""
	if not clean(place_name):
		return _no("Name the shop or market.")
	acc = _coord(accuracy)
	if acc is None or acc < 0 or acc > ACCURACY_M:
		return _no("Location is not accurate enough to save a pin. Try again in the open.")
	if _coord(lat) is None or _coord(lng) is None:
		return _no("Turn on location and try again.")
	wanted = clean(status) or "Pending"
	if wanted not in {"Pending", "Approved"}:
		return _no("Status must be Pending or Approved.")
	if wanted == "Approved" and not sees_all:
		return _no("Only AJ, a Team Manager, or an HR Manager can approve a place pin.")
	return {
		"ok": True,
		"status": wanted if sees_all else "Pending",
		"latitude": float(lat),
		"longitude": float(lng),
		"place_name": clean(place_name),
	}


def pin_block(status, previous, sees_all) -> str:
	"""Field staff cannot approve a pin or edit one that is already approved."""
	wanted = clean(status) or "Pending"
	before = clean(previous)
	if wanted not in {"Pending", "Approved"}:
		return "Status must be Pending or Approved."
	if wanted == "Approved" and before != "Approved" and not sees_all:
		return "Only AJ, a Team Manager, or an HR Manager can approve a place pin."
	if before == "Approved" and not sees_all:
		return "An approved pin can only be changed by AJ, a Team Manager, or an HR Manager."
	return ""


def _same_day(value, day) -> bool:
	return bool(day and as_date(value) == day)


def _van_report(employee, reports, day):
	keys = {
		clean(employee.get("sales_person")).casefold(),
		clean(employee.get("employee_name")).casefold(),
		clean(employee.get("name")).casefold(),
	}
	keys.discard("")
	for row in reports or []:
		if not isinstance(row, dict) or not _same_day(row.get("date"), day):
			continue
		if whole(row.get("docstatus")) == 2:
			continue
		who = clean(row.get("worked_by")).casefold()
		if who and who in keys:
			return clean(row.get("name"))
	return ""


def _task_report(employee, tasks, day):
	for row in tasks or []:
		if not isinstance(row, dict) or not _same_day(row.get("date"), day):
			continue
		if whole(row.get("docstatus")) == 2:
			continue
		if clean(row.get("employee")) == clean(employee.get("name")):
			return clean(row.get("name"))
	return ""


def _clock(value) -> str:
	text = str(value or "").strip()
	if len(text) >= 16 and text[10] in {" ", "T"}:
		return text[11:16]
	return text


def task_counts(todos, user, day) -> tuple[int, int]:
	open_n = overdue = 0
	person = clean(user)
	if not person or not day:
		return 0, 0
	for row in todos or []:
		if not isinstance(row, dict) or clean(row.get("allocated_to")) != person:
			continue
		if clean(row.get("status") or "Open") != "Open":
			continue
		open_n += 1
		due = as_date(row.get("date"))
		if due and due < day:
			overdue += 1
	return open_n, overdue


def team_employees(employees, company, allowed, sees_all) -> tuple[list, dict, int]:
	"""Active employees this person may see.

	A company narrows the list only when the employee has a company. An employee
	with no company stays visible. Someone who does not see every company only
	gets the companies on their User Permission.
	"""
	chosen = clean(company)
	if chosen.casefold() in {"all", "all companies"}:
		chosen = ""
	allowed_set = {clean(name) for name in allowed or [] if clean(name)}
	permitted = []
	other = 0
	for row in employees or []:
		if not isinstance(row, dict):
			continue
		if clean(row.get("status") or "Active") not in {"", "Active"}:
			other += 1
			continue
		row_company = clean(row.get("company"))
		if not sees_all:
			if not allowed_set or (row_company and row_company not in allowed_set):
				continue
		permitted.append(row)
	counts = {}
	for row in permitted:
		key = clean(row.get("company")) or "No company"
		counts[key] = counts.get(key, 0) + 1
	if not chosen:
		visible = permitted
	else:
		visible = [row for row in permitted if not clean(row.get("company")) or clean(row.get("company")) == chosen]
	return visible, counts, other


def team_empty_reason(company, visible, counts, other=0, read_error="") -> str:
	"""Why the team list is empty. Blank when there are rows to show."""
	if read_error:
		return clean(read_error)
	if visible:
		return ""
	chosen = clean(company)
	total = sum((counts or {}).values())
	if chosen and total:
		return f"No Active Employee records for {chosen}."
	if chosen and not total:
		return f"No Active Employee records for {chosen}."
	if not total and other:
		return f"No Active Employee records. {other} employees have another status."
	if not total:
		return "No Active Employee records."
	return "No Active Employee records you can see."


def team_board(employees, tasks, van_reports, punches, todos, day) -> list:
	"""One row per active employee for the team page."""
	day_d = as_date(day)
	rows = []
	for employee in employees or []:
		if not isinstance(employee, dict):
			continue
		if clean(employee.get("status") or "Active") not in {"", "Active"}:
			continue
		kind = clean(employee.get("staff_kind"))
		if kind == "Van":
			report_name = _van_report(employee, van_reports, day_d)
			report_doctype = "Van Daily Report" if report_name else ""
		else:
			report_name = _task_report(employee, tasks, day_d)
			report_doctype = "Daily Task Report" if report_name else ""
		mine = [
			row
			for row in punches or []
			if isinstance(row, dict) and clean(row.get("employee")) == clean(employee.get("name")) and _same_day(row.get("time"), day_d)
		]
		mine.sort(key=lambda row: str(row.get("time") or ""))
		ins = [row for row in mine if clean(row.get("log_type")).upper() == "IN"]
		outs = [row for row in mine if clean(row.get("log_type")).upper() == "OUT"]
		latest = mine[-1] if mine else {}
		open_tasks, overdue = task_counts(todos, employee.get("user_id"), day_d)
		rows.append(
			{
				"employee": clean(employee.get("name")),
				"label": clean(employee.get("employee_name") or employee.get("name")),
				"staff_kind": kind or "Type not set",
				"company": clean(employee.get("company")),
				"filed": bool(report_name),
				"report_doctype": report_doctype,
				"report_name": report_name,
				"check_in": _clock(ins[0].get("time")) if ins else "",
				"check_out": _clock(outs[-1].get("time")) if outs else "",
				"place": clean(latest.get("place")),
				"photo": clean(latest.get("photo")),
				"needs_photo": not clean(employee.get("image")),
				"open_tasks": open_tasks,
				"overdue_tasks": overdue,
				"person": clean(employee.get("user_id") or employee.get("employee_name") or employee.get("name")),
			}
		)
	rows.sort(key=lambda row: row["label"].casefold())
	return rows


def missing_notice(rows, day) -> str:
	"""Desk text for AJ. Empty when every active employee has filed."""
	missing = [clean(row.get("label")) for row in rows or [] if not row.get("filed")]
	missing = [name for name in missing if name]
	if not missing:
		return ""
	return f"Daily reports missing for {as_date(day) or day}: " + ", ".join(missing)
