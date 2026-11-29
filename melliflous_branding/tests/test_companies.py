# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest

from melliflous_branding.companies import (
	can_edit_distributor_profile,
	choose_customer_company,
	company_allowed,
	customer_visible,
	plan_customer_companies,
	sees_all_companies,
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
