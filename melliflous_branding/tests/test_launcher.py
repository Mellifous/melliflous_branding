# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The card screen. No document is saved."""

import json
import unittest
from pathlib import Path

from melliflous_branding.card_access import CARDS
from melliflous_branding.hisab_only_desk import redirect_to_hisab
from melliflous_branding.hisab_open import open_plan
from melliflous_branding.launcher import LAUNCHER_CARDS, visible_launcher_cards

PACKAGE = Path(__file__).resolve().parents[1]


def _call(card) -> str:
	how, kind, extra = card["open"]
	if how == "pay":
		return 'hisab.open_payment("in")'
	if how == "new":
		return f'hisab.new_doc("{kind}"'
	if extra:
		return f'hisab.open_doc("{kind}", "{extra}")'
	return f'hisab.open_doc("{kind}")'


class LauncherCardTests(unittest.TestCase):
	def test_owner_sees_erp_access_and_a_closed_card_stays_hidden(self):
		held = {card["key"]: "Full" for card in LAUNCHER_CARDS if not card.get("owner")}
		owner = visible_launcher_cards(held, is_owner=True)
		self.assertIn("access", owner)
		self.assertIn("hisaab", owner)
		staff = visible_launcher_cards(held, is_owner=False)
		self.assertNotIn("access", staff)
		self.assertIn("sell", staff)
		closed = dict(held)
		closed.pop("hisaab")
		self.assertNotIn("hisaab", visible_launcher_cards(closed, is_owner=False))
		self.assertEqual(visible_launcher_cards(None, is_owner=True), ["attendance"])
		self.assertEqual(visible_launcher_cards(None, is_owner=False), ["attendance"])

	def test_only_sell_and_purchases_open_a_form(self):
		forms = []
		for card in LAUNCHER_CARDS:
			how, kind, extra = card["open"]
			if how == "pay":
				self.assertEqual(kind, "in")
				continue
			if how == "new":
				self.assertEqual(extra, {"melliflous_fast": 1})
				forms.append(kind)
				continue
			plan = open_plan(kind, extra)
			self.assertNotIn("List", plan["route"])
			self.assertNotIn("Form", plan["route"])
			self.assertNotEqual(plan["route"][:1], ["query-report"])
		self.assertEqual(forms, ["Sales Invoice", "Purchase Invoice"])
		stock = open_plan("smart-reports", "stock")
		self.assertEqual(stock["route"], ["smart-reports"])
		self.assertEqual(stock["options"]["tab"], "stock")
		self.assertEqual(open_plan("Payment Entry")["route"], ["cash-bank"])
		self.assertEqual(open_plan("check-in")["route"], ["check-in"])
		self.assertEqual(open_plan("Journal Entry", "JE-1")["route"][0], "Form")

	def test_new_access_keys_have_no_doctypes_and_start_full(self):
		for key in ("hisaab", "sell", "purchases", "reports"):
			card = next(row for row in CARDS if row["key"] == key)
			self.assertEqual(card["doctypes"], ())
			self.assertEqual(card["paths"], ())
			self.assertEqual(card["methods"], ())

	def test_desk_and_app_land_on_the_launcher_and_deep_links_stay(self):
		self.assertTrue(redirect_to_hisab("/desk"))
		self.assertTrue(redirect_to_hisab("/app"))
		self.assertFalse(redirect_to_hisab("/desk/launcher", ["launcher"]))
		self.assertFalse(redirect_to_hisab("/desk/command-home", ["command-home"]))
		self.assertFalse(redirect_to_hisab("/app/sales-invoice/SI-1", ["Form", "Sales Invoice", "SI-1"]))
		self.assertFalse(redirect_to_hisab("/desk/sales-invoice", ["List", "Sales Invoice"]))
		self.assertFalse(redirect_to_hisab("/desk/permission-manager", ["permission-manager"]))
		self.assertFalse(redirect_to_hisab("/desk/query-report/General Ledger", ["query-report", "General Ledger"]))
		script = (PACKAGE / "public/js/command_home.js").read_text()
		self.assertIn('frappe.set_route("launcher")', script)
		self.assertIn("frappe-mobile-nav", script)
		sidebar = (PACKAGE / "public/js/hisab_sidebar.js").read_text()
		self.assertIn('frappe.set_route("launcher")', sidebar)
		self.assertIn("launcher: true", sidebar)
		records = (PACKAGE / "hisab_only_desk_records.py").read_text()
		self.assertIn('home_page = "launcher"', records)
		page = json.loads((PACKAGE / "melliflous_branding/page/launcher/launcher.json").read_text())
		home = json.loads((PACKAGE / "melliflous_branding/page/command_home/command_home.json").read_text())
		self.assertEqual([row["role"] for row in page["roles"]], [row["role"] for row in home["roles"]])

	def test_the_card_screen_is_two_columns_and_not_red(self):
		script = (PACKAGE / "melliflous_branding/page/launcher/launcher.js").read_text()
		self.assertIn("grid-template-columns:1fr 1fr", script)
		self.assertIn("min-height:96px", script)
		self.assertIn("var(--hisab-card)", script)
		self.assertIn("var(--hisab-ink)", script)
		self.assertNotIn("#c8102e", script)
		self.assertNotIn("#b91c1c", script)
		self.assertNotIn("frappe.set_route", script)
		self.assertNotIn("frappe.new_doc", script)
		self.assertNotIn('"List"', script)
		for card in LAUNCHER_CARDS:
			self.assertIn(_call(card), script)
		css = (PACKAGE / "public/css/hisab_theme.css").read_text()
		self.assertIn("--hisab-burger-clearance", css)
		self.assertIn("body.hisab-shell .layout-main-section", css)
		self.assertIn('can_create("Payment Entry")', script)
		self.assertNotIn('open_doc("Payment Entry")', script)

	def test_payments_opens_the_dialog_and_can_switch_to_payment_out(self):
		helper = (PACKAGE / "public/js/hisab_ui.js").read_text()
		self.assertIn("hisab.open_payment = openPayment", helper)
		self.assertIn("window.melliflousAllocatePayment({ direction: side, company: headerCompany() })", helper)
		self.assertIn("frappe.boot.melliflous_branding", helper)
		dialog = (PACKAGE / "public/js/payment_allocate.js").read_text()
		self.assertLess(
			dialog.index('can_create("Payment Entry")'),
			dialog.index("new frappe.ui.Dialog"),
		)
		self.assertIn('seed.direction === "out"', dialog)
		self.assertIn('__("Payment Out")', dialog)
		self.assertIn("setDirection(\"out\")", dialog)
		self.assertIn("bookCompany()", dialog)
		self.assertIn("frappe.boot.melliflous_branding", dialog)
		self.assertIn('__("Download voucher (PDF)")', dialog)
		self.assertIn('__("Payment In record ho gaya")', dialog)
		self.assertIn('__("Payment Out record ho gaya")', dialog)
		self.assertIn('__("Done")', dialog)
		self.assertIn("hisab.button", dialog)
		self.assertIn("hisab-ui-button", dialog)
		self.assertIn("closeBack", dialog)
		self.assertNotIn("switcher.style", dialog)
		page = (PACKAGE / "melliflous_branding/page/launcher/launcher.js").read_text()
		self.assertNotIn("!access.cards ||", page)
		self.assertIn('card.key === "attendance"', page)

	def test_distributor_card_follows_the_open_page_list(self):
		held = {card["key"]: "Full" for card in LAUNCHER_CARDS if not card.get("owner")}
		hidden = visible_launcher_cards(held, is_owner=False, open_pages=["launcher", "vans-360"])
		self.assertNotIn("distributor", hidden)
		self.assertIn("vans", hidden)
		self.assertIn("hisaab", hidden)
		shown = visible_launcher_cards(held, is_owner=False, open_pages=["distributor-360"])
		self.assertIn("distributor", shown)
		self.assertIn("distributor", visible_launcher_cards(held, is_owner=False, open_pages=None))
		self.assertIn("distributor", visible_launcher_cards(held, is_owner=True))
		script = (PACKAGE / "melliflous_branding/page/launcher/launcher.js").read_text()
		self.assertIn('card.key === "distributor"', script)
		self.assertIn('hisab.page_open("distributor-360")', script)
		helper = (PACKAGE / "public/js/hisab_ui.js").read_text()
		open_doc = helper.split("function openDoc", 1)[1].split("function openParty", 1)[0]
		self.assertIn('kind === "distributor-360"', open_doc)
		self.assertIn("pageOpen(kind)", open_doc)
