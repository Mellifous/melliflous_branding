# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Command Home, Khata, cash book, bill scan, and owner reports. No Frappe import.

Primary sales are Sales Invoices. Secondary sales are Van Daily Reports.
The two series stay separate so a van day is never added on top of its invoice.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from urllib.parse import quote

from melliflous_branding.targets import as_date, clean_text


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def clean(value) -> str:
	return clean_text(value)


def flag(value) -> bool:
	if isinstance(value, bool):
		return value
	return clean(value).casefold() in {"1", "true", "yes", "y"}


def inr(value) -> str:
	"""Indian grouping: 125400.5 is ₹1,25,400.50. Whole rupees drop the paise."""
	number = money(value)
	sign = "-" if number < 0 else ""
	whole, _, frac = f"{abs(number):.2f}".partition(".")
	if len(whole) > 3:
		head, tail = whole[:-3], whole[-3:]
		parts = []
		while head:
			parts.append(head[-2:])
			head = head[:-2]
		whole = ",".join(reversed(parts)) + "," + tail
	text = f"{sign}₹{whole}"
	if frac != "00":
		text += "." + frac
	return text


def allowed_company(requested, allowed, sees_all=False) -> str:
	name = clean(requested)
	if not name:
		return ""
	if sees_all:
		return name
	permitted = {clean(row) for row in allowed or [] if clean(row)}
	return name if name in permitted else ""


def sales_chart(days, primary, secondary) -> dict:
	"""Two series. primary_total is not primary plus secondary."""
	points = []
	for day in days or []:
		key = str(day)[:10]
		points.append(
			{
				"date": key,
				"primary": money((primary or {}).get(key)),
				"secondary": money((secondary or {}).get(key)),
			}
		)
	return {
		"points": points,
		"primary_total": round(sum(row["primary"] for row in points), 2),
		"secondary_total": round(sum(row["secondary"] for row in points), 2),
	}


def latest_transactions(rows, limit=12) -> list:
	ordered = sorted(
		rows or [],
		key=lambda row: (str(row.get("date") or ""), str(row.get("name") or "")),
		reverse=True,
	)
	found = []
	seen = set()
	for row in ordered:
		doctype = clean(row.get("doctype"))
		name = clean(row.get("name"))
		if not doctype or not name or (doctype, name) in seen:
			continue
		seen.add((doctype, name))
		found.append(
			{
				"date": str(row.get("date") or "")[:10],
				"doctype": doctype,
				"name": name,
				"party": clean(row.get("party")),
				"amount": money(row.get("amount")),
				"status": clean(row.get("status")),
				"kind": clean(row.get("kind")) or doctype,
			}
		)
		if len(found) >= int(limit or 12):
			break
	return found


def khata_timeline(entries) -> list:
	"""Running balance. Positive means the party owes us (To Collect)."""
	ordered = sorted(
		entries or [],
		key=lambda row: (str(row.get("date") or ""), str(row.get("name") or ""), str(row.get("kind") or "")),
	)
	balance = 0.0
	rows = []
	for entry in ordered:
		effect = money(entry.get("effect"))
		balance = round(balance + effect, 2)
		rows.append(
			{
				"date": str(entry.get("date") or "")[:10],
				"kind": clean(entry.get("kind")),
				"label": clean(entry.get("label")) or ("You Gave" if effect > 0 else "You Got"),
				"doctype": clean(entry.get("doctype")),
				"name": clean(entry.get("name")),
				"amount": abs(effect),
				"effect": effect,
				"balance": balance,
				"tone": "collect" if balance > 0 else "pay" if balance < 0 else "even",
			}
		)
	return rows


def party_tone(balance) -> str:
	amount = money(balance)
	if amount > 0:
		return "collect"
	if amount < 0:
		return "pay"
	return "even"


def whatsapp_link(mobile, message) -> str:
	digits = "".join(ch for ch in str(mobile or "") if ch.isdigit())
	if digits.startswith("0") and len(digits) == 11:
		digits = "91" + digits[1:]
	elif len(digits) == 10:
		digits = "91" + digits
	if len(digits) < 11:
		return ""
	return "https://wa.me/" + digits + "?text=" + quote(clean(message) or "Payment reminder")


def reminder_message(party, total_due, overdue) -> str:
	lines = [f"Hello {clean(party) or 'there'},"]
	lines.append(f"Total due: {inr(total_due)}.")
	rows = overdue or []
	if rows:
		lines.append("Overdue:")
		for row in rows[:8]:
			lines.append(f"- {clean(row.get('name'))} {inr(row.get('amount'))}")
	lines.append("Please clear the dues. Thank you.")
	return "\n".join(lines)


