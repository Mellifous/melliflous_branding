# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hide standard workspaces. Hisab pages stay. Nothing is deleted."""


def execute():
	from melliflous_branding.hisab_only_desk_records import ensure_hisab_only_desk
	from melliflous_branding.payment_history_records import ensure_payment_voucher

	ensure_hisab_only_desk()
	ensure_payment_voucher()
