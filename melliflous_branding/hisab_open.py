# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Where a Hisab screen should open a document. Nothing is routed here."""

from __future__ import annotations


def _clean(value) -> str:
	return " ".join(str(value or "").split())


# A page name, not a DocType. Checked before the form fallback.
PAGE_ROUTES = {
	"command-home": ["command-home"],
	"distributor-360": ["distributor-360"],
	"vans-360": ["vans-360"],
	"smart-reports": ["smart-reports"],
	"check-in": ["check-in"],
	"team": ["team"],
	"access": ["access"],
	"launcher": ["launcher"],
	"cash-bank": ["cash-bank"],
}


def open_plan(doctype, name="") -> dict:
	"""The route a screen should open. A page name stays a page. Invoices stay the fast form."""
	kind = _clean(doctype)
	label = _clean(name)
	if kind in PAGE_ROUTES:
		options = {"tab": label} if kind == "smart-reports" and label else {}
		return {"route": list(PAGE_ROUTES[kind]), "options": options}
	if kind in {"Customer", "Supplier"}:
		return {"route": ["parties-khata"], "options": {"party": label, "party_type": kind}}
	if kind == "Payment Entry":
		return {"route": ["cash-bank"], "options": {"voucher": label}}
	if kind in {"Sales Invoice", "Purchase Invoice"}:
		return {"route": ["Form", kind, label], "options": {"melliflous_fast": 1}}
	if not kind:
		return {"route": [], "options": {}}
	return {"route": ["Form", kind, label], "options": {}}


def party_plan(party_type, party="") -> dict:
	"""Customer and Supplier open Parties & Khata. Any other type does not open a form."""
	kind = _clean(party_type)
	if kind not in {"Customer", "Supplier"}:
		return {"route": [], "options": {}}
	return open_plan(kind, party)
