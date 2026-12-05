# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The migrate entry point.

Nothing in this module imports the rest of the app. Frappe loads it while it is
still removing orphan DocTypes. An import error or a long setup step there
kills the migrate and leaves no traceback on Frappe Cloud. The hook only queues
the setup, after the migrate commits.
"""

from __future__ import annotations


def after_migrate():
	"""Queue setup. Never raises."""
	try:
		_queue_post_migrate()
	except Exception:
		_record("queue post-migrate")


def after_install():
	"""Run setup once on install. Never raises."""
	try:
		_run_inline()
	except Exception:
		_record("post-install")


def _queue_post_migrate() -> None:
	import frappe

	message = "Queuing Melliflous post-migrate setup"
	frappe.logger().info(message)
	frappe.logger("melliflous_branding").info(message)
	print(message, flush=True)
	frappe.enqueue(
		"melliflous_branding.install.run_post_migrate",
		queue="long",
		timeout=1800,
		enqueue_after_commit=True,
		job_name="melliflous-post-migrate",
	)


def _run_inline() -> None:
	from melliflous_branding.install import run_post_migrate

	run_post_migrate()


def _record(label: str) -> None:
	import traceback

	text = traceback.format_exc()
	title = " ".join(f"Migrate: {label}".split())[:140] or "Migrate"
	try:
		import frappe

		frappe.logger().error("%s\n%s", title, text)
		frappe.logger("melliflous_branding").error("%s\n%s", title, text)
		if getattr(frappe, "db", None):
			frappe.log_error(title=title, message=text)
		else:
			raise RuntimeError("no database")
	except Exception:
		try:
			print(title, flush=True)
			print(text, flush=True)
		except Exception:
			return
