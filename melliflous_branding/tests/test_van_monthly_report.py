# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.vans import (
	achievement_percent,
	assemble_dashboard,
	build_monthly_sales_report,
	calendar_days_in_month,
	monthly_target_amount,
	pro_rata_percent,
	sr_split_for_van,
	status_band,
	target_day_count,
)


def _van(code, daily, sr="", officer=""):
	return {
		"code": code,
		"name": code,
		"status": "Live",
		"daily_target": daily,
		"dedicated_sr": sr,
		"sales_officer": officer,
		"area": code,
	}


def _day(van, day, sales, worked_by, cash=0, online=0, counters=0, worked="Yes"):
	return {
		"name": f"{van}-{day}",
		"date": day,
		"van": van,
		"worked": worked,
		"worked_by": worked_by,
		"sales": sales,
		"cash": cash,
		"online": online,
		"counters_visited": counters,
		"productive_counters": counters,
	}


class TestVanMonthlyReport(unittest.TestCase):
	def test_monthly_target_uses_calendar_days(self):
		self.assertEqual(calendar_days_in_month("2026-02-10"), 28)
		self.assertEqual(calendar_days_in_month("2024-02-10"), 29)
		self.assertEqual(calendar_days_in_month("2026-12-24"), 31)
		self.assertEqual(monthly_target_amount(3000, 31), 93000)
		self.assertEqual(monthly_target_amount(2500, 31), 77500)
		self.assertEqual(target_day_count("2026-12-01", "2026-12-31"), 31)
		self.assertEqual(target_day_count("2026-12-05", "2026-12-12"), 8)
		self.assertEqual(monthly_target_amount(3000, 0), 0)
		self.assertEqual(monthly_target_amount(0, 31), 0)

	def test_pro_rata_and_zero_cases(self):
		self.assertEqual(pro_rata_percent(7200, 3000, 3), 80.0)
		self.assertEqual(pro_rata_percent(8550, 3000, 3), 95.0)
		self.assertIsNone(pro_rata_percent(100, 3000, 0))
		self.assertIsNone(pro_rata_percent(100, 0, 12))
		self.assertIsNone(pro_rata_percent(0, 0, 0))
		self.assertIsNone(achievement_percent(500, 0))
		self.assertEqual(achievement_percent(0, 93000), 0.0)
		self.assertEqual(achievement_percent(93000, 93000), 100.0)

	def test_status_band_boundaries(self):
		self.assertEqual(status_band(69.9)["key"], "red")
		self.assertEqual(status_band(70)["key"], "yellow")
		self.assertEqual(status_band(70.0)["label"], "Yellow (70–84.9%)")
		self.assertEqual(status_band(84.9)["key"], "yellow")
		self.assertEqual(status_band(85)["key"], "green")
		self.assertEqual(status_band(85.0)["label"], "Green (≥85%)")
		self.assertEqual(status_band(0)["key"], "red")
		self.assertEqual(status_band(None)["key"], "none")
		self.assertEqual(status_band(None)["label"], "—")

	def test_sr_split_marks_shared_vans(self):
		van = _van("NORTH VAN", 5000, "Asha Rao", "Vikram Sen")
		reports = [
			_day("NORTH VAN", "2026-12-01", 1000, "Asha Rao"),
			_day("NORTH VAN", "2026-12-02", 800, "Asha Rao"),
			_day("NORTH VAN", "2026-12-03", 400, "Vikram Sen"),
			_day("NORTH VAN", "2026-12-04", 200, "Meera Das"),
			_day("NORTH VAN", "2026-12-05", 0, "", worked="No"),
		]
		split = sr_split_for_van(van, reports)
		self.assertTrue(split["shared"])
		self.assertEqual(split["sr_label"], "Asha Rao, Vikram Sen, Meera Das")
		by_name = {row["name"]: row for row in split["split"]}
		self.assertEqual(by_name["Asha Rao"]["days"], 2)
		self.assertEqual(by_name["Asha Rao"]["sales"], 1800)
		self.assertEqual(by_name["Asha Rao"]["role"], "SR")
		self.assertEqual(by_name["Vikram Sen"]["role"], "Sales Officer (SO)")
		self.assertEqual(by_name["Meera Das"]["sales"], 200)
		solo = sr_split_for_van(van, reports[:2])
		self.assertFalse(solo["shared"])
		self.assertEqual(solo["sr_label"], "Asha Rao")
		blank = sr_split_for_van(_van("EAST VAN", 4000), [])
		self.assertEqual(blank["sr_label"], "Unassigned")
		self.assertFalse(blank["shared"])

	def test_report_sorts_by_sales_and_builds_kpis(self):
		vans = [
			_van("ALPHA VAN", 10000, "Priya Shah"),
			_van("BETA VAN", 6500, "Arun Mehta", "Kiran Bose"),
			_van("GAMMA VAN", 4500, ""),
			_van("DELTA VAN", 0, "Neha Iyer"),
		]
		reports = [
			_day("ALPHA VAN", "2026-12-01", 9000, "Priya Shah", cash=8000, counters=10),
			_day("ALPHA VAN", "2026-12-02", 9000, "Priya Shah", cash=9000, counters=12),
			_day("BETA VAN", "2026-12-01", 4000, "Arun Mehta", cash=3000, counters=8),
			_day("BETA VAN", "2026-12-02", 2000, "Kiran Bose", cash=1500, counters=6),
			_day("GAMMA VAN", "2026-12-01", 0, "", worked="No"),
			_day("DELTA VAN", "2026-12-01", 500, "Neha Iyer", cash=500, counters=2),
		]
		report = build_monthly_sales_report(
			vans, reports, "2026-12-02", "2026-12-01", "2026-12-31", "Sample Foods Pvt Ltd", "Sample Spices"
		)
		self.assertEqual(report["title"], "Van 360 Monthly Sales Report")
		self.assertIn("MTD as of 2 Dec 2026", report["period_label"])
		self.assertEqual(report["calendar_days"], 31)
		self.assertEqual([row["van"] for row in report["rows"]], ["ALPHA VAN", "BETA VAN", "DELTA VAN", "GAMMA VAN"])
		alpha = report["rows"][0]
		self.assertEqual(alpha["sales"], 18000)
		self.assertIsNone(alpha["monthly_target"])
		self.assertEqual(alpha["target_label"], "Not set")
		self.assertEqual(alpha["days_worked"], 2)
		self.assertEqual(alpha["status"]["key"], "none")
		beta = report["rows"][1]
		self.assertEqual([line["name"] for line in beta["split"]], ["Arun Mehta", "Kiran Bose"])
		self.assertEqual(len(beta["split"]), 2)
		gamma = report["rows"][3]
		self.assertEqual(gamma["sr_name"], "Unassigned")
		self.assertEqual(gamma["days_worked"], 0)
		self.assertIsNone(gamma["achievement_percent"])
		delta = report["rows"][2]
		self.assertIsNone(delta["achievement_percent"])
		self.assertEqual(delta["status"]["key"], "none")
		self.assertIsNone(delta["pro_rata_percent"])
		self.assertEqual(report["kpis"]["sales"], 24500)
		self.assertEqual(report["kpis"]["collections"], 22000)
		self.assertEqual(report["kpis"]["van_days_worked"], 5)
		self.assertIsNone(report["kpis"]["achievement_percent"])
		self.assertEqual(report["totals"]["label"], "TOTAL (4 VANS)")
		self.assertTrue(any("no target set" in note for note in report["notes"]))
		payload = assemble_dashboard(vans, reports, [], [], [], "2026-12-02", "2026-12-01", "2026-12-31")
		self.assertEqual(payload["monthly_report"]["kpis"]["sales"], 24500)

	def test_custom_range_and_colour_mix(self):
		vans = [
			_van("GREEN VAN", 1000, "Lata Roy"),
			_van("YELLOW VAN", 1000, "Omar Ali"),
			_van("RED VAN", 1000, "Sana Iqbal"),
		]
		reports = [
			_day("GREEN VAN", "2026-11-03", 900, "Lata Roy"),
			_day("YELLOW VAN", "2026-11-03", 750, "Omar Ali"),
			_day("RED VAN", "2026-11-03", 400, "Sana Iqbal"),
		]
		targets = [
			{"month": "2026-11-01", "van": "GREEN VAN", "amount": 30000, "target_kind": "Van"},
			{"month": "2026-11-01", "van": "YELLOW VAN", "amount": 30000, "target_kind": "Van"},
			{"month": "2026-11-01", "van": "RED VAN", "amount": 30000, "target_kind": "Van"},
		]
		report = build_monthly_sales_report(vans, reports, "2026-11-03", "2026-11-03", "2026-11-03", monthly_targets=targets)
		self.assertEqual(report["title"], "Van 360 Daily Sales Report")
		self.assertEqual(report["range_kind"], "day")
		self.assertEqual(report["calendar_days"], 1)
		bands = {row["van"]: row["status"]["key"] for row in report["rows"]}
		self.assertEqual(bands["GREEN VAN"], "green")
		self.assertEqual(bands["YELLOW VAN"], "yellow")
		self.assertEqual(bands["RED VAN"], "red")
		custom = build_monthly_sales_report(vans, reports, "2026-11-04", "2026-11-02", "2026-11-04")
		self.assertEqual(custom["range_kind"], "custom")
		self.assertIn("Custom range", custom["period_label"])
		self.assertIsNone(custom["rows"][0]["monthly_target"])
		self.assertEqual(custom["rows"][0]["target_label"], "Not set")

	def test_page_keeps_filters_exports_and_lower_sections(self):
		page = (Path(__file__).resolve().parents[1] / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("+ Daily Report", page)
		self.assertIn('data-preset="MTD"', page)
		self.assertIn("Excel", page)
		self.assertIn("PDF", page)
		self.assertIn("Cash", page)
		self.assertIn("Stock", page)
		self.assertIn("Bills & orders", page)
		self.assertIn("isDeskAdmin", page)
		self.assertIn("employee-activity", page)
		self.assertIn("parties-khata", page)
		self.assertIn("hisab-ui", page)
		records = (Path(__file__).resolve().parents[1] / "van_records.py").read_text()
		self.assertIn("dedicated_sr", records)
		self.assertIn("build_monthly_sales_report", records)
		self.assertIn('payload["monthly_report"]', records)


if __name__ == "__main__":
	unittest.main()
