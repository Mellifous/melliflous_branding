# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.card_access import held_level, seed_rules
from melliflous_branding.companies import (
	FLOOR_DOCTYPES,
	FLOOR_EMAILS,
	FLOOR_ROLE,
	can_edit_distributor_profile,
	has_floor_role,
)
from melliflous_branding.distributors import can_open_distributor_360
from melliflous_branding.vans import can_open_vans_360, van_access


class FloorAccessTests(unittest.TestCase):
	def test_the_role_sees_every_distributor_and_van_without_delete(self):
		roles = ["Sales User", "Distributor Editor", "Van Editor", FLOOR_ROLE]
		self.assertTrue(has_floor_role(roles))
		self.assertEqual(van_access("anukumari@skgourmetspices.com", "anukumari@skgourmetspices.com", roles), "edit")
		self.assertNotEqual(van_access("anukumari@skgourmetspices.com", "anukumari@skgourmetspices.com", roles), "delete")
		self.assertTrue(can_open_vans_360("anu", "anukumari@skgourmetspices.com", roles))
		self.assertTrue(can_open_distributor_360("anu", roles))
		self.assertTrue(can_edit_distributor_profile("anu", "anukumari@skgourmetspices.com", [FLOOR_ROLE]))
		rules = {key: {"Owner": "", "Manager": "", "Employee": ""} for key in seed_rules()}
		people = {"distributor": {"anukumari@skgourmetspices.com": ""}, "vans": {"anukumari@skgourmetspices.com": ""}}
		self.assertEqual(held_level("distributor", "anukumari@skgourmetspices.com", "", roles, rules, people), "Create & Edit")
		self.assertEqual(held_level("vans", "priti@skgourmetspices.com", "priti@skgourmetspices.com", roles, rules, people), "Create & Edit")
		self.assertEqual(held_level("invoice", "anukumari@skgourmetspices.com", "", roles, rules, people), "")
		self.assertIn("public/js/van_list.js", (Path(__file__).resolve().parents[1] / "hooks.py").read_text())
		self.assertIn("Motihari", (Path(__file__).resolve().parents[1] / "public" / "js" / "van_list.js").read_text())
		rights = (Path(__file__).resolve().parents[1] / "company_records.py").read_text()
		self.assertIn("_COMPANY_RIGHTS", rights)
		self.assertIn('"select": 1', rights)
		self.assertIn("Distributor Profile", FLOOR_DOCTYPES)
		self.assertIn("Van Daily Report", FLOOR_DOCTYPES)
		self.assertEqual(FLOOR_EMAILS, ("anukumari@skgourmetspices.com", "priti@skgourmetspices.com"))
		self.assertNotIn("System Manager", FLOOR_ROLE)
		self.assertNotIn("HR Manager", FLOOR_ROLE)

	def test_sales_user_without_the_role_stays_limited(self):
		roles = ["Sales User"]
		self.assertFalse(has_floor_role(roles))
		self.assertEqual(van_access("raju@example.com", "raju@example.com", roles), "read")
		rules = seed_rules()
		self.assertEqual(held_level("vans", "raju@example.com", "", roles, rules, {}), "Full")


class FloorSiteTests(unittest.TestCase):
	def test_two_users_match_admin_counts_and_can_save(self):
		try:
			import frappe
		except Exception:
			self.skipTest("frappe is not installed")
		if not getattr(getattr(frappe, "local", None), "site", None):
			self.skipTest("no site")
		from melliflous_branding.company_records import ensure_floor_access

		ensure_floor_access()
		company = _ensure_company(frappe)
		customer = _ensure_customer(frappe, company)
		admin_profiles = set(frappe.get_all("Distributor Profile", pluck="name", limit=0) or [])
		admin_vans = set(frappe.get_all("Van", pluck="name", limit=0) or [])
		for email in ("floor-anu@example.com", "floor-priti@example.com"):
			user = _ensure_user(frappe, email)
			_only_floor_role(frappe, user)
			frappe.db.delete("User Permission", {"user": user, "allow": "Company"})
			previous = frappe.session.user
			try:
				frappe.set_user(user)
				self.assertEqual(set(frappe.get_list("Distributor Profile", pluck="name", limit=0) or []), admin_profiles)
				self.assertEqual(set(frappe.get_list("Van", pluck="name", limit=0) or []), admin_vans)
				self.assertFalse(frappe.has_permission("Distributor Profile", "delete", user=user))
				self.assertFalse(frappe.has_permission("Van Daily Report", "cancel", user=user))
				profile = frappe.get_doc(
					{"doctype": "Distributor Profile", "customer": customer, "company": company}
				)
				if not frappe.db.exists("Distributor Profile", customer):
					profile.insert()
				van_name = "ZZ-FLOOR"
				if not frappe.db.exists("Van", van_name):
					frappe.get_doc(
						{"doctype": "Van", "code": van_name, "van_type": "Company Van", "company": company}
					).insert()
				report = frappe.get_doc(
					{"doctype": "Van Daily Report", "van": van_name, "date": "2026-12-07", "worked": "Yes"}
				)
				report.insert()
				report.save()
			finally:
				frappe.set_user(previous)


def _ensure_company(frappe):
	name = frappe.db.get_value("Company", {}, "name")
	if name:
		return name
	doc = frappe.get_doc(
		{"doctype": "Company", "company_name": "Floor Test Co", "abbr": "FTC", "default_currency": "INR", "country": "India"}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _ensure_customer(frappe, company):
	if frappe.db.exists("Customer", "Floor Test Distributor"):
		return "Floor Test Distributor"
	doc = frappe.get_doc({"doctype": "Customer", "customer_name": "Floor Test Distributor", "customer_type": "Company"})
	if frappe.db.has_column("Customer", "custom_company"):
		doc.custom_company = company
	doc.insert(ignore_permissions=True)
	return doc.name


def _ensure_user(frappe, email):
	if frappe.db.exists("User", email):
		return email
	doc = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0})
	doc.insert(ignore_permissions=True)
	return doc.name


def _only_floor_role(frappe, user):
	from melliflous_branding.companies import FLOOR_ROLE

	doc = frappe.get_doc("User", user)
	doc.set("roles", [{"role": FLOOR_ROLE}])
	if doc.meta.has_field("role_profiles"):
		doc.set("role_profiles", [])
	if doc.meta.has_field("role_profile_name"):
		doc.role_profile_name = None
	doc.save(ignore_permissions=True)
