# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Give AJ the Team Manager role, seed the two sites, and add the employee fields."""

from melliflous_branding.team_records import ensure_team


def execute():
	ensure_team()
