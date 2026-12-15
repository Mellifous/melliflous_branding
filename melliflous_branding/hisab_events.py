# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Tell open desks that one document changed. The message is only the type and the name.

On submit, on_update and on_submit both fire, so each submit sends two
hisab_doc_changed events. Every listener must debounce about 1 second per doctype+name.
"""

from __future__ import annotations

EVENT = "hisab_doc_changed"

# ERPNext v16 sets these while it rebuilds stock or the ledger. A repost must not ping every desk.
# through_repost_item_valuation: erpnext/stock/doctype/repost_item_valuation/repost_item_valuation.py line 647
# through_repost_accounting_ledger: erpnext/accounts/doctype/repost_accounting_ledger/repost_accounting_ledger.py lines 155 and 295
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


def _child_rows(doc, field):
	getter = getattr(doc, "get", None)
	rows = getter(field) if callable(getter) else None
	if rows is None:
		rows = getattr(doc, field, None)
	return rows or []


def journal_entry_has_party(doc) -> bool:
	"""True when one accounts row has both party_type and party."""
	for row in _child_rows(doc, "accounts"):
		getter = getattr(row, "get", None)
		if callable(getter):
			party_type = getter("party_type")
			party = getter("party")
		else:
			party_type = getattr(row, "party_type", "")
			party = getattr(row, "party", "")
		if _clean(party_type) and _clean(party):
			return True
	return False


def should_publish(doc) -> bool:
	payload = event_payload(doc)
	if not payload["doctype"] or not payload["name"]:
		return False
	if payload["doctype"] == "Journal Entry" and not journal_entry_has_party(doc):
		return False
	return True


def skip_publish(flags=None) -> bool:
	"""True during import, patch, migrate, install, or an ERPNext repost."""
	return any(_flag_on(flags, name) for name in SKIP_FLAGS)


def publish_doc_changed(doc, method=None):
	"""Doc event. A socket failure must not stop the save."""
	try:
		import frappe

		if skip_publish(getattr(frappe, "flags", None)):
			return
		if not should_publish(doc):
			return
		payload = event_payload(doc)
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
