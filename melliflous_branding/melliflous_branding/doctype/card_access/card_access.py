# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document


class CardAccess(Document):
	def before_save(self):
		self.owner_level = "Full"
