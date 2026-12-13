# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Show Hisab 360 on the desk. The page route stays /desk/command-home."""


def execute():
	from melliflous_branding.desk_cards_records import ensure_landing_cards

	ensure_landing_cards()
