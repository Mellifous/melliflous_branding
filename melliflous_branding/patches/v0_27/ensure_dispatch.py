# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Dispatch fields on Delivery Note, and Goods Ready on the sales order."""

from melliflous_branding.pipeline_records import ensure_dispatch_fields


def execute():
	ensure_dispatch_fields()
