# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Install and migrate hooks. Both are safe to run more than once."""

from __future__ import annotations

from melliflous_branding.migrate_safe import run_migrate_step


def after_install():
	"""Kept for older callers. Install goes through the guarded hook."""
	from melliflous_branding.migrate_hook import after_install as start

	start()


def after_migrate():
	"""Kept for older callers. Migrate only queues the setup."""
	from melliflous_branding.migrate_hook import after_migrate as start

	start()


def run_post_migrate():
	"""The queued setup. Each step is isolated. One failure does not stop the next."""
	steps = (
		("Team folders", _team_folders),
		("Raven roles", _raven_roles),
		("Targets", _targets),
		("Distributors", _distributors),
		("Simple desk", _simple_desk),
		("Customer fields", _customer_fields),
		("Customer company", _customer_company),
		("Company access", _company_access),
		("Invoice admin", _invoice_admin),
		("Bill lock", _bill_lock),
		("Invoice numbers", _invoice_numbers),
		("Divisions", _divisions),
		("Recipes", _recipes),
		("HSN catalog", _hsn),
		("Vans", _vans),
		("Priti price lists", _price_lists),
		("Activity link", _activity),
		("Bulk invoice link", _bulk_invoice),
		("Dispatch fields", _dispatch),
		("Card access", _card_access),
		("Staff check-in", _staff_checkin),
		("Distributor and van access", _floor_access),
		("Quick Actions workspace", _quick_actions),
		("Manual e-invoice", _einvoice),
		("Inline payment", _inline_payment),
		("Single home", _single_home),
		("Landing cards", _landing_cards),
		("GST tax invoice", _gst_invoice),
		("Hisab shell", _hisab_shell),
		("Hisab only desk", _hisab_only_desk),
		("Payment voucher", _payment_voucher),
		("Payment stages", _payment_stages),
	)
	for label, step in steps:
		run_migrate_step(label, step)


def _team_folders():
	from melliflous_branding.team_files import ensure_team_folders

	ensure_team_folders()


def _raven_roles():
	from melliflous_branding.raven_roles import grant_missing_raven_roles

	grant_missing_raven_roles()


def _targets():
	from melliflous_branding.target_records import ensure_target_places

	ensure_target_places()


def _distributors():
	from melliflous_branding.distributor_records import ensure_distributor_places

	ensure_distributor_places()


def _simple_desk():
	from melliflous_branding.simple_records import ensure_simple_desk

	ensure_simple_desk()


def _customer_fields():
	from melliflous_branding.customer_records import ensure_customer_fields

	ensure_customer_fields()


def _customer_company():
	from melliflous_branding.company_records import ensure_customer_company

	ensure_customer_company()


def _company_access():
	from melliflous_branding.company_access_records import ensure_company_access_link

	ensure_company_access_link()


def _invoice_admin():
	from melliflous_branding.invoice_admin_records import ensure_invoice_admin

	ensure_invoice_admin()


def _bill_lock():
	from melliflous_branding.bill_lock_records import ensure_bill_lock

	ensure_bill_lock()


def _invoice_numbers():
	from melliflous_branding.invoice_number_records import ensure_invoice_numbers

	ensure_invoice_numbers()


def _divisions():
	from melliflous_branding.division_records import ensure_divisions

	ensure_divisions()


def _recipes():
	from melliflous_branding.recipe_records import ensure_recipe_places

	ensure_recipe_places()


def _hsn():
	from melliflous_branding.hsn_records import ensure_hsn_catalog

	ensure_hsn_catalog()


def _vans():
	from melliflous_branding.van_records import ensure_vans

	ensure_vans()


def _price_lists():
	from melliflous_branding.price_list_records import ensure_priti_price_lists

	ensure_priti_price_lists()


def _activity():
	from melliflous_branding.activity_records import ensure_activity_link

	ensure_activity_link()


def _bulk_invoice():
	from melliflous_branding.bulk_invoice_records import ensure_bulk_invoice_link

	ensure_bulk_invoice_link()


def _dispatch():
	from melliflous_branding.pipeline_records import ensure_dispatch_fields

	ensure_dispatch_fields()


def _card_access():
	from melliflous_branding.card_access_records import ensure_card_access

	ensure_card_access()


def _staff_checkin():
	from melliflous_branding.team_records import ensure_team

	ensure_team()


def _floor_access():
	from melliflous_branding.company_records import ensure_floor_access

	ensure_floor_access()


def _quick_actions():
	from melliflous_branding.quick_actions_workspace import remove_quick_actions_workspace

	remove_quick_actions_workspace()


def _einvoice():
	from melliflous_branding.invoice_admin_records import keep_einvoice_manual

	keep_einvoice_manual()


def _inline_payment():
	from melliflous_branding.inline_payment_records import ensure_inline_payment

	ensure_inline_payment()


def _single_home():
	from melliflous_branding.single_home import ensure_single_home

	ensure_single_home()


def _landing_cards():
	from melliflous_branding.desk_cards_records import ensure_landing_cards

	ensure_landing_cards()


def _gst_invoice():
	from melliflous_branding.gst_invoice_records import ensure_gst_invoice

	ensure_gst_invoice()


def _hisab_shell():
	from melliflous_branding.hisab_shell_records import ensure_hisab_shell

	ensure_hisab_shell()


def _hisab_only_desk():
	from melliflous_branding.hisab_only_desk_records import ensure_hisab_only_desk

	ensure_hisab_only_desk()


def _payment_voucher():
	from melliflous_branding.payment_history_records import ensure_payment_voucher

	ensure_payment_voucher()


def _payment_stages():
	from melliflous_branding.payment_sync_records import backfill_payment_stages

	backfill_payment_stages()
