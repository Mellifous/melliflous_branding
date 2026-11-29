# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Customer company field and the one-company backfill. Safe to run again."""

from melliflous_branding.company_access_records import ensure_company_access_link
from melliflous_branding.company_records import ensure_customer_company
from melliflous_branding.distributor_records import ensure_distributor_editor


def execute():
	ensure_distributor_editor()
	ensure_customer_company()
	ensure_company_access_link()