def payment_plan(grand, received=0, mode="Cash", fully_paid=False, split_amount=0, split_mode="") -> dict:
	"""Amount received, one optional split, and the balance still due. Nothing is saved."""
	total = money(grand)
	first = total if flag(fully_paid) else money(received)
	second = 0.0 if flag(fully_paid) else money(split_amount)
	if first < 0:
		first = 0.0
	if second < 0:
		second = 0.0
	if first > total:
		first = total
		second = 0.0
	elif first + second > total:
		second = round(total - first, 2)
	legs = []
	if first > 0:
		legs.append({"mode": clean(mode) or "Cash", "amount": first})
	if second > 0:
		legs.append({"mode": clean(split_mode) or "UPI", "amount": second})
	got = round(sum(row["amount"] for row in legs), 2)
	return {"grand": total, "received": got, "balance": round(max(0.0, total - got), 2), "legs": legs}


def account_cards(rows) -> dict:
	cash, bank = [], []
	for row in rows or []:
		kind = clean(row.get("account_type")).casefold()
		slot = {
			"account": clean(row.get("account") or row.get("name")),
			"balance": money(row.get("balance")),
			"kind": "Cash" if kind == "cash" else "Bank",
		}
		if not slot["account"]:
			continue
		(cash if kind == "cash" else bank).append(slot)
	return {
		"cash": cash,
		"bank": bank,
		"cash_total": round(sum(row["balance"] for row in cash), 2),
		"bank_total": round(sum(row["balance"] for row in bank), 2),
		"total": round(sum(row["balance"] for row in cash + bank), 2),
	}


def cash_bank_total(accounts) -> float:
	"""General-ledger cash and bank only. Van cash-in-hand is not added here."""
	return round(sum(money(row.get("balance")) for row in accounts or []), 2)


def party_rows_sql(party_doctype, name_field, invoice, party_field, group_field="", mobile=False, division=False) -> str:
	"""Party balance query. Every joined column is qualified so MySQL cannot call it ambiguous.

	`division` lives on both the party and the invoice. The invoice alias `i` owns it.
	"""
	sign = 1 if party_doctype == "Customer" else -1
	mobile_sql = "coalesce(p.`mobile_no`, '')" if mobile else "''"
	group_sql = f"coalesce(p.`{group_field}`, '')" if group_field else "''"
	division_sql = "and i.`division` = %s" if division else ""
	return f"""
		select p.`name` as name, p.`{name_field}` as party_name,
			{mobile_sql} as mobile, {group_sql} as party_group,
			coalesce(sum(i.`outstanding_amount`), 0) * {int(sign)} as balance
		from `tab{party_doctype}` p
		left join `tab{invoice}` i
			on i.`{party_field}` = p.`name`
			and i.`docstatus` = 1
			and i.`company` = %s
			{division_sql}
		group by p.`name`, p.`{name_field}`, {mobile_sql}, {group_sql}
	"""


def receivable_ageing(rows, today) -> list:
	today = as_date(today) or date.today()
	grouped = {}
	for row in rows or []:
		party = clean(row.get("party"))
		outstanding = money(row.get("outstanding"))
		if not party or outstanding <= 0:
			continue
		slot = grouped.setdefault(
			party,
			{
				"party": party,
				"mobile": clean(row.get("mobile")),
				"0_30": 0.0,
				"31_60": 0.0,
				"61_90": 0.0,
				"90_plus": 0.0,
				"overdue": 0.0,
				"invoices": [],
			},
		)
		if not slot["mobile"]:
			slot["mobile"] = clean(row.get("mobile"))
		due = as_date(row.get("due"))
		days = (today - due).days if due else 0
		if days <= 30:
			key = "0_30"
		elif days <= 60:
			key = "31_60"
		elif days <= 90:
			key = "61_90"
		else:
			key = "90_plus"
		slot[key] = round(slot[key] + outstanding, 2)
		if days > 0:
			slot["overdue"] = round(slot["overdue"] + outstanding, 2)
			slot["invoices"].append({"name": clean(row.get("name")), "amount": outstanding, "days": days})
	found = list(grouped.values())
	found.sort(key=lambda row: (-row["overdue"], row["party"].casefold()))
	return found


def bill_profit(rows) -> list:
	found = []
	for row in rows or []:
		revenue = money(row.get("revenue"))
		cost = money(row.get("cost"))
		profit = round(revenue - cost, 2)
		margin = round(profit / revenue * 100, 1) if revenue else None
		found.append(
			{
				"name": clean(row.get("name")),
				"party": clean(row.get("party")),
				"revenue": revenue,
				"cost": cost,
				"profit": profit,
				"margin": margin,
				"low": margin is not None and margin < 5,
			}
		)
	found.sort(key=lambda row: (row["low"], row["margin"] if row["margin"] is not None else 999))
	return found


