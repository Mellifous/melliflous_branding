# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Rules for Hisab 360 Simple. No document is saved here."""

from __future__ import annotations

from datetime import date, timedelta

BACKDATE_DAYS = 3
DISCOUNT_WARN = 20
HOME_BUTTONS = ("New Sale", "Payment In", "New Purchase", "Payment Out", "Add Expense", "Add Party")

# The first screen after login. A card is omitted when the user cannot open it.
LAUNCH_CARDS = (
	{"key": "hisab", "label": "Hisaab 360", "route": "command-home", "tone": "#c8102e", "number": "sales_today"},
	{"key": "distributor", "label": "Distributor 360", "route": "distributor-360", "tone": "#4338ca", "read": "Customer", "number": "to_collect"},
	{"key": "vans", "label": "Vans 360", "route": "vans-360", "tone": "#0f766e", "read": "Van", "number": "van_cash"},
	{"key": "pay_in", "label": "Payment In", "action": "payment-in", "tone": "#15803d", "create": "Payment Entry", "number": "to_collect"},
	{"key": "pay_out", "label": "Payment Out", "action": "payment-out", "tone": "#c2410c", "create": "Payment Entry", "number": "to_pay"},
	{"key": "sell", "label": "New Bill", "action": "new-sale", "tone": "#16a34a", "create": "Sales Invoice", "number": "sales_today"},
	{"key": "buy", "label": "Purchases", "route": "purchase-invoice", "tone": "#ea580c", "read": "Purchase Invoice"},
	{"key": "stock", "label": "Stock", "route": "smart-reports", "tone": "#7e22ce", "read": "Item", "number": "low_stock"},
	{"key": "reports", "label": "Reports", "route": "smart-reports", "tone": "#57534e", "read": "Sales Invoice"},
	{"key": "attendance", "label": "Attendance", "route": "check-in", "tone": "#b45309", "read": "Employee Checkin"},
	{"key": "access", "label": "ERP Access", "route": "access", "tone": "#334155", "admin": True},
)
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


def post_login_route(is_admin=False, show_desk=False) -> str:
	"""Every user lands on the card home. Only an admin with ?show_desk=1 stays on the old desk."""
	if show_desk and is_admin:
		return "desktop"
	return "command-home"


def visible_launch_cards(can_read, can_create, is_admin=False) -> list:
	"""Hide a card the user cannot open. Never show it and then fail."""
	shown = []
	for card in LAUNCH_CARDS:
		if card.get("admin") and not is_admin:
			continue
		need = card.get("read")
		if need and not can_read(need):
			continue
		make = card.get("create")
		if make and not can_create(make):
			continue
		if not (card.get("route") or card.get("action")):
			continue
		shown.append(dict(card))
	return shown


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


def return_qty(sold, already_returned, qty) -> dict:
	left = float(sold or 0) - float(already_returned or 0)
	asked = float(qty or 0)
	if asked <= 0:
		return {"ok": False, "error": "Enter a quantity to return."}
	if asked > left:
		return {"ok": False, "error": f"Only {left:g} can be returned."}
	return {"ok": True, "error": ""}


def return_warehouse(reason) -> str:
	if str(reason or "").casefold() in {"damaged", "expired"}:
		return "Damaged"
	return ""


def purchase_checks(supplier_invoice, batch_item, batch_no, expiry) -> dict:
	if not str(supplier_invoice or "").strip():
		return {"ok": False, "error": "Supplier invoice number is required."}
	if batch_item and not str(batch_no or "").strip():
		return {"ok": False, "error": "Enter the batch number."}
	if batch_item and not str(expiry or "").strip():
		return {"ok": False, "error": "Enter the expiry date."}
	return {"ok": True, "error": ""}


def expense_document(has_gst_bill) -> str:
	return "Purchase Invoice" if has_gst_bill else "Journal Entry"


def stock_value_impact(kind, qty, rate) -> float:
	amount = round(float(qty or 0) * float(rate or 0), 2)
	if str(kind or "").casefold() in {"reduce", "issue"}:
		return -abs(amount)
	return abs(amount)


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


REPORT_GROUPS = (
	("Sales", ("Sales register", "Item-wise sales", "Party-wise sales")),
	("Purchases", ("Purchase register", "Item-wise purchases")),
	("Parties", ("Party statement", "To collect", "To pay", "Ageing")),
	("Stock", ("Stock summary", "Batch-wise stock", "Expiring batches", "Low stock")),
	("GST", ("GSTR-1", "GSTR-3B", "HSN summary")),
	("Money", ("Day book", "Profit and loss", "Bill-wise profit", "Cash flow", "Balance sheet")),
)

SETTINGS_TABS = (
	"Company & GST",
	"Invoice print & numbering",
	"Payment accounts",
	"Switches",
	"Users",
)


def cheque_counts_in_bank(status) -> bool:
	"""A cheque is not bank money until it is cleared."""
	return str(status or "").strip().casefold() == "cleared"


def split_cheques(rows) -> dict:
	received = []
	issued = []
	for row in rows or []:
		mode = str(row.get("mode") or row.get("mode_of_payment") or "").casefold()
		if "cheque" not in mode:
			continue
		status = str(row.get("status") or row.get("cheque_status") or "Pending")
		item = {"name": row.get("name"), "status": status, "in_bank": cheque_counts_in_bank(status)}
		if str(row.get("payment_type") or "").casefold() == "pay":
			issued.append(item)
		else:
			received.append(item)
	return {"received": received, "issued": issued}


def find_reports(query) -> list:
	needle = " ".join(str(query or "").split()).casefold()
	found = []
	for group, names in REPORT_GROUPS:
		for name in names:
			if not needle or needle in name.casefold() or needle in group.casefold():
				found.append({"group": group, "name": name})
	return found


def layout_columns(width) -> int:
	width = int(width or 0)
	if width < 480:
		return 1
	if width < 900:
		return 2
	return 3
