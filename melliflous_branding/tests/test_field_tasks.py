# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.companies import FLOOR_ROLE
from melliflous_branding.field_tasks import (
	board,
	can_create_task,
	can_delete_task,
	can_see_task,
	is_overdue,
	locked_change,
	prepare_task,
	sees_every_task,
	summarise,
)

PACKAGE = Path(__file__).resolve().parents[1]
TODAY = "2026-12-07"


def task(**kwargs):
	row = {
		"name": "T1",
		"title": "Call the shop",
		"assigned_to": "ravi@example.com",
		"assigned_by": "floor-anu@example.com",
		"owner": "floor-anu@example.com",
		"priority": "High",
		"due_date": "2026-12-01",
		"status": "Open",
		"progress": 0,
		"distributor": "A J Enterprises",
		"van": "GOPALGANJ VAN",
		"company": "Melliflous International Multi Trade Pvt Ltd",
	}
	row.update(kwargs)
	return row


class FieldTaskRuleTests(unittest.TestCase):
	def test_done_sets_full_progress_and_a_completion_date(self):
		done = prepare_task({"status": "Done", "progress": 10}, TODAY)
		self.assertEqual(done["progress"], 100)
		self.assertEqual(done["completed_on"], TODAY)
		kept = prepare_task({"status": "Done", "progress": 10, "completed_on": "2026-12-05"}, TODAY)
		self.assertEqual(kept["completed_on"], "2026-12-05")
		open_task = prepare_task({"status": "In Progress", "progress": 140, "completed_on": TODAY}, TODAY)
		self.assertEqual(open_task["progress"], 100)
		self.assertEqual(open_task["completed_on"], "")
		self.assertEqual(prepare_task({"status": "Open", "progress": -4}, TODAY)["progress"], 0)

	def test_overdue_is_an_open_task_past_its_date(self):
		self.assertTrue(is_overdue("Open", "2026-12-01", TODAY))
		self.assertTrue(is_overdue("In Progress", "2026-12-06", TODAY))
		self.assertFalse(is_overdue("Open", TODAY, TODAY))
		self.assertFalse(is_overdue("Done", "2026-12-01", TODAY))
		self.assertFalse(is_overdue("Cancelled", "2026-12-01", TODAY))
		self.assertFalse(is_overdue("Open", "", TODAY))

	def test_the_manager_sees_every_task_and_only_a_system_manager_deletes(self):
		roles = [FLOOR_ROLE]
		self.assertTrue(sees_every_task("floor-anu@example.com", roles))
		self.assertTrue(can_create_task("floor-anu@example.com", roles))
		self.assertFalse(can_delete_task("floor-anu@example.com", roles))
		self.assertTrue(can_delete_task("boss@example.com", ["System Manager"]))
		self.assertTrue(can_see_task("floor-anu@example.com", roles, "ravi@example.com", "someone", "someone"))
		self.assertFalse(sees_every_task("ravi@example.com", ["Sales User"]))
		self.assertFalse(can_create_task("ravi@example.com", ["Sales User"]))
		self.assertTrue(
			can_see_task("ravi@example.com", ["Sales User"], "ravi@example.com", "floor-anu@example.com", "floor-anu@example.com")
		)
		self.assertFalse(
			can_see_task("ravi@example.com", ["Sales User"], "priya@example.com", "floor-anu@example.com", "floor-anu@example.com")
		)
		self.assertTrue(
			can_see_task("floor-anu@example.com", ["Sales User"], "priya@example.com", "floor-anu@example.com", "floor-anu@example.com")
		)

	def test_an_assignee_cannot_reassign_or_change_the_link(self):
		before = task()
		self.assertEqual(locked_change(before, task(progress=40, status="In Progress")), "")
		self.assertEqual(locked_change(before, task(assigned_to="priya@example.com")), "assigned_to")
		self.assertEqual(locked_change(before, task(van="ARA VAN")), "van")
		self.assertEqual(locked_change(before, task(company="Foods")), "company")

	def test_the_board_counts_and_puts_overdue_first(self):
		rows = [
			task(name="later", title="Later", due_date="2026-12-20", priority="Low"),
			task(name="late", title="Late", due_date="2026-12-01", priority="Urgent", status="In Progress", progress=25),
			task(name="finished", title="Finished", status="Done", progress=100, due_date="2026-12-01", assigned_to="priya@example.com"),
		]
		shown = board(rows, TODAY)
		self.assertEqual(shown["tasks"][0]["name"], "late")
		self.assertTrue(shown["tasks"][0]["overdue"])
		self.assertEqual(shown["summary"], {"open": 1, "in_progress": 1, "done": 1, "overdue": 1, "completion": 33})
		mine = board(rows, TODAY, assignee="priya@example.com")
		self.assertEqual([row["name"] for row in mine["tasks"]], ["finished"])
		self.assertEqual(summarise([], TODAY)["completion"], 0)

	def test_the_page_and_the_permission_hook_are_wired(self):
		doctype = json.loads((PACKAGE / "melliflous_branding/doctype/field_task/field_task.json").read_text())
		rights = {row["role"]: row for row in doctype["permissions"]}
		self.assertEqual(rights["System Manager"]["delete"], 1)
		self.assertEqual(rights["Distributor & Van Manager"]["create"], 1)
		self.assertEqual(rights["Distributor & Van Manager"]["delete"], 0)
		self.assertEqual(rights["All"]["create"], 0)
		self.assertEqual(rights["All"]["write"], 1)
		self.assertEqual(doctype["fields"][0]["fieldname"], "title")
		child = json.loads((PACKAGE / "melliflous_branding/doctype/field_task_update/field_task_update.json").read_text())
		self.assertEqual(child["istable"], 1)
		self.assertEqual([row["fieldname"] for row in child["fields"]], ["date", "user", "progress", "note"])
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("field_task_records.has_task_permission", hooks)
		self.assertIn("field_task_records.task_permission_query", hooks)
		records = (PACKAGE / "field_task_records.py").read_text()
		self.assertNotIn("sendmail", records)
		self.assertNotIn("company_allowed", records)
		self.assertIn('"doctype": "ToDo"', records)
		self.assertIn("Notification Log", records)
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("+ New Task", page)
		self.assertIn("field_task_records.task_board", page)
		self.assertIn("open tasks", page)
		vans = (PACKAGE / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("+ Task", vans)
		self.assertIn("field_task_records.open_counts", vans)
		self.assertIn("Field Task", FLOOR_ROLE and (PACKAGE / "companies.py").read_text())


class FieldTaskSiteTests(unittest.TestCase):
	def test_anu_assigns_a_task_and_the_assignee_updates_only_that_one(self):
		try:
			import frappe
		except Exception:
			self.skipTest("frappe is not installed")
		if not getattr(getattr(frappe, "local", None), "site", None):
			self.skipTest("no site")
		if not frappe.db.exists("DocType", "Field Task"):
			self.skipTest("Field Task is not installed")
		from melliflous_branding.company_records import ensure_floor_access

		ensure_floor_access()
		company = frappe.db.get_value("Company", {}, "name") or ""
		manager = _user(frappe, "floor-task-anu@example.com", FLOOR_ROLE)
		assignee = _user(frappe, "floor-task-ravi@example.com", "Sales User")
		other = _user(frappe, "floor-task-priya@example.com", "Sales User")
		frappe.db.delete("User Permission", {"user": manager, "allow": "Company"})
		previous = frappe.session.user
		own = ""
		try:
			frappe.set_user(manager)
			created = frappe.get_doc(
				{
					"doctype": "Field Task",
					"title": "Collect the empty jars",
					"assigned_to": assignee,
					"priority": "Urgent",
					"due_date": "2026-12-01",
					"status": "Open",
					"company": company,
					"description": "From the van",
				}
			)
			self.assertTrue(frappe.has_permission("Field Task", "create", doc=created, user=manager))
			self.assertFalse(frappe.has_permission("Field Task", "delete", doc=created, user=manager))
			created.insert()
			own = created.name
			self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "Field Task", "reference_name": own, "allocated_to": assignee, "status": "Open"}))
			second = frappe.get_doc(
				{
					"doctype": "Field Task",
					"title": "Someone else's round",
					"assigned_to": other,
					"priority": "Low",
					"status": "Open",
					"company": company,
				}
			)
			second.insert()
			frappe.set_user(assignee)
			self.assertFalse(frappe.has_permission("Field Task", "create", user=assignee))
			visible = set(frappe.get_list("Field Task", pluck="name", limit_page_length=100) or [])
			self.assertIn(own, visible)
			self.assertNotIn(second.name, visible)
			self.assertFalse(frappe.has_permission("Field Task", "read", doc=second.name, user=assignee))
			doc = frappe.get_doc("Field Task", own)
			doc.status = "In Progress"
			doc.progress = 40
			doc.append("updates", {"note": "Spoke to the shop", "progress": 40})
			doc.save()
			self.assertEqual(doc.progress, 40)
			self.assertEqual(doc.updates[-1].user, assignee)
			self.assertEqual(doc.updates[-1].note, "Spoke to the shop")
			doc.status = "Done"
			doc.save()
			self.assertEqual(doc.progress, 100)
			self.assertTrue(doc.completed_on)
			doc.assigned_to = other
			with self.assertRaises(frappe.PermissionError):
				doc.save()
		finally:
			frappe.set_user(previous)


def _user(frappe, email, role):
	if frappe.db.exists("User", email):
		name = email
	else:
		doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": "System User",
			}
		)
		doc.insert(ignore_permissions=True)
		name = doc.name
	if role and frappe.db.exists("Role", role):
		frappe.get_doc("User", name).add_roles(role)
	return name
