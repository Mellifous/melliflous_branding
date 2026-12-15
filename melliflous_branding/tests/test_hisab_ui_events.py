# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The unused open helpers and the hisab_doc_changed event. No document is saved."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

from melliflous_branding import hooks
from melliflous_branding.hisab_events import SKIP_FLAGS, event_payload, publish_doc_changed, skip_publish
from melliflous_branding.hisab_open import open_plan, party_plan

PACKAGE = Path(__file__).resolve().parents[1]
PUBLISH = "melliflous_branding.hisab_events.publish_doc_changed"
SYNC = "melliflous_branding.payment_sync_records.sync_party_payment"
WATCHED = (
	"Sales Invoice",
	"Purchase Invoice",
	"Payment Entry",
	"Journal Entry",
	"Delivery Note",
	"Stock Entry",
	"Stock Reconciliation",
	"Van Daily Report",
	"Cash Transfer",
)


def _handlers(value):
	if isinstance(value, str):
		return [value]
	return list(value or [])


class _Flags:
	def __init__(self, **names):
		for name in SKIP_FLAGS:
			setattr(self, name, False)
		for name, value in names.items():
			setattr(self, name, value)


class OpenPlanTests(unittest.TestCase):
	def test_party_and_fast_forms(self):
		customer = open_plan("Customer", "Anil Traders")
		self.assertEqual(customer["route"], ["parties-khata"])
		self.assertEqual(customer["options"]["party_type"], "Customer")
		self.assertEqual(party_plan("Supplier", "Mill")["route"], ["parties-khata"])
		self.assertEqual(party_plan("Item", "HALDI")["route"], [])
		payment = open_plan("Payment Entry", "ACC-PAY-2026-00001")
		self.assertEqual(payment["route"], ["cash-bank"])
		sale = open_plan("Sales Invoice", "SI-1")
		self.assertEqual(sale["route"], ["Form", "Sales Invoice", "SI-1"])
		self.assertEqual(sale["options"]["melliflous_fast"], 1)
		purchase = open_plan("Purchase Invoice", "PI-1")
		self.assertEqual(purchase["route"][1], "Purchase Invoice")


class EventTests(unittest.TestCase):
	def test_payload_is_only_the_document(self):
		payload = event_payload({"doctype": "Sales Invoice", "name": "SI-1", "customer": "Anil", "grand_total": 10})
		self.assertEqual(payload, {"doctype": "Sales Invoice", "name": "SI-1"})

	def test_skip_flags_cover_import_and_repost(self):
		self.assertFalse(skip_publish(_Flags()))
		for name in (
			"in_import",
			"in_patch",
			"in_migrate",
			"in_install",
			"through_repost_item_valuation",
			"through_repost_accounting_ledger",
		):
			self.assertIn(name, SKIP_FLAGS)
			self.assertTrue(skip_publish(_Flags(**{name: True})))

	def _frappe(self, publish):
		fake = types.ModuleType("frappe")
		fake.flags = _Flags()
		fake.publish_realtime = publish
		fake.log_error = lambda title=None: None
		fake.logged = []

		def log_error(title=None):
			fake.logged.append(title)

		fake.log_error = log_error
		return fake

	def test_publish_uses_after_commit_and_a_small_payload(self):
		seen = []

		def publish_realtime(event, payload, after_commit=False):
			seen.append((event, dict(payload), after_commit))

		sys.modules["frappe"] = self._frappe(publish_realtime)
		try:
			publish_doc_changed({"doctype": "Cash Transfer", "name": "CT-1", "company": "SK Gourmet"})
		finally:
			sys.modules.pop("frappe", None)
		self.assertEqual(seen, [("hisab_doc_changed", {"doctype": "Cash Transfer", "name": "CT-1"}, True)])

	def test_skip_flags_publish_nothing(self):
		seen = []
		fake = self._frappe(lambda *args, **kwargs: seen.append(args))
		fake.flags = _Flags(in_migrate=True)
		sys.modules["frappe"] = fake
		try:
			publish_doc_changed({"doctype": "Sales Invoice", "name": "SI-1"})
		finally:
			sys.modules.pop("frappe", None)
		self.assertEqual(seen, [])

	def test_journal_entry_publishes_only_when_a_row_has_a_party(self):
		seen = []

		def publish_realtime(event, payload, after_commit=False):
			seen.append(dict(payload))

		sys.modules["frappe"] = self._frappe(publish_realtime)
		try:
			publish_doc_changed(
				{
					"doctype": "Journal Entry",
					"name": "ACC-JV-2026-00001",
					"accounts": [{"account": "Cash", "party_type": "", "party": ""}],
				}
			)
			publish_doc_changed(
				{
					"doctype": "Journal Entry",
					"name": "ACC-JV-2026-00002",
					"accounts": [
						{"account": "Debtors", "party_type": "Customer", "party": "Anil Traders"},
					],
				}
			)
		finally:
			sys.modules.pop("frappe", None)
		self.assertEqual(seen, [{"doctype": "Journal Entry", "name": "ACC-JV-2026-00002"}])

	def test_a_failed_publish_does_not_raise(self):
		def publish_realtime(event, payload, after_commit=False):
			raise RuntimeError("socket down")

		fake = self._frappe(publish_realtime)
		sys.modules["frappe"] = fake
		try:
			publish_doc_changed({"doctype": "Stock Entry", "name": "STE-1"})
		finally:
			sys.modules.pop("frappe", None)
		self.assertEqual(fake.logged, ["hisab_doc_changed"])


class HookRegistrationTests(unittest.TestCase):
	def test_publish_is_appended_and_payment_sync_stays(self):
		for doctype in WATCHED:
			events = hooks.doc_events[doctype]
			for name in ("on_update", "on_submit", "on_cancel"):
				self.assertIn(PUBLISH, _handlers(events[name]))
		for name in ("on_update", "on_submit", "on_cancel"):
			handlers = _handlers(hooks.doc_events["Payment Entry"][name])
			self.assertIn(SYNC, handlers)
			self.assertLess(handlers.index(SYNC), handlers.index(PUBLISH))
		for name in ("on_submit", "on_cancel"):
			self.assertIn(SYNC, _handlers(hooks.doc_events["Journal Entry"][name]))
		self.assertEqual(
			hooks.doc_events["Stock Entry"]["validate"],
			"melliflous_branding.recipe_records.guard_recipe_stock",
		)
		self.assertEqual(
			hooks.doc_events["Van Daily Report"]["validate"],
			"melliflous_branding.van_records.prepare_report",
		)
		self.assertIn("note_pipeline_document", _handlers(hooks.doc_events["Sales Invoice"]["on_cancel"])[0])
		script = (PACKAGE / "public/js/hisab_ui.js").read_text()
		self.assertIn("console.error", script)
		self.assertNotIn("msgprint", script)
		css = (PACKAGE / "public/css/hisab_ui.css").read_text()
		self.assertTrue(css.strip().startswith("/*"))
		self.assertIn(".hisab-ui", css)
		self.assertNotIn("msgprint", css)
