# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hide the retired van links and the invoice van field. Does not edit V04 to V09."""

from melliflous_branding.van_records import ensure_vans


def execute():
	ensure_vans()
