# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Rules for Hisab 360 Simple. No document is saved here."""

from __future__ import annotations

from datetime import date, timedelta

BACKDATE_DAYS = 3
DISCOUNT_WARN = 20
HOME_BUTTONS = ("New Sale", "Payment In", "New Purchase", "Payment Out", "Add Expense", "Add Party")
HOME_MONEY = ("To Collect", "To Pay", "Cash + Bank", "Sales Today")
NAV_TOP = ("Home", "Sell", "Buy", "Parties", "Items & Stock", "Cash & Bank", "Reports", "Distributors & Vans")
SELL_MENU = ("Sale Invoices", "Payment In", "Sales Return", "Quotations", "Sales Orders", "Delivery Challans")


def _day(value):
	if isinstance(value, date):
		return value
	text = str(value or "")[:10]
	year, month, day = text.split("-")
	return date(int(year), int(month), int(day))


def fefo_batch(batches, today, qty) -> dict:
	"""Earliest unexpired batch with stock. Expired stock is never chosen."""
	today = _day(today)
	usable = []
	for batch in batches or []:
		expiry = _day(batch.get("expiry"))
		left = float(batch.get("qty") or 0)
		if left <= 0 or expiry < today:
			continue
		usable.append({**batch, "expiry": expiry, "qty": left, "near": (expiry - today).days < 60})
	usable.sort(key=lambda row: (row["expiry"], row.get("name") or ""))
	if not usable:
		return {"ok": False, "error": "No stock in a valid batch.", "picks": []}
	need = float(qty or 0)
	picks = []
	for batch in usable:
		take = min(need, batch["qty"])
		if take <= 0:
			continue
		picks.append({"name": batch.get("name"), "qty": take, "near": batch["near"]})
		need -= take
		if need <= 0:
			break
	if need > 0:
		have = sum(row["qty"] for row in usable)
		return {"ok": False, "error": f"Only {have:g} in stock.", "picks": picks}
	return {"ok": True, "error": "", "picks": picks, "warn": any(row["near"] for row in picks)}


def backdate_allowed(role, posting, today, frozen=None) -> dict:
	today = _day(today)
	posting = _day(posting)
	if frozen and posting <= _day(frozen):
		return {"ok": False, "error": "That date is in a frozen period."}
	if posting > today:
		return {"ok": True, "error": ""}
	if role in {"Owner", "Accountant"}:
		return {"ok": True, "error": ""}
	if (today - posting).days > BACKDATE_DAYS:
		return {"ok": False, "error": f"Sales can back-date {BACKDATE_DAYS} days."}
	return {"ok": True, "error": ""}


def discount_check(percent) -> dict:
	if float(percent or 0) > DISCOUNT_WARN:
		return {"ok": True, "warn": f"Discount is above {DISCOUNT_WARN}%."}
	return {"ok": True, "warn": ""}


def update_stock_for(linked_delivery_note) -> int:
	"""A bill from a delivery note must not move stock again."""
	return 0 if linked_delivery_note else 1


def sale_taps(kind) -> int:
	if kind == "cash":
		return 6
	if kind == "credit":
		return 7
	if kind == "payment":
		return 5
	return 0


def cancel_plan(invoice, now) -> dict:
	"""What Edit/Cancel may do. Nothing is cancelled here."""
	invoice = invoice or {}
	now = _day(now)
	irn_on = invoice.get("irn_date")
	if irn_on and (now - _day(irn_on)).days >= 1:
		return {
			"ok": False,
			"offer_return": True,
			"steps": [],
			"message": "Cancel is blocked. Issue a Sales Return instead.",
		}
	steps = []
	if invoice.get("eway_bill"):
		steps.append("e-way bill")
	if invoice.get("irn"):
		steps.append("e-invoice")
	if float(invoice.get("paid") or 0) > 0:
		steps.append("payment")
	steps.append("invoice")
	return {
		"ok": True,
		"offer_return": False,
		"steps": steps,
		"message": "Cancel " + ", ".join(steps) + ".",
		"card_stage": "goods_ready" if invoice.get("goods_ready") else "sales_order",
	}


def duplicate_warning(previous, current, minutes) -> str:
	if not previous or not current:
		return ""
	if minutes > 10:
		return ""
	same = (
		previous.get("party") == current.get("party")
		and previous.get("items") == current.get("items")
		and float(previous.get("total") or 0) == float(current.get("total") or 0)
	)
	return "This looks like the bill you just saved." if same else ""
