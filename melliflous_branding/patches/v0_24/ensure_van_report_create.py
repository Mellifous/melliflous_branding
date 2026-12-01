# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Let a sales user file a van day. Anu Kumari gets Sales User if she has no filing role."""

from melliflous_branding.van_records import ensure_van_report_create


def execute():
	ensure_van_report_create()
