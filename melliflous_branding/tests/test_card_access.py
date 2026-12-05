# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import subprocess
import unittest
from pathlib import Path

from melliflous_branding.card_access import (
	CARDS,
	OWNER_EMAIL,
	SYNC_ROLE,
	can_access,
	match_request,
	missing_standard_perms,
	role_rights,
	seed_rules,
	tier_of,
)

PACKAGE = Path(__file__).resolve().parents[1]
ACCESS_RENDER = r"""
const fs = require("fs");
function node(tag) {
  const el = {
    nodeType: 1,
    tag,
    children: [],
    text: "",
    className: "",
    dataset: {},
    style: {},
    appendChild(child) {
      if (!child || (child.nodeType !== 1 && child.nodeType !== 3)) {
        throw new Error("appendChild expected a node");
      }
      this.children.push(child);
      return child;
    },
    append() {
      Array.from(arguments).forEach((child) => this.appendChild(child));
    },
    set textContent(value) { this.text = String(value); },
    get textContent() { return this.text; },
    setAttribute() {},
    addEventListener() {},
    querySelector() { return node("select"); },
    querySelectorAll() { return []; },
  };
  return el;
}
global.document = {
  createElement: (tag) => node(tag),
  createTextNode: (text) => ({ nodeType: 3, text: text }),
  head: node("head"),
};
global.Option = function (text, value) {
  return { nodeType: 1, tag: "option", text: text, value: value };
};
global.__ = (text) => text;
const labels = ["New Quotation", "Payment Received", "New Sales Order", "Stock Balance", "Distributor 360", "Vans 360", "Attendance", "My Desk", "New Invoice"];
let main;
global.frappe = {
  pages: { access: {} },
  show_alert() {},
  ui: { make_app_page() { main = node("main"); return { main: main }; } },
  call(opts) {
    opts.callback({
      message: {
        cards: labels.map((label, index) => ({ key: "c" + index, label: label, manager: "Full", employee: "Full", people: [] })),
        users: [{ user: "raju@example.com", label: "Raju" }],
        levels: ["View", "Create & Edit", "Full"],
        logs: [],
      },
    });
  },
};
eval(fs.readFileSync(process.argv[1], "utf8"));
frappe.pages.access.on_page_load(node("wrapper"));
const root = main.children[0];
const sections = root.children.filter((child) => child.tag === "section");
if (sections.length !== labels.length) {
  console.error("rendered " + sections.length);
  process.exit(1);
}
const titles = sections.map((section) => section.children[0].text);
if (titles.join("|") !== labels.join("|")) {
  console.error(titles.join("|"));
  process.exit(1);
}
console.log(sections.length + " cards");
"""
HOME = (
	"New Quotation",
	"Payment Received",
	"New Sales Order",
	"Stock Balance",
	"Distributor 360",
	"Vans 360",
	"Attendance",
)


