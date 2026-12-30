# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest

from melliflous_branding.companies import (
	access_grid,
	can_edit_distributor_profile,
	choose_customer_company,
	company_allowed,
	company_in_sql,
	customer_visible,
	restrict_company_rows,
	plan_customer_companies,
	sees_all_companies,
	tick_action,
	without_company_access,
)


class TestCompanySeparation(unittest.TestCase):
	def test_admins_see_every_company_and_everyone_else_needs_an_assignment(self):
		self.assertTrue(sees_all_companies("Administrator", "", []))
		self.assertTrue(sees_all_companies("boss@example.com", "", ["System Manager"]))
		self.assertTrue(sees_all_companies("Akash", "akash@skgourmetspices.com", ["Sales User"]))
		self.assertFalse(sees_all_companies("priya@example.com", "", ["Sales User"]))
		self.assertFalse(sees_all_companies("priya@example.com", "", ["Sales Manager"]))
		self.assertTrue(company_allowed("Foods", [], True))
		self.assertFalse(company_allowed("Foods", [], False))
		self.assertFalse(company_allowed("", ["Foods"], False))
		self.assertTrue(company_allowed("Foods", ["Foods", "Spices"], False))
		self.assertFalse(company_allowed("Other", ["Foods"], False))
		self.assertEqual(company_in_sql([], False), " and 1=0")
		self.assertEqual(company_in_sql(["Foods"], True), "")
		self.assertEqual(company_in_sql(["Foods", "Spices"], False, "si"), " and si.company in ('Foods', 'Spices')")

	def test_restricted_rows_stay_inside_assigned_companies(self):
		rows = [
			{"code": "NORTH VAN", "company": "Foods"},
			{"code": "OTHER VAN", "company": "Spices"},
		]
		empty = restrict_company_rows(rows, "", ["Foods"], False)
		self.assertEqual([row["code"] for row in empty], ["NORTH VAN"])
		own = restrict_company_rows(rows, "Foods", ["Foods"], False)
		self.assertEqual([row["code"] for row in own], ["NORTH VAN"])
		other = restrict_company_rows(rows, "Spices", ["Foods"], False)
		self.assertEqual(other, [])
		self.assertFalse(company_allowed("Spices", ["Foods"], False))

	def test_a_customer_is_shared_only_when_a_company_is_listed(self):
		self.assertTrue(customer_visible("Foods", [], ["Foods"], False))
		self.assertFalse(customer_visible("Foods", [], ["Spices"], False))
		self.assertTrue(customer_visible("Foods", ["Spices"], ["Spices"], False))
		self.assertFalse(customer_visible("", [], ["Foods"], False))
		self.assertTrue(customer_visible("Other", [], [], True))
		self.assertFalse(customer_visible("Foods", ["Spices"], [], False))

	def test_backfill_fills_one_agreed_company_and_leaves_a_mix_blank(self):
		self.assertEqual(choose_customer_company(["Foods", "Foods"], ["Foods"]), "Foods")
		self.assertEqual(choose_customer_company(["Foods"], ["Spices"]), "")
		self.assertEqual(choose_customer_company([], []), "")
		plan = plan_customer_companies(
			[
				{"name": "Set", "current": "", "invoice_companies": ["Foods"], "profile_companies": ["Foods"]},
				{"name": "Mixed", "current": "", "invoice_companies": ["Foods", "Spices"], "profile_companies": []},
				{"name": "Kept", "current": "Spices", "invoice_companies": ["Foods"], "profile_companies": []},
				{"name": "Empty", "current": "", "invoice_companies": [], "profile_companies": []},
			]
		)
		self.assertEqual(plan["set"], {"Set": "Foods"})
		self.assertEqual(plan["ambiguous"], [{"customer": "Mixed", "companies": ["Foods", "Spices"]}])
		self.assertEqual(plan["already"], ["Kept"])
		self.assertEqual(plan["unset"], ["Empty"])
		self.assertFalse(can_edit_distributor_profile("priya@example.com", "", []))
		self.assertFalse(can_edit_distributor_profile("boss@example.com", "boss@example.com", ["System Manager"]))
		self.assertTrue(can_edit_distributor_profile("Priti", "priti@skgourmetspices.com", ["Distributor Editor"]))

	def test_company_access_ticks_and_locks_admins(self):
		self.assertEqual(tick_action(True, False, True), "refuse")
		self.assertEqual(tick_action(False, False, True), "create")
		self.assertEqual(tick_action(False, True, False), "delete")
		self.assertEqual(tick_action(False, True, True), "keep")
		grid = access_grid(
			[
				{"name": "Administrator", "full_name": "Administrator", "email": "admin@example.com", "roles": ["System Manager"]},
				{"name": "priti@skgourmetspices.com", "full_name": "Priti", "email": "priti@skgourmetspices.com", "roles": ["Distributor Editor"]},
				{"name": "anu@example.com", "full_name": "Anu", "email": "anu@example.com", "roles": ["Sales User"]},
			],
			["Foods", "Spices"],
			[{"user": "priti@skgourmetspices.com", "for_value": "Foods", "is_default": 1}],
		)
		self.assertEqual(grid["companies"], ["Foods", "Spices"])
		self.assertEqual(grid["missing"], ["Anu"])
		locked = next(row for row in grid["rows"] if row["user"] == "Administrator")
		self.assertTrue(locked["locked"])
		self.assertEqual(locked["ticks"], {})
		priti = next(row for row in grid["rows"] if row["label"] == "Priti")
		self.assertEqual(priti["ticks"], {"Foods": True, "Spices": False})
		self.assertEqual(priti["default"], "Foods")
		self.assertTrue(priti["edit_distributors"])
		self.assertEqual(
			without_company_access(
				[{"link_to": "company-access", "label": "Company Access"}, {"link_to": "vans-360"}],
				False,
			),
			[{"link_to": "vans-360"}],
		)
		self.assertEqual(len(without_company_access([{"link_to": "company-access"}], True)), 1)
		from pathlib import Path

		package = Path(__file__).resolve().parents[1]
		sidebar = (package / "melliflous_branding/sidebar/melliflous_branding/melliflous_branding.json").read_text()
		self.assertEqual(sidebar.count("company-access"), 1)
		page = (package / "melliflous_branding/page/company_access/company_access.js").read_text()
		self.assertIn("set_company_access", page)
		self.assertIn("set_distributor_editor", page)
		self.assertIn("min-height: 44px", page)
		self.assertIn("All companies", page)
		self.assertIn("will see nothing", page)
		self.assertNotIn("company-access", (package / "hooks.py").read_text().split("add_to_apps_screen", 1)[1].split("DESK_ASSET_VERSION", 1)[0])
