# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import json
import subprocess
import unittest
from pathlib import Path

from melliflous_branding.hisab_nav import build_sidebar
from melliflous_branding.page_access import (
	bundled_page_catalog,
	getpage,
	page_is_open,
	pages_for_boot,
	unavailable_distributor_page,
)

PACKAGE = Path(__file__).resolve().parents[1]
ANU = ["Sales Manager", "Sales User", "Customer", "Distributor Editor", "Raven User"]


def page_roles(name) -> list:
	payload = json.loads((PACKAGE / "melliflous_branding" / "page" / name / f"{name}.json").read_text())
	return [row["role"] for row in payload["roles"]]


class PageAccessTests(unittest.TestCase):
	def test_a_sales_user_can_open_vans_and_distributor_360(self):
		self.assertNotIn("System Manager", ANU)
		self.assertTrue(page_is_open(ANU, page_roles("vans_360")))
		self.assertTrue(page_is_open(["Sales User"], page_roles("vans_360")))
		self.assertTrue(page_is_open(ANU, page_roles("distributor_360")))
		self.assertFalse(page_is_open(["Accounts User"], page_roles("vans_360")))
		self.assertFalse(page_is_open(["Customer", "Raven User"], page_roles("distributor_360")))
		self.assertTrue(page_is_open(["Sales User"], []))
		self.assertTrue(page_is_open(["Administrator"], ["System Manager"]))

	def test_the_desk_loader_reads_page_roles_without_doctype_permission(self):
		body = (PACKAGE / "page_access.py").read_text()
		hooks = (PACKAGE / "hooks.py").read_text()
		self.assertIn("frappe.desk.desk_page.getpage", hooks)
		self.assertIn("melliflous_branding.page_access.getpage", hooks)
		self.assertIn("page.flags.ignore_permissions = True", body)
		self.assertIn("page.load_from_db()", body)
		self.assertNotIn('get_doc("Page", name)', body)
		self.assertIn("ignore_permissions=True", body)
		self.assertIn('"Has Role"', body)
		self.assertIn("roles_for_page", body)
		self.assertIn("raise frappe.PermissionError", body)
		self.assertIn('frappe.response["403"] = 1', body)

	def test_accounts_user_cannot_open_distributor_360_and_the_page_gains_no_role(self):
		roles = page_roles("distributor_360")
		self.assertEqual(
			roles,
			["System Manager", "Sales Manager", "Sales User", "Distributor & Van Manager"],
		)
		self.assertNotIn("Accounts User", roles)
		self.assertFalse(page_is_open(["Accounts User"], roles))
		self.assertTrue(page_is_open(["Sales User"], roles))
		self.assertTrue(page_is_open(["Distributor & Van Manager"], roles))
		catalog = bundled_page_catalog()
		accounts = pages_for_boot("test.accountant", ["Accounts User"], catalog)
		sales = pages_for_boot("sales@example.com", ["Sales User"], catalog)
		van = pages_for_boot("van@example.com", ["Van Manager"], catalog)
		both = pages_for_boot("lead@example.com", ["Distributor & Van Manager"], catalog)
		self.assertNotIn("distributor-360", accounts)
		self.assertNotIn("vans-360", accounts)
		self.assertTrue(accounts)
		self.assertIn("distributor-360", sales)
		self.assertIn("vans-360", sales)
		self.assertIn("vans-360", van)
		self.assertNotIn("distributor-360", van)
		self.assertIn("distributor-360", both)
		self.assertIn("vans-360", both)

	def test_a_failed_boot_list_does_not_hide_distributor_from_sales_van_or_owner(self):
		self.assertIsNone(pages_for_boot("sales@example.com", ["Sales User"], None))
		self.assertIsNone(pages_for_boot("van@example.com", ["Van Manager"], []))
		self.assertIsNone(pages_for_boot("Administrator", ["Administrator"], None))
		self.assertIsNone(pages_for_boot("akash@skgourmetspices.com", ["Employee"], None))
		self.assertEqual(pages_for_boot("test.accountant", ["Accounts User"], None), [])
		self.assertEqual(pages_for_boot("test.accountant", ["Accounts User"], []), [])
		self.assertIsNone(pages_for_boot("test.accountant", None, None))
		partial = [("launcher", ["Accounts User", "Sales User"])]
		self.assertIn("distributor-360", pages_for_boot("sales@example.com", ["Sales User"], partial))
		self.assertNotIn("distributor-360", pages_for_boot("test.accountant", ["Accounts User"], partial))

	def test_sidebar_and_parties_omit_distributor_360_for_an_accounts_user(self):
		catalog = bundled_page_catalog()
		accounts = set(pages_for_boot("test.accountant", ["Accounts User"], catalog))
		sales = set(pages_for_boot("sales@example.com", ["Sales User"], catalog))

		def labels(pages):
			nav = build_sidebar(
				can_read=lambda doctype: doctype == "Customer",
				reports=set(),
				doctypes={"Customer"},
				pages=pages,
				is_admin=False,
			)
			found = []
			for section in nav["sections"]:
				for link in section["links"]:
					found.append(link["label"])
			return found

		self.assertNotIn("Distributor 360", labels(accounts))
		self.assertIn("Distributor 360", labels(sales))
		parties = (PACKAGE / "melliflous_branding/page/parties_khata/parties_khata.js").read_text()
		line = next(row for row in parties.splitlines() if "Distributor 360" in row)
		self.assertIn("distributorPageOpen()", line)
		self.assertIn('hisab.page_open("distributor-360")', parties)

	def test_the_getpage_intercept_names_distributor_360_only(self):
		script = (PACKAGE / "public/js/hisab_ui.js").read_text()
		check = script.split("function isDistributorGetpage", 1)[1].split("function showRoleNote", 1)[0]
		watch = script.split("function watchDistributorGetpage", 1)[1].split("function dropCachedPages", 1)[0]
		self.assertIn('opts.method !== "frappe.desk.desk_page.getpage"', check)
		self.assertIn('args.name === "distributor-360"', check)
		self.assertNotIn("403", check)
		self.assertNotIn("403", watch)
		self.assertIn("opts.silent = true", check)
		self.assertIn("Not available for your role", script)
		self.assertIn("melliflous_open_pages", script)
		self.assertIn("frappe.views.pageview", script)
		self.assertIn("frappe.request.call", script)

	def test_two_distributor_getpage_403s_stay_quiet_and_another_page_does_not(self):
		"""Both router loads are quiet. A 403 for a different page still opens the modal."""
		script = PACKAGE / "public/js/hisab_ui.js"
		runner = r"""
const fs = require("fs");
const modals = [];
const byId = {};
const host = {
	firstChild: null,
	insertBefore(node) { this.firstChild = node; },
};
function element() {
	const node = { id: "", textContent: "" };
	return new Proxy(node, {
		set(obj, prop, value) {
			obj[prop] = value;
			if (prop === "id" && value) byId[value] = obj;
			return true;
		},
	});
}
global.window = global;
global.localStorage = { _d: {}, getItem(k) { return this._d[k] || null; }, setItem(k, v) { this._d[k] = String(v); }, removeItem(k) { delete this._d[k]; } };
global.document = {
	body: host,
	querySelector() { return host; },
	getElementById(id) { return byId[id] || null; },
	createElement: element,
};
function rawRequest(opts) {
	opts = opts || {};
	if (opts.error && !opts.error_callback) opts.error_callback = opts.error;
	if (opts.silent) {
		if (typeof opts.error_callback === "function") opts.error_callback();
		return;
	}
	modals.push((opts.args && opts.args.name) || opts.method || opts.url || "modal");
	if (typeof opts.error_callback === "function") opts.error_callback();
}
function rawCall(opts) {
	if (typeof opts === "string") opts = { method: opts, args: arguments[1] };
	return frappe.request.call({
		method: opts.method,
		url: "/api/method/" + (opts.method || ""),
		args: Object.assign({}, opts.args || {}),
		silent: !!opts.silent,
		error: opts.error,
	});
}
global.frappe = {
	call: rawCall,
	request: { call: rawRequest },
	views: {
		pageview: {
			with_page(name, callback) {
				return frappe.call({
					method: "frappe.desk.desk_page.getpage",
					args: { name: name },
					type: "GET",
					error() {},
					callback: callback,
				});
			},
		},
	},
};
const savedCall = frappe.call;
eval(fs.readFileSync(process.argv[1], "utf8"));
function distributor() {
	return { method: "frappe.desk.desk_page.getpage", args: { name: "distributor-360" } };
}
const beforeSaved = modals.length;
savedCall(distributor());
savedCall(distributor());
const savedQuiet = modals.length - beforeSaved;
const beforeView = modals.length;
frappe.views.pageview.with_page("distributor-360", function () {});
frappe.views.pageview.with_page("distributor-360", function () {});
const viewQuiet = modals.length - beforeView;
const beforeOther = modals.length;
frappe.views.pageview.with_page("vans-360", function () {});
const otherPageModals = modals.length - beforeOther;
const line = (host.firstChild && host.firstChild.textContent) || "";
process.stdout.write(JSON.stringify({
	savedQuiet: savedQuiet,
	viewQuiet: viewQuiet,
	otherPageModals: otherPageModals,
	otherPage: modals[modals.length - 1] || "",
	line: line,
}));
"""
		result = subprocess.run(
			["node", "-e", runner, str(script)],
			check=False,
			capture_output=True,
			text=True,
		)
		self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
		payload = json.loads(result.stdout)
		self.assertEqual(payload["savedQuiet"], 0)
		self.assertEqual(payload["viewQuiet"], 0)
		self.assertEqual(payload["otherPageModals"], 1)
		self.assertEqual(payload["otherPage"], "vans-360")
		self.assertEqual(payload["line"], "Not available for your role")

	def test_distributor_getpage_is_a_stub_for_accounts_and_normal_for_sales(self):
		"""Accounts User gets a quiet page. Sales gets the real one. Vans still 403s."""
		denied = unavailable_distributor_page("distributor-360", False)
		self.assertIn("Not available for your role", denied["content"])
		self.assertIn("Not available for your role", denied["script"])
		self.assertNotIn("distributor_records", denied["script"])
		self.assertNotIn("frappe.call", denied["script"])
		self.assertNotIn("403", denied["script"])
		self.assertIsNone(unavailable_distributor_page("distributor-360", True))
		self.assertIsNone(unavailable_distributor_page("vans-360", False))

		import sys
		import types

		from melliflous_branding import page_access as page_access

		class Response(dict):
			def __getattr__(self, key):
				try:
					return self[key]
				except KeyError as exc:
					raise AttributeError(key) from exc

			def __setattr__(self, key, value):
				self[key] = value

		class PermissionError(Exception):
			pass

		fake = types.ModuleType("frappe")
		fake.PermissionError = PermissionError
		fake.response = Response({"403": 1, "docs": [], "_server_messages": "[]"})
		fake.local = types.SimpleNamespace(message_log=["Not permitted"])
		fake.session = types.SimpleNamespace(user="test.accountant")

		def clear_messages():
			fake.local.message_log = []

		fake.clear_messages = clear_messages
		added = "frappe" not in sys.modules
		previous = sys.modules.get("frappe")
		sys.modules["frappe"] = fake
		original_can = page_access.user_can_open_page
		original_load = page_access.load_page
		loaded = []

		def remember(name):
			loaded.append(name)
			return {"doctype": "Page", "name": name, "script": "real-page"}

		try:
			page_access.user_can_open_page = lambda user, name: False
			page_access.load_page = remember
			getpage("distributor-360")
			doc = fake.response.docs[-1]
			self.assertEqual(loaded, [])
			self.assertEqual(doc["name"], "distributor-360")
			self.assertIn("Not available for your role", doc["content"])
			self.assertNotIn("distributor_records", doc["script"])
			self.assertNotIn("403", fake.response)
			self.assertNotIn("_server_messages", fake.response)
			self.assertEqual(fake.local.message_log, [])

			fake.response = Response()
			page_access.user_can_open_page = lambda user, name: True
			getpage("distributor-360")
			self.assertEqual(fake.response.docs[-1]["script"], "real-page")
			self.assertEqual(loaded, ["distributor-360"])

			def deny(name):
				raise fake.PermissionError(f"No read permission for Page {name}")

			page_access.user_can_open_page = lambda user, name: False
			page_access.load_page = deny
			with self.assertRaises(PermissionError):
				getpage("vans-360")
		finally:
			page_access.user_can_open_page = original_can
			page_access.load_page = original_load
			if added:
				sys.modules.pop("frappe", None)
			else:
				sys.modules["frappe"] = previous

	def test_the_narrow_distributor_layout_folds_filters_and_clears_the_nav(self):
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("@media (max-width: 767.98px)", page)
		narrow = page.split("@media (max-width: 767.98px)", 1)[1]
		self.assertIn("compact row", narrow)
		self.assertIn("minmax(0, 1fr) minmax(0, 1fr)", narrow)
		self.assertIn("d360-filters-toggle", narrow)
		self.assertIn("d360-pipe-filters", narrow)
		self.assertIn("var(--hisab-burger-clearance)", narrow)
		self.assertIn('__("Filters")', page)
		toggle = page.split('__("Filters")', 1)[1].split("root.appendChild(modeRow)", 1)[0]
		self.assertNotIn("pipelineTerritory", toggle)
		self.assertNotIn("pipelineMonth", toggle)
		self.assertNotIn("pipelineStage", toggle)
		desktop = page.split("@media (max-width: 767.98px)", 1)[0]
		self.assertIn("grid-template-columns: 1fr 1fr", desktop)
