# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.daily import (
	ACCURACY_M,
	OWNER_EMAIL,
	RADIUS_M,
	SEED_SITES,
	TEAM_ROLE,
	decide_checkin,
	request_block,
	review_checkin,
	waiting_block,
	haversine_m,
	missing_notice,
	photo_error,
	pin_block,
	prepare_daily,
	propose_pin,
	sees_team,
	strike_rate,
	team_board,
	team_employees,
	team_empty_reason,
)

PACKAGE = Path(__file__).resolve().parents[1]
OFFICE = {"name": "Office", "location_name": "Office", "latitude": 26.1, "longitude": 85.4}
PHOTO = "data:image/jpeg;base64," + ("a" * 40)


def near_office():
	return 26.1001, 85.4


class TeamTests(unittest.TestCase):
	def test_access_is_the_team_manager_role_and_aj(self):
		self.assertTrue(sees_team("Administrator", "", []))
		self.assertTrue(sees_team("Priti", "priti@skgourmetspices.com", ["System Manager"]))
		self.assertTrue(sees_team("Priti", "priti@skgourmetspices.com", [TEAM_ROLE]))
		self.assertTrue(sees_team("Akash", OWNER_EMAIL, ["Sales User"]))
		self.assertFalse(sees_team("Raju", "raju@example.com", ["Sales User"]))
		self.assertFalse(sees_team("Priti", "priti@skgourmetspices.com", ["Employee"]))

	def test_a_weak_fix_waits_and_a_sharp_fix_outside_50m_is_refused(self):
		self.assertEqual(RADIUS_M, 50)
		self.assertEqual(ACCURACY_M, 40)
		self.assertAlmostEqual(haversine_m(26.1, 85.4, 26.1, 85.4), 0, places=3)
		lat, lng = near_office()
		self.assertLess(haversine_m(lat, lng, 26.1, 85.4), 50)
		accepted = decide_checkin("Office", "IN", lat, lng, 12, OFFICE, None, False, PHOTO)
		self.assertTrue(accepted["ok"])
		self.assertEqual(accepted["status"], "Approved")
		far = decide_checkin("Office", "IN", 26.11, 85.4, 10, OFFICE, None, False, PHOTO)
		self.assertFalse(far["ok"])
		self.assertIn("50 m", far["message"])
		blurry = decide_checkin("Office", "IN", lat, lng, 40.1, OFFICE, None, False, PHOTO)
		self.assertTrue(blurry["ok"])
		self.assertEqual(blurry["status"], "Pending Approval")
		self.assertLess(blurry["distance"], 50)
		far_and_weak = decide_checkin("Office", "IN", 26.11, 85.4, 80, OFFICE, None, False, PHOTO)
		self.assertTrue(far_and_weak["ok"])
		self.assertEqual(far_and_weak["status"], "Pending Approval")
		self.assertGreater(far_and_weak["distance"], 50)
		sharp = decide_checkin("Office", "IN", lat, lng, 40, OFFICE, None, False, PHOTO)
		self.assertEqual(sharp["status"], "Approved")
		empty = decide_checkin("Office", "IN", lat, lng, 5, {"location_name": "Office"}, None, False, PHOTO)
		self.assertIn("no pin", empty["message"])
		self.assertIn("waiting", waiting_block({"name": "REQ-1"}))
		self.assertEqual(waiting_block(None), "")
		self.assertFalse(review_checkin("Pending Approval", "Approved", False)["ok"])
		approved = review_checkin("Pending Approval", "Approved", True)
		self.assertEqual(approved["status"], "Approved")
		rejected = review_checkin("Pending Approval", "Rejected", True)
		self.assertEqual(rejected["status"], "Rejected")
		self.assertIn("no longer waiting", review_checkin("Approved", "Rejected", True)["message"])
		self.assertIn("Team Manager", request_block("Approved", "Pending Approval", False))
		self.assertEqual(request_block("Approved", "Pending Approval", True), "")

	def test_field_staff_need_an_approved_pin_and_cannot_approve_their_own(self):
		place = {"name": "PIN-1", "place_name": "Market", "status": "Approved", "latitude": 26.1, "longitude": 85.4}
		pending = dict(place, status="Pending")
		refused = decide_checkin("Field sales", "IN", 26.1, 85.4, 8, None, pending, False, PHOTO)
		self.assertIn("approve", refused["message"])
		ok = decide_checkin("Van", "IN", 26.1, 85.4, 8, None, place, False, PHOTO)
		self.assertTrue(ok["ok"])
		missing = decide_checkin("Field sales", "IN", 26.1, 85.4, 8, None, None, False, PHOTO)
		self.assertIn("Choose", missing["message"])
		proposal = propose_pin("Market", 26.1, 85.4, 10, False, "Approved")
		self.assertFalse(proposal["ok"])
		saved = propose_pin("Market", 26.1, 85.4, 10, False, "Pending")
		self.assertEqual(saved["status"], "Pending")
		self.assertIn("approve", pin_block("Approved", "Pending", False))
		self.assertEqual(pin_block("Approved", "Pending", True), "")
		self.assertIn("approved pin", pin_block("Pending", "Approved", False).lower())

	def test_checkout_is_required_and_a_saved_picture_is_refused(self):
		out = decide_checkin("Office", "OUT", *near_office(), 10, OFFICE, None, False, PHOTO)
		self.assertIn("Check in before", out["message"])
		again = decide_checkin("Office", "IN", *near_office(), 10, OFFICE, None, True, PHOTO)
		self.assertIn("Check out", again["message"])
		done = decide_checkin("Office", "OUT", *near_office(), 10, OFFICE, None, True, PHOTO)
		self.assertTrue(done["ok"])
		self.assertIn("live photo", photo_error("hello"))
		self.assertEqual(photo_error(PHOTO), "")

	def test_van_staff_do_not_get_a_second_form_and_strike_is_automatic(self):
		van = prepare_daily({"employee": "E1", "date": "2026-11-30", "staff_kind": "Van"}, "E1", False, False)
		self.assertIn("Van Daily Report", van["errors"][0])
		own = prepare_daily(
			{"employee": "E2", "date": "2026-11-30", "staff_kind": "Field sales", "counters_visited": 10, "productive_counters": 4},
			"E1",
			False,
			False,
		)
		self.assertIn("only your own", own["errors"][0])
		filed = prepare_daily(
			{"employee": "E1", "date": "2026-11-30", "staff_kind": "Office", "counters_visited": 0},
			"E1",
			False,
			False,
		)
		self.assertEqual(filed["errors"], [])
		self.assertEqual(strike_rate(4, 10), 40)
		self.assertEqual(filed["strike_rate"], 0)

	def test_team_board_marks_missing_days_and_overdue_tasks(self):
		employees = [
			{"name": "E1", "employee_name": "Raju", "user_id": "raju@example.com", "status": "Active", "staff_kind": "Field sales"},
			{"name": "E2", "employee_name": "Mina", "user_id": "mina@example.com", "status": "Active", "staff_kind": "Van", "sales_person": "Mina"},
			{"name": "E3", "employee_name": "Old", "status": "Left", "staff_kind": "Office"},
			{"name": "E4", "employee_name": "No Type", "status": "Active"},
			{"name": "E5", "employee_name": "Blank Status", "status": ""},
		]
		tasks = [{"name": "T1", "employee": "E1", "date": "2026-11-30", "docstatus": 0}]
		vans = [{"name": "V1", "date": "2026-11-30", "worked_by": "Someone else", "docstatus": 1}]
		punches = [
			{"employee": "E1", "log_type": "IN", "time": "2026-11-30 09:05:00", "place": "Market", "photo": "/private/files/a.jpg"},
		]
		todos = [
			{"allocated_to": "raju@example.com", "status": "Open", "date": "2026-11-29"},
			{"allocated_to": "raju@example.com", "status": "Open", "date": "2026-12-01"},
			{"allocated_to": "raju@example.com", "status": "Closed", "date": "2026-11-01"},
		]
		rows = team_board(employees, tasks, vans, punches, todos, date(2026, 11, 30))
		by_name = {row["employee"]: row for row in rows}
		self.assertNotIn("E3", by_name)
		self.assertEqual(by_name["E4"]["staff_kind"], "Type not set")
		self.assertIn("E5", by_name)
		self.assertTrue(by_name["E1"]["filed"])
		self.assertEqual(by_name["E1"]["check_in"], "09:05")
		self.assertEqual(by_name["E1"]["check_out"], "")
		self.assertEqual(by_name["E1"]["open_tasks"], 2)
		self.assertEqual(by_name["E1"]["overdue_tasks"], 1)
		self.assertFalse(by_name["E2"]["filed"])
		self.assertEqual(by_name["E2"]["report_doctype"], "")
		notice = missing_notice(rows, "2026-11-30")
		self.assertIn("Mina", notice)
		self.assertNotIn("Raju", notice)
		self.assertEqual(missing_notice([{"label": "Raju", "filed": True}], "2026-11-30"), "")

	def test_company_filter_does_not_hide_people_without_a_company(self):
		rows = [
			{"name": "E1", "employee_name": "Raju", "status": "Active", "company": "MIMT"},
			{"name": "E2", "employee_name": "Mina", "status": "Active", "company": "Foods"},
			{"name": "E3", "employee_name": "Office", "status": "Active", "company": ""},
			{"name": "E4", "employee_name": "Left", "status": "Left", "company": "MIMT"},
		]
		everyone, counts, other = team_employees(rows, "", [], True)
		self.assertEqual({row["name"] for row in everyone}, {"E1", "E2", "E3"})
		self.assertEqual(counts["MIMT"], 1)
		self.assertEqual(counts["Foods"], 1)
		self.assertEqual(counts["No company"], 1)
		self.assertEqual(other, 1)
		self.assertEqual(team_empty_reason("", everyone, counts, other), "")
		mimt, _counts, _other = team_employees(rows, "MIMT", [], True)
		self.assertEqual({row["name"] for row in mimt}, {"E1", "E3"})
		self.assertEqual(team_empty_reason("MIMT", [], counts, 0), "No Active Employee records for MIMT.")
		self.assertEqual(team_empty_reason("", [], {}, 2), "No Active Employee records. 2 employees have another status.")
		self.assertEqual(team_empty_reason("", [], {}, 0), "No Active Employee records.")
		limited, limited_counts, _other = team_employees(rows, "", ["Foods"], False)
		self.assertEqual({row["name"] for row in limited}, {"E2", "E3"})
		self.assertNotIn("MIMT", limited_counts)
		none, none_counts, _other = team_employees(rows, "", [], False)
		self.assertEqual(none, [])
		self.assertEqual(none_counts, {})
		self.assertEqual(team_empty_reason("", none, none_counts, 0), "No Active Employee records.")

	def test_pages_and_the_seven_pm_note_are_wired_once(self):
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("0 19 * * *", hooks)
		self.assertIn("remind_missing_reports", hooks)
		records = (PACKAGE / "team_records.py").read_text()
		self.assertNotIn("sendmail", records)
		self.assertIn("OWNER_EMAIL", records)
		self.assertIn(OWNER_EMAIL, (PACKAGE / "daily.py").read_text())
		self.assertIn("Bathna Plant", str(SEED_SITES))
		check = (PACKAGE / "public" / "js" / "attendance_panel.js").read_text()
		self.assertIn("getUserMedia", check)
		self.assertGreater(check.index("getUserMedia"), check.index("function beginPunch"))
		self.assertIn('facingMode: "user"', check)
		self.assertIn("no location pin yet", check)
		self.assertIn("Pending approval", check)
		self.assertNotIn("not sharp enough", check)
		self.assertNotIn('type="file"', check)
		self.assertNotIn("type='file'", check)
		self.assertIn("melliflousMountAttendance", (PACKAGE / "melliflous_branding" / "page" / "check_in" / "check_in.js").read_text())
		team = (PACKAGE / "melliflous_branding" / "page" / "team" / "team.js").read_text()
		self.assertIn("melliflousMountAttendance", team)
		self.assertIn("employee-activity", team)
		self.assertIn("team-page", team)
		self.assertIn("All companies", team)
		self.assertIn("empty_reason", team)
		self.assertIn("tabEmployee", (PACKAGE / "team_records.py").read_text())
		self.assertIn("Type not set", (PACKAGE / "daily.py").read_text())
		self.assertNotIn('filters={"status": "Active"}', (PACKAGE / "team_records.py").read_text())
		self.assertIn('data-punch="approve"', team)
		self.assertIn('data-punch="reject"', team)
		self.assertIn("Checkin Request", (PACKAGE / "hooks.py").read_text())
		sidebar = json.loads((PACKAGE / "melliflous_branding" / "sidebar" / "melliflous_branding" / "melliflous_branding.json").read_text())
		labels = [item.get("label") for item in sidebar["items"]]
		self.assertEqual(labels.count("Team"), 1)
		self.assertEqual(labels.count("Check in"), 1)
		self.assertEqual(labels.count("Daily Task Report"), 1)
		van = json.loads((PACKAGE / "melliflous_branding" / "doctype" / "van_daily_report" / "van_daily_report.json").read_text())
		names = {field["fieldname"] for field in van["fields"]}
		self.assertTrue({"missed_counters", "done_today", "pending_reason", "help_needed", "photo"} <= names)
		report = json.loads((PACKAGE / "melliflous_branding" / "doctype" / "daily_task_report" / "daily_task_report.json").read_text())
		order = report["field_order"]
		self.assertLess(order.index("order_value"), order.index("order_count"))
		self.assertLess(order.index("invoice_value"), order.index("invoice_count"))
		self.assertLess(order.index("dispatch_value"), order.index("dispatches"))
		patches = (PACKAGE / "patches.txt").read_text()
		self.assertIn("v0_23.ensure_team_role", patches)
		self.assertIn("v0_23.ensure_team", patches)
		grant = (PACKAGE / "team_records.py").read_text()
		self.assertNotIn("priti@", grant)
		self.assertNotIn("priti@", (PACKAGE / "daily.py").read_text())


if __name__ == "__main__":
	unittest.main()
