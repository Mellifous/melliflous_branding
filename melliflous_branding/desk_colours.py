# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One colour language for Hisab 360 and the standard screens it opens.

Sales and money in are green. Purchase and money out are red or orange.
Accounts are blue, customers purple, items and stock teal, GST amber.
"""

from __future__ import annotations

TONES: dict[str, dict[str, str]] = {
	"status": {
		"paid": "paid",
		"unpaid": "unpaid",
		"due": "unpaid",
		"overdue": "overdue",
		"overdue and discounted": "overdue",
		"draft": "draft",
		"cancelled": "cancelled",
		"canceled": "cancelled",
		"return": "return",
		"credit note issued": "return",
		"debit note issued": "return",
		"return issued": "return",
		"partly paid": "partial",
		"partially paid": "partial",
		"partly paid and discounted": "partial",
		"unpaid and discounted": "unpaid",
	},
	"amount": {
		"receivable": "receivable",
		"to collect": "receivable",
		"money in": "receivable",
		"payable": "payable",
		"to pay": "payable",
		"money out": "payable",
	},
	"stock": {
		"low": "low",
		"low stock": "low",
		"out": "out",
		"out of stock": "out",
		"expired": "out",
		"near expiry": "expiry",
		"near-expiry": "expiry",
		"expiring": "expiry",
	},
	"section": {
		"home": "home",
		"sales": "sales",
		"purchase": "purchase",
		"accounts": "accounts",
		"customers": "customers",
		"items": "items",
		"gst": "gst",
		"gst & tax": "gst",
		"reports": "accounts",
		"vans": "items",
		"vans & field": "items",
		"settings": "accounts",
	},
}

TOKEN_VARS: dict[str, str] = {
	"home": "--hisab-home",
	"sales": "--hisab-sales",
	"purchase": "--hisab-purchase",
	"accounts": "--hisab-accounts",
	"customers": "--hisab-customers",
	"items": "--hisab-items",
	"gst": "--hisab-gst",
	"paid": "--hisab-paid",
	"unpaid": "--hisab-unpaid",
	"overdue": "--hisab-overdue",
	"draft": "--hisab-draft",
	"cancelled": "--hisab-cancelled",
	"return": "--hisab-return",
	"partial": "--hisab-partial",
	"receivable": "--hisab-receivable",
	"payable": "--hisab-payable",
	"low": "--hisab-low",
	"out": "--hisab-out",
	"expiry": "--hisab-expiry",
}


def _fold(value) -> str:
	if value is None:
		return ""
	return " ".join(str(value).strip().casefold().split())


def hisab_tone(kind, value) -> str:
	"""Token for a status, amount, stock level, or sidebar section. Blank when unknown."""
	table = TONES.get(_fold(kind)) or {}
	return table.get(_fold(value), "")


def css_var(token) -> str:
	"""CSS variable for a tone token. Blank when the token is not one of ours."""
	return TOKEN_VARS.get(_fold(token), "")
