# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Create the Team Manager role before DocType sync. AJ is granted it after sync."""

from melliflous_branding.team_records import ensure_team_role


def execute():
	ensure_team_role()
