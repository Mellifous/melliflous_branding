# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.vans import (
	VanError,
	apply_person_targets,
	assemble_dashboard,
	build_monthly_sales_report,
	build_report_views,
	calendar_days_in_month,
	can_set_van_targets,
	day_count_label,
	copy_last_month_amounts,
	derived_daily_target,
	draft_report_summary,
	index_monthly_targets,
	monthly_report_export,
	prepare_monthly_target_row,
	report_person,
	resolve_van_period_target,
	should_prefill_worked_by,
	sr_leaderboard,
	starter_hide_plan,
	unique_target_key,
	van_is_hidden,
	vans_for_period,
)


def _van(code, daily=1000, sr="", status="Live", hidden=0):
	return {
		"code": code,
		"name": code,
		"status": status,
		"daily_target": daily,
		"dedicated_sr": sr,
		"sales_officer": "",
		"hidden": hidden,
		"territory": "North",
	}


def _day(van, iso, sales, person, docstatus=1, name=None, cash=None):
	return {
		"name": name or f"{van}-{iso}-{person or 'blank'}",
		"date": iso,
		"van": van,
		"worked": "Yes",
		"worked_by": person,
		"sales": sales,
		"cash": sales if cash is None else cash,
		"online": 0,
		"counters_visited": 2,
		"productive_counters": 1,
		"docstatus": docstatus,
		"target": 0,
	}


