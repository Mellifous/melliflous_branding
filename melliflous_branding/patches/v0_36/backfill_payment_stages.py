# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Recompute Distributor 360 payment stamps from submitted receipts.

Does not insert or change a Payment Entry or a Sales Invoice.
"""


def execute():
	from melliflous_branding.payment_sync_records import backfill_payment_stages

	backfill_payment_stages()
