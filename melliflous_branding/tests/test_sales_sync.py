# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from datetime import date, datetime
from pathlib import Path

from melliflous_branding import hooks
from melliflous_branding.branding import tone_for
from melliflous_branding.desk import filter_app_rows, filter_desktop_icons, filter_legacy_home
from melliflous_branding.desk_cards import (
	LANDING_CARDS,
	LANDING_REDIRECTS,
	card_by_label,
	icon_click_route,
	legacy_home_icon_plan,
	legacy_home_updates,
	place_hisab_360_app,
)
from melliflous_branding.desk_cards_records import landing_icon_payload, landing_icon_updates
from melliflous_branding.desk_ux import amount_sql_is_usable, chart_day, effective_total_sql, sales_chart
from melliflous_branding.distributors import build_dashboard
from melliflous_branding.sales_sync import (
	each_day,
	invoice_amount_sql,
	invoice_total,
	period_bounds,
	primary_picture,
	sales_by_person,
	secondary_from_reports,
	secondary_picture,
)
from melliflous_branding.vans import fleet_overview

PACKAGE = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 13)
COMPANY = "Foods"
DIVISION = "Spices"
# SI/335 + SI/336 = akash ₹2,47,936. SI/337 = anukumari ₹1,07,071.
PRIMARY = 355007.0
AKASH = 247936.0
ANU = 107071.0
SECONDARY = 247000.0


def december_invoices():
	"""The three December invoices. base_grand_total is 0, which is what Command Home used to sum."""
	return [
		{
			"name": "SI/335",
			"posting_date": datetime(2026, 12, 8, 0, 0, 0),
			"docstatus": 1,
			"is_return": 0,
			"company": COMPANY,
			"division": "",
			"customer": "AJ Traders",
			"owner": "akash",
			"rounded_total": 0,
			"grand_total": 0,
			"base_grand_total": 0,
			"base_net_total": 120000,
		},
		{
			"name": "SI/336",
			"posting_date": "2026-12-09",
			"docstatus": 1,
			"is_return": 0,
			"company": COMPANY,
			"division": "",
			"customer": "AJ Traders",
			"sales_person": "akash",
			"rounded_total": 0,
			"grand_total": 0,
			"base_grand_total": 0,
			"base_net_total": 127936,
		},
		{
			"name": "SI/337",
			"posting_date": "2026-12-10 00:00:00",
			"docstatus": 1,
			"is_return": 0,
			"company": COMPANY,
			"division": "",
			"customer": "AJ Traders",
			"sales_person": "anukumari",
			"rounded_total": 0,
			"grand_total": 0,
			"base_grand_total": 0,
			"base_net_total": 107071,
		},
		{
			"name": "SI/RETURN",
			"posting_date": "2026-12-09",
			"docstatus": 1,
			"is_return": 1,
			"company": COMPANY,
			"division": "",
			"customer": "AJ Traders",
			"grand_total": 0,
			"base_net_total": 999,
		},
		{
			"name": "SI/OTHER",
			"posting_date": "2026-12-09",
			"docstatus": 1,
			"is_return": 0,
			"company": "Other",
			"division": "",
			"customer": "AJ Traders",
			"grand_total": 80000,
			"base_grand_total": 80000,
		},
		{
			"name": "SI/DIV",
			"posting_date": "2026-12-09",
			"docstatus": 1,
			"is_return": 0,
			"company": COMPANY,
			"division": "Other",
			"customer": "AJ Traders",
			"grand_total": 50,
			"base_grand_total": 50,
		},
	]


