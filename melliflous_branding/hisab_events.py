# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Tell open desks that one document changed. The message is only the type and the name."""

from __future__ import annotations

EVENT = "hisab_doc_changed"

# ERPNext v16 sets these while it rebuilds stock or the ledger. A repost must not ping every desk.
SKIP_FLAGS = (
	"in_import",
	"in_patch",
	"in_migrate",
	"in_install",
	"through_repost_item_valuation",
	"through_repost_accounting_ledger",
)


def _clean(value) -> str:
	return " ".join(str(value or "").split())


def event_payload(doc) -> dict:
	"""Only doctype and name. Party, company, and amounts stay off the wire."""
	if doc is None:
		return {"doctype": "", "name": ""}
	getter = getattr(doc, "get", None)
	doctype = getter("doctype") if callable(getter) else None
	name = getter("name") if callable(getter) else None
	if not doctype:
		doctype = getattr(doc, "doctype", "")
	if not name:
		name = getattr(doc, "name", "")
	return {"doctype": _clean(doctype), "name": _clean(name)}


def _flag_on(flags, name) -> bool:
	if flags is None:
		return False
	if isinstance(flags, dict):
		return bool(flags.get(name))
	return bool(getattr(flags, name, False))


def skip_publish(flags=None) -> bool:
	"""True during import, patch, migrate, install, or an ERPNext repost."""
	return any(_flag_on(flags, name) for name in SKIP_FLAGS)


def publish_doc_changed(doc, method=None):
	"""Doc event. A socket failure must not stop the save."""
	try:
		import frappe

		if skip_publish(getattr(frappe, "flags", None)):
			return
		payload = event_payload(doc)
		if not payload["doctype"] or not payload["name"]:
			return
		if set(payload) != {"doctype", "name"}:
			return
		frappe.publish_realtime(EVENT, payload, after_commit=True)
	except Exception:
		_log_failure()


def _log_failure() -> None:
	try:
		import frappe

		frappe.log_error(title="hisab_doc_changed")
	except Exception:
		return
