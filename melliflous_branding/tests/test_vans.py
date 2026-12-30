# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from datetime import date
from pathlib import Path

from melliflous_branding.distributors import secondary_from_lines
from melliflous_branding.vans import (
	FORBIDDEN_CODES,
	VanError,
	rename_plan,
	assemble_dashboard,
	plain_row,
	add_secondary_qty,
	beat_status,
	build_report_views,
	cash_balances,
	holder_label,
	summarize_van_cash,
	exceptions,
	fleet_overview,
	map_fa_lines,
	material_issue_payload,
	may_delete,
	show_owner_banner,
	parse_fa_csv,
	period_bounds,
	place_vans_360_app,
	vans_360_boot_app,
	report_action_allowed,
	report_sees_every_company,
	report_figures,
	owner_problem,
	report_name,
	report_table,
	reported_vs_invoiced,
	select_selling_documents,
	selling_documents,
	van_party_names,
	rows_to_csv,
	seed_vans,
	sees_division,
	stock_action,
	transfer_payload,
	validate_report,
	van_access,
)


class TestVans(unittest.TestCase):
	def test_seed_is_the_seven_named_vans_and_never_v04_to_v09(self):
		rows = seed_vans()
		codes = [row["code"] for row in rows]
		self.assertEqual(codes, ["V01", "V02", "V03", "V10", "V11", "V12", "V13"])
		records = (Path(__file__).resolve().parents[1] / "van_records.py").read_text()
		self.assertNotIn("_seed_van_rows()", records.split("def ensure_vans", 1)[1].split("\ndef ", 1)[0])
		self.assertEqual(rows[0]["area"], "Motihari")
		self.assertEqual(rows[0]["daily_target"], 6500)
		self.assertEqual(rows[3]["daily_target"], 8000)
		self.assertEqual(rows[4]["daily_target"], 10000)
		self.assertEqual(rows[2]["daily_target"], 0)
		self.assertEqual(rows[2]["status"], "Pipeline")
		self.assertEqual(rename_plan("V01", "motihari van", merge=False), "MOTIHARI VAN")
		with self.assertRaises(VanError):
			rename_plan("V01", "V05", merge=False)
		with self.assertRaises(VanError):
			rename_plan("V01", "V01 East", merge=True)
		van = json.loads((Path(__file__).resolve().parents[1] / "melliflous_branding/doctype/van/van.json").read_text())
		self.assertEqual(van["allow_rename"], 1)
		self.assertEqual(van["title_field"], "code")
		self.assertEqual(van["autoname"], "field:code")
		self.assertNotIn("van_name", van["field_order"])
		self.assertFalse(set(codes) & FORBIDDEN_CODES)

	def test_permissions(self):
		self.assertEqual(van_access("Administrator", "", []), "delete")
		self.assertTrue(may_delete("akash@skgourmetspices.com", "akash@skgourmetspices.com", ["System Manager"]))
		self.assertEqual(van_access("Priti Sharma", "priti@skgourmetspices.com", []), "none")
		self.assertEqual(van_access("Priti Sharma", "priti@skgourmetspices.com", ["Van Editor"]), "edit")
		self.assertFalse(may_delete("Priti Sharma", "priti@skgourmetspices.com", ["System Manager"]))
		self.assertEqual(van_access("Sasank", "sasank@skgourmetspices.com", []), "none")
		self.assertEqual(van_access("Sasank", "sasank@skgourmetspices.com", ["Van Reader"]), "read")
		self.assertFalse(sees_division("Sasank", "sasank@skgourmetspices.com", [], "SK Gourmet Spices", "Melliflous"))
		self.assertTrue(sees_division("Sasank", "sasank@skgourmetspices.com", ["Van Reader"], "Sunkeera", "Melliflous"))
		self.assertEqual(van_access("accounts@example.com", "", ["Accounts User"]), "none")
		sales = van_access("Anu Kumari", "anu@skgourmetspices.com", ["Sales User"])
		self.assertEqual(sales, "read")
		self.assertTrue(
			report_action_allowed(sales, "create", "MIMT", ["MIMT"], False, "", ["Anu Kumari"], ["Kaushal Kishore"])
		)
		self.assertFalse(
			report_action_allowed(sales, "create", "Foods", ["MIMT"], False, "", ["Anu Kumari"], ["Kaushal Kishore"])
		)
		self.assertTrue(
			report_action_allowed(
				sales,
				"write",
				"MIMT",
				["MIMT"],
				False,
				"anu@skgourmetspices.com",
				["anu@skgourmetspices.com", "Anu Kumari"],
				["Kaushal Kishore"],
			)
		)
		self.assertTrue(
			report_action_allowed(
				sales,
				"submit",
				"MIMT",
				["MIMT"],
				False,
				"someone-else",
				["Anu Kumari"],
				["Ravindar Kumar", "Anu Kumari"],
			)
		)
		self.assertFalse(
			report_action_allowed(
				sales,
				"write",
				"MIMT",
				["MIMT"],
				False,
				"kaushal@skgourmetspices.com",
				["Anu Kumari"],
				["Kaushal Kishore", "Ravindar Kumar"],
			)
		)
		self.assertTrue(report_action_allowed("edit", "write", "MIMT", ["MIMT"], False, "other", ["Priti"], ["Kaushal"]))
		self.assertTrue(report_action_allowed("delete", "create", "", [], True))
		self.assertFalse(report_action_allowed("none", "create", "MIMT", ["MIMT"], False))
		from melliflous_branding.companies import FLOOR_ROLE

		self.assertTrue(report_sees_every_company(False, ["Sales User", FLOOR_ROLE]))
		self.assertFalse(report_sees_every_company(False, ["Sales User"]))
		self.assertTrue(report_action_allowed("edit", "create", "Foods", [], True))
		self.assertTrue(report_action_allowed("edit", "write", "Foods", [], True, "other", ["Anu"], ["Someone else"]))
		self.assertFalse(report_action_allowed("edit", "delete", "Foods", [], True))
		report = json.loads(
			(Path(__file__).resolve().parents[1] / "melliflous_branding/doctype/van_daily_report/van_daily_report.json").read_text()
		)
		sales_perm = next(row for row in report["permissions"] if row["role"] == "Sales User")
		self.assertEqual(sales_perm["create"], 1)
		self.assertEqual(next(row for row in report["permissions"] if row["role"] == "Van Reader")["create"], 0)

	def test_report_views_use_the_same_sales_figure_as_the_header(self):
		vans = [{"code": "V01", "status": "Live", "dedicated_sr": "Raju", "territory": "North", "daily_target": 100}]
		reports = [
			{"name": "R1", "date": "2026-11-02", "van": "V01", "worked": "Yes", "worked_by": "Raju", "entry_mode": "Enter items", "docstatus": 0, "sales": 50, "cash": 40, "online": 10, "counters_visited": 10, "productive_counters": 4},
			{"name": "R2", "date": "2026-11-03", "van": "V01", "worked": "Yes", "worked_by": "Raju", "entry_mode": "Leave blank", "docstatus": 0, "sales": 0, "cash": 5, "online": 0, "counters_visited": 0, "productive_counters": 0},
		]
		lines = [
			{"report": "R1", "entry_mode": "Enter items", "docstatus": 0, "qty": 2, "rate": 25, "amount": 50},
			{"report": "R2", "entry_mode": "Leave blank", "docstatus": 1, "qty": 9, "rate": 11, "amount": 99},
		]
		views = build_report_views(vans, reports, lines, "2026-11-02", "2026-11-03")
		header = fleet_overview(vans, reports, "2026-11-03", "2026-11-02", "2026-11-03")
		van = views["van"]["rows"][0]
		self.assertEqual(van["sales"], header["sales"])
		self.assertEqual(van["sales"], 50)
		self.assertEqual(van["collections"], 55)
		self.assertEqual(van["days_worked"], 2)
		self.assertEqual(van["days_missed"], 0)
		self.assertEqual(van["counters"], 10)
		self.assertEqual(van["strike"], 40)
		self.assertEqual(views["employee"]["rows"][0]["label"], "Raju")
		self.assertEqual(views["territory"]["rows"][0]["label"], "North")
		self.assertEqual(views["van"]["totals"]["sales"], 50)
		self.assertEqual(len(van["daily"]), 2)
		self.assertEqual(van["daily"][1]["sales"], 0)

	def test_mismatch_second_beat_and_stock_choice(self):
		figures = report_figures(1000, 400, 100, 450, 50)
		self.assertEqual(figures["total_collected"], 500)
		self.assertEqual(figures["mismatch"], 0)
		self.assertEqual(report_name("V01", "2026-11-28", 0), "V01-2026-11-28")
		with self.assertRaises(VanError):
			report_name("V01", "2026-11-28", 1)
		validate_report({"van": "V01", "date": "2026-11-28", "worked": "No", "reason": "SR Absent", "entry_mode": "Leave blank"}, 0)
		with self.assertRaises(VanError):
			validate_report({"van": "V01", "date": "2026-11-28", "worked": "No", "reason": "SR Absent", "entry_mode": "Leave blank"}, 1)
		validate_report(
			{"van": "V01", "date": "2026-11-28", "worked": "Yes", "entry_mode": "Amount only"},
			1,
			enforce_unique=False,
		)
		self.assertEqual(stock_action("Company Van", "Leave blank", [], 0), "blank")
		self.assertEqual(stock_action("Distributor Van", "Enter items", [{"item": "Chilli", "qty": 2}], 0), "lines")
		self.assertEqual(stock_action("Company Van", "Upload FieldAssist", [{"item": "Chilli", "qty": 2}], 1), "done")
		self.assertEqual(owner_problem("Company Van", "Shop A"), "A company van cannot also have a distributor.")
		self.assertEqual(owner_problem("Distributor Van", "", is_new=True, code="V99"), "Choose one owner: a distributor, or Company.")
		self.assertEqual(owner_problem("Distributor Van", "", is_new=False, code="V01"), "")
		self.assertEqual(owner_problem("Distributor Van", "", is_new=True, code="V01"), "")
		self.assertEqual(owner_problem("Company Van", ""), "")
		lines = secondary_from_lines(
			[
				{"date": "2026-11-02", "entry_mode": "Enter items", "docstatus": 1, "qty": 2, "rate": 10, "amount": 20},
				{"date": "2026-11-03", "entry_mode": "Leave blank", "docstatus": 1, "qty": 0, "amount": 0},
			]
		)
		self.assertEqual(lines[(2026, 11)]["amount"], 20)
		self.assertNotIn((2026, 11, "blank"), lines)

	def test_stock_payloads_and_secondary_sales_do_not_touch_a_ledger(self):
		issue = material_issue_payload("Melliflous", "Van V01", [{"item": "Chilli", "qty": 3, "rate": 10}], "2026-11-28", "V01")
		self.assertEqual(issue["purpose"], "Material Issue")
		self.assertEqual(issue["items"][0]["s_warehouse"], "Van V01")
		move = transfer_payload("Melliflous", "Depot", "Van V01", [{"item": "Chilli", "qty": 5, "rate": 10}], "2026-11-28", "load")
		self.assertEqual(move["purpose"], "Material Transfer")
		self.assertEqual(move["to_warehouse"], "Van V01")
		updated = add_secondary_qty(
			[{"item": "Chilli", "opening_qty": 10, "primary_qty": 0, "secondary_qty": 1, "rate": 20}],
			{"Chilli": 4},
		)
		self.assertEqual(updated[0]["secondary_qty"], 5)
		self.assertEqual(updated[0]["closing_qty"], 5)

	def test_fieldassist_csv_uses_the_remembered_map(self):
		parsed = parse_fa_csv("SKU,Qty,Rate\nChilli Powder,2,50\nUnknown Masala,1,10\n")
		mapped = map_fa_lines(parsed, {"Chilli Powder": "CHILLI"})
		self.assertEqual(mapped["lines"][0]["item"], "CHILLI")
		self.assertEqual(mapped["lines"][0]["amount"], 100)
		self.assertEqual(mapped["missing"], ["Unknown Masala"])

	def test_dashboard_is_one_pass(self):
		vans = [
			{"code": "V01", "name": "V01", "status": "Live", "daily_target": 6500, "area": "Motihari"},
			{"code": "V02", "name": "V02", "status": "Idle", "daily_target": 0, "area": "Ara"},
		]
		reports = [
			{
				"date": "2026-11-02",
				"van": "V01",
				"worked": "Yes",
				"worked_by": "Raju",
				"sales": 1000,
				"target": 6500,
				"cash": 2000,
				"online": 0,
				"credit": 3000,
				"discount": 0,
				"mismatch": 0,
				"counters_visited": 10,
				"productive_counters": 8,
				"new_outlets": 1,
				"cash_held_by": "Raju",
				"beat": "Motihari East",
				"modified": "2026-11-02 18:00:00",
			},
			{
				"date": "2026-11-03",
				"van": "V01",
				"worked": "No",
				"reason": "SR Absent",
				"sales": 0,
				"target": 6500,
				"cash": 0,
				"online": 0,
				"credit": 0,
				"discount": 0,
				"mismatch": 0,
				"counters_visited": 0,
				"productive_counters": 0,
				"new_outlets": 0,
				"modified": "2026-11-03 09:00:00",
			},
		]
		start, end = period_bounds("Custom", date(2026, 11, 3), "2026-11-01", "2026-11-03")
		overview = fleet_overview(vans, reports, date(2026, 11, 3), start, end)
		self.assertEqual(overview["sales"], 1000)
		self.assertEqual(overview["target"], 6500 * 3)
		self.assertEqual(overview["vans_worked"], 1)
		week = fleet_overview(vans[:1], [], date(2026, 11, 27), date(2026, 11, 23), date(2026, 11, 29))
		self.assertEqual(week["target"], 6500 * 7)
		month = fleet_overview(vans[:1], [], date(2026, 11, 27), date(2026, 11, 1), date(2026, 11, 30))
		self.assertEqual(month["target"], 6500 * 30)
		self.assertEqual(overview["new_outlets"], 1)
		self.assertEqual(overview["vans_logged_today"], 0)
		kinds = {row["kind"] for row in exceptions(vans, reports, start, end)}
		self.assertIn("idle", kinds)
		self.assertIn("absent", kinds)
		self.assertIn("<70% target", kinds)
		balances = cash_balances(reports, [{"from_holder": "Raju", "to_bank": "HDFC", "amount": 500}])
		self.assertEqual({row["holder"]: row["balance"] for row in balances}["Raju"], 1500)
		merged = cash_balances(
			[
				{"cash_held_by": "AJ SIR", "cash": 100},
				{"cash_held_by": "AJ Sir", "cash": 50},
				{"cash_held_by": "GEETA DEVI", "cash": 20},
				{"cash_held_by": "Geeta devi", "cash": 5},
				{"cash_held_by": "0", "cash": 0},
				{"cash_held_by": "N/A", "cash": 0},
			],
			[],
		)
		by_holder = {row["holder"]: row["balance"] for row in merged}
		self.assertEqual(by_holder[holder_label("AJ Sir")], 150)
		self.assertEqual(by_holder["Geeta Devi"], 25)
		self.assertNotIn("0", by_holder)
		self.assertNotIn("N/A", by_holder)
		snapshot = summarize_van_cash(
			[
				{"date": "2026-12-02", "cash_held_by": "Raju", "cash": 231152},
				{"date": "2026-01-02", "cash_held_by": "Raju", "cash": 1060661},
			],
			[],
			date(2026, 12, 13),
		)
		self.assertEqual(snapshot["month"], 231152)
		self.assertEqual(snapshot["all_time"], 1291813)
		self.assertEqual(snapshot["holders"], 1)
		future = exceptions(
			[{"code": "V01", "status": "Live"}],
			[{"date": "2026-12-20", "van": "V01", "worked": "No", "reason": "SR Absent", "sales": 0, "target": 100}],
			date(2026, 12, 1),
			date(2026, 12, 31),
			date(2026, 12, 13),
		)
		self.assertIn("Future-dated", {row["kind"] for row in future})
		self.assertNotIn("absent", {row["kind"] for row in future})
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("holders", page)
		self.assertIn("Future-dated", page)
		compared = reported_vs_invoiced(
			reports,
			[{"van": "V01", "posting_date": "2026-11-02", "grand_total": 4800, "docstatus": 1}],
			start,
			end,
		)
		billed = [row for row in compared if row["date"] == "2026-11-02"][0]
		self.assertEqual(billed["invoiced"], 4800)
		self.assertEqual(billed["unbilled"], 0)
		many = reported_vs_invoiced(
			[],
			[
				{"name": "SI-1", "van": "V01", "posting_date": "2026-11-02", "grand_total": 100, "docstatus": 1},
				{"name": "SI-2", "van": "V01", "posting_date": "2026-11-02", "grand_total": 200, "docstatus": 1},
				{"name": "SI-3", "van": "V01", "posting_date": "2026-11-02", "grand_total": 300, "docstatus": 1},
			],
			start,
			end,
		)
		same_day = [row for row in many if row["date"] == "2026-11-02"][0]
		self.assertEqual(same_day["invoiced"], 600)
		self.assertEqual(same_day["invoices"], ["SI-1", "SI-2", "SI-3"])
		listed = selling_documents(
			[
				{"doctype": "Quotation", "name": "QTN-1", "van": "V01", "grand_total": 10, "transaction_date": "2026-11-01"},
				{"doctype": "Quotation", "name": "QTN-2", "van": "V01", "grand_total": 20, "transaction_date": "2026-11-02"},
				{"doctype": "Sales Order", "name": "SO-1", "van": "V01", "grand_total": 30, "transaction_date": "2026-11-02"},
				{"doctype": "Sales Order", "name": "SO-2", "van": "V01", "grand_total": 40, "transaction_date": "2026-11-03"},
				{"doctype": "Quotation", "name": "QTN-1", "van": "V01", "grand_total": 10, "transaction_date": "2026-11-01"},
			]
		)
		self.assertEqual([(row["doctype"], row["name"]) for row in listed], [
			("Sales Order", "SO-2"),
			("Sales Order", "SO-1"),
			("Quotation", "QTN-2"),
			("Quotation", "QTN-1"),
		])
		beats = beat_status(
			[{"beat_name": "Motihari East", "van": "V01", "planned_counters": 20, "every_n_days": 1, "active": 1}],
			reports,
			date(2026, 11, 10),
		)
		self.assertEqual(beats[0]["overdue"], 1)
		columns, data = report_table("Van summary", reports, vans, [], [], date(2026, 11, 3))
		self.assertIn("V01", rows_to_csv(columns, data))

	def test_dashboard_with_no_reports_for_every_period(self):
		class Loose(dict):
			def __getattr__(self, key):
				return self.get(key)

		van = Loose({"code": "V01", "name": "V01", "status": "Live", "daily_target": 6500, "area": "Motihari"})
		self.assertTrue(hasattr(van, "as_dict"))
		self.assertIsNone(van.as_dict)
		self.assertEqual(plain_row(van)["code"], "V01")
		for preset in ("Today", "Week", "MTD", "Custom"):
			start, end = period_bounds(preset, "2026-11-28", "2026-11-01", "2026-11-28")
			payload = assemble_dashboard([van], [], [], [], [], "2026-11-28", start, end)
			self.assertEqual(payload["overview"]["sales"], 0)
			self.assertEqual(payload["overview"]["vans_logged_today"], 0)
			self.assertEqual(payload["leaderboard"], [])
			self.assertEqual(payload["reported_vs_invoiced"], [])
			self.assertEqual(payload["cash"]["balances"], [])
			self.assertEqual(payload["vans"][0]["code"], "V01")
		empty = assemble_dashboard([], None, None, None, None, "2026-11-28", "2026-11-28", "2026-11-28")
		self.assertEqual(empty["overview"]["sales"], 0)
		self.assertEqual(empty["vans"], [])
		package = Path(__file__).resolve().parents[1]
		records = (package / "van_records.py").read_text()
		self.assertNotIn('hasattr(row, "as_dict")', records)
		self.assertIn("plain_row", records)
		self.assertIn("def _list_or_empty", records)
		self.assertIn('except frappe.PermissionError', records)
		invoices = records.split("def _invoices", 1)[1].split("\ndef ", 1)[0]
		territory = records.split("def _attach_territory", 1)[1].split("\ndef ", 1)[0]
		self.assertIn('frappe.get_all(\n\t\t"Sales Invoice"', invoices)
		self.assertNotIn("frappe.get_list", invoices)
		self.assertIn('_list_or_empty("Customer"', territory)
		self.assertIn('_list_or_empty(\n\t\t\t"Distributor Profile"', territory)
		self.assertIn("/desk/melliflous-branding/van", (package / "melliflous_branding/page/vans_360/vans_360.js").read_text())
		self.assertIn("/desk/melliflous-branding/van", (package / "melliflous_branding/page/van/van.js").read_text())

	def test_tile_sits_once_beside_the_existing_apps(self):
		placed = place_vans_360_app(
			[{"app_name": "distributor_360", "app_title": "Distributor 360"}],
			"Priti",
			"priti@skgourmetspices.com",
			["Van Editor"],
		)
		self.assertEqual([row["app_title"] for row in placed], ["Distributor 360", "Vans 360"])
		again = place_vans_360_app(placed, "Priti", "priti@skgourmetspices.com", ["Van Editor"])
		named = place_vans_360_app(
			[{"app_name": "distributor_360", "app_title": "Distributor 360"}],
			"Priti Sharma",
			"priti@skgourmetspices.com",
			[],
		)
		self.assertEqual([row["app_title"] for row in named], ["Distributor 360"])
		self.assertEqual(len(again), 2)
		hidden = place_vans_360_app(placed, "accounts@example.com", "", ["Accounts User"])
		self.assertEqual([row["app_title"] for row in hidden], ["Distributor 360"])
		package = Path(__file__).resolve().parents[1]
		script = (package / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("vans_dashboard", script)
		self.assertIn("Excel", script)
		self.assertIn("PDF", script)
		self.assertIn('"hidden": 1', (package / "van_records.py").read_text())
		page_script = (package / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("show_owner_banner", page_script)
		self.assertLess(page_script.index("show_owner_banner"), page_script.index("Set owner"))
		self.assertTrue(show_owner_banner("Administrator", []))
		self.assertTrue(show_owner_banner("boss@example.com", ["System Manager"]))
		self.assertFalse(
			show_owner_banner(
				"anukumari@skgourmetspices.com",
				["Distributor & Van Manager", "Sales User"],
			)
		)
		page = (package / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("let booting = true", page)
		self.assertLess(page.index("let booting = true"), page.index("booting = false"))
		van = json.loads((package / "melliflous_branding/doctype/van/van.json").read_text())
		covers = {row["fieldname"]: row for row in van["fields"]}
		self.assertEqual(covers["covers"]["hidden"], 1)
		self.assertEqual(covers["covers_section"]["hidden"], 1)
		self.assertEqual(covers["covers"]["options"], "Van Cover")
		self.assertNotIn("Reported vs invoiced", (package / "melliflous_branding/page/vans_360/vans_360.js").read_text())
		self.assertIn("v0_22.ensure_van_owner", (package / "patches.txt").read_text())
		self.assertIn("View by", script)
		self.assertIn("wa.me", script)
		self.assertIn("data-export=\"share\"", script)
		self.assertIn("v0_17.ensure_vans", (package / "patches.txt").read_text())
		self.assertIn("place_vans_boot", (package / "boot.py").read_text())
		self.assertEqual(vans_360_boot_app()["app_logo_url"], "/assets/melliflous_branding/images/vans_360.png")
		self.assertTrue((package / "public/images/vans_360.png").is_file())
		theme = (package / "public/js/desk_theme.js").read_text()
		self.assertEqual(theme.count('{ label: "Vans 360"'), 1)
		self.assertIn('href: "/desk/vans-360"', theme)
		self.assertNotIn('label: "Vans"', theme)
		self.assertIn("tone-van", (package / "public/css/desk_theme.css").read_text())
		self.assertIn("placeVanMark", script)
		self.assertIn("Van 360 Monthly Sales Report", script)
		self.assertIn("Total MTD Sales", script)
		self.assertIn("data-monthly-kpi", script)
		self.assertIn("data-monthly-van", script)
		self.assertIn("No reports yet for this period", script)
		self.assertIn("Daily Report", script)
		self.assertIn("Cash Transfer", script)
		self.assertIn('data-preset="MTD"', script)
		self.assertEqual(json.loads((package / "melliflous_branding/page/vans_360/vans_360.json").read_text())["icon"], "truck")

	def test_untagged_bills_show_until_a_van_is_chosen(self):
		rows = [
			{"doctype": "Quotation", "name": "SKG-QTN-2612-004", "van": "", "customer": "Shree Radha Supplier", "posting_date": "2026-12-12", "grand_total": 400, "docstatus": 0},
			{"doctype": "Sales Order", "name": "SO-OPEN", "custom_van": None, "customer": "ATHARV AGENCY", "posting_date": "2026-12-11", "grand_total": 50, "docstatus": 1},
			{"doctype": "Sales Invoice", "name": "SI/2026/27/337", "van": "", "customer": "Shree Radha Supplier", "posting_date": "2026-12-13", "grand_total": 3370, "docstatus": 1},
			{"doctype": "Sales Invoice", "name": "SI-VAN", "van": "V01", "customer": "Anil Traders - 1", "posting_date": "2026-12-10", "grand_total": 10, "docstatus": 1},
			{"doctype": "Sales Invoice", "name": "SI-CANCEL", "van": "", "customer": "Gone", "posting_date": "2026-12-13", "grand_total": 9, "docstatus": 2},
		]
		shown = selling_documents(select_selling_documents(rows))
		self.assertEqual([row["name"] for row in shown], ["SI/2026/27/337", "SKG-QTN-2612-004", "SO-OPEN", "SI-VAN"])
		self.assertEqual([row["doctype"] for row in shown], ["Sales Invoice", "Quotation", "Sales Order", "Sales Invoice"])
		self.assertTrue(shown[0]["untagged"])
		self.assertEqual(shown[0]["van_label"], "Untagged")
		self.assertEqual(shown[0]["no_van"], "No van")
		self.assertEqual(shown[0]["van"], "")
		self.assertEqual(shown[-1]["van"], "V01")
		self.assertFalse(shown[-1]["untagged"])
		vans = [{"name": "V01", "code": "V01", "distributor": "Shree Radha Supplier"}]
		self.assertEqual(van_party_names(vans, "V01"), ["Shree Radha Supplier"])
		self.assertEqual(van_party_names(vans, ""), [])
		picked = selling_documents(select_selling_documents(rows, "V01", van_party_names(vans, "V01")))
		self.assertEqual([row["name"] for row in picked], ["SI/2026/27/337", "SKG-QTN-2612-004", "SI-VAN"])
		package = Path(__file__).resolve().parents[1]
		records = (package / "van_records.py").read_text()
		body = records.split("def _selling_rows", 1)[1].split("\ndef ", 1)[0]
		self.assertNotIn('"custom_van":', body)
		self.assertIn('filters["company"] = company', body)
		self.assertIn('filters["division"] = division', body)
		self.assertIn('"docstatus": ["<", 2]', body)
		dashboard = records.split("def vans_dashboard", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("select_selling_documents", dashboard)
		page = (package / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("Untagged", page)
		self.assertIn("No van", page)
		self.assertIn("van: state.van", page)
		self.assertIn("All vans", page)


if __name__ == "__main__":
	unittest.main()
