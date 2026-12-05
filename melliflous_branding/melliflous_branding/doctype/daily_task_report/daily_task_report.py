# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

from frappe.model.document import Document


class DailyTaskReport(Document):
	def validate(self):
		from melliflous_branding.team_records import prepare_daily_task

		prepare_daily_task(self)
