# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Where a Hisab screen should open a document. Nothing is routed here."""

from __future__ import annotations


def _clean(value) -> str:
	return " ".join(str(value or "").split())


def open_plan(doctype, name="") -> dict:
	"""The route a later screen will use. Pages do not call this yet."""
	kind = _clean(doctype)
	label = _clean(name)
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
