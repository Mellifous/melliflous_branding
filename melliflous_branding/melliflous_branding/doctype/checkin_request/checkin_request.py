# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document

from melliflous_branding.team_records import prepare_checkin_request


class CheckinRequest(Document):
	def validate(self):
		prepare_checkin_request(self)
