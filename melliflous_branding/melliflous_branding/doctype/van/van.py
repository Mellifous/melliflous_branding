# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from melliflous_branding.vans import FORBIDDEN_CODES, VanError, clean, owner_problem, rename_plan


class Van(Document):
	def validate(self):
		code = clean(self.code).upper()
		if code in FORBIDDEN_CODES:
			frappe.throw(_("{0} must not be created.").format(code))
		if not self.is_new() and self.name and code != self.name:
			frappe.throw(_("Use Rename to change the van code so linked reports follow it."))
		problem = owner_problem(self.van_type, self.distributor, is_new=self.is_new(), code=code)
		if problem:
			frappe.throw(_(problem))
		if clean(self.van_type) == "Company Van":
			self.distributor = None
		self.code = code

	def before_rename(self, old, new, merge=False):
		try:
			renamed = rename_plan(old, new, merge)
		except VanError as exc:
			frappe.throw(_(str(exc)))
		return {"new": renamed}

	def after_rename(self, old, new, merge=False):
		if merge or not frappe.db.has_column("Van", "code"):
			return
		frappe.db.set_value("Van", new, "code", new, update_modified=False)
