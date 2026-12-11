# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Item and Supplier company fields, then fill blank home companies with MIMT.

A home company that is already set is left alone. Safe to run again: the
second run finds nothing blank from this pass.
"""

import frappe

from melliflous_branding.company_records import backfill_mimt_home_companies, ensure_master_company_fields


def execute():
	ensure_master_company_fields()
	backfill_mimt_home_companies()
	frappe.clear_cache()
