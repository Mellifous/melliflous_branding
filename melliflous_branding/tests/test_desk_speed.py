# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Speed of Distributor 360 and Parties & Khata. No document is saved."""

import unittest
from pathlib import Path

from melliflous_branding.branding import resolve_desk_company
from melliflous_branding.desk_ux import readable_party_rows

PACKAGE = Path(__file__).resolve().parents[1]
ONE = ["Melliflous TEST"]
FIVE = ["AJ Enterprises", "Melliflous Beverages", "Melliflous Foods", "Melliflous International", "Melliflous TEST"]


class DeskCompanyTests(unittest.TestCase):
	def test_an_empty_company_uses_the_one_permitted_company(self):
		self.assertEqual(resolve_desk_company("", "", ONE), "Melliflous TEST")
		self.assertEqual(resolve_desk_company(None, None, ONE), "Melliflous TEST")

	def test_several_companies_and_no_name_stay_blank(self):
		self.assertEqual(resolve_desk_company("", "", FIVE), "")
		self.assertEqual(resolve_desk_company(None, ["", None], FIVE), "")

	def test_a_named_company_is_kept_so_the_caller_can_refuse_it(self):
		self.assertEqual(resolve_desk_company("AJ Enterprises", "", ONE), "AJ Enterprises")
		self.assertEqual(resolve_desk_company("", "Melliflous TEST", FIVE), "Melliflous TEST")


class KhataListTests(unittest.TestCase):
	def test_a_party_the_user_cannot_open_is_left_off_the_list(self):
		rows = [
			{"name": "CUST-OPEN", "party_name": "Open"},
			{"name": "CUST-HIDDEN", "party_name": "Hidden"},
		]
		kept = readable_party_rows(rows, ["CUST-OPEN"])
		self.assertEqual([row["name"] for row in kept], ["CUST-OPEN"])
		page = (PACKAGE / "melliflous_branding/page/parties_khata/parties_khata.js").read_text()
		load_list = page.split("function loadList()", 1)[1].split("function loadDetail()", 1)[0]
		self.assertNotIn("loadDetail()", load_list)
		self.assertNotIn("rows[0]", load_list)


class OpenPathTests(unittest.TestCase):
	def test_the_pipeline_opens_once_and_uses_the_header_company(self):
		script = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("boot.melliflous_branding.company", script)
		self.assertIn("pipelineFlight", script)
		show = script.split("on_page_show = function", 1)[1].split("if (window.frappe && frappe.realtime", 1)[0]
		self.assertIn("if (!openedOnce)", show)
		self.assertLess(show.index("if (!openedOnce)"), show.index("melliflousDistributor360Reload"))

	def test_form_hints_wait_for_a_form_and_the_badge_waits_for_the_bar(self):
		sidebar = (PACKAGE / "public/js/hisab_sidebar.js").read_text()
		shell = sidebar.split("function refreshShell", 1)[1].split("function hookLists", 1)[0]
		self.assertNotIn("loadHints()", shell)
		self.assertIn("loadHints(() => applyHints(frm))", sidebar)
		self.assertIn("hisab-form-hints", sidebar)
		theme = (PACKAGE / "public/js/desk_theme.js").read_text()
		shortcuts = theme.split("function showShortcuts()", 1)[1].split("function accessStamp", 1)[0]
		self.assertLess(shortcuts.index("if (!home && !selling)"), shortcuts.index("shortcutBar()"))
