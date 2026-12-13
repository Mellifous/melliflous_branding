# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Landing cards on the desktop. The old Home workspace stays hidden."""


def execute():
	from melliflous_branding.desk_cards_records import ensure_landing_cards

	ensure_landing_cards()
