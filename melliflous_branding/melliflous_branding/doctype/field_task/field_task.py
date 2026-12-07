# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from melliflous_branding.field_task_records import apply_task_fields, guard_assignee_edits, sync_assignment


class FieldTask(Document):
	def before_validate(self):
		if self.is_new():
			self.flags.assignee_before = None
		else:
			self.flags.assignee_before = frappe.db.get_value("Field Task", self.name, "assigned_to")

	def validate(self):
		if not (self.title or "").strip():
			frappe.throw(_("Write a title."))
		if not self.assigned_to:
			frappe.throw(_("Choose who this task is for."))
		if self.distributor and not frappe.db.exists("Customer", self.distributor):
			frappe.throw(_("That distributor was not found."))
		if self.van and not frappe.db.exists("Van", self.van):
			frappe.throw(_("That van was not found."))
		guard_assignee_edits(self)
		apply_task_fields(self)

	def on_update(self):
		sync_assignment(self)
