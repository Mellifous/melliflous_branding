# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document


class CheckinRequest(Document):
	def validate(self):
		# Imported here so loading this DocType during migrate cannot import the setup module.
		from melliflous_branding.team_records import prepare_checkin_request

		prepare_checkin_request(self)
