# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.card_access import held_level, seed_rules
from melliflous_branding.companies import (
	FLOOR_DOCTYPES,
	FLOOR_EMAILS,
	FLOOR_ROLE,
	can_edit_distributor_profile,
	floor_customer_permission,
	has_floor_role,
	skips_company_filter,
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
		for doctype in (
			"Customer",
			"Customer Primary Target",
			"Distributor Profile",
			"Distributor KYC",
			"Distributor Visit",
			"Van Beat",
			"Beat Retailer",
			"Trade Scheme",
			"Scheme Claim",
			"Distributor Complaint",
			"Field Task",
			"Distributor Stock Statement",
			"Payment Follow-up",
		):
			self.assertIn(doctype, FLOOR_DOCTYPES)
			self.assertTrue(skips_company_filter([FLOOR_ROLE], doctype, False))
		self.assertFalse(skips_company_filter(["Sales User"], "Customer", False))
		self.assertTrue(skips_company_filter(["Sales User"], "Customer", True))
		floor_rights = rights.split("_FLOOR_RIGHTS = {", 1)[1].split("_COMPANY_RIGHTS", 1)[0]
		self.assertIn('"read": 1', floor_rights)
		self.assertIn('"write": 1', floor_rights)
		self.assertIn('"create": 1', floor_rights)
		self.assertIn('"select": 1', floor_rights)
		self.assertIn('"delete": 0', floor_rights)
		self.assertIn('"cancel": 0', floor_rights)
		target = json.loads(
			(Path(__file__).resolve().parents[1] / "melliflous_branding/doctype/customer_primary_target/customer_primary_target.json").read_text()
		)
		floor = next(row for row in target["permissions"] if row["role"] == FLOOR_ROLE)
		self.assertEqual(floor["delete"], 0)
		self.assertEqual(floor["cancel"], 0)
		self.assertEqual(floor["create"], 1)
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		picker = page.split('fieldname: "distributor"', 1)[1].split("companyControl", 1)[0]
		self.assertIn("ignore_user_permissions: 1", picker)
		self.assertIn("melliflous_branding.patches.v0_30.ensure_floor_book", (Path(__file__).resolve().parents[1] / "patches.txt").read_text())
		self.assertTrue(floor_customer_permission([FLOOR_ROLE], "read", False))
		self.assertTrue(floor_customer_permission([FLOOR_ROLE], "write", False))
		self.assertTrue(floor_customer_permission([FLOOR_ROLE], "create", False))
		self.assertFalse(floor_customer_permission([FLOOR_ROLE], "delete", False))
		self.assertFalse(floor_customer_permission([FLOOR_ROLE], "cancel", False))
		self.assertIsNone(floor_customer_permission(["Sales User"], "read", False))
		self.assertIsNone(floor_customer_permission(["System Manager", FLOOR_ROLE], "delete", True))
		opened = rights.split("def assert_customer_visible", 1)[1].split("\ndef doctype_condition", 1)[0]
		self.assertLess(opened.index("floor_customer_permission"), opened.index("You cannot open this customer."))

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
			van_name = "ZZ-FLOOR"
			item = _ensure_item(frappe)
			_clear_floor_rows(frappe, van_name)
			if not frappe.db.exists("Van", van_name):
				frappe.get_doc(
					{"doctype": "Van", "code": van_name, "van_type": "Company Van", "company": company}
				).insert(ignore_permissions=True)
			try:
				frappe.set_user(user)
				self.assertEqual(set(frappe.get_list("Distributor Profile", pluck="name", limit=0) or []), admin_profiles)
				self.assertEqual(set(frappe.get_list("Van", pluck="name", limit=0) or []), admin_vans)
				self.assertFalse(frappe.has_permission("Distributor Profile", "delete", user=user))
				self.assertTrue(frappe.has_permission("Van Daily Report", "create", user=user))
				self.assertTrue(frappe.has_permission("Cash Transfer", "create", user=user))
				self.assertFalse(frappe.has_permission("Van Daily Report", "delete", user=user))
				self.assertFalse(frappe.has_permission("Van Daily Report", "cancel", user=user))
				self.assertFalse(frappe.has_permission("Sales Invoice", "create", user=user))
				profile = frappe.get_doc(
					{"doctype": "Distributor Profile", "customer": customer, "company": company}
				)
				if not frappe.db.exists("Distributor Profile", customer):
					profile.insert()
				report = frappe.get_doc(
					{
						"doctype": "Van Daily Report",
						"van": van_name,
						"date": "2026-12-07",
						"worked": "Yes",
						"company": company,
						"sales": 0,
						"cash": 0,
						"online": 0,
						"credit": 0,
						"counters_visited": 3,
						"productive_counters": 1,
						"entry_mode": "Enter items",
						"items": [{"item": item, "qty": 2, "rate": 10}],
					}
				)
				self.assertTrue(frappe.has_permission("Van Daily Report", "create", doc=report, user=user))
				self.assertFalse(frappe.has_permission("Van Daily Report", "delete", doc=report, user=user))
				self.assertFalse(frappe.has_permission("Van Daily Report", "cancel", doc=report, user=user))
				report.insert()
				self.assertEqual(report.counters_visited, 3)
				self.assertEqual(len(report.items), 1)
				report.save()
				cash = frappe.get_doc(
					{
						"doctype": "Cash Transfer",
						"posting_date": "2026-12-07",
						"from_holder": "Anu",
						"to_holder": "Bank",
						"amount": 1,
						"company": company,
						"reference": "ZZ-FLOOR",
					}
				)
				self.assertTrue(frappe.has_permission("Cash Transfer", "create", doc=cash, user=user))
				self.assertFalse(frappe.has_permission("Cash Transfer", "delete", doc=cash, user=user))
				cash.insert()
			finally:
				frappe.set_user(previous)

	def test_floor_manager_opens_customers_of_different_companies(self):
		try:
			import frappe
		except Exception:
			self.skipTest("frappe is not installed")
		if not getattr(getattr(frappe, "local", None), "site", None):
			self.skipTest("no site")
		from melliflous_branding.api.access_check import check_user_access
		from melliflous_branding.company_records import ensure_floor_access

		ensure_floor_access()
		first, second = _two_companies(frappe)
		left = _ensure_customer_home(frappe, "Floor Customer A", first)
		right = _ensure_customer_home(frappe, "Floor Customer B", second)
		user = _ensure_user(frappe, "floor-customer-read@example.com")
		_only_floor_role(frappe, user)
		frappe.db.delete("User Permission", {"user": user, "allow": "Company"})
		previous = frappe.session.user
		try:
			for name in (left, right):
				doc = frappe.get_doc("Customer", name)
				self.assertNotEqual((doc.get("custom_company") or "").strip(), "")
				self.assertTrue(frappe.has_permission("Customer", "read", doc=doc, user=user))
				self.assertTrue(frappe.has_permission("Customer", "write", doc=doc, user=user))
				self.assertFalse(frappe.has_permission("Customer", "delete", doc=doc, user=user))
				self.assertFalse(frappe.has_permission("Customer", "cancel", doc=doc, user=user))
			if frappe.db.exists("DocType", "Distributor Profile"):
				if not frappe.db.exists("Distributor Profile", left):
					frappe.get_doc(
						{"doctype": "Distributor Profile", "customer": left, "company": first}
					).insert(ignore_permissions=True)
				profile = frappe.get_doc("Distributor Profile", left)
				self.assertTrue(frappe.has_permission("Distributor Profile", "read", doc=profile, user=user))
				self.assertTrue(frappe.has_permission("Distributor Profile", "write", doc=profile, user=user))
				self.assertFalse(frappe.has_permission("Distributor Profile", "delete", doc=profile, user=user))
				self.assertFalse(frappe.has_permission("Distributor Profile", "cancel", doc=profile, user=user))
			if frappe.db.exists("DocType", "Distributor KYC"):
				rights = _role_rights(frappe, "Distributor KYC", "Distributor & Van Manager")
				self.assertEqual(rights.get("read"), 1)
				self.assertEqual(rights.get("write"), 1)
				self.assertEqual(rights.get("create"), 1)
				self.assertEqual(rights.get("delete"), 0)
				self.assertEqual(rights.get("cancel"), 0)
			frappe.set_user("Administrator")
			report = check_user_access(user)
			self.assertGreaterEqual(len(report["customers"]), 1)
			for row in report["customers"]:
				self.assertTrue(row["read"], row["name"])
				self.assertTrue(row["write"], row["name"])
				self.assertFalse(row["delete"], row["name"])
				self.assertFalse(row["cancel"], row["name"])
		finally:
			frappe.set_user(previous)

	def test_the_dashboard_opens_customers_of_different_companies(self):
		try:
			import frappe
		except Exception:
			self.skipTest("frappe is not installed")
		if not getattr(getattr(frappe, "local", None), "site", None):
			self.skipTest("no site")
		from melliflous_branding.distributor_records import dashboard

		first, second = _two_companies(frappe)
		left = _ensure_customer_home(frappe, "Floor Dash A", first)
		right = _ensure_customer_home(frappe, "Floor Dash B", second)
		user = _ensure_user(frappe, "floor-dashboard@example.com")
		_only_floor_role(frappe, user)
		frappe.db.delete("User Permission", {"user": user, "allow": "Company"})
		previous = frappe.session.user
		try:
			frappe.set_user(user)
			self.assertFalse(frappe.has_permission("Customer", "delete", user=user))
			self.assertFalse(frappe.has_permission("Customer", "cancel", user=user))
			for name, home in ((left, first), (right, second)):
				try:
					payload = dashboard(name, home)
				except frappe.PermissionError as exc:
					self.fail(str(exc))
				self.assertEqual(payload.get("customer"), name)
				self.assertNotIn("You cannot open this customer.", str(payload))
		finally:
			frappe.set_user(previous)


def _role_rights(frappe, doctype, role):
	for table in ("Custom DocPerm", "DocPerm"):
		if not frappe.db.table_exists(table):
			continue
		row = frappe.db.get_value(
			table,
			{"parent": doctype, "role": role, "permlevel": 0},
			["read", "write", "create", "delete", "cancel"],
			as_dict=True,
		)
		if row:
			return row
	return {}


def _two_companies(frappe):
	names = frappe.get_all("Company", pluck="name", limit=2) or []
	if len(names) >= 2 and names[0] != names[1]:
		return names[0], names[1]
	first = names[0] if names else _ensure_company(frappe)
	return first, _ensure_named_company(frappe, "Floor Other Co", "FOC")


def _ensure_named_company(frappe, name, abbr):
	if frappe.db.exists("Company", name):
		return name
	doc = frappe.get_doc(
		{"doctype": "Company", "company_name": name, "abbr": abbr, "default_currency": "INR", "country": "India"}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _ensure_customer_home(frappe, name, company):
	if frappe.db.exists("Customer", name):
		if frappe.db.has_column("Customer", "custom_company"):
			frappe.db.set_value("Customer", name, "custom_company", company, update_modified=False)
		return name
	doc = frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company"})
	if frappe.db.has_column("Customer", "custom_company"):
		doc.custom_company = company
	doc.insert(ignore_permissions=True)
	return doc.name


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


def _ensure_item(frappe):
	if not frappe.db.exists("DocType", "Item"):
		return "ZZ-FLOOR-SKU"
	name = "ZZ-FLOOR-SKU"
	if frappe.db.exists("Item", name):
		return name
	group = frappe.db.get_value("Item Group", {}, "name") or "All Item Groups"
	uom = frappe.db.get_value("UOM", {}, "name") or "Nos"
	doc = frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": name,
			"item_name": name,
			"item_group": group,
			"stock_uom": uom,
			"is_stock_item": 0,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _clear_floor_rows(frappe, van_name):
	for name in frappe.get_all("Van Daily Report", filters={"van": van_name}, pluck="name") or []:
		frappe.delete_doc("Van Daily Report", name, force=1, ignore_permissions=True)
	for name in frappe.get_all("Cash Transfer", filters={"reference": "ZZ-FLOOR"}, pluck="name") or []:
		frappe.delete_doc("Cash Transfer", name, force=1, ignore_permissions=True)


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
