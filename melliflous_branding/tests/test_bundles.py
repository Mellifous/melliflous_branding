# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.bundles import (
	MANAGED_ROLES,
	BundleError,
	bundle_card_levels,
	bundle_plan,
	bundle_roles,
	company_changes,
	distributor_limit,
	role_changes,
	sees_every_distributor,
)
from melliflous_branding.card_access import CARD_KEYS
from melliflous_branding.distributors import can_see_profile

PACKAGE = Path(__file__).resolve().parents[1]


class BundleTests(unittest.TestCase):
	def test_each_bundle_grants_the_cards_and_roles_it_should(self):
		field = bundle_card_levels("Field staff")
		self.assertEqual(field["attendance"], "Create & Edit")
		self.assertEqual(field["my_desk"], "Create & Edit")
		self.assertEqual(field["distributor"], "")
		self.assertEqual(field["quotation"], "")
		self.assertEqual(bundle_roles("Field staff"), [])

		office = bundle_card_levels("Office/Backend")
		self.assertEqual(office["distributor"], "Create & Edit")
		self.assertEqual(office["vans"], "Create & Edit")
		self.assertEqual(office["invoice"], "")
		self.assertEqual(bundle_roles("Office/Backend"), ["Sales Manager", "Distributor Editor", "Van Editor"])
		self.assertNotIn("Van Manager", bundle_roles("Office/Backend"))

		books = bundle_card_levels("Accountant")
		for key in ("quotation", "sales_order", "invoice", "payment", "stock", "my_desk", "attendance"):
			self.assertEqual(books[key], "Create & Edit")
		self.assertEqual(books["distributor"], "")
		self.assertEqual(books["vans"], "")
		self.assertIn("Sales User", bundle_roles("Accountant"))
		self.assertNotIn("Sales Manager", bundle_roles("Accountant"))

		edit = bundle_card_levels("Sales Manager", "Create & Edit")
		self.assertEqual(edit["distributor"], "Create & Edit")
		self.assertEqual(edit["vans"], "Create & Edit")
		self.assertNotIn("Van Manager", bundle_roles("Sales Manager", "Create & Edit"))
		full = bundle_card_levels("Sales Manager", "Full")
		self.assertEqual(full["distributor"], "Full")
		self.assertEqual(full["vans"], "Full")
		self.assertIn("Van Manager", bundle_roles("Sales Manager", "Full"))
		for levels in (field, office, books, edit, full):
			self.assertEqual(set(levels), set(CARD_KEYS))

	def test_managed_roles_leave_system_manager_and_other_roles_alone(self):
		self.assertNotIn("System Manager", MANAGED_ROLES)
		add, remove = role_changes(["System Manager", "Sales User", "Employee"], [])
		self.assertEqual(add, [])
		self.assertEqual(remove, ["Sales User"])
		add, remove = role_changes(["Sales User"], bundle_roles("Office/Backend"))
		self.assertIn("Sales Manager", add)
		self.assertIn("Sales User", remove)
		self.assertNotIn("System Manager", add + remove)

	def test_companies_and_a_specific_distributor_list(self):
		self.assertEqual(company_changes(["Foods"], ["Foods", "MIMT"]), (["MIMT"], []))
		self.assertEqual(company_changes(["Foods", "MIMT"], ["MIMT"]), ([], ["Foods"]))
		self.assertIsNone(distributor_limit("All in companies", ["AJ Traders"]))
		self.assertEqual(distributor_limit("Specific", ["AJ Traders", "AJ Traders", ""]), ["AJ Traders"])
		self.assertEqual(distributor_limit("Specific", []), [])

	def test_create_and_edit_on_the_card_is_not_limited_to_assigned_profiles(self):
		self.assertTrue(sees_every_distributor(["Sales User"], "Create & Edit"))
		self.assertTrue(sees_every_distributor(["Sales User"], "Full"))
		self.assertFalse(sees_every_distributor(["Sales User"], ""))
		self.assertFalse(sees_every_distributor(["Sales User"], "View"))
		self.assertTrue(sees_every_distributor(["Sales Manager"], ""))
		self.assertTrue(sees_every_distributor(["Employee"], ""))

	def test_owner_cannot_be_saved_onto_someone(self):
		with self.assertRaises(BundleError):
			bundle_plan("Owner")
		plan = bundle_plan("Field staff", companies=["Foods"], scope="Specific", distributors=["DP-1"])
		self.assertEqual(plan["companies"], ["Foods"])
		self.assertEqual(plan["distributors"], ["DP-1"])
		self.assertNotIn("System Manager", plan["roles"])

	def test_a_named_list_hides_every_other_distributor(self):
		manager = {"user": "mina@example.com", "roles": ["Sales Manager"], "distributor_names": {"DP-1"}}
		self.assertTrue(can_see_profile(manager, {"name": "DP-1", "customer": "AJ Traders"}))
		self.assertFalse(can_see_profile(manager, {"name": "DP-2", "customer": "Other"}))
		open_list = {"user": "mina@example.com", "roles": ["Sales Manager"]}
		self.assertTrue(can_see_profile(open_list, {"name": "DP-2"}))

	def test_the_page_saves_a_bundle_and_does_not_touch_system_manager(self):
		page = (PACKAGE / "melliflous_branding" / "page" / "access" / "access.js").read_text()
		records = (PACKAGE / "bundle_records.py").read_text()
		self.assertIn("save_access_bundle", page)
		self.assertIn("People", page)
		self.assertIn("account_is_locked", records)
		self.assertNotIn("System Manager", bundle_roles("Sales Manager", "Full"))
		self.assertIn('role != "System Manager"', records)
		limited = (PACKAGE / "distributor_records.py").read_text().split("def _distributor_card_level", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("_person_level", limited)
		self.assertNotIn("held_level", limited)
		self.assertIn("v0_26.ensure_card_access", (PACKAGE / "patches.txt").read_text())
