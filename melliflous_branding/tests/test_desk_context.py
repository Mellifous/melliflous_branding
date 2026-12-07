# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt

import importlib
import inspect
import re
import sys
import types
import unittest
from pathlib import Path

from melliflous_branding.branding import companies_for_user, desk_company_allowed

PACKAGE = Path(__file__).resolve().parents[1]
COMPANIES = [
	"AJ Enterprises",
	"Melliflous Beverages",
	"Melliflous Foods (OPC) Pvt Ltd",
	"Melliflous International Multi Trade Pvt Ltd",
]
METHOD = "melliflous_branding.api.set_desk_context"


def _resolve(path):
	"""The same lookup Frappe uses for a whitelisted method path."""
	try:
		import frappe
	except ModuleNotFoundError:
		frappe = None
	if frappe is not None and hasattr(frappe, "get_attr"):
		return frappe.get_attr(path)
	module_name, name = path.rsplit(".", 1)
	stub = types.ModuleType("frappe")

	def whitelist(allow_guest=False, xss_safe=False, methods=None):
		def decorator(fn):
			fn.whitelisted = True
			fn.methods = methods
			return fn

		return decorator

	stub.whitelist = whitelist
	stub._ = lambda text, *args, **kwargs: text
	previous = sys.modules.get("frappe")
	previous_module = sys.modules.get(module_name)
	sys.modules["frappe"] = stub
	sys.modules.pop(module_name, None)
	try:
		module = importlib.import_module(module_name)
		return getattr(module, name)
	finally:
		sys.modules.pop(module_name, None)
		if previous is None:
			sys.modules.pop("frappe", None)
		else:
			sys.modules["frappe"] = previous
		if previous_module is not None:
			sys.modules[module_name] = previous_module


class TestDeskContext(unittest.TestCase):
	def test_the_navbar_path_resolves_to_a_whitelisted_method(self):
		script = (PACKAGE / "public" / "js" / "melliflous_branding.js").read_text()
		found = re.search(r'method:\s*"(melliflous_branding\.api\.set_desk_context)"', script)
		self.assertIsNotNone(found)
		self.assertEqual(found.group(1), METHOD)
		fn = _resolve(found.group(1))
		self.assertTrue(callable(fn))
		source = inspect.getsource(fn)
		self.assertIn("whitelist", source)
		self.assertIn("POST", source)
		self.assertIn("set_default_company", source)
		self.assertTrue(getattr(fn, "whitelisted", False))
		stored = _resolve("melliflous_branding.api.set_default_company")
		saved = inspect.getsource(stored)
		self.assertIn("get_permitted_companies", saved)
		self.assertIn("desk_company_allowed", saved)

	def test_the_360_role_may_store_a_company_from_its_boot_list(self):
		boot = companies_for_user([COMPANIES[3]], COMPANIES, sees_every_company=True)
		self.assertEqual(boot, sorted(COMPANIES, key=str.casefold))
		self.assertTrue(desk_company_allowed(COMPANIES[2], boot))
		self.assertFalse(desk_company_allowed("Some Other Co", boot))
		self.assertFalse(desk_company_allowed("", boot))
