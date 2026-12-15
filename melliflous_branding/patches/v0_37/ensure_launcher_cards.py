# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Seed the launcher cards. Existing choices stay. No DocPerm is written for an empty doctype list."""

from melliflous_branding.card_access_records import ensure_card_access


def execute():
	ensure_card_access()
