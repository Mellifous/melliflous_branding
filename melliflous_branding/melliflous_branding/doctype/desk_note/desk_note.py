# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class DeskNote(Document):
	def validate(self):
		if not self.user or not self.date:
			frappe.throw(_("A note needs a person and a day."))
		existing = frappe.db.get_value("Desk Note", {"user": self.user, "date": self.date, "name": ["!=", self.name]}, "name")
		if existing:
			frappe.throw(_("This day already has a note."))
