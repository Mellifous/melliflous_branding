# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import subprocess
import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.daily import (
	ACCURACY_M,
	OWNER_EMAIL,
	RADIUS_M,
	OFFICE_LAT,
	OFFICE_LNG,
	SEED_SITES,
	staff_checkin_plan,
	TEAM_ROLE,
	decide_checkin,
	face_verdict,
	gps_problem,
	manual_mark,
	punches_for_team,
	visible_employee_ids,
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
OFFICE = {"name": "Office", "location_name": "Office", "latitude": OFFICE_LAT, "longitude": OFFICE_LNG}
# Check in passes page.main (jQuery, no appendChild). Team passes a DOM node.
ATTENDANCE_MOUNT = r"""
const fs = require("fs");
function el(tag) {
  const node = {
    nodeType: 1,
    tag,
    className: "",
    children: [],
    dataset: {},
    style: {},
    classList: { names: [], add(name) { this.names.push(name); } },
    appendChild(child) {
      if (!child || child.nodeType !== 1) throw new Error("appendChild expected a node");
      this.children.push(child);
      return child;
    },
    append() {
      Array.from(arguments).forEach((child) => this.appendChild(child));
    },
    addEventListener() {},
    querySelector() { return null; },
    set textContent(value) { this.text = String(value); },
    get textContent() { return this.text || ""; },
    set innerHTML(value) { this.markup = String(value); },
    get innerHTML() { return this.markup || ""; },
  };
  return node;
}
function panel(host) {
  return (host.children || []).find((child) => child.className === "check-day");
}
function buttonReady(host) {
  const section = panel(host);
  return section && section.markup.indexOf('data-act="punch"') !== -1 && section.markup.indexOf("Check in") !== -1;
}
global.window = global;
global.document = {
  createElement: (tag) => el(tag),
  getElementById() { return null; },
  head: el("head"),
};
global.__ = (text) => text;
const opened = {};
global.frappe = {
  pages: { "check-in": {}, team: {} },
  utils: { escape_html: (value) => String(value == null ? "" : value) },
  ui: {
    make_app_page(opts) {
      const node = el("main");
      const main = {
        0: node,
        length: 1,
        jquery: "3.7.1",
        append() { Array.from(arguments).forEach((child) => node.appendChild(child)); },
      };
      if (typeof main.appendChild === "function") {
        console.error("jquery main must not have appendChild");
        process.exit(1);
      }
      opened[opts.title] = node;
      return { main };
    },
  },
  call(opts) {
    const method = (opts && opts.method) || "";
    if (method.indexOf("my_attendance") !== -1) {
      opts.callback({
        message: {
          employee: "HR-1",
          employee_name: "Raju",
          staff_kind: "Office",
          work_location: { location_name: "Office" },
        },
      });
      return;
    }
    if (opts && opts.callback) opts.callback({ message: { rows: [], companies: [], counts: {} } });
  },
};
eval(fs.readFileSync(process.argv[1], "utf8"));
const host = el("div");
window.melliflousMountAttendance(host);
if (!buttonReady(host)) {
  console.error("dom mount " + (panel(host) && panel(host).markup));
  process.exit(1);
}
const box = el("div");
window.melliflousMountAttendance({ 0: box, length: 1, jquery: "3.7.1" });
if (!buttonReady(box)) {
  console.error("jquery mount " + (panel(box) && panel(box).markup));
  process.exit(1);
}
window.melliflousMountAttendance(null);
window.melliflousMountAttendance({ length: 0, jquery: "3.7.1" });
eval(fs.readFileSync(process.argv[2], "utf8"));
frappe.pages["check-in"].on_page_load(el("div"));
if (!buttonReady(opened["Check in"])) {
  console.error("check-in page " + (panel(opened["Check in"]) && panel(opened["Check in"]).markup));
  process.exit(1);
}
eval(fs.readFileSync(process.argv[3], "utf8"));
const wrapper = el("div");
frappe.pages.team.on_page_load(wrapper);
const day = opened.Attendance.children.find((child) => child.className === "team-day");
const mine = day && day.children[0];
const board = day && day.children[1];
if (!wrapper.classList.names.includes("team-page") || !buttonReady(mine) || !board || board.markup.indexOf("All companies") === -1) {
  console.error("team page " + (board && board.markup));
  process.exit(1);
}
console.log("check-in button; team board");
"""
PHOTO = "data:image/jpeg;base64," + ("a" * 40)
PASSING = {"ok": True, "faces": 1, "sharpness": 800, "brightness": 120, "hot": 0}


def near_office():
	return OFFICE_LAT + 0.0001, OFFICE_LNG


class TeamTests(unittest.TestCase):
	def test_linked_staff_get_the_employee_role_and_system_managers_do_not(self):
		users = [
			{"name": "anukumari@skgourmetspices.com", "email": "anukumari@skgourmetspices.com", "full_name": "Anu Kumari", "enabled": 1, "user_type": "System User", "roles": ["Sales User"]},
			{"name": "priti@skgourmetspices.com", "email": "priti@skgourmetspices.com", "full_name": "Priti", "enabled": 1, "user_type": "System User", "roles": ["Sales User", "Employee"]},
			{"name": "akash@skgourmetspices.com", "email": "akash@skgourmetspices.com", "full_name": "AJ", "enabled": 1, "user_type": "System User", "roles": ["System Manager"]},
			{"name": "new@example.com", "email": "new@example.com", "full_name": "New", "enabled": 1, "user_type": "System User", "roles": ["Sales User"]},
			{"name": "Administrator", "email": "admin@example.com", "enabled": 1, "user_type": "System User", "roles": ["Administrator"]},
		]
		employees = [
			{"name": "HR-ANU", "employee_name": "Anu Kumari", "user_id": "anukumari@skgourmetspices.com", "status": "Active"},
			{"name": "HR-PRI", "employee_name": "Priti", "user_id": "priti@skgourmetspices.com", "status": "Active"},
			{"name": "HR-AJ", "employee_name": "AJ", "user_id": "akash@skgourmetspices.com", "status": "Active"},
			{"name": "HR-BLANK", "employee_name": "No Login", "user_id": "", "status": "Active"},
		]
		plan = staff_checkin_plan(users, employees)
		self.assertEqual(plan["grant"], ["anukumari@skgourmetspices.com"])
		self.assertEqual([row["user"] for row in plan["missing"]], ["new@example.com"])
		self.assertEqual(plan["unlinked_employees"][0]["employee"], "HR-BLANK")
		self.assertNotIn("System Manager", plan["grant"])
		self.assertNotIn("HR Manager", str(plan))

	def test_access_is_the_team_manager_role_and_aj(self):
		self.assertTrue(sees_team("Administrator", "", []))
		self.assertTrue(sees_team("Priti", "priti@skgourmetspices.com", ["System Manager"]))
		self.assertTrue(sees_team("Priti", "priti@skgourmetspices.com", [TEAM_ROLE]))
		self.assertTrue(sees_team("HR", "hr@example.com", ["HR Manager"]))
		self.assertTrue(sees_team("HR", "hr@example.com", ["  HR Manager  "]))
		self.assertTrue(sees_team("Akash", OWNER_EMAIL, ["Sales User"]))
		self.assertFalse(sees_team("Raju", "raju@example.com", ["Sales User"]))
		self.assertFalse(sees_team("TEST Sales", "test.sales@example.com", ["Sales User"]))
		self.assertFalse(sees_team("TEST Accountant", "test.accountant@example.com", ["Accounts User"]))
		self.assertFalse(sees_team("Priti", "priti@skgourmetspices.com", ["Employee"]))
		self.assertFalse(sees_team("HR User", "hruser@example.com", ["HR User"]))

	def test_a_weak_fix_waits_and_a_sharp_fix_outside_50m_is_refused(self):
		self.assertEqual(RADIUS_M, 50)
		self.assertEqual(ACCURACY_M, 40)
		self.assertAlmostEqual(haversine_m(OFFICE_LAT, OFFICE_LNG, OFFICE_LAT, OFFICE_LNG), 0, places=3)
		lat, lng = near_office()
		self.assertLess(haversine_m(lat, lng, OFFICE_LAT, OFFICE_LNG), 50)
		accepted = decide_checkin("Office", "IN", lat, lng, 12, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(accepted["ok"])
		self.assertEqual(accepted["status"], "Approved")
		far = decide_checkin("Office", "IN", 26.11, 85.4, 10, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertFalse(far["ok"])
		self.assertIn("50 m", far["message"])
		blurry = decide_checkin("Office", "IN", lat, lng, 40.1, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(blurry["ok"])
		self.assertEqual(blurry["status"], "Pending Approval")
		self.assertLess(blurry["distance"], 50)
		far_and_weak = decide_checkin("Office", "IN", 26.11, 85.4, 80, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(far_and_weak["ok"])
		self.assertEqual(far_and_weak["status"], "Pending Approval")
		self.assertGreater(far_and_weak["distance"], 50)
		sharp = decide_checkin("Office", "IN", lat, lng, 40, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertEqual(sharp["status"], "Approved")
		empty = decide_checkin("Office", "IN", lat, lng, 5, {"location_name": "Office"}, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(empty["ok"])
		self.assertEqual(empty["place"], "Office")
		unset = decide_checkin("", "IN", lat, lng, 5, None, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(unset["ok"])
		self.assertEqual(unset["place"], "Office")
		self.assertIn("waiting", waiting_block({"name": "REQ-1"}))
		self.assertEqual(waiting_block(None), "")
		self.assertFalse(review_checkin("Pending Approval", "Approved", False)["ok"])
		approved = review_checkin("Pending Approval", "Approved", True)
		self.assertEqual(approved["status"], "Approved")
		rejected = review_checkin("Pending Approval", "Rejected", True)
		self.assertEqual(rejected["status"], "Rejected")
		self.assertIn("no longer waiting", review_checkin("Approved", "Rejected", True)["message"])
		refused = request_block("Approved", "Pending Approval", False)
		self.assertIn("Team Manager", refused)
		self.assertIn("HR Manager", refused)
		self.assertIn("AJ", refused)
		self.assertEqual(request_block("Approved", "Pending Approval", True), "")

	def test_field_staff_need_an_approved_pin_and_cannot_approve_their_own(self):
		place = {"name": "PIN-1", "place_name": "Market", "status": "Approved", "latitude": 26.1, "longitude": 85.4}
		pending = dict(place, status="Pending")
		refused = decide_checkin("Field sales", "IN", 26.1, 85.4, 8, None, pending, False, PHOTO, assessment=PASSING)
		self.assertFalse(refused["ok"])
		self.assertIn("50 m", refused["message"])
		ok = decide_checkin("Van", "IN", 26.1, 85.4, 8, None, place, False, PHOTO, assessment=PASSING)
		self.assertTrue(ok["ok"])
		missing = decide_checkin("Field sales", "IN", OFFICE_LAT, OFFICE_LNG, 8, None, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(missing["ok"])
		self.assertEqual(missing["place"], "Office")
		proposal = propose_pin("Market", 26.1, 85.4, 10, False, "Approved")
		self.assertFalse(proposal["ok"])
		saved = propose_pin("Market", 26.1, 85.4, 10, False, "Pending")
		self.assertEqual(saved["status"], "Pending")
		self.assertIn("approve", pin_block("Approved", "Pending", False))
		self.assertIn("HR Manager", pin_block("Approved", "Pending", False))
		self.assertEqual(pin_block("Approved", "Pending", True), "")
		changed = pin_block("Pending", "Approved", False)
		self.assertIn("approved pin", changed.lower())
		self.assertIn("HR Manager", changed)

	def test_checkout_is_required_and_a_saved_picture_is_refused(self):
		out = decide_checkin("Office", "OUT", *near_office(), 10, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertIn("Check in before", out["message"])
		again = decide_checkin("Office", "IN", *near_office(), 10, OFFICE, None, True, PHOTO, assessment=PASSING)
		self.assertIn("Check out", again["message"])
		done = decide_checkin("Office", "OUT", *near_office(), 10, OFFICE, None, True, PHOTO, assessment=PASSING)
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
		self.assertTrue(by_name["E1"]["needs_photo"])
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

	def test_pending_punches_use_the_employee_name(self):
		rows = [
			{"name": "E1", "employee_name": "Raju", "status": "Active"},
			{"employee": "E2", "employee_name": "Mina"},
			{"employee_name": "No id"},
			"E3",
		]
		self.assertEqual(visible_employee_ids(rows), ["E1", "E2"])
		waiting = [
			{"employee": "E1", "name": "P1"},
			{"employee": "E9", "name": "P9"},
		]
		self.assertEqual([row["name"] for row in punches_for_team(waiting, visible_employee_ids(rows), False)], ["P1"])
		records = (PACKAGE / "team_records.py").read_text()
		self.assertIn("visible_employee_ids(visible)", records)
		self.assertNotIn('[row["employee"] for row in visible]', records)

	def test_pages_and_the_seven_pm_note_are_wired_once(self):
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("0 19 * * *", hooks)
		self.assertIn("remind_missing_reports", hooks)
		records = (PACKAGE / "team_records.py").read_text()
		self.assertNotIn("sendmail", records)
		self.assertIn("OWNER_EMAIL", records)
		self.assertIn("Only AJ, a Team Manager, or an HR Manager can open the team.", records)
		self.assertIn(OWNER_EMAIL, (PACKAGE / "daily.py").read_text())
		page = json.loads((PACKAGE / "melliflous_branding" / "page" / "team" / "team.json").read_text())
		self.assertIn("HR Manager", [row["role"] for row in page["roles"]])
		self.assertIn("Bathna Plant", str(SEED_SITES))
		check = (PACKAGE / "public" / "js" / "attendance_panel.js").read_text()
		self.assertIn("getUserMedia", check)
		self.assertGreater(check.index("getUserMedia"), check.index("function beginPunch"))
		self.assertIn('facingMode: "user"', check)
		self.assertIn("Take selfie", check)
		self.assertIn("not linked to an Employee", check)
		self.assertIn("Pending approval", check)
		self.assertNotIn("face-api", check)
		self.assertNotIn("jsdelivr", check)
		self.assertNotIn("cdn.jsdelivr", check)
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
		self.assertIn("Upload employee photo", team)
		self.assertIn("team-pair", team)
		self.assertIn("Waiting for approval", team)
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
		self.assertIn("v0_25.ensure_face_fields", patches)
		grant = (PACKAGE / "team_records.py").read_text()
		self.assertNotIn("priti@", grant)
		self.assertNotIn("priti@", (PACKAGE / "daily.py").read_text())

	def test_check_in_mounts_a_jquery_main_and_the_team_page_still_mounts(self):
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn('DESK_ASSET_VERSION = "20261218a"', hooks)
		self.assertIn("attendance_panel.js?v={DESK_ASSET_VERSION}", hooks)
		check_in = (PACKAGE / "melliflous_branding" / "page" / "check_in" / "check_in.js").read_text()
		team = (PACKAGE / "melliflous_branding" / "page" / "team" / "team.js").read_text()
		self.assertIn("melliflousMountAttendance(page.main)", check_in)
		self.assertIn("melliflousMountAttendance(mine)", team)
		rendered = subprocess.run(
			[
				"node",
				"-e",
				ATTENDANCE_MOUNT,
				str(PACKAGE / "public" / "js" / "attendance_panel.js"),
				str(PACKAGE / "melliflous_branding" / "page" / "check_in" / "check_in.js"),
				str(PACKAGE / "melliflous_branding" / "page" / "team" / "team.js"),
			],
			check=False,
			capture_output=True,
			text=True,
		)
		self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
		self.assertIn("check-in button; team board", rendered.stdout)

	def test_boot_access_sets_team_for_managers_and_fails_closed(self):
		import importlib
		import sys
		import types

		emails = {}
		roles_for = {}
		utils = types.ModuleType("frappe.utils")
		utils.now_datetime = lambda: None
		fake = types.ModuleType("frappe")
		fake.utils = utils
		fake._ = lambda text, *args, **kwargs: text
		fake.session = types.SimpleNamespace(user="Guest")
		fake.whitelist = lambda *args, **kwargs: (lambda fn: fn)

		class DB:
			def table_exists(self, name):
				return False

			def exists(self, *args, **kwargs):
				return True

			def get_value(self, *args, **kwargs):
				user = args[1] if len(args) > 1 else ""
				return emails.get(user, "")

		fake.db = DB()
		fake.get_roles = lambda user: list(roles_for.get(user) or [])
		previous = sys.modules.get("frappe")
		previous_utils = sys.modules.get("frappe.utils")
		previous_records = sys.modules.get("melliflous_branding.card_access_records")
		sys.modules["frappe"] = fake
		sys.modules["frappe.utils"] = utils
		sys.modules.pop("melliflous_branding.card_access_records", None)
		try:
			records = importlib.import_module("melliflous_branding.card_access_records")

			def person(user, email, roles):
				emails[user] = email
				roles_for[user] = roles
				return records.boot_access(user)

			guest = records.boot_access("Guest")
			self.assertFalse(guest["team"])
			self.assertEqual(guest["cards"], {})
			self.assertTrue(person("Administrator", "", [])["team"])
			self.assertTrue(person("Akash", OWNER_EMAIL, ["Sales User"])["team"])
			self.assertTrue(person("Priti", "priti@skgourmetspices.com", ["System Manager"])["team"])
			self.assertTrue(person("Mina", "mina@example.com", [TEAM_ROLE])["team"])
			hr = person("HR", "hr@example.com", ["HR Manager"])
			self.assertTrue(hr["team"])
			self.assertFalse(hr["owner"])
			sales = person("TEST Sales", "test.sales@example.com", ["Sales User"])
			self.assertFalse(sales["team"])
			self.assertIn("attendance", sales["cards"])
			self.assertFalse(person("TEST Accountant", "test.accountant@example.com", ["Accounts User"])["team"])
			self.assertFalse(person("Raju", "raju@example.com", ["Employee"])["team"])

			import melliflous_branding.daily as daily

			original = daily.sees_team

			def broken(*args, **kwargs):
				raise RuntimeError("team lookup failed")

			daily.sees_team = broken
			try:
				closed = person("HR", "hr@example.com", ["HR Manager"])
			finally:
				daily.sees_team = original
			self.assertFalse(closed["team"])
			self.assertIn("attendance", closed["cards"])
		finally:
			sys.modules.pop("melliflous_branding.card_access_records", None)
			if previous_records is not None:
				sys.modules["melliflous_branding.card_access_records"] = previous_records
			if previous is None:
				sys.modules.pop("frappe", None)
			else:
				sys.modules["frappe"] = previous
			if previous_utils is None:
				sys.modules.pop("frappe.utils", None)
			else:
				sys.modules["frappe.utils"] = previous_utils
		boot = (PACKAGE / "boot.py").read_text()
		records = (PACKAGE / "card_access_records.py").read_text()
		self.assertIn('"team": False', boot)
		self.assertIn("sees_team", records)
		self.assertIn('"team": _team_flag(user, email, roles)', records)

	def test_a_clear_matching_photo_counts_and_a_bad_one_does_not(self):
		from io import BytesIO
		import base64
		from PIL import Image, ImageEnhance, ImageFilter

		from melliflous_branding.photo_check import (
			BLUR_MIN,
			DARK_MIN,
			HOT_LEVEL,
			HOT_SHARE,
			MATCH_MAX,
			MSG_BLUR,
			MSG_BRIGHT,
			MSG_DARK,
			MSG_MANY,
			MSG_NONE,
			MSG_SMALL,
			MIN_LONG_SIDE,
			_group,
			assess_photo,
		)

		panel = (PACKAGE / "public" / "js" / "attendance_panel.js").read_text()
		self.assertIn(f"const BLUR_MIN = {BLUR_MIN}", panel)
		self.assertIn(f"const DARK_MIN = {DARK_MIN}", panel)
		self.assertIn(f"const HOT_LEVEL = {HOT_LEVEL}", panel)
		self.assertIn(f"const HOT_SHARE = {HOT_SHARE}", panel)
		self.assertIn("Take selfie", panel)
		self.assertIn('facingMode: "user"', panel)
		self.assertNotIn("face-api", panel)
		for message in (MSG_BLUR, MSG_DARK, MSG_BRIGHT):
			self.assertIn(message, panel)
		self.assertEqual(face_verdict(False, 0.1)["status"], "No reference photo")
		self.assertEqual(face_verdict(True, 0.4)["status"], "Matched")
		self.assertEqual(face_verdict(True, 0.61)["status"], "Not matched")
		self.assertEqual(face_verdict(True, None)["status"], "Not matched")
		self.assertEqual(len(_group([(0, 0, 40, 40), (2, 2, 40, 40), (4, 4, 40, 40)])), 1)
		self.assertEqual(len(_group([(0, 0, 40, 40)])), 0)
		self.assertEqual(len(_group([(0, 0, 40, 40)] * 3 + [(220, 0, 40, 40)] * 3)), 2)
		lat, lng = near_office()
		matched = decide_checkin("Office", "IN", lat, lng, 12, OFFICE, None, False, PHOTO, assessment=PASSING, face_status="Matched", face_score=0.4)
		self.assertEqual(matched["status"], "Approved")
		self.assertTrue(matched["photo_quality_ok"])
		miss = decide_checkin("Office", "IN", lat, lng, 12, OFFICE, None, False, PHOTO, assessment=PASSING, face_status="Not matched", face_score=0.9)
		self.assertEqual(miss["status"], "Approved")
		self.assertNotIn("Face", miss["hold_reason"])
		both = decide_checkin("Office", "IN", lat, lng, 80, OFFICE, None, False, PHOTO, assessment=PASSING, face_status="No reference photo")
		self.assertIn("Weak GPS", both["hold_reason"])
		self.assertNotIn("reference photo", both["hold_reason"])
		self.assertEqual(both["status"], "Pending Approval")
		failed = decide_checkin("Office", "IN", None, None, None, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertTrue(failed["ok"])
		self.assertEqual(failed["status"], "Pending Approval")
		self.assertIn("GPS failed", failed["hold_reason"])
		zero = decide_checkin("Office", "IN", 0, 0, 5, OFFICE, None, False, PHOTO, assessment=PASSING)
		self.assertIn("GPS failed", zero["hold_reason"])
		self.assertTrue(gps_problem(None, 85.4, 10))
		self.assertFalse(gps_problem(lat, lng, 12))
		self.assertFalse(manual_mark("E1", "2026-12-02", "IN", "", False)["ok"])
		self.assertFalse(manual_mark("E1", "2026-12-02", "IN", "", True)["ok"])
		marked = manual_mark("E1", "2026-12-02", "IN", "Phone had no signal", True)
		self.assertTrue(marked["ok"])
		self.assertEqual(marked["note"], "Phone had no signal")
		waiting = [
			{"employee": "E1", "name": "A"},
			{"employee": "E9", "name": "B"},
		]
		self.assertEqual([row["name"] for row in punches_for_team(waiting, ["E1"], False)], ["A"])
		self.assertEqual(len(punches_for_team(waiting, [], True)), 2)

		def encoded(image):
			buf = BytesIO()
			image.convert("RGB").save(buf, format="JPEG", quality=90)
			return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

		self.assertEqual(assess_photo(encoded(Image.new("RGB", (100, 80), (140, 140, 140))))["error"], MSG_SMALL)
		self.assertGreaterEqual(MIN_LONG_SIDE, 480)
		flat = Image.new("RGB", (200, 160), (140, 140, 140)).resize((520, 640))
		self.assertEqual(assess_photo(encoded(flat))["error"], MSG_BLUR)
		dark = ImageEnhance.Brightness(Image.new("RGB", (200, 160), (80, 80, 80))).enhance(0.1).resize((520, 640))
		self.assertEqual(assess_photo(encoded(dark))["error"], MSG_DARK)
		blown = Image.new("RGB", (200, 160), (255, 255, 255)).resize((520, 640))
		self.assertEqual(assess_photo(encoded(blown))["error"], MSG_BRIGHT)
		stripes = Image.new("L", (52, 64), 30)
		for x in range(0, 52, 4):
			for y in range(64):
				stripes.putpixel((x, y), 210)
		stripes = stripes.resize((520, 640), Image.NEAREST)
		none = assess_photo(encoded(stripes))
		self.assertEqual(none["error"], MSG_NONE)
		self.assertEqual(none["faces"], 0)
		soft = stripes.filter(ImageFilter.GaussianBlur(2))
		self.assertIn(assess_photo(encoded(soft))["error"], {MSG_BLUR, MSG_NONE})


if __name__ == "__main__":
	unittest.main()
