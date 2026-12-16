# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Frappe v16 call promises have no finally. A refused Distributor 360 stays quiet."""

import re
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
DIRECT_FINALLY = re.compile(r"frappe\s*\.\s*call\b[\s\S]{0,5000}?\.finally\s*\(")


def _scripts():
	roots = (PACKAGE / "public" / "js", PACKAGE / "melliflous_branding" / "page")
	for root in roots:
		yield from root.rglob("*.js")


class FrappeCallFinallyTests(unittest.TestCase):
	def test_no_public_script_chains_finally_on_frappe_call(self):
		for path in _scripts():
			text = path.read_text()
			stripped = re.sub(r"Promise\.resolve\(\s*frappe\s*\.\s*call\b", "SAFE_CALL", text)
			self.assertIsNone(
				DIRECT_FINALLY.search(stripped),
				f"{path.relative_to(PACKAGE)} chains .finally on frappe.call",
			)

	def test_a_refused_distributor_page_says_not_available_inline(self):
		page = (PACKAGE / "melliflous_branding/page/distributor_360/distributor_360.js").read_text()
		self.assertIn("Not available for your role", page)
		self.assertIn("silent: true", page)
		self.assertNotIn(".finally(", page)
