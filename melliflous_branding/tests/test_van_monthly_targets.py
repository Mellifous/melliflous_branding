# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import unittest
from pathlib import Path

from melliflous_branding.vans import (
	VanError,
	apply_person_targets,
	build_monthly_sales_report,
	can_set_van_targets,
	copy_last_month_amounts,
	derived_daily_target,
	duplicate_target_problem,
	prepare_monthly_target_row,
	pro_rata_percent,
	resolve_van_period_target,
	sr_leaderboard,
	target_sheet_rows,
	unique_target_key,
)


def _van(code, daily, sr=""):
	return {
		"code": code,
		"name": code,
		"status": "Live",
		"daily_target": daily,
		"dedicated_sr": sr,
		"sales_officer": "",
	}


def _day(van, day, sales, worked_by):
	return {
		"name": f"{van}-{day}",
		"date": day,
		"van": van,
		"worked": "Yes",
		"worked_by": worked_by,
		"sales": sales,
		"cash": sales,
		"online": 0,
		"target": 0,
		"counters_visited": 4,
		"productive_counters": 3,
	}


class TestVanMonthlyTargets(unittest.TestCase):
	def test_monthly_target_overrides_daily_fallback(self):
		self.assertEqual(derived_daily_target(93000, 31), 3000)
		self.assertEqual(derived_daily_target(0, 31), 0)
		self.assertEqual(derived_daily_target(5000, 0), 0)
		van = _van("NORTH VAN", 1000, "Priya Shah")
		fallback = resolve_van_period_target(van, {}, "2026-11-01", "2026-11-30")
		self.assertEqual(fallback["basis"], "daily")
		self.assertEqual(fallback["monthly_target"], 30000)
		self.assertEqual(fallback["daily_target"], 1000)
		monthly = resolve_van_period_target(van, {"NORTH VAN": 45000}, "2026-11-01", "2026-11-30")
		self.assertEqual(monthly["basis"], "monthly")
		self.assertEqual(monthly["monthly_target"], 45000)
		self.assertEqual(monthly["daily_target"], 1500)
		custom = resolve_van_period_target(van, {"NORTH VAN": 45000}, "2026-11-02", "2026-11-04")
		self.assertEqual(custom["monthly_target"], 4500)
		zero = resolve_van_period_target(van, {"NORTH VAN": 0}, "2026-11-01", "2026-11-30")
		self.assertEqual(zero["basis"], "monthly")
		self.assertEqual(zero["monthly_target"], 0)
		self.assertIsNone(pro_rata_percent(100, zero["daily_target"], 4))

	def test_report_notes_name_the_basis_and_pro_rata_uses_monthly(self):
		vans = [_van("NORTH VAN", 1000, "Priya Shah"), _van("SOUTH VAN", 1000, "")]
		reports = [
			_day("NORTH VAN", "2026-11-01", 1500, "Priya Shah"),
			_day("NORTH VAN", "2026-11-02", 1500, "Priya Shah"),
			_day("SOUTH VAN", "2026-11-01", 500, "Neha Iyer"),
		]
		targets = [
			{"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "target_kind": "Van", "van": "NORTH VAN", "amount": 30000}
		]
		report = build_monthly_sales_report(
			vans, reports, "2026-11-02", "2026-11-01", "2026-11-30", "Sample Foods Pvt Ltd", "Sample Spices", targets
		)
		north = next(row for row in report["rows"] if row["van"] == "NORTH VAN")
		south = next(row for row in report["rows"] if row["van"] == "SOUTH VAN")
		self.assertEqual(north["target_basis"], "monthly")
		self.assertEqual(north["monthly_target"], 30000)
		self.assertEqual(north["daily_target"], 1000)
		self.assertEqual(north["pro_rata_percent"], 150.0)
		self.assertEqual(south["target_basis"], "daily")
		self.assertEqual(south["monthly_target"], 30000)
		self.assertTrue(any("Monthly targets set for this month" in note and "NORTH VAN" in note for note in report["notes"]))
		self.assertTrue(any("fall back to daily target" in note for note in report["notes"]))

	def test_person_targets_show_on_the_leaderboard(self):
		reports = [
			_day("NORTH VAN", "2026-11-01", 4000, "Kiran Bose"),
			_day("EAST VAN", "2026-11-02", 2000, "Kiran Bose"),
			_day("WEST VAN", "2026-11-01", 1000, "Neha Iyer"),
		]
		board = sr_leaderboard(reports, "2026-11-01", "2026-11-30")
		targets = [
			{"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "target_kind": "Person", "person": "Kiran Bose", "amount": 10000},
			{"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "target_kind": "Person", "person": "Arun Mehta", "amount": 8000},
		]
		applied = apply_person_targets(board, targets, "2026-11-01", "2026-11-30")
		by_name = {row["worked_by"]: row for row in applied}
		self.assertEqual(by_name["Kiran Bose"]["target"], 10000)
		self.assertEqual(by_name["Kiran Bose"]["sales"], 6000)
		self.assertEqual(by_name["Kiran Bose"]["achievement_percent"], 60.0)
		self.assertEqual(by_name["Kiran Bose"]["target_basis"], "monthly")
		self.assertEqual(by_name["Neha Iyer"]["target_basis"], "daily")
		self.assertEqual(by_name["Arun Mehta"]["sales"], 0)
		self.assertEqual(by_name["Arun Mehta"]["target"], 8000)
		self.assertIsNone(by_name["Neha Iyer"]["achievement_percent"])

	def test_copy_last_month_uniqueness_and_zero(self):
		current = [
			{"van": "NORTH VAN", "amount": None},
			{"van": "EAST VAN", "amount": 12000},
			{"person": "Kiran Bose", "amount": ""},
		]
		previous = [
			{"month": "2026-10-01", "van": "NORTH VAN", "amount": 28000},
			{"month": "2026-10-01", "van": "EAST VAN", "amount": 9000},
			{"month": "2026-10-01", "person": "Kiran Bose", "amount": 0},
		]
		copied = copy_last_month_amounts(current, previous)
		self.assertEqual(copied[0]["amount"], 28000)
		self.assertEqual(copied[1]["amount"], 12000)
		self.assertEqual(copied[2]["amount"], 0)
		sheet = target_sheet_rows(
			[_van("NORTH VAN", 1000, "Priya Shah")],
			["Kiran Bose"],
			[{"month": "2026-11-01", "van": "NORTH VAN", "amount": 31000}],
		)
		self.assertEqual(sheet["vans"][0]["amount"], 31000)
		self.assertTrue(sheet["vans"][0]["has_monthly"])
		self.assertIsNone(sheet["people"][0]["amount"])
		key = unique_target_key("Sample Foods Pvt Ltd", "2026-11-18", "NORTH VAN")
		self.assertEqual(key, "Sample Foods Pvt Ltd|2026-11|van:NORTH VAN")
		self.assertEqual(
			unique_target_key("Sample Foods Pvt Ltd", "2026-11-01", person="Kiran Bose"),
			"Sample Foods Pvt Ltd|2026-11|person:kiran bose",
		)
		prepared = prepare_monthly_target_row(
			{"company": "Sample Foods Pvt Ltd", "month": "2026-11-18", "van": "NORTH VAN", "amount": 0}
		)
		self.assertEqual(prepared["amount"], 0)
		self.assertEqual(prepared["month"], "2026-11-01")
		with self.assertRaises(VanError):
			prepare_monthly_target_row({"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "amount": 10})
		problem = duplicate_target_problem(
			[
				{"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "van": "NORTH VAN", "amount": 1},
				{"company": "Sample Foods Pvt Ltd", "month": "2026-11-20", "van": "NORTH VAN", "amount": 2},
			]
		)
		self.assertIn("already exists", problem)
		other_company = duplicate_target_problem(
			[
				{"company": "Sample Foods Pvt Ltd", "month": "2026-11-01", "van": "NORTH VAN", "amount": 1},
				{"company": "Other Foods Pvt Ltd", "month": "2026-11-01", "van": "NORTH VAN", "amount": 2},
			]
		)
		self.assertEqual(other_company, "")

	def test_only_owner_and_managers_can_set_targets(self):
		self.assertTrue(can_set_van_targets("Administrator", "", []))
		self.assertTrue(can_set_van_targets("boss@example.com", "boss@example.com", ["System Manager"]))
		self.assertTrue(can_set_van_targets("lead", "", ["Sales Manager"]))
		self.assertTrue(can_set_van_targets("vanlead", "", ["Van Manager"]))
		self.assertTrue(can_set_van_targets("floor", "", ["Distributor & Van Manager"]))
		self.assertFalse(can_set_van_targets("reader", "", ["Van Reader"]))
		self.assertFalse(can_set_van_targets("sales", "", ["Sales User"]))
		self.assertFalse(can_set_van_targets("editor", "", ["Van Editor"]))
		package = Path(__file__).resolve().parents[1]
		page = (package / "melliflous_branding/page/vans_360/vans_360.js").read_text()
		self.assertIn("Set Targets", page)
		self.assertIn("Copy last month", page)
		self.assertIn("can_set_targets", page)
		doctype = json.loads((package / "melliflous_branding/doctype/van_monthly_target/van_monthly_target.json").read_text())
		roles = {row["role"] for row in doctype["permissions"]}
		self.assertEqual(roles, {"System Manager", "Sales Manager", "Van Manager", "Distributor & Van Manager"})
		self.assertNotIn("Sales User", roles)
		self.assertIn("v0_38.ensure_van_monthly_targets", (package / "patches.txt").read_text())
		sidebar = (package / "melliflous_branding/sidebar/melliflous_branding/melliflous_branding.json").read_text()
		self.assertNotIn("Van Monthly Target", sidebar)
		hooks = (package / "hooks.py").read_text()
		self.assertIn("Van Monthly Target", hooks)
		self.assertIn("monthly_target_permission_query", hooks)


if __name__ == "__main__":
	unittest.main()
