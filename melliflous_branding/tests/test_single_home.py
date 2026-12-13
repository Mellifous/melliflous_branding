# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.single_home import (
	hide_home_workspace,
	home_default_updates,
	standard_home_kind,
)

PACKAGE = Path(__file__).resolve().parents[1]


class SingleHomeRouteTests(unittest.TestCase):
	def test_desk_and_app_home_routes_are_the_old_workspace(self):
		for path in ("/desk/home", "/app/home", "/desk/home/", "/app/home?x=1", "/desk/setup/home"):
			self.assertEqual(standard_home_kind(path), "workspace", path)
		self.assertEqual(standard_home_kind("", ["Workspaces", "Home"]), "workspace")
		self.assertEqual(standard_home_kind("/desk", ["home"]), "workspace")

	def test_bare_desk_and_app_are_the_default_home(self):
		for path in ("/desk", "/app", "/desk/", ""):
			self.assertEqual(standard_home_kind(path), "desktop", path)
		self.assertEqual(standard_home_kind("", ["desktop"]), "desktop")
		self.assertEqual(standard_home_kind("", ["Desk"]), "desktop")
		self.assertEqual(standard_home_kind("", [""]), "desktop")

	def test_command_home_and_other_pages_stay_put(self):
		self.assertEqual(standard_home_kind("/desk/command-home"), "")
		self.assertEqual(standard_home_kind("/desk/command-home", ["command-home"]), "")
		self.assertEqual(standard_home_kind("/app/command-home", ["command-home"]), "")
		self.assertEqual(standard_home_kind("/desk/selling", ["Workspaces", "Selling"]), "")
		self.assertEqual(standard_home_kind("/desk/parties-khata", ["parties-khata"]), "")
		self.assertEqual(standard_home_kind("", ["Workspaces", "private", "Home"]), "")
		self.assertEqual(standard_home_kind("/desk/sales-invoice/home", ["Form", "Sales Invoice", "home"]), "")

	def test_only_the_standard_home_workspace_is_hidden(self):
		updates = hide_home_workspace(
			[
				{"name": "Home", "label": "Home", "is_hidden": 0},
				{"name": "Selling", "label": "Selling", "is_hidden": 0},
				{"name": "Command Home", "label": "Command Home", "is_hidden": 0},
				{"name": "Home-user@example.com", "label": "Home", "is_hidden": 0},
			]
		)
		self.assertEqual(updates, [{"name": "Home", "is_hidden": 1}])
		self.assertEqual(hide_home_workspace([{"name": "Home", "is_hidden": 1}]), [])
		self.assertEqual(hide_home_workspace([]), [])

	def test_users_pinned_to_home_are_unpinned(self):
		updates = home_default_updates(
			[
				{"name": "anu@example.com", "default_workspace": "Home"},
				{"name": "mina@example.com", "default_workspace": "Selling"},
				{"name": "blank@example.com", "default_workspace": ""},
				{"name": "anu@example.com", "default_workspace": "Home"},
			]
		)
		self.assertEqual(updates, [{"name": "anu@example.com", "default_workspace": ""}])


class SingleHomePageTests(unittest.TestCase):
	def test_the_router_sends_home_clicks_to_command_home(self):
		script = (PACKAGE / "public/js/command_home.js").read_text()
		for path in ("/desk/home", "/app/home", "/desk", "/app"):
			self.assertIn(path, script)
		self.assertNotIn('frappe.set_route("command-home")', script)
		self.assertIn('frappe.set_route("desktop")', script)
		self.assertIn("melliflous-home", script)
		self.assertIn("workspaces", script)
		self.assertIn(".navbar-bottom", script)
		self.assertIn("all apps", script)
		self.assertNotIn('addEventListener("keyup"', script)
		self.assertIn("standard_home_kind", script)
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("command_home.js?v=", hooks)
		install = (PACKAGE / "install.py").read_text()
		self.assertIn("ensure_single_home", install)
		self.assertIn("v0_32.single_command_home", (PACKAGE / "patches.txt").read_text())
		patch = (PACKAGE / "patches/v0_32/single_command_home.py").read_text()
		self.assertIn("ensure_single_home", patch)
		self.assertNotIn("delete_doc", patch)
		records = (PACKAGE / "single_home.py").read_text()
		self.assertIn('is_hidden", 1', records)
		self.assertIn("default_workspace", records)
		self.assertNotIn("import frappe\n", records.split("def ensure_single_home", 1)[0])

	def test_mobile_home_is_one_screen_and_dates_do_not_wrap(self):
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		for label in (
			"+ New Invoice",
			"Hide ₹",
			"To Collect",
			"To Pay",
			"Cash + Bank",
			"Van Cash",
			"Stock Value",
			"Low Stock",
			"Expiring",
			"Parties & Khata",
			"Distributor 360",
			"Vans 360",
			"Cash & Bank",
			"Smart Reports",
			"Bill Scanner",
			"More actions (Selling · Purchase · Accounts)",
			"7d",
			"30d",
			"This Month",
			"90d",
			"Hide Sales",
			"Latest transactions",
			"All apps",
			"+ Sales Invoice",
			"All-time net",
		):
			self.assertIn(label, home)
		self.assertIn("white-space:nowrap", home)
		self.assertIn("flex-shrink:0", home)
		self.assertIn("min-width:44px", home)
		self.assertIn("grid-template-columns:repeat(2,minmax(0,1fr))", home)
		self.assertIn("grid-template-columns:repeat(3,minmax(0,1fr))", home)
		self.assertIn("grid-template-columns:repeat(4,minmax(0,1fr))", home)
		self.assertIn("grid-template-columns:repeat(6,minmax(0,1fr))", home)
		self.assertIn('matchMedia("(max-width: 720px)")', home)
		self.assertIn("moreOpen: false", home)
		self.assertIn(".mx-more:not(.is-open) .mx-more-body{display:none}", home)
		self.assertIn("mx-target", home)
		self.assertIn("delta_pct", home)
		self.assertLess(home.index("moreOpen: false"), home.index('matchMedia("(max-width: 720px)")'))


if __name__ == "__main__":
	unittest.main()
