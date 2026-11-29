# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.activity import OWNER_EMAIL, identity_from, people_directory, same_person, sees_everyone, timeline

PACKAGE = Path(__file__).resolve().parents[1]


class TestEmployeeActivity(unittest.TestCase):
	def test_only_admin_system_manager_and_aj_see_everyone(self):
		self.assertTrue(sees_everyone("Administrator", "", []))
		self.assertTrue(sees_everyone("AJ", "aj@example.com", ["System Manager"]))
		self.assertTrue(sees_everyone("Akash", OWNER_EMAIL, ["Sales User"]))
		self.assertFalse(sees_everyone("Priti", "priti@skgourmetspices.com", ["Sales User", "Van Editor"]))

	def test_a_sales_user_only_matches_themself(self):
		self.assertTrue(same_person("priti@skgourmetspices.com", "priti@skgourmetspices.com", "Priti", ["Priti", "priti@skgourmetspices.com"]))
		self.assertFalse(same_person("priti@skgourmetspices.com", "priti@skgourmetspices.com", "Raju", ["Priti"]))

	def test_timeline_is_newest_first(self):
		rows = timeline(
			[
				{"when": "2026-11-01 09:00:00", "title": "Old"},
				{"when": "2026-11-28 18:00:00", "title": "New"},
				{"when": "", "title": "Blank"},
			]
		)
		self.assertEqual([row["title"] for row in rows], ["New", "Old", "Blank"])

	def test_group_nodes_are_left_out_and_desk_users_are_included(self):
		people = people_directory(
			[
				{"name": "Sales Team", "sales_person_name": "Sales Team", "is_group": 1},
				{"name": "Ravindar Kumar", "sales_person_name": "Ravindar Kumar", "is_group": 0},
			],
			[{"name": "EMP-ANU", "employee_name": "Anu Gupta", "user_id": "anu@skgourmetspices.com"}],
			[
				{"name": "priti@skgourmetspices.com", "full_name": "Priti", "email": "priti@skgourmetspices.com", "enabled": 1, "user_type": "System User"},
				{"name": "anu@skgourmetspices.com", "full_name": "Anu Gupta", "email": "anu@skgourmetspices.com", "enabled": 1, "user_type": "System User"},
				{"name": "Guest", "full_name": "Guest", "enabled": 1, "user_type": "System User"},
			],
		)
		labels = [row["label"] for row in people]
		self.assertEqual(labels, ["Anu Gupta", "Priti", "Ravindar Kumar"])
		self.assertNotIn("Sales Team", labels)

	def test_sales_person_follows_employee_to_the_user(self):
		identity = identity_from(
			"Ravindar Kumar",
			user=None,
			employee=None,
			sales={"name": "Ravindar Kumar", "sales_person_name": "Ravindar Kumar", "employee": "EMP-RAV"},
			employee_of_sales={"name": "EMP-RAV", "employee_name": "Ravindar Kumar", "user_id": "ravindar@skgourmetspices.com"},
		)
		self.assertEqual(identity["user"], "ravindar@skgourmetspices.com")
		self.assertIn("Ravindar Kumar", identity["aliases"])
		self.assertIn("ravindar@skgourmetspices.com", identity["aliases"])

	def test_page_is_the_only_new_entry(self):
		sidebar = (PACKAGE / "melliflous_branding/sidebar/melliflous_branding/melliflous_branding.json").read_text()
		self.assertEqual(sidebar.count("employee-activity"), 1)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertNotIn("employee_activity", hooks)
		self.assertIn("ensure_activity_link", (PACKAGE / "install.py").read_text())
		self.assertIn("employee-activity", (PACKAGE / "melliflous_branding/page/vans_360/vans_360.js").read_text())
		self.assertIn("employee-activity", (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text())
