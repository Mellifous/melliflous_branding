# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Seed home-card access so every tier keeps the access they have today."""

from melliflous_branding.card_access_records import ensure_card_access


def execute():
	ensure_card_access()
