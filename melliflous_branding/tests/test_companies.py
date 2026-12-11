# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.companies import (
	access_grid,
	can_edit_distributor_profile,
	choose_customer_company,
	company_allowed,
	company_in_sql,
	customer_visible,
	plan_blank_companies,
	plan_customer_companies,
	plan_permission_save,
	sees_all_companies,
	tick_action,
	without_company_access,
)
from melliflous_branding.divisions import MIMT_COMPANY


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
		self.assertEqual(locked["note"], "All companies")
		self.assertIn("will see nothing", next(row for row in grid["rows"] if row["label"] == "Anu")["note"])
		self.assertIn("first ticked", priti["note"])
		self.assertEqual(
			without_company_access(
				[{"link_to": "company-access", "label": "Company Access"}, {"link_to": "vans-360"}],
				False,
			),
			[{"link_to": "vans-360"}],
		)
		self.assertEqual(len(without_company_access([{"link_to": "company-access"}], True)), 1)
		package = Path(__file__).resolve().parents[1]
		sidebar = (package / "melliflous_branding/sidebar/melliflous_branding/melliflous_branding.json").read_text()
		self.assertEqual(sidebar.count("company-access"), 1)
		page = (package / "melliflous_branding/page/company_access/company_access.js").read_text()
		self.assertIn("save_company_access", page)
		self.assertIn("Save", page)
		self.assertNotIn("set_distributor_editor", page)
		self.assertIn("min-height: 44px", page)
		self.assertIn("All companies", page)
		self.assertIn("will see nothing", page)
		self.assertNotIn("company-access", (package / "hooks.py").read_text().split("add_to_apps_screen", 1)[1].split("DESK_ASSET_VERSION", 1)[0])

	def test_one_save_defaults_the_first_tick_and_blank_rows_become_mimt(self):
		self.assertFalse(customer_visible("", [], ["Foods"], False))
		self.assertTrue(customer_visible("", ["Foods"], ["Foods"], False))
		self.assertTrue(customer_visible("Foods", [], [], True))
		plan = plan_permission_save(["Foods", "Spices"], ["Spices"], ["Spices", "Foods"], False)
		self.assertEqual(plan["default"], "Foods")
		self.assertEqual(
			plan["creates"],
			[{"company": "Foods", "is_default": 1, "apply_to_all_doctypes": 1}],
		)
		self.assertEqual(plan["deletes"], [])
		self.assertEqual(plan["kept"], ["Spices"])
		only = plan_permission_save(["Foods", "Spices"], [], ["Spices"], False)
		self.assertEqual(only["default"], "Spices")
		self.assertEqual(only["creates"][0]["apply_to_all_doctypes"], 1)
		self.assertEqual(only["creates"][0]["is_default"], 1)
		cleared = plan_permission_save(["Foods"], ["Foods"], [], False)
		self.assertEqual(cleared["deletes"], ["Foods"])
		self.assertEqual(cleared["default"], "")
		fresh = plan_permission_save(["Foods", "Spices"], [], [], False)
		self.assertEqual(fresh["creates"], [])
		self.assertEqual(fresh["default"], "")
		locked = plan_permission_save(["Foods"], [], ["Foods"], True)
		self.assertTrue(locked["refused"])
		self.assertEqual(locked["creates"], [])
		filled = plan_blank_companies(
			[{"name": "Item A", "current": ""}, {"name": "Item B", "current": "Foods"}, {"name": "Item C", "current": "  "}],
			MIMT_COMPANY,
		)
		self.assertEqual(filled["set"], {"Item A": MIMT_COMPANY, "Item C": MIMT_COMPANY})
		self.assertEqual(filled["already"], ["Item B"])
		self.assertEqual(plan_blank_companies([{"name": "Item A", "current": ""}], "")["skipped"], ["Item A"])
		package = Path(__file__).resolve().parents[1]
		hooks = (package / "hooks.py").read_text()
		self.assertIn("company_records.item_permission_query", hooks)
		self.assertIn("company_records.has_item_permission", hooks)
		self.assertIn("company_records.supplier_permission_query", hooks)
		self.assertIn("company_records.has_supplier_permission", hooks)
		self.assertIn("company_records.prepare_item_company", hooks)
		self.assertIn("company_records.prepare_supplier_company", hooks)
		self.assertIn("public/js/company_master.js", hooks)
		fixture = json.loads((package / "fixtures" / "custom_field.json").read_text())
		by_name = {row["name"]: row for row in fixture}
		self.assertEqual(by_name["Item-custom_company"]["ignore_user_permissions"], 1)
		self.assertEqual(by_name["Item-custom_company"]["options"], "Company")
		self.assertEqual(by_name["Item-custom_also_companies"]["options"], "Item Company")
		self.assertEqual(by_name["Supplier-custom_company"]["insert_after"], "supplier_name")
		self.assertEqual(by_name["Supplier-custom_also_companies"]["options"], "Supplier Company")
		for folder, title in (("item_company", "Item Company"), ("supplier_company", "Supplier Company")):
			child = json.loads((package / "melliflous_branding" / "doctype" / folder / f"{folder}.json").read_text())
			self.assertEqual(child["istable"], 1)
			self.assertEqual(child["name"], title)
			company = next(field for field in child["fields"] if field["fieldname"] == "company")
			self.assertEqual(company["reqd"], 1)
		patches = (package / "patches.txt").read_text()
		self.assertIn("melliflous_branding.patches.v0_31.ensure_master_companies", patches)
		self.assertIn("backfill_mimt_home_companies", (package / "patches" / "v0_31" / "ensure_master_companies.py").read_text())
		self.assertIn("ensure_master_company_fields", (package / "install.py").read_text())
		self.assertIn('ifnull(custom_company, \'\') = \'\'', (package / "company_records.py").read_text())
		theme = (package / "public" / "js" / "desk_theme.js").read_text()
		tiles = (package / "public" / "js" / "desk_tiles.js").read_text()
		self.assertIn("/desk/company-access", theme)
		self.assertIn("Company Access", theme)
		self.assertIn("System Manager", theme)
		self.assertIn("/desk/company-access", tiles)
		self.assertIn("System Manager", tiles)
		self.assertNotIn("Distributor 360", tiles)
