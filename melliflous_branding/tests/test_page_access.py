# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.page_access import page_is_open

PACKAGE = Path(__file__).resolve().parents[1]
ANU = ["Sales Manager", "Sales User", "Customer", "Distributor Editor", "Raven User"]


def page_roles(name) -> list:
	payload = json.loads((PACKAGE / "melliflous_branding" / "page" / name / f"{name}.json").read_text())
	return [row["role"] for row in payload["roles"]]


class PageAccessTests(unittest.TestCase):
	def test_a_sales_user_can_open_vans_and_distributor_360(self):
		self.assertNotIn("System Manager", ANU)
		self.assertTrue(page_is_open(ANU, page_roles("vans_360")))
		self.assertTrue(page_is_open(["Sales User"], page_roles("vans_360")))
		self.assertTrue(page_is_open(ANU, page_roles("distributor_360")))
		self.assertFalse(page_is_open(["Accounts User"], page_roles("vans_360")))
		self.assertFalse(page_is_open(["Customer", "Raven User"], page_roles("distributor_360")))
		self.assertTrue(page_is_open(["Sales User"], []))
		self.assertTrue(page_is_open(["Administrator"], ["System Manager"]))

	def test_the_desk_loader_reads_page_roles_without_doctype_permission(self):
		body = (PACKAGE / "page_access.py").read_text()
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("frappe.desk.desk_page.getpage", hooks)
		self.assertIn("melliflous_branding.page_access.getpage", hooks)
		self.assertIn("page.flags.ignore_permissions = True", body)
		self.assertIn("page.load_from_db()", body)
		self.assertNotIn('get_doc("Page", name)', body)
		self.assertIn("ignore_permissions=True", body)
		self.assertIn('"Has Role"', body)
		self.assertIn("roles_for_page", body)
