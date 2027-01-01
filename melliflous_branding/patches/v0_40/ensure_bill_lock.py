# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Add cancel-reason fields and seed AJ on Bill Cancel Users when that user exists."""

from melliflous_branding.bill_lock_records import ensure_bill_lock


def execute():
	ensure_bill_lock()
