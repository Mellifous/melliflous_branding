# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Give every tier My Desk. Existing card choices stay as they are."""

from melliflous_branding.card_access_records import ensure_card_access


def execute():
	ensure_card_access()