class CardAccessTests(unittest.TestCase):
	def test_seed_keeps_every_tier_on_every_home_card(self):
		rules = seed_rules()
		labels = [card["label"] for card in CARDS]
		for label in HOME:
			self.assertIn(label, labels)
		self.assertIn("New Invoice", labels)
		self.assertIn("My Desk", labels)
		self.assertEqual(len(CARDS), 9)
		for card in CARDS:
			self.assertEqual(rules[card["key"]], {"Owner": "Full", "Manager": "Full", "Employee": "Full"})

	def test_one_tier_and_owners_cannot_be_locked_out(self):
		self.assertEqual(tier_of("Administrator", "", []), "Owner")
		self.assertEqual(tier_of("Priti", "priti@example.com", ["System Manager", "Team Manager"]), "Owner")
		self.assertEqual(tier_of("Akash", OWNER_EMAIL, ["Sales User"]), "Owner")
		self.assertEqual(tier_of("Mina", "mina@example.com", ["Team Manager"]), "Manager")
		self.assertEqual(tier_of("Raju", "raju@example.com", ["Sales User"]), "Employee")
		closed = {card["key"]: {"Owner": "", "Manager": "", "Employee": ""} for card in CARDS}
		self.assertTrue(can_access("attendance", "Full", "Administrator", "", [], closed, {}))
		self.assertTrue(can_access("attendance", "Full", "Akash", OWNER_EMAIL, ["Sales User"], closed, {}))
		self.assertTrue(can_access("invoice", "Full", "Priti", "priti@example.com", ["System Manager"], closed, {}))
		self.assertFalse(can_access("attendance", "View", "Raju", "raju@example.com", ["Sales User"], closed, {}))

	def test_tier_level_and_a_named_person(self):
		rules = seed_rules()
		rules["stock"]["Employee"] = "View"
		rules["vans"]["Employee"] = ""
		self.assertTrue(can_access("stock", "View", "raju@example.com", "", ["Sales User"], rules, {}))
		self.assertFalse(can_access("stock", "Create & Edit", "raju@example.com", "", ["Sales User"], rules, {}))
		self.assertTrue(can_access("stock", "Full", "mina@example.com", "", ["Team Manager"], rules, {}))
		people = {"quotation": {"raju@example.com": "View"}, "vans": {"raju@example.com": "Create & Edit"}}
		self.assertFalse(can_access("quotation", "Create & Edit", "raju@example.com", "", ["Sales User"], rules, people))
		self.assertTrue(can_access("vans", "Create & Edit", "raju@example.com", "", ["Employee"], rules, people))
		self.assertFalse(can_access("vans", "Full", "raju@example.com", "", ["Employee"], rules, people))
		self.assertFalse(can_access("vans", "View", "other@example.com", "", ["Employee"], rules, {}))
		self.assertTrue(can_access("attendance", "Full", "raju@example.com", "", ["Employee"]))
		by_email = {"distributor": {"priti@skgourmetspices.com": ""}}
		self.assertFalse(can_access("distributor", "View", "Priti", "priti@skgourmetspices.com", ["Sales User"], rules, by_email))
		self.assertTrue(can_access("distributor", "View", "Priti", "other@example.com", ["Sales User"], rules, by_email))

	def test_pages_and_methods_use_the_same_card(self):
		self.assertEqual(match_request("/desk/team")[0], "attendance")
		self.assertEqual(match_request("/desk/check-in")[0], "attendance")
		self.assertEqual(match_request("/desk/query-report/Stock%20Balance")[0], "stock")
		self.assertEqual(match_request("/api/method/melliflous_branding.team_records.punch", "melliflous_branding.team_records.punch")[1], "Create & Edit")
		self.assertEqual(match_request("", "melliflous_branding.team_records.approve_checkin")[1], "Full")
		self.assertEqual(match_request("", "frappe.desk.query_report.run", {"report_name": "Stock Balance"})[0], "stock")
		self.assertIsNone(match_request("/desk"))
		self.assertIsNone(match_request("/desk/access"))
		view = role_rights("View")
		self.assertEqual(view["read"], 1)
		self.assertEqual(view["write"], 0)
		self.assertEqual(view["delete"], 0)
		full = role_rights("Full")
		self.assertEqual(full["delete"], 1)
		self.assertEqual(full["cancel"], 1)
		edit = role_rights("Create & Edit")
		self.assertEqual(edit["create"], 1)
		self.assertEqual(edit["delete"], 0)
		self.assertIsNone(role_rights(""))

	def test_a_team_manager_row_does_not_drop_the_doctype_roles(self):
		standard = [
			{"role": "Sales User", "permlevel": 0, "if_owner": 0, "read": 1, "create": 1, "write": 1, "submit": 1},
			{"role": "Sales Manager", "permlevel": 0, "read": 1, "create": 1, "write": 1, "submit": 1},
			{"role": "Van Editor", "permlevel": 0, "read": 1, "create": 1, "write": 1, "submit": 1},
			{"role": "Van Reader", "permlevel": 0, "read": 1, "create": 0, "write": 0},
			{"role": "Van Manager", "permlevel": 0, "read": 1, "create": 1, "delete": 1},
			{"role": "System Manager", "permlevel": 0, "read": 1, "create": 1},
		]
		custom = [{"role": "Team Manager", "permlevel": 0, "if_owner": 0, "read": 1, "create": 1}]
		missing = missing_standard_perms(standard, custom)
		self.assertEqual(
			{row["role"] for row in missing},
			{"Sales User", "Sales Manager", "Van Editor", "Van Reader", "Van Manager", "System Manager"},
		)
		self.assertEqual(missing_standard_perms(standard, custom + standard), [])
		records = (PACKAGE / "card_access_records.py").read_text()
		upsert = records.split("def _upsert_perm", 1)[1].split("\ndef ", 1)[0]
		self.assertIn("_copy_missing_standard_perms(doctype)", upsert)
		self.assertNotIn("add_roles", records.split("def _copy_missing_standard_perms", 1)[1].split("\ndef ", 1)[0])

	def test_the_screen_the_hook_and_the_manager_role_are_wired(self):
		hooks = (PACKAGE / "hooks.py").read_text()
		records = (PACKAGE / "card_access_records.py").read_text()
		script = (PACKAGE / "public" / "js" / "desk_theme.js").read_text()
		page = (PACKAGE / "melliflous_branding" / "page" / "access" / "access.js").read_text()
		self.assertIn("card_access_records.guard_request", hooks)
		self.assertIn("card_access_records.has_quotation_permission", hooks)
		self.assertIn("card_access_records.has_checkin_doctype_permission", hooks)
		self.assertIn("v0_26.ensure_card_access", (PACKAGE / "patches.txt").read_text())
		self.assertEqual(SYNC_ROLE, "Team Manager")
		self.assertIn('SYNC_ROLE', records)
		self.assertNotIn("add_user_permission", records)
		self.assertNotIn("User Permission", records)
		self.assertIn("melliflous-access-link", script)
		self.assertIn("Not permitted", script)
		self.assertIn('card: "attendance"', script)
		self.assertIn("Not permitted", page)
		self.assertIn("access_board", page)
		self.assertIn("save_card_access", page)
		# tierRow returns {row, select}. appendChild needs the element or the first card throws and the list stays blank.
		self.assertIn('tierRow(__("Owner"), "Full", true).row', page)
		rendered = subprocess.run(
			["node", "-e", ACCESS_RENDER, str(PACKAGE / "melliflous_branding" / "page" / "access" / "access.js")],
			check=False,
			capture_output=True,
			text=True,
		)
		self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
		self.assertIn("9 cards", rendered.stdout)


if __name__ == "__main__":
	unittest.main()
