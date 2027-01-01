# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import unittest
from pathlib import Path

from melliflous_branding.bill_lock import (
	AMEND_DENIED,
	CANCEL_DENIED,
	CANCEL_NEEDS_REASON,
	LOCKED_UPDATE,
	SEED_CANCEL_USER,
	SUBMITTED_RENAME_DENIED,
	amend_block,
	can_cancel_bills,
	cancel_block,
	cancel_log_text,
	locked_update_block,
	submitted_rename_block,
)
from melliflous_branding.invoice_admin import rename_block

PACKAGE = Path(__file__).resolve().parents[1]


class TestBillLock(unittest.TestCase):
	def test_submitted_rename_is_blocked_for_everyone(self):
		self.assertEqual(submitted_rename_block(1), SUBMITTED_RENAME_DENIED)
		self.assertIsNone(submitted_rename_block(0))
		self.assertIsNone(submitted_rename_block(2))
		self.assertEqual(rename_block("Administrator", [], 1, "Series was wrong"), SUBMITTED_RENAME_DENIED)
		self.assertEqual(rename_block(SEED_CANCEL_USER, [SEED_CANCEL_USER], 1, "Fix"), SUBMITTED_RENAME_DENIED)
		self.assertIsNone(rename_block("Administrator", [], 0, ""))
		self.assertIsNone(rename_block("Administrator", [], 2, "Series was wrong"))

	def test_cancel_needs_an_allowed_user_and_a_reason(self):
		self.assertFalse(can_cancel_bills("sales@example.com", [SEED_CANCEL_USER]))
		self.assertTrue(can_cancel_bills("Administrator", []))
		self.assertTrue(can_cancel_bills(SEED_CANCEL_USER, [SEED_CANCEL_USER]))
		self.assertEqual(cancel_block("sales@example.com", [SEED_CANCEL_USER], "Wrong party"), CANCEL_DENIED)
		self.assertEqual(cancel_block("Administrator", [], ""), CANCEL_NEEDS_REASON)
		self.assertEqual(cancel_block(SEED_CANCEL_USER, [SEED_CANCEL_USER], "  "), CANCEL_NEEDS_REASON)
		self.assertIsNone(cancel_block("Administrator", [], "Duplicate bill"))
		self.assertIsNone(cancel_block(SEED_CANCEL_USER, [SEED_CANCEL_USER], "Wrong party"))
		self.assertEqual(amend_block("sales@example.com", [SEED_CANCEL_USER]), AMEND_DENIED)
		self.assertIsNone(amend_block("Administrator", []))
		logged = cancel_log_text(SEED_CANCEL_USER, "2027-01-01 10:00:00", "Wrong party")
		self.assertIn(SEED_CANCEL_USER, logged)
		self.assertIn("Wrong party", logged)
		self.assertIn("2027-01-01 10:00:00", logged)

	def test_system_updates_to_outstanding_still_work(self):
		before = {
			"customer": "Sample Mart",
			"grand_total": 1000,
			"outstanding_amount": 1000,
			"status": "Unpaid",
			"items": [{"item_code": "TEA", "qty": 1}],
		}
		paid = dict(before, outstanding_amount=0, status="Paid")
		self.assertIsNone(locked_update_block("Sales Invoice", before, paid))
		credit = dict(before, outstanding_amount=400, status="Partly Paid")
		self.assertIsNone(locked_update_block("Sales Invoice", before, credit))
		pipeline = dict(before, custom_pipeline_stage="payment")
		self.assertIsNone(locked_update_block("Sales Invoice", before, pipeline))
		edited = dict(before, customer="Other Mart")
		self.assertEqual(locked_update_block("Sales Invoice", before, edited), LOCKED_UPDATE)
		items = dict(before, items=[{"item_code": "TEA", "qty": 2}])
		self.assertEqual(locked_update_block("Sales Invoice", before, items), LOCKED_UPDATE)
		payment = {"party": "Sample Mart", "paid_amount": 500, "unallocated_amount": 0, "status": "Submitted"}
		cleared = dict(payment, clearance_date="2027-01-02", status="Submitted")
		self.assertIsNone(locked_update_block("Payment Entry", payment, cleared))
		changed_party = dict(payment, party="Other Mart")
		self.assertEqual(locked_update_block("Payment Entry", payment, changed_party), LOCKED_UPDATE)

	def test_hooks_settings_and_ui_lock_submitted_bills(self):
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("bill_lock_records.guard_rename", hooks)
		self.assertIn("bill_lock_records.guard_cancel", hooks)
		self.assertIn("bill_lock_records.guard_update_after_submit", hooks)
		self.assertIn("bill_lock_records.guard_amend", hooks)
		self.assertIn("bill_lock_records.log_cancel", hooks)
		settings = (PACKAGE / "melliflous_branding/doctype/melliflous_settings/melliflous_settings.json").read_text()
		self.assertIn("bill_cancel_users", settings)
		self.assertIn("Bill Cancel User", settings)
		self.assertIn("v0_40.ensure_bill_lock", (PACKAGE / "patches.txt").read_text())
		script = (PACKAGE / "public/js/invoice_admin.js").read_text()
		self.assertIn("Locked", script)
		self.assertIn("Reason for cancellation", script)
		self.assertIn("cancel_bill", script)
		self.assertIn("A submitted bill cannot be renamed.", script)
		fast = (PACKAGE / "public/js/sales_invoice_fast.js").read_text()
		self.assertIn("Locked", fast)
		home = (PACKAGE / "melliflous_branding/page/command_home/command_home.js").read_text()
		self.assertIn("Locked", home)
		self.assertIn(SEED_CANCEL_USER, (PACKAGE / "bill_lock.py").read_text())
		self.assertNotIn("Custom DocPerm", (PACKAGE / "bill_lock_records.py").read_text())
		seed = (PACKAGE / "bill_lock_records.py").read_text().split("def _seed_cancel_user", 1)[1].split("\ndef ", 1)[0]
		self.assertIn('frappe.db.exists("DocType", SETTINGS)', seed)
		self.assertNotIn("table_exists(SETTINGS)", seed)
