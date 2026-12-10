# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from melliflous_branding.distributor_home import claim_status_error


class SchemeClaim(Document):
	def validate(self):
		if int(self.docstatus or 0):
			frappe.throw(_("A claim is not submitted. Accounts sets the status."))
		previous = "Draft"
		if not self.is_new():
			previous = frappe.db.get_value("Scheme Claim", self.name, "claim_status") or "Draft"
		message = claim_status_error(frappe.session.user, frappe.get_roles(), previous, self.claim_status)
		if message:
			frappe.throw(_(message), frappe.PermissionError)
