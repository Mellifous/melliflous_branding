# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import ast
import unittest
from pathlib import Path

from melliflous_branding.migrate_safe import migrate_error_title, run_migrate_step

PACKAGE = Path(__file__).resolve().parents[1]


class MigrateSafeTests(unittest.TestCase):
	def test_a_failed_step_is_recorded_and_the_next_step_still_runs(self):
		seen = []

		def boom():
			raise RuntimeError("office pin")

		def note(label):
			seen.append(label)

		original = run_migrate_step.__globals__["note_migrate_failure"]
		run_migrate_step.__globals__["note_migrate_failure"] = note
		try:
			run_migrate_step("Office pin", boom)
			run_migrate_step("Employee role", lambda: seen.append("ran"))
		finally:
			run_migrate_step.__globals__["note_migrate_failure"] = original
		self.assertEqual(seen, ["Office pin", "ran"])

	def test_the_error_title_is_one_short_line(self):
		title = migrate_error_title("Employee role anukumari@skgourmetspices.com\ntraceback")
		self.assertNotIn("\n", title)
		self.assertLessEqual(len(title), 140)
		self.assertTrue(title.startswith("Migrate:"))

	def test_noting_a_failure_does_not_raise_when_the_log_cannot_be_written(self):
		from melliflous_branding import migrate_safe

		class Broken:
			db = object()

			@staticmethod
			def log_error(**kwargs):
				raise RuntimeError("Error Log refused the insert")

		original = migrate_safe.frappe if hasattr(migrate_safe, "frappe") else None
		import sys

		sys.modules["frappe"] = Broken
		try:
			migrate_safe.note_migrate_failure("Staff check-in")
		finally:
			if original is None:
				sys.modules.pop("frappe", None)
			else:
				sys.modules["frappe"] = original

	def test_every_migrate_step_is_isolated_and_checkin_does_not_save_the_user(self):
		install = (PACKAGE / "install.py").read_text()
		self.assertIn("run_migrate_step(label, step)", install)
		self.assertNotIn("frappe.logger", install)
		records = (PACKAGE / "team_records.py").read_text()
		grant = records.split("def _give_employee_role", 1)[1].split("\ndef ", 1)[0]
		self.assertNotIn("add_roles", grant)
		self.assertNotIn(".role_profiles", grant)
		self.assertIn("Has Role", grant)
		self.assertIn("role_profile_name", grant)
		photo = records.split('"fieldname": "custom_photo"', 1)[1].split("},", 1)[0]
		self.assertNotIn("in_list_view", photo)
		self.assertIn("Attach Image", photo)
		self.assertIn('"read_only": 0', photo)
		self.assertIn("custom_checkin_section", photo)
		form = (PACKAGE / "public" / "js" / "employee_checkin.js").read_text()
		self.assertIn("custom_photo", form)
		self.assertIn('"read_only", 0', form)
		self.assertIn('"Employee Checkin": "public/js/employee_checkin.js"', (PACKAGE / "hooks.py").read_text())
		pin = records.split("def _pin_office", 1)[1].split("\ndef ", 1)[0]
		self.assertIn('has_column("Work Location", "latitude")', pin)
		self.assertIn('has_column("Work Location", "longitude")', pin)
		self.assertIn('"Work Location"', pin)
		office = json_location_fields()
		self.assertIn("latitude", office)
		self.assertIn("longitude", office)
		hook = (PACKAGE / "migrate_hook.py").read_text()
		tree = ast.parse(hook)
		for node in tree.body:
			if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("melliflous"):
				self.fail(node.module)
		self.assertIn("enqueue_after_commit=True", hook)
		self.assertIn("melliflous_branding.install.run_post_migrate", hook)
		self.assertIn("frappe.logger().info", hook)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("melliflous_branding.migrate_hook.after_migrate", hooks)
		self.assertNotIn("melliflous_branding.install.after_migrate", hooks)

	def test_the_hook_returns_when_queueing_fails(self):
		import sys

		from melliflous_branding import migrate_hook

		class Broken:
			@staticmethod
			def logger(*args, **kwargs):
				raise RuntimeError("log down")

		sys.modules["frappe"] = Broken
		try:
			migrate_hook.after_migrate()
		finally:
			sys.modules.pop("frappe", None)


def json_location_fields():
	import json

	doc = json.loads((PACKAGE / "melliflous_branding" / "doctype" / "work_location" / "work_location.json").read_text())
	return {field["fieldname"] for field in doc["fields"]}
