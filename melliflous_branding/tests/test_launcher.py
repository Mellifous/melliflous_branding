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
LAUNCHER_RENDER = r"""
const fs = require("fs");
function el(tag) {
  const node = {
    nodeType: 1,
    tag,
    className: "",
    children: [],
    style: { setProperty() {} },
    addEventListener() {},
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    append() {
      Array.from(arguments).forEach((child) => this.appendChild(child));
    },
    set textContent(value) { this.text = String(value); },
    get textContent() { return this.text || ""; },
  };
  return node;
}
const screens = [];
global.window = global;
global.document = { createElement: (tag) => el(tag), head: el("head") };
global.__ = (text) => text;
global.frappe = {
  pages: { launcher: {} },
  boot: {},
  model: { can_create() { return true; } },
  ui: {
    make_app_page() {
      const main = el("main");
      screens.push(main);
      return { main };
    },
  },
};
eval(fs.readFileSync(process.argv[1], "utf8"));
function labels(access) {
  frappe.boot = { melliflous_access: access };
  frappe.pages.launcher.on_page_load(el("div"));
  const root = screens[screens.length - 1].children[0];
  return root.children.map((child) => child.textContent);
}
const full = {
  owner: false,
  team: false,
  cards: {
    hisaab: "Full",
    distributor: "Full",
    vans: "Full",
    payment: "Full",
    sell: "Full",
    purchases: "Full",
    stock: "Full",
    reports: "Full",
    attendance: "Full",
  },
};
function show(name, access) {
  console.log(name + "=" + labels(access).join("|"));
}
show("staff", full);
show("managers", Object.assign({}, full, { team: true }));
show("closed", { owner: true, team: true });
show("missing", { owner: true, team: true, cards: null });
"""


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

	def test_team_sits_beside_attendance_and_stays_closed_without_cards(self):
		import subprocess

		script = (PACKAGE / "melliflous_branding/page/launcher/launcher.js").read_text()
		attendance = script.index('key: "attendance"')
		team = script.index('key: "team"')
		access = script.index('key: "access"')
		self.assertLess(attendance, team)
		self.assertLess(team, access)
		self.assertIn('label: __("Team")', script)
		self.assertIn("team: true", script)
		self.assertIn('tone: "var(--hisab-gst)"', script)
		self.assertIn('window.hisab.open_doc("team")', script)
		self.assertIn("if (card.team) return !!access.team;", script)
		self.assertLess(
			script.index('if (!access.cards) return card.key === "attendance"'),
			script.index("if (card.team) return !!access.team;"),
		)
		self.assertIn("min-height:96px", script)
		held = {card["key"]: "Full" for card in LAUNCHER_CARDS if not card.get("owner") and not card.get("team")}
		self.assertNotIn("team", visible_launcher_cards(held, is_owner=False))
		self.assertNotIn("team", visible_launcher_cards(held, is_owner=True, sees_team=False))
		shown = visible_launcher_cards(held, is_owner=False, sees_team=True)
		self.assertIn("team", shown)
		self.assertLess(shown.index("attendance"), shown.index("team"))
		self.assertEqual(visible_launcher_cards(None, is_owner=True, sees_team=True), ["attendance"])
		self.assertEqual(open_plan("team")["route"], ["team"])
		self.assertNotIn("Form", open_plan("team")["route"])
		pages = (PACKAGE / "public/js/hisab_ui.js").read_text().split("var PAGES = {", 1)[1].split("};", 1)[0]
		self.assertIn('"team": true', pages)
		rendered = subprocess.run(
			["node", "-e", LAUNCHER_RENDER, str(PACKAGE / "melliflous_branding/page/launcher/launcher.js")],
			check=False,
			capture_output=True,
			text=True,
		)
		self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
		rows = {}
		for line in rendered.stdout.splitlines():
			name, _, labels = line.partition("=")
			rows[name] = labels.split("|") if labels else []
		self.assertIn("Attendance", rows["staff"])
		self.assertNotIn("Team", rows["staff"])
		self.assertEqual(rows["managers"].index("Team"), rows["managers"].index("Attendance") + 1)
		self.assertNotIn("ERP Access", rows["managers"])
		self.assertEqual(rows["closed"], ["Attendance"])
		self.assertEqual(rows["missing"], ["Attendance"])