def stock_health(bins, batches, today) -> dict:
	today = as_date(today) or date.today()
	limit = today + timedelta(days=60)
	expiring = 0
	for batch in batches or []:
		expiry = as_date(batch.get("expiry_date"))
		if expiry and today <= expiry <= limit and money(batch.get("qty")) > 0:
			expiring += 1
	low = 0
	for row in bins or []:
		level = row.get("reorder_level")
		if level in (None, ""):
			continue
		if money(row.get("qty")) < money(level):
			low += 1
	return {
		"stock_value": round(sum(money(row.get("stock_value")) for row in bins or []), 2),
		"low_stock": low,
		"expiring": expiring,
	}


def gst_exports() -> list:
	return [
		{"label": "GSTR-1", "report": "GSTR-1"},
		{"label": "GSTR-3B", "report": "GSTR-3B"},
		{"label": "Sales Register", "report": "Sales Register"},
		{"label": "Purchase Register", "report": "Purchase Register"},
	]


def match_party(name, parties) -> str:
	folded = clean(name).casefold()
	if not folded:
		return ""
	for row in parties or []:
		for key in ("name", "party_name", "customer_name", "supplier_name"):
			if clean(row.get(key)).casefold() == folded:
				return clean(row.get("name"))
	return ""


def match_item(line, items) -> str:
	line = line or {}
	code = clean(line.get("item_code") or line.get("code")).casefold()
	hsn = clean(line.get("hsn"))
	name = clean(line.get("item") or line.get("item_name") or line.get("name")).casefold()
	for row in items or []:
		item_code = clean(row.get("item_code"))
		if code and item_code.casefold() == code:
			return item_code
		if hsn and clean(row.get("gst_hsn_code")) == hsn and name and name == clean(row.get("item_name")).casefold():
			return item_code
		if name and clean(row.get("item_name")).casefold() == name:
			return item_code
	return ""


_INVOICE_NO = re.compile(
	r"(?:invoice|bill|inv)\.?\s*(?:no|number|#)\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,30})",
	re.I,
)
_DATE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b")
_TOTAL = re.compile(r"(?:grand\s*total|invoice\s*total|net\s*amount|amount\s*payable)\s*[:\-]?\s*₹?\s*([0-9][0-9,]*\.?\d*)", re.I)
_PARTY = re.compile(r"(?:bill\s*to|party|supplier|customer|sold\s*to)\s*[:\-]\s*(.+)", re.I)
_LINE = re.compile(r"^(.{3,60}?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s*$")


def parse_bill_text(text) -> dict:
	"""Structured fields from bill text. Empty text is an editable blank, not an error."""
	raw = str(text or "").replace("\r", "\n")
	party = ""
	party_match = _PARTY.search(raw)
	if party_match:
		party = clean(party_match.group(1))[:140]
	number = ""
	number_match = _INVOICE_NO.search(raw)
	if number_match:
		number = clean(number_match.group(1))[:40]
	bill_date = ""
	date_match = _DATE.search(raw)
	if date_match:
		bill_date = _normalise_date(date_match.group(1))
	total = 0.0
	total_match = _TOTAL.search(raw)
	if total_match:
		total = money(total_match.group(1).replace(",", ""))
	items = []
	for line in raw.split("\n"):
		matched = _LINE.match(clean(line))
		if not matched:
			continue
		items.append(
			{
				"item": clean(matched.group(1))[:140],
				"qty": money(matched.group(2)),
				"rate": money(matched.group(3)),
				"amount": money(matched.group(4)),
			}
		)
	warning = ""
	if not raw.strip():
		warning = "No text could be read from this file. Type the lines, then create a draft."
	elif not items and not party and not number:
		warning = "The file had text, but no invoice lines were recognised. Edit the preview before creating a draft."
	return {
		"party": party,
		"invoice_no": number,
		"date": bill_date,
		"items": items,
		"grand_total": total or round(sum(row["amount"] for row in items), 2),
		"warning": warning,
		"source": "parser",
	}


def _normalise_date(value) -> str:
	text = clean(value).replace("/", "-")
	for fmt in ("%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d"):
		try:
			return datetime.strptime(text, fmt).date().isoformat()
		except ValueError:
			continue
	return ""


def van_transfer(company, division, holder, bank, amount, day, reference) -> dict:
	"""The Cash Transfer Vans 360 already reads. It does not post the general ledger by itself."""
	return {
		"doctype": "Cash Transfer",
		"company": clean(company),
		"division": clean(division),
		"from_holder": clean(holder),
		"to_bank": clean(bank),
		"to_holder": "",
		"amount": money(amount),
		"posting_date": str(day or "")[:10],
		"reference": clean(reference)[:140],
	}
