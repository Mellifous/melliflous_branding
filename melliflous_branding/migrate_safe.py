# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One migrate step must not abort the rest of migrate."""

from __future__ import annotations

import traceback


def migrate_error_title(label: str) -> str:
	"""One line, short enough for Error Log's title field (Data, 140)."""
	text = " ".join(f"Migrate: {label}".split())
	return text[:140] or "Migrate"


def run_migrate_step(label: str, fn) -> None:
	"""Run fn. On any failure, record it and continue."""
	try:
		fn()
	except Exception:
		note_migrate_failure(label)


def note_migrate_failure(label: str) -> None:
	"""Write the traceback to Error Log. Never raises."""
	text = traceback.format_exc()
	title = migrate_error_title(label)
	try:
		import frappe

		frappe.logger().error("%s\n%s", title, text)
		frappe.logger("melliflous_branding").error("%s\n%s", title, text)
		if not getattr(frappe, "db", None):
			raise RuntimeError("no database")
		# Title stays one line. v16 log_error swaps title and message when the
		# title contains a newline, and the title column is only 140 characters.
		frappe.log_error(title=title, message=text)
	except Exception:
		try:
			print(f"{title}\n{text}")
		except Exception:
			return
