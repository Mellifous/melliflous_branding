# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Install and migrate hooks. Both are safe to run more than once."""

from __future__ import annotations


def after_install():
	from melliflous_branding.team_files import ensure_team_folders

	ensure_team_folders()


def after_migrate():
	from melliflous_branding.company_access_records import ensure_company_access_link
	from melliflous_branding.company_records import ensure_customer_company
	from melliflous_branding.customer_records import ensure_customer_fields
	from melliflous_branding.distributor_records import ensure_distributor_places
	from melliflous_branding.division_records import ensure_divisions
	from melliflous_branding.hsn_records import ensure_hsn_catalog
	from melliflous_branding.invoice_admin_records import ensure_invoice_admin
	from melliflous_branding.invoice_number_records import ensure_invoice_numbers
	from melliflous_branding.raven_roles import grant_missing_raven_roles
	from melliflous_branding.recipe_records import ensure_recipe_places
	from melliflous_branding.simple_records import ensure_simple_desk
	from melliflous_branding.target_records import ensure_target_places
	from melliflous_branding.team_files import ensure_team_folders

	ensure_team_folders()
	grant_missing_raven_roles()
	ensure_target_places()
	ensure_distributor_places()
	ensure_simple_desk()
	ensure_customer_fields()
	ensure_customer_company()
	ensure_company_access_link()
	ensure_invoice_admin()
	ensure_invoice_numbers()
	ensure_divisions()
	ensure_recipe_places()
	ensure_hsn_catalog()
	from melliflous_branding.price_list_records import ensure_priti_price_lists
	from melliflous_branding.van_records import ensure_vans

	ensure_vans()
	ensure_priti_price_lists()
	from melliflous_branding.activity_records import ensure_activity_link
	from melliflous_branding.bulk_invoice_records import ensure_bulk_invoice_link

	ensure_activity_link()
	ensure_bulk_invoice_link()
	try:
		from melliflous_branding.pipeline_records import ensure_dispatch_fields

		ensure_dispatch_fields()
	except Exception:
		import frappe

		frappe.logger("melliflous_branding").exception("Could not add dispatch fields")
	try:
		from melliflous_branding.card_access_records import ensure_card_access

		ensure_card_access()
	except Exception:
		import frappe

		frappe.logger("melliflous_branding").exception("Could not seed card access")
	try:
		from melliflous_branding.team_records import ensure_team

		ensure_team()
	except Exception:
		import frappe

		frappe.logger("melliflous_branding").exception("Could not set up staff check-in")
	try:
		from melliflous_branding.quick_actions_workspace import remove_quick_actions_workspace

		remove_quick_actions_workspace()
	except Exception:
		import frappe

		frappe.logger("melliflous_branding").exception("Could not remove the Quick Actions workspace")
	try:
		from melliflous_branding.invoice_admin_records import keep_einvoice_manual

		keep_einvoice_manual()
	except Exception:
		import frappe

		frappe.logger("melliflous_branding").exception("Could not turn off automatic e-invoice")