def december_vans_and_reports():
	vans = [
		{"name": "V01", "code": "V01", "company": COMPANY, "division": DIVISION, "distributor": "AJ Traders", "territory": "Motihari"},
		{"name": "V02", "code": "V02", "company": "Other", "division": DIVISION, "distributor": "Someone", "territory": "Ara"},
	]
	reports = [
		{"name": "R1", "van": "V01", "date": "2026-12-03", "docstatus": 0, "sales": 200000, "company": "", "worked_by": "Raju", "entry_mode": "Amount only"},
		{"name": "R2", "van": "V01", "date": datetime(2026, 12, 11), "docstatus": 1, "sales": 47000, "company": "", "worked_by": "", "entry_mode": "Amount only"},
		{"name": "R-OLD", "van": "V01", "date": "2026-11-30", "docstatus": 1, "sales": 99999, "worked_by": "Raju"},
		{"name": "R-CANCEL", "van": "V01", "date": "2026-12-04", "docstatus": 2, "sales": 50000, "worked_by": "Raju"},
		{"name": "R-OTHER", "van": "V02", "date": "2026-12-05", "docstatus": 1, "sales": 80000, "worked_by": "Raju"},
	]
	return vans, reports


class SalesSyncTests(unittest.TestCase):
	def test_zero_base_grand_total_does_not_zero_the_invoice(self):
		self.assertEqual(invoice_total(december_invoices()[0]), 120000)
		self.assertEqual(invoice_total({"rounded_total": 10, "grand_total": 99, "base_net_total": 1}), 10)
		self.assertIn("NULLIF(`rounded_total`, 0)", invoice_amount_sql(["rounded_total", "grand_total", "base_grand_total", "base_net_total"]))
		self.assertIn("NULLIF(`base_net_total`, 0)", invoice_amount_sql(["rounded_total", "grand_total", "base_grand_total", "base_net_total"]))
		sql = invoice_amount_sql(["rounded_total", "grand_total", "base_net_total"])
		self.assertLess(sql.index("rounded_total"), sql.index("grand_total"))
		self.assertLess(sql.index("grand_total"), sql.index("base_net_total"))

	def test_chart_keys_match_date_datetime_and_strings(self):
		"""A date-object key used to miss the string day, so every bar was ₹0."""
		start, end = period_bounds("month", TODAY)
		raw = {
			date(2026, 12, 8): 120000,
			datetime(2026, 12, 9, 18, 30): 127936,
			"2026-12-10 00:00:00": 107071,
		}
		chart = sales_chart(each_day(start, end), raw, {"2026-12-11 00:00:00": SECONDARY})
		self.assertEqual(chart["primary_total"], PRIMARY)
		self.assertNotEqual(chart["primary_total"], 0)
		by_date = {row["date"]: row for row in chart["points"]}
		self.assertEqual(by_date["2026-12-08"]["primary"], 120000)
		self.assertEqual(by_date["2026-12-09"]["primary"], 127936)
		self.assertEqual(by_date["2026-12-10"]["primary"], 107071)
		self.assertEqual(sum(row["primary"] for row in chart["points"]), PRIMARY)
		self.assertEqual(chart["secondary_total"], SECONDARY)

	def test_command_home_matches_smart_reports_and_vans_for_december(self):
		start, end = period_bounds("month", TODAY)
		self.assertEqual((start, end), (date(2026, 12, 1), TODAY))
		for preset in ("7d", "30d", "month", "90d"):
			window = period_bounds(preset, TODAY)
			self.assertLessEqual(date(2026, 12, 8), window[1])
			self.assertGreaterEqual(date(2026, 12, 10), window[0])
		invoices = december_invoices()
		primary = primary_picture(invoices, COMPANY, DIVISION, start, end)
		self.assertEqual(primary["total"], PRIMARY)
		self.assertEqual(primary["by_person"]["akash"], AKASH)
		self.assertEqual(primary["by_person"]["anukumari"], ANU)
		vans, reports = december_vans_and_reports()
		secondary = secondary_picture(vans, reports, COMPANY, DIVISION, start, end)
		self.assertEqual(secondary["total"], SECONDARY)
		chart = sales_chart(each_day(start, end), primary["by_day"], secondary["by_day"])
		self.assertEqual(chart["primary_total"], PRIMARY)
		self.assertEqual(chart["secondary_total"], SECONDARY)
		self.assertEqual(sum(row["primary"] for row in chart["points"]), chart["primary_total"])
		self.assertEqual(sum(row["secondary"] for row in chart["points"]), chart["secondary_total"])
		people = sales_by_person(primary, secondary)
		self.assertEqual(sum(row["amount"] for row in people["primary"]), PRIMARY)
		self.assertEqual(sum(row["amount"] for row in people["secondary"]), SECONDARY)
		overview = fleet_overview(
			[van for van in vans if van["company"] == COMPANY],
			[row for row in reports if row["van"] == "V01"],
			TODAY,
			start,
			end,
		)
		self.assertEqual(overview["sales"], SECONDARY)
		self.assertEqual(secondary_from_reports([row for row in reports if row["van"] == "V01"], start, end)["total"], SECONDARY)
		built = build_dashboard(
			{
				"customer": "AJ Traders",
				"company": COMPANY,
				"currency": "INR",
				"invoices": [row for row in invoices if row["name"] != "SI/DIV"],
				"lines": [],
				"vans": vans,
				"territory": "Motihari",
				"van_reports": [row for row in reports if row["van"] == "V01" and row["docstatus"] != 2],
			},
			TODAY,
		)
		self.assertEqual(built["primary_mtd"], PRIMARY)
		self.assertEqual(built["signals"]["secondary_mtd"], SECONDARY)
		self.assertNotEqual(built["signals"]["secondary_mtd"], None)

	def test_blank_division_is_kept_and_another_division_is_not(self):
		start, end = period_bounds("7d", TODAY)
		primary = primary_picture(december_invoices(), COMPANY, DIVISION, start, end)
		self.assertEqual(primary["total"], PRIMARY)
		tagged = primary_picture(
			[{"name": "SI/DIV", "posting_date": "2026-12-09", "docstatus": 1, "is_return": 0, "company": COMPANY, "division": "Other", "grand_total": 50}],
			COMPANY,
			DIVISION,
			start,
			end,
		)
		self.assertEqual(tagged["total"], 0)

	def test_the_amount_expression_is_not_rejected_as_a_column(self):
		"""has_column(the whole CASE) was false, so every Command Home period was ₹0."""
		expr = effective_total_sql("rounded_total", "base_grand_total")
		self.assertIn("case when", expr)
		self.assertTrue(amount_sql_is_usable(expr, ["rounded_total", "base_grand_total", "grand_total"]))
		self.assertFalse(amount_sql_is_usable("missing_total", ["grand_total"]))
		self.assertTrue(amount_sql_is_usable("grand_total", ["grand_total"]))
		self.assertEqual(chart_day(datetime(2026, 12, 8, 18, 0)), "2026-12-08")
		self.assertEqual(chart_day("2026-12-10 00:00:00"), "2026-12-10")
		body = (PACKAGE / "desk_ux_records.py").read_text().split("def _sum_by_day", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("amount_sql_is_usable", body)
		self.assertNotIn("has_column(doctype, amount_field)", body)
		page = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertNotIn("point.primary", page)
		self.assertNotIn("mx-bars", page)
		self.assertNotIn("mx-fill", page)
		self.assertNotIn("function bar(", page)
		self.assertIn("function chart(", page)
		self.assertIn("primary_total", page)
		self.assertIn("secondary_total", page)
		self.assertIn("This Month", page)
		self.assertIn("Hide Sales", page)
		self.assertIn("Primary", page)
		self.assertIn("Secondary", page)
		self.assertIn("Both", page)
		self.assertIn("Invoice Count", page)
		self.assertIn("vs previous", page)
		self.assertIn("monthly target", page)
		self.assertIn("mx-target-fill", page)
		self.assertIn("Latest transactions", page)
		self.assertIn("mx-date", page)
		theme = (PACKAGE / "public/css/hisab_theme.css").read_text()
		self.assertNotIn(".mx-fill", theme)
		script = (PACKAGE / "public/js/command_home.js").read_text()
		self.assertIn('set_route("launcher")', script)
		self.assertIn("show_desk", script)


class LandingCardTests(unittest.TestCase):
	def test_opening_desk_stays_on_the_cards_and_home_stays_hidden(self):
		self.assertEqual(
			[row["target"] for row in LANDING_REDIRECTS],
			["/desk/launcher", "/desk/launcher", "/desk/launcher", "/desk/launcher"],
		)
		icons = filter_desktop_icons(
			[
				{"label": "Home", "link": "Home"},
				{"label": "Hisab 360", "link": "/desk/command-home", "icon_type": "Link", "parent_icon": None},
				{"label": "Command Home", "link": "command-home"},
				{"label": "Selling", "link": "selling"},
			]
		)
		self.assertEqual([row["label"] for row in icons], ["Hisab 360", "Command Home", "Selling"])
		self.assertEqual(filter_legacy_home([{"label": "Home"}, {"label": "Buying"}]), [{"label": "Buying"}])
		updates = legacy_home_updates(
			[
				{"name": "Home", "label": "Home", "is_hidden": 0},
				{"name": "Selling", "label": "Selling", "is_hidden": 0},
			]
		)
		self.assertEqual(updates, [{"name": "Home", "is_hidden": 1}])
		self.assertIn("command_home.js", "\n".join(hooks.app_include_js))
		page = json.loads((PACKAGE / "melliflous_branding/page/command_home/command_home.json").read_text())
		self.assertEqual(page["name"], "command-home")
		self.assertEqual(page["title"], "Hisab 360")

	def test_desktop_icons_use_frappe_v16_link_types(self):
		"""Page is not a Desktop Icon link type. Insert and a later save both reject it."""
		allowed = ("Workspace Sidebar", "External")
		fields = {"icon_type", "link_type", "link_to", "link", "icon", "hidden", "standard", "idx"}
		for index, card in enumerate(LANDING_CARDS, start=1):
			payload = landing_icon_payload(card, fields, index)
			self.assertIn(payload["link_type"], allowed)
			self.assertNotEqual(payload["link_type"], "Page")
			self.assertNotIn("link_to", payload)
			self.assertEqual(payload["link"], "/desk/" + card["route"])
			saved = {
				"link_type": card["link_type"],
				"link": card["route"],
				"link_to": card["link_to"],
				"hidden": 0,
			}
			saved.update(landing_icon_updates(saved, card, fields))
			self.assertIn(saved["link_type"], allowed)
			self.assertNotEqual(saved["link_type"], "Page")
			self.assertEqual(saved["link"], "/desk/" + card["route"])
			self.assertFalse(saved.get("link_to"))
		command = landing_icon_payload(LANDING_CARDS[0], fields, 1)
		self.assertEqual(command["label"], "Hisab 360")
		self.assertEqual(command["icon_type"], "Link")
		self.assertEqual(command["link_type"], "External")
		self.assertEqual(command["link"], "/desk/command-home")
		self.assertNotIn("parent_icon", command)
		wide = set(fields)
		wide.update(("app", "parent_icon"))
		placed_icon = landing_icon_payload(LANDING_CARDS[0], wide, 1)
		self.assertEqual(placed_icon["app"], "melliflous_branding")
		self.assertIsNone(placed_icon["parent_icon"])
		self.assertEqual(placed_icon["icon_type"], "Link")
		selling = next(card for card in LANDING_CARDS if card["label"] == "Selling")
		kept = landing_icon_updates(
			{"link_type": "Workspace Sidebar", "link_to": "Selling", "link": "", "hidden": 0},
			selling,
			fields,
		)
		self.assertNotIn("link_type", kept)
		self.assertNotIn("link_to", kept)
		script = (PACKAGE / "public/js/command_home.js").read_text()
		self.assertIn('removeAttribute("target")', script)
		self.assertIn('"/desk/" + route', script)
		self.assertIn("parentElement", script)
		self.assertIn('set_route("launcher")', script)
		self.assertIn('"hisab 360": "command-home"', script)
		self.assertIn('"command home": "command-home"', script)
		records = (PACKAGE / "desk_cards_records.py").read_text()
		self.assertNotIn('card["link_type"]', records)
		self.assertNotIn("card['link_to']", records)
		self.assertIn("legacy_home_icon_plan", records)
		self.assertIn("rename_doc", records)

	def test_hisab_360_is_on_the_desk_tiles_and_the_apps_grid(self):
		"""First shortcut and an Access card. Both open /desk/command-home in this tab."""
		theme = (PACKAGE / "public/js/desk_theme.js").read_text()
		block = theme.split("const SHORTCUTS = [", 1)[1].split("];", 1)[0]
		self.assertLess(block.index('label: "Hisab 360"'), block.index('label: "New Quotation"'))
		hisab = block.split('label: "Hisab 360"', 1)[1].split("},", 1)[0]
		self.assertIn('href: "/desk/command-home"', hisab)
		self.assertIn('route: "command-home"', hisab)
		self.assertIn('tone: "tone-brand"', hisab)
		self.assertNotIn("target", hisab)
		self.assertNotIn("card:", hisab)
		bar = theme.split("function shortcutBar()", 1)[1].split("function attendanceBadge", 1)[0]
		self.assertIn('removeAttribute("target")', bar)
		self.assertIn("frappe.set_route(item.route)", bar)
		self.assertNotIn('setAttribute("target"', bar)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn('title: __("Hisab 360")', home)
		self.assertNotIn('title: __("Home")', home)
		self.assertNotIn("Command Home", home)
		rows = place_hisab_360_app(
			[
				{"app_title": "ERPNext", "app_name": "erpnext", "on_apps_screen": True, "sequence_id": 1},
				{"app_title": "Distributor 360", "app_name": "distributor_360", "on_apps_screen": True},
				{"app_title": "Vans 360", "app_name": "vans_360", "on_apps_screen": True},
				{"app_title": "Framework", "app_name": "frappe", "on_apps_screen": True},
			]
		)
		self.assertEqual(
			[row["app_title"] for row in rows],
			["ERPNext", "Hisab 360", "Distributor 360", "Vans 360", "Framework"],
		)
		tile = rows[1]
		self.assertEqual(tile["app_route"], "/desk/command-home")
		self.assertEqual(tile["app_name"], "hisab_360")
		self.assertTrue(tile["on_apps_screen"])
		self.assertEqual(tile["dock"], [])
		again = place_hisab_360_app(rows + [{"app_title": "Command Home", "app_route": "/desk/command-home"}])
		self.assertEqual([row["app_title"] for row in again], [row["app_title"] for row in rows])
		self.assertEqual([row["app_title"] for row in place_hisab_360_app(None)], ["Hisab 360"])
		filtered = filter_app_rows(rows)
		kept = next(row for row in filtered if row["app_title"] == "Hisab 360")
		self.assertTrue(kept["on_apps_screen"])
		self.assertEqual(kept["app_route"], "/desk/command-home")
		framework = next(row for row in filtered if row["app_title"] == "Framework")
		self.assertFalse(framework["on_apps_screen"])
		self.assertEqual(card_by_label("Command Home")["label"], "Hisab 360")
		self.assertEqual(card_by_label("Hisab 360")["route"], "command-home")
		self.assertEqual(icon_click_route({"label": "Hisab 360"}), "command-home")
		self.assertEqual(icon_click_route({"label": "Command Home", "link": "/desk/command-home"}), "/desk/command-home")
		self.assertEqual(legacy_home_icon_plan(["Selling"]), {"action": ""})
		self.assertEqual(legacy_home_icon_plan(["Command Home"]), {"action": "rename", "to": "Hisab 360"})
		self.assertEqual(legacy_home_icon_plan(["Command Home", "Hisab 360"]), {"action": "hide"})
		boot = (PACKAGE / "boot.py").read_text()
		self.assertLess(boot.index("place_hisab_360_app"), boot.index("apply_simple_boot"))
		self.assertIn("v0_34.rename_hisab_card", (PACKAGE / "patches.txt").read_text())
		self.assertEqual(tone_for("Hisab 360"), "brand")


if __name__ == "__main__":
	unittest.main()
