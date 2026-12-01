# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.card_access import match_request
from melliflous_branding.desk_home import (
	attendance_label,
	may_assign,
	may_view,
	performance,
	report_streak,
	split_tasks,
	upcoming,
)

PACKAGE = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 1)


class DeskHomeTests(unittest.TestCase):
	def test_an_employee_sees_only_their_own_desk(self):
		self.assertTrue(may_view("raju@example.com", "raju@example.com", "Employee"))
		self.assertFalse(may_view("raju@example.com", "mina@example.com", "Employee"))
		self.assertTrue(may_view("mina@example.com", "raju@example.com", "Manager"))
		self.assertTrue(may_view("akash@skgourmetspices.com", "raju@example.com", "Owner"))
		self.assertFalse(may_view("raju@example.com", "", "Employee"))
		self.assertFalse(may_assign("Employee"))
		self.assertTrue(may_assign("Manager"))
		self.assertTrue(may_assign("Owner"))

	def test_tasks_split_by_state_and_priority(self):
		rows = split_tasks(
			[
				{"name": "L", "description": "Low", "status": "Open", "priority": "Low", "date": "2026-12-03"},
				{"name": "H", "description": "High", "status": "Open", "priority": "High", "date": "2026-12-04"},
				{"name": "O", "description": "Late", "status": "Open", "priority": "Medium", "date": "2026-11-30"},
				{"name": "C", "description": "Done", "status": "Closed", "priority": "High", "date": "2026-11-28"},
				{"name": "X", "description": "Dropped", "status": "Cancelled", "priority": "High", "date": "2026-11-01"},
			],
			TODAY,
		)
		self.assertEqual([row["name"] for row in rows["pending"]], ["H", "L"])
		self.assertEqual([row["name"] for row in rows["overdue"]], ["O"])
		self.assertEqual([row["name"] for row in rows["completed"]], ["C"])
		self.assertEqual([row["name"] for row in upcoming(rows["pending"] + rows["overdue"], [], TODAY)], ["L", "H"])

	def test_attendance_and_the_report_streak(self):
		self.assertEqual(attendance_label([], TODAY), "Not checked in")
		self.assertEqual(
			attendance_label([{"log_type": "IN", "time": "2026-12-01 09:05:00"}], TODAY),
			"Checked in 09:05",
		)
		self.assertEqual(report_streak(["2026-11-29", "2026-11-30", "2026-12-01"], TODAY), 3)
		self.assertEqual(report_streak(["2026-11-29", "2026-11-30"], TODAY), 2)
		self.assertEqual(report_streak(["2026-11-20"], TODAY), 0)

	def test_field_and_office_performance(self):
		field = performance(
			"Van",
			[{"name": "T1", "doctype": "Daily Task Report", "date": "2026-12-01", "docstatus": 1, "order_value": 100, "collections": 40, "counters_visited": 4, "productive_counters": 2}],
			[{"name": "V1", "doctype": "Van Daily Report", "date": "2026-11-30", "docstatus": 1, "sales": 50, "target": 80, "total_collected": 20, "counters_visited": 6, "productive_counters": 3}],
			[{"log_type": "IN", "time": "2026-12-01 09:00:00"}],
			[],
			TODAY,
		)
		self.assertEqual(field["mode"], "field")
		self.assertEqual(field["week"]["sales"], 150)
		self.assertEqual(field["week"]["target"], 80)
		self.assertEqual(field["week"]["collections"], 60)
		self.assertEqual(field["week"]["visits"], 10)
		self.assertEqual(field["week"]["strike_rate"], 50)
		self.assertEqual(field["streak"], 2)
		office = performance(
			"Office",
			[{"name": "T2", "doctype": "Daily Task Report", "date": "2026-12-01", "docstatus": 0}],
			[],
			[{"log_type": "IN", "time": "2026-12-01 09:00:00"}, {"log_type": "IN", "time": "2026-11-30 09:00:00"}],
			[
				{"status": "Closed", "date": "2026-12-01", "priority": "High"},
				{"status": "Open", "date": "2026-11-28", "priority": "Low"},
			],
			TODAY,
		)
		self.assertEqual(office["mode"], "desk")
		self.assertEqual(office["week"]["completed"], 1)
		self.assertEqual(office["week"]["assigned"], 2)
		self.assertEqual(office["week"]["attendance_days"], 2)
		self.assertEqual(office["week"]["reports"], 1)

	def test_the_card_is_on_the_home_and_the_page(self):
		found = match_request("/desk/my-desk")
		self.assertEqual(found, ("my_desk", "View"))
		self.assertEqual(match_request("", "melliflous_branding.desk_home_records.complete_task")[1], "Create & Edit")
		self.assertEqual(match_request("", "melliflous_branding.desk_home_records.assign_task")[1], "Create & Edit")
		script = (PACKAGE / "public" / "js" / "desk_theme.js").read_text()
		page = (PACKAGE / "melliflous_branding" / "page" / "my_desk" / "my_desk.js").read_text()
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn('card: "my_desk"', script)
		self.assertIn('href: "/desk/my-desk"', script)
		self.assertIn("load_desk", page)
		self.assertIn("complete_task", page)
		self.assertIn("save_meeting", page)
		self.assertIn("desk_home_records.has_desk_note_permission", hooks)
		self.assertIn("desk_home_records.meeting_query", hooks)
		self.assertIn("20261201g", hooks)


if __name__ == "__main__":
	unittest.main()
