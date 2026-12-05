# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document


class PlacePin(Document):
	def validate(self):
		from melliflous_branding.team_records import prepare_place_pin

		prepare_place_pin(self)
