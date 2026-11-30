# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document

from melliflous_branding.team_records import prepare_place_pin


class PlacePin(Document):
	def validate(self):
		prepare_place_pin(self)
