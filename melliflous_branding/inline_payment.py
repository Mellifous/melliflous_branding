# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Inline payment on the standard Sales Invoice. No Frappe import."""

from __future__ import annotations

from melliflous_branding.desk_ux import payment_plan
from melliflous_branding.payments import match_mode

INLINE_FIELDS = (
	{
		"fieldname": "custom_inline_payment_section",
		"label": "Amount received",
		"fieldtype": "Section Break",
		"insert_after": "grand_total",
		"collapsible": 1,
		"hidden": 1,
	},
	{
		"fieldname": "custom_amount_received",
		"label": "Amount Received",
		"fieldtype": "Currency",
		"insert_after": "custom_inline_payment_section",
		"hidden": 1,
	},
	{
		"fieldname": "custom_payment_mode",
		"label": "Payment Mode",
		"fieldtype": "Select",
		"options": "Cash\nUPI\nBank",
		"insert_after": "custom_amount_received",
		"hidden": 1,
	},
	{
		"fieldname": "custom_mark_fully_paid",
		"label": "Mark as Fully Paid",
		"fieldtype": "Check",
		"insert_after": "custom_payment_mode",
		"hidden": 1,
	},
	{
		"fieldname": "custom_split_amount",
		"label": "Split Amount",
		"fieldtype": "Currency",
		"insert_after": "custom_mark_fully_paid",
		"hidden": 1,
	},
	{
		"fieldname": "custom_split_mode",
		"label": "Split Mode",
		"fieldtype": "Select",
		"options": "\nCash\nUPI\nBank",
		"insert_after": "custom_split_amount",
		"hidden": 1,
	},
)


def plan_from_invoice(doc) -> dict:
	doc = doc or {}
	getter = doc.get if hasattr(doc, "get") else (lambda key, default=None: doc.get(key, default) if isinstance(doc, dict) else default)
	return payment_plan(
		getter("grand_total"),
		getter("custom_amount_received"),
		getter("custom_payment_mode") or "Cash",
		getter("custom_mark_fully_paid"),
		getter("custom_split_amount"),
		getter("custom_split_mode"),
	)


def legs_to_collect(plan, already) -> list:
	"""Legs still missing after payments already allocated to this invoice."""
	left = round(float(already or 0), 2)
	pending = []
	for leg in (plan or {}).get("legs") or []:
		amount = round(float(leg.get("amount") or 0), 2)
		if left >= amount:
			left = round(left - amount, 2)
			continue
		take = round(amount - left, 2)
		left = 0.0
		if take > 0:
			pending.append({"mode": leg.get("mode") or "Cash", "amount": take})
	return pending


def mode_name(mode, names) -> str:
	return match_mode(mode, names) or ""