class TestVans360Rules(unittest.TestCase):
	def test_01_targets_stay_per_month(self):
		rows = [
			{"month": "2026-11-01", "van": "NORTH VAN", "amount": 30000, "target_kind": "Van"},
			{"month": "2026-12-01", "van": "NORTH VAN", "amount": 45000, "target_kind": "Van"},
		]
		self.assertEqual(index_monthly_targets(rows, "2026-11-10")[0]["NORTH VAN"], 30000)
		self.assertEqual(index_monthly_targets(rows, "2026-12-10")[0]["NORTH VAN"], 45000)

	def test_02_missing_target_is_not_set(self):
		found = resolve_van_period_target(_van("NORTH VAN"), {}, "2026-12-01", "2026-12-31")
		self.assertEqual(found["basis"], "not_set")
		self.assertIsNone(found["monthly_target"])
		self.assertEqual(found["target_label"], "Not set")

	def test_03_sr_swap_shows_each_person(self):
		vans = [_van("NORTH VAN", sr="Priya Shah")]
		reports = [
			_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah"),
			_day("NORTH VAN", "2026-12-16", 700, "Arun Mehta"),
		]
		row = build_monthly_sales_report(vans, reports, "2026-12-16", "2026-12-01", "2026-12-31")["rows"][0]
		self.assertEqual({line["name"]: line["sales"] for line in row["split"]}, {"Priya Shah": 1000, "Arun Mehta": 700})
		self.assertNotIn("*", row["sr_label"])
		board = {item["worked_by"]: item["sales"] for item in sr_leaderboard(reports, "2026-12-01", "2026-12-31")}
		self.assertEqual(board, {"Priya Shah": 1000, "Arun Mehta": 700})

	def test_04_reassignment_does_not_rewrite_history(self):
		reports = [_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah")]
		row = build_monthly_sales_report([_van("NORTH VAN", sr="Neha Iyer")], reports, "2026-12-01", "2026-12-01", "2026-12-31")["rows"][0]
		self.assertEqual(row["split"][0]["name"], "Priya Shah")
		self.assertNotEqual(row["sr_name"], "Neha Iyer")

	def test_05_last_month_keeps_who_worked(self):
		reports = [_day("NORTH VAN", "2026-11-03", 900, "Priya Shah")]
		row = build_monthly_sales_report([_van("NORTH VAN", sr="Arun Mehta")], reports, "2026-11-30", "2026-11-01", "2026-11-30")["rows"][0]
		self.assertEqual(row["split"][0]["name"], "Priya Shah")

	def test_06_one_sr_two_vans(self):
		reports = [_day("NORTH VAN", "2026-12-01", 1000, "Kiran Bose"), _day("EAST VAN", "2026-12-01", 600, "Kiran Bose")]
		board = sr_leaderboard(reports, "2026-12-01", "2026-12-31")
		report = build_monthly_sales_report([_van("NORTH VAN"), _van("EAST VAN")], reports, "2026-12-01", "2026-12-01", "2026-12-31")
		self.assertEqual(board[0]["sales"], 1600)
		self.assertEqual(report["kpis"]["sales"], 1600)

	def test_07_two_srs_same_day(self):
		reports = [
			_day("NORTH VAN", "2026-12-05", 400, "Priya Shah", name="R1"),
			_day("NORTH VAN", "2026-12-05", 300, "Arun Mehta", name="R2"),
		]
		row = build_monthly_sales_report([_van("NORTH VAN", sr="Priya Shah")], reports, "2026-12-05", "2026-12-05", "2026-12-05")["rows"][0]
		self.assertEqual(row["sales"], 700)
		self.assertEqual({line["name"]: line["sales"] for line in row["split"]}, {"Priya Shah": 400, "Arun Mehta": 300})
		views = build_report_views([_van("NORTH VAN")], reports, [], "2026-12-05", "2026-12-05", "2026-12-05")
		self.assertEqual({item["label"]: item["sales"] for item in views["employee"]["rows"]}, {"Priya Shah": 400, "Arun Mehta": 300})
		self.assertEqual(views["van"]["rows"][0]["days_worked"], 1)

	def test_08_blank_sr_is_unassigned(self):
		reports = [_day("NORTH VAN", "2026-12-06", 250, "")]
		row = build_monthly_sales_report([_van("NORTH VAN", sr="Priya Shah")], reports, "2026-12-06", "2026-12-01", "2026-12-31")["rows"][0]
		self.assertEqual(row["split"][0]["name"], "Unassigned")
		self.assertEqual(report_person(reports[0]), "Unassigned")
		self.assertFalse(should_prefill_worked_by(False, "2026-12-06", "2026-12-06", ""))
		self.assertFalse(should_prefill_worked_by(True, "2026-12-01", "2026-12-06", ""))
		self.assertTrue(should_prefill_worked_by(True, "2026-12-06", "2026-12-06", ""))
		views = build_report_views([_van("NORTH VAN", sr="Priya Shah")], reports, [], "2026-12-06", "2026-12-06", "2026-12-06")
		self.assertEqual(views["employee"]["rows"][0]["label"], "Unassigned")

	def test_09_renamed_sr_keeps_report_name(self):
		board = sr_leaderboard([_day("NORTH VAN", "2026-12-07", 100, "Old Name")], "2026-12-01", "2026-12-31")
		self.assertEqual(board[0]["worked_by"], "Old Name")

	def test_10_drafts_still_count_and_are_noted(self):
		reports = [
			_day("NORTH VAN", "2026-12-08", 100, "Priya Shah", docstatus=1),
			_day("NORTH VAN", "2026-12-08", 50, "Priya Shah", docstatus=0, name="DRAFT"),
			_day("NORTH VAN", "2026-12-10", -20, "Priya Shah", docstatus=1, name="RET"),
		]
		report = build_monthly_sales_report([_van("NORTH VAN")], reports, "2026-12-10", "2026-12-01", "2026-12-31")
		self.assertEqual(report["kpis"]["sales"], 130)
		self.assertEqual(report["drafts"], {"count": 1, "sales": 50})
		self.assertTrue(any("draft report" in note for note in report["notes"]))
		self.assertEqual(draft_report_summary(reports, "2026-12-01", "2026-12-31")["count"], 1)

	def test_11_invoices_are_not_added(self):
		payload = assemble_dashboard(
			[_van("NORTH VAN")],
			[_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah")],
			[{"name": "SI-1", "van": "NORTH VAN", "posting_date": "2026-12-01", "grand_total": 1000, "docstatus": 1}],
			[],
			[],
			"2026-12-01",
			"2026-12-01",
			"2026-12-31",
		)
		self.assertEqual(payload["monthly_report"]["kpis"]["sales"], 1000)

	def test_12_person_target_across_vans(self):
		reports = [_day("NORTH VAN", "2026-12-01", 1000, "Kiran Bose"), _day("EAST VAN", "2026-12-02", 500, "Kiran Bose")]
		targets = [{"month": "2026-12-01", "target_kind": "Person", "person": "Kiran Bose", "amount": 20000}]
		board = apply_person_targets(sr_leaderboard(reports, "2026-12-01", "2026-12-31"), targets, "2026-12-01", "2026-12-31")
		kiran = next(row for row in board if row["worked_by"] == "Kiran Bose")
		self.assertEqual(kiran["sales"], 1500)
		self.assertEqual(kiran["target"], 20000)

	def test_13_van_target_is_not_split(self):
		reports = [_day("NORTH VAN", "2026-12-01", 400, "Priya Shah"), _day("NORTH VAN", "2026-12-02", 300, "Arun Mehta")]
		targets = [{"month": "2026-12-01", "van": "NORTH VAN", "amount": 31000, "target_kind": "Van"}]
		row = build_monthly_sales_report([_van("NORTH VAN")], reports, "2026-12-02", "2026-12-01", "2026-12-31", monthly_targets=targets)["rows"][0]
		self.assertEqual(row["monthly_target"], 31000)
		self.assertTrue(all("target" not in line for line in row["split"]))

	def test_14_one_target_per_month(self):
		self.assertEqual(unique_target_key("Sample Foods", "2026-12-02", "NORTH VAN"), "Sample Foods|2026-12|van:NORTH VAN")

	def test_15_copy_last_month_keeps_typed_amount(self):
		copied = copy_last_month_amounts(
			[{"van": "NORTH VAN", "amount": 12000}, {"van": "EAST VAN", "amount": None}],
			[{"month": "2026-11-01", "van": "NORTH VAN", "amount": 9000}, {"month": "2026-11-01", "van": "EAST VAN", "amount": 8000}],
		)
		self.assertEqual(copied[0]["amount"], 12000)
		self.assertEqual(copied[1]["amount"], 8000)

	def test_16_calendar_days(self):
		self.assertEqual(calendar_days_in_month("2026-02-01"), 28)
		self.assertEqual(calendar_days_in_month("2026-11-01"), 30)
		self.assertEqual(calendar_days_in_month("2026-12-01"), 31)
		self.assertEqual(derived_daily_target(31000, 31), 1000)

	def test_17_future_sales_excluded(self):
		reports = [_day("NORTH VAN", "2026-12-20", 100, "Priya Shah"), _day("NORTH VAN", "2026-12-28", 999, "Priya Shah")]
		report = build_monthly_sales_report([_van("NORTH VAN")], reports, "2026-12-20", "2026-12-01", "2026-12-31")
		self.assertEqual(report["kpis"]["sales"], 100)

	def test_18_cross_month_uses_each_month(self):
		targets = {
			"2026-11": {"NORTH VAN": 30000},
			"2026-12": {"NORTH VAN": 31000},
		}
		found = resolve_van_period_target(_van("NORTH VAN"), {}, "2026-11-25", "2026-12-05", targets)
		# Nov 25-30 = 6/30 * 30000 = 6000; Dec 1-5 = 5/31 * 31000
		self.assertEqual(found["basis"], "monthly")
		self.assertEqual(found["monthly_target"], 11000)

	def test_19_unset_van_does_not_inflate_target(self):
		report = build_monthly_sales_report(
			[_van("IDLE VAN", 1000, status="Idle"), _van("LIVE VAN", 1000, "Priya Shah")],
			[],
			"2026-12-10",
			"2026-12-01",
			"2026-12-31",
		)
		self.assertIsNone(report["kpis"]["monthly_target"])
		self.assertIsNone(report["kpis"]["achievement_percent"])
		self.assertEqual(report["kpis"]["vans_without_target"], 2)

	def test_20_zero_and_negative(self):
		zero = resolve_van_period_target(_van("NORTH VAN"), {"NORTH VAN": 0}, "2026-12-01", "2026-12-31")
		self.assertEqual(zero["monthly_target"], 0)
		self.assertEqual(zero["basis"], "monthly")
		with self.assertRaises(VanError):
			prepare_monthly_target_row({"company": "Sample Foods", "month": "2026-12-01", "van": "NORTH VAN", "amount": -1})

	def test_21_permissions(self):
		self.assertTrue(can_set_van_targets("Administrator", "", []))
		self.assertTrue(can_set_van_targets("m", "", ["Sales Manager"]))
		self.assertFalse(can_set_van_targets("s", "", ["Sales User"]))
		self.assertFalse(can_set_van_targets("v", "", ["Van Reader"]))
		records = (Path(__file__).resolve().parents[1] / "van_records.py").read_text()
		self.assertIn("_require_target_manager", records)
		self.assertIn("refuse_company", records.split("def save_van_monthly_targets", 1)[1])

	def test_22_company_keys(self):
		self.assertNotEqual(
			unique_target_key("A Co", "2026-12-01", "NORTH VAN"),
			unique_target_key("B Co", "2026-12-01", "NORTH VAN"),
		)

	def test_23_dates_are_day_only(self):
		report = build_monthly_sales_report(
			[_van("NORTH VAN")],
			[_day("NORTH VAN", "2026-12-01 23:30:00", 10, "Priya Shah")],
			"2026-12-01",
			"2026-12-01",
			"2026-12-31",
		)
		self.assertEqual(report["kpis"]["sales"], 10)

	def test_24_missed_days_live_only(self):
		report = build_monthly_sales_report(
			[_van("IDLE VAN", 0, status="Idle"), _van("LIVE VAN", 0, "Priya Shah")],
			[],
			"2026-12-10",
			"2026-12-01",
			"2026-12-31",
		)
		by_van = {row["van"]: row["days_missed"] for row in report["rows"]}
		self.assertEqual(by_van["IDLE VAN"], 0)
		self.assertEqual(by_van["LIVE VAN"], 10)
		self.assertEqual(report["elapsed_days"], 10)

	def test_25_totals_reconcile(self):
		reports = [
			_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah"),
			_day("NORTH VAN", "2026-12-02", 700, "Arun Mehta"),
			_day("EAST VAN", "2026-12-01", 200, ""),
		]
		report = build_monthly_sales_report([_van("NORTH VAN"), _van("EAST VAN")], reports, "2026-12-02", "2026-12-01", "2026-12-31")
		board = sr_leaderboard(reports, "2026-12-01", "2026-12-31")
		self.assertEqual(report["kpis"]["sales"], sum(row["sales"] for row in board))
		for row in report["rows"]:
			self.assertEqual(row["sales"], sum(line["sales"] for line in row["split"]))

	def test_26_export_matches_monthly_report(self):
		targets = [{"month": "2026-12-01", "van": "NORTH VAN", "amount": 31000, "target_kind": "Van"}]
		report = build_monthly_sales_report(
			[_van("NORTH VAN"), _van("EAST VAN")],
			[_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah"), _day("NORTH VAN", "2026-12-02", 500, "Arun Mehta")],
			"2026-12-02",
			"2026-12-01",
			"2026-12-31",
			monthly_targets=targets,
		)
		columns, data = monthly_report_export(report)
		self.assertIn("SR", columns)
		flat = " ".join(str(cell) for row in data for cell in row)
		self.assertIn("Priya Shah", flat)
		self.assertIn("Arun Mehta", flat)
		self.assertIn("Not set", flat)
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn('kind: "Monthly report"', page)

	def test_27_week_range_without_target(self):
		found = resolve_van_period_target(_van("NORTH VAN"), {}, "2026-12-07", "2026-12-13")
		self.assertEqual(found["target_label"], "Not set")

	def test_28_split_is_on_the_row_not_only_notes(self):
		reports = []
		vans = []
		for index in range(6):
			code = f"VAN {index}"
			vans.append(_van(code, sr=f"SR {index}"))
			reports.append(_day(code, "2026-12-01", 100, f"SR {index}"))
			reports.append(_day(code, "2026-12-02", 50, f"Cover {index}"))
		report = build_monthly_sales_report(vans, reports, "2026-12-02", "2026-12-01", "2026-12-31")
		self.assertTrue(all(len(row["split"]) == 2 for row in report["rows"]))
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("vans-sr-line", page)

	def test_hidden_starter_vans(self):
		self.assertEqual(starter_hide_plan("V01", 0, 0), {"hidden": 1, "starter_retired": 1})
		self.assertIsNone(starter_hide_plan("V01", 0, 1))
		self.assertIsNone(starter_hide_plan("NORTH VAN", 0, 0))
		self.assertIsNone(starter_hide_plan("V01 EAST", 0, 0))
		hidden = _van("V01", hidden=1)
		self.assertTrue(van_is_hidden(hidden))
		kept = vans_for_period([hidden, _van("NORTH VAN")], [], "2026-12-01", "2026-12-31")
		self.assertEqual([row["code"] for row in kept], ["NORTH VAN"])
		shown = vans_for_period([hidden], [_day("V01", "2026-12-02", 80, "Priya Shah")], "2026-12-01", "2026-12-31")
		self.assertEqual(shown[0]["code"], "V01")
		report = build_monthly_sales_report(shown, [_day("V01", "2026-12-02", 80, "Priya Shah")], "2026-12-02", "2026-12-01", "2026-12-31")
		self.assertEqual(report["kpis"]["sales"], 80)
		self.assertEqual(report["rows"][0]["days_missed"], 0)
		patch = (Path(__file__).resolve().parents[1] / "patches/v0_39/hide_starter_vans.py").read_text()
		self.assertIn("starter_hide_plan", patch)
		self.assertIn("v0_39.hide_starter_vans", (Path(__file__).resolve().parents[1] / "patches.txt").read_text())

	def _records(self):
		return (Path(__file__).resolve().parents[1] / "van_records.py").read_text()

	def test_restricted_dashboard_company_empty_uses_permission_checked_vans(self):
		records = self._records()
		vans = records.split("def _vans", 1)[1].split("\ndef ", 1)[0]
		dashboard = records.split("def vans_dashboard", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("frappe.get_list", vans)
		self.assertNotIn("frappe.get_all", vans)
		self.assertIn("_restrict_rows_to_viewer", vans)
		self.assertIn("_vans(", dashboard)
		self.assertIn("refuse_company", dashboard)
		self.assertIn("_viewer_sees_every_van_company", dashboard)

	def test_restricted_dashboard_own_company_still_refuses_and_lists(self):
		records = self._records()
		dashboard = records.split("def vans_dashboard", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("if company:", dashboard)
		self.assertIn("refuse_company(company)", dashboard)
		self.assertIn('_vans(company, division, van)', dashboard)

	def test_restricted_dashboard_other_company_is_refused(self):
		records = self._records()
		dashboard = records.split("def vans_dashboard", 1)[1].split("\ndef ", 1)[0]
		self.assertLess(dashboard.index("refuse_company(company)"), dashboard.index("_vans("))

	def test_restricted_download_company_empty_uses_permission_checked_vans(self):
		records = self._records()
		download = records.split("def van_report_download", 1)[1].split("\ndef ", 1)[0]
		vans = records.split("def _vans", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("frappe.get_list", vans)
		self.assertIn("_vans(", download)
		self.assertIn("refuse_company", download)
		self.assertIn("_viewer_sees_every_van_company", download)

	def test_restricted_download_own_company_refuses_then_lists(self):
		download = self._records().split("def van_report_download", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("refuse_company(company)", download)
		self.assertLess(download.index("refuse_company(company)"), download.index("_vans("))

	def test_restricted_download_other_company_is_refused(self):
		download = self._records().split("def van_report_download", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("refuse_company(company)", download)
		self.assertNotIn("frappe.get_all(\n\t\t\"Van\"", download)

	def test_target_sheet_reports_keep_permission_checks(self):
		sheet = self._records().split("def van_target_sheet", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("_reports(", sheet)
		self.assertNotIn("frappe.get_all", sheet)
		query = self._records().split("def _division_query", 1)[1].split("\ndef ", 1)[0]
		self.assertNotIn("ifnull(`tabVan`.`hidden`", query)
		self.assertNotIn("`tabVan`.`hidden`", query)
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("filters: { hidden: 0 }", page)
		self.assertNotIn("fallback daily", page)
		self.assertIn("Type one amount for each van for this month.", page)
		self.assertIn("Not set", page)

	def test_export_total_collections_day_wording_and_notes(self):
		self.assertEqual(day_count_label(1), "1 day")
		self.assertEqual(day_count_label(2), "2 days")
		targets = [{"month": "2026-12-01", "van": "NORTH VAN", "amount": 31000, "target_kind": "Van"}]
		report = build_monthly_sales_report(
			[_van("NORTH VAN"), _van("EAST VAN")],
			[_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah"), _day("EAST VAN", "2026-12-01", 200, "")],
			"2026-12-01",
			"2026-12-01",
			"2026-12-31",
			monthly_targets=targets,
		)
		notes = [note for note in report["notes"] if "no target set" in note]
		self.assertEqual(len(notes), 1)
		_columns, data = monthly_report_export(report)
		total = data[-1]
		self.assertEqual(total[0], "TOTAL")
		self.assertEqual(total[4], report["totals"]["collections"])
		self.assertEqual(report["totals"]["collections"], 1200)

	def test_case_a_views_reconcile_with_two_srs_and_a_draft(self):
		vans = [_van("NORTH VAN", sr="Priya Shah"), _van("EAST VAN")]
		reports = [
			_day("NORTH VAN", "2026-12-01", 1000, "Priya Shah"),
			_day("NORTH VAN", "2026-12-01", 400, "Arun Mehta", name="NORTH VAN-2026-12-01-cover"),
			_day("NORTH VAN", "2026-12-02", 700, "Kiran Bose"),
			_day("EAST VAN", "2026-12-01", 200, ""),
			_day("EAST VAN", "2026-12-03", 150, "Neha Iyer", docstatus=0),
		]
		targets = [{"month": "2026-12-01", "van": "NORTH VAN", "amount": 31000, "target_kind": "Van"}]
		payload = assemble_dashboard(vans, reports, [], [], [], "2026-12-03", "2026-12-01", "2026-12-31", targets)
		report = payload["monthly_report"]
		views = build_report_views(vans, reports, [], "2026-12-01", "2026-12-31", "2026-12-03")
		north = next(row for row in report["rows"] if row["van"] == "NORTH VAN")
		east = next(row for row in report["rows"] if row["van"] == "EAST VAN")
		self.assertEqual(len(north["split"]), 3)
		self.assertEqual(sum(line["sales"] for line in north["split"]), north["sales"])
		self.assertTrue(any(line["name"] == "Unassigned" for line in east["split"]))
		self.assertEqual(report["kpis"]["sales"], 2450)
		self.assertEqual(report["totals"]["sales"], 2450)
		self.assertEqual(sum(row["sales"] for row in report["rows"]), 2450)
		self.assertEqual(sum(row["sales"] for row in payload["leaderboard"]), 2450)
		self.assertEqual(views["employee"]["totals"]["sales"], 2450)
		self.assertEqual(views["van"]["totals"]["sales"], 2450)
		_columns, data = monthly_report_export(report)
		exported_sales = [row[3] for row in data if row[1] == "Van total"]
		self.assertEqual(sum(exported_sales), 2450)
		self.assertEqual(data[-1][3], 2450)
		self.assertEqual(data[-1][4], report["totals"]["collections"])
		self.assertEqual(draft_report_summary(reports, "2026-12-01", "2026-12-03")["count"], 1)
		self.assertIsNone(east["monthly_target"])
		self.assertEqual(north["monthly_target"], 31000)


if __name__ == "__main__":
	unittest.main()
