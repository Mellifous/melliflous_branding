# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One monthly target for a van or a person."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from melliflous_branding.vans import VanError, prepare_monthly_target_row


class VanMonthlyTarget(Document):
	def validate(self):
		try:
			prepared = prepare_monthly_target_row(self.as_dict())
		except VanError as exc:
			frappe.throw(_(str(exc)))
		self.company = prepared["company"]
		self.month = prepared["month"]
		self.target_kind = prepared["target_kind"]
		self.van = prepared["van"]
		self.person = prepared["person"]
		self.amount = prepared["amount"]
		self.unique_key = prepared["unique_key"]
		existing = frappe.db.get_value(
			"Van Monthly Target",
			{"unique_key": self.unique_key, "name": ["!=", self.name or ""]},
			"name",
		)
		if existing:
			frappe.throw(_("A monthly target already exists for this company, month, and van or person."))
