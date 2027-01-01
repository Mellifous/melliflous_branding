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


def readable_party_rows(rows, readable_names) -> list:
	"""Drop parties the user cannot open. The list SQL does not apply that check."""
	allowed = {clean(name) for name in readable_names or [] if clean(name)}
	return [row for row in rows or [] if clean((row or {}).get("name")) in allowed]


def allowed_company(requested, allowed, sees_all=False) -> str:
	name = clean(requested)
	if not name:
		return ""
	if sees_all:
		return name
	permitted = {clean(row) for row in allowed or [] if clean(row)}
	return name if name in permitted else ""


def effective_total(rounded_total=None, grand_total=None) -> float:
	"""The rupee the books show. A positive rounded total wins; otherwise the grand total."""
	rounded = money(rounded_total)
	if rounded > 0:
		return rounded
	return money(grand_total)


def amount_sql_is_usable(amount_field, columns) -> bool:
	"""A bare column has to exist. An SQL expression is not a column name.

	Command Home passed `case when ifnull(rounded_total, 0) > 0 ...` into
	has_column. That check failed, the day map came back empty, and every
	period drew Primary as ₹0 while Smart Reports ran the same expression.
	"""
	text = str(amount_field or "").strip()
	if not text or text == "0":
		return False
	bare = text.strip("`")
	if bare.isidentifier():
		return bare in set(columns or [])
	return True


def chart_day(value) -> str:
	"""YYYY-MM-DD. A date, a datetime, and '2026-12-08 00:00:00' share one bucket."""
	if value is None or value == "":
		return ""
	if isinstance(value, datetime):
		return value.date().isoformat()
	if isinstance(value, date):
		return value.isoformat()
	text = str(value).strip()
	if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
		return text[:10]
	return ""


def effective_total_sql(rounded_column, grand_column) -> str:
	"""SQL for effective_total. Columns are already quoted or plain identifiers from this module."""
	if rounded_column:
		return f"case when ifnull({rounded_column}, 0) > 0 then {rounded_column} else ifnull({grand_column}, 0) end"
	return f"ifnull({grand_column}, 0)"


def report_period(period, today) -> dict:
	"""Named windows for Command Home and Smart Reports.

	`7`, `30`, `90` are rolling day counts ending today. This month starts on
	the 1st. Last month is the previous calendar month. All time has no start.
	"""
	today = as_date(today) or date.today()
	key = clean(period).casefold().replace("-", "_").replace(" ", "_")
	aliases = {
		"7": "7_days",
		"7_days": "7_days",
		"7d": "7_days",
		"30": "30_days",
		"30_days": "30_days",
		"30d": "30_days",
		"90": "90_days",
		"90_days": "90_days",
		"90d": "90_days",
		"this_month": "this_month",
		"mtd": "this_month",
		"month": "this_month",
		"last_month": "last_month",
		"all": "all_time",
		"all_time": "all_time",
	}
	kind = aliases.get(key, "this_month")
	if kind == "7_days":
		start, end = today - timedelta(days=6), today
		prev_end = start - timedelta(days=1)
		prev_start = prev_end - timedelta(days=6)
	elif kind == "30_days":
		start, end = today - timedelta(days=29), today
		prev_end = start - timedelta(days=1)
		prev_start = prev_end - timedelta(days=29)
	elif kind == "90_days":
		start, end = today - timedelta(days=89), today
		prev_end = start - timedelta(days=1)
		prev_start = prev_end - timedelta(days=89)
	elif kind == "last_month":
		end = today.replace(day=1) - timedelta(days=1)
		start = end.replace(day=1)
		prev_end = start - timedelta(days=1)
		prev_start = prev_end.replace(day=1)
	elif kind == "all_time":
		start, end = date(2000, 1, 1), today
		prev_start = prev_end = None
	else:
		kind = "this_month"
		start, end = today.replace(day=1), today
		prev_end = start - timedelta(days=1)
		prev_start = prev_end.replace(day=1)
	days = []
	if kind != "all_time":
		cursor = start
		while cursor <= end:
			days.append(cursor.isoformat())
			cursor += timedelta(days=1)
	return {
		"key": kind,
		"start": start.isoformat(),
		"end": end.isoformat(),
		"previous_start": prev_start.isoformat() if prev_start else "",
		"previous_end": prev_end.isoformat() if prev_end else "",
		"days": days,
	}


def sales_chart(days, primary, secondary, invoice_counts=None, previous_total=None, target=None) -> dict:
	"""Two series. primary_total is not primary plus secondary."""
	primary_days = _fold_days(primary)
	secondary_days = _fold_days(secondary)
	counts = invoice_counts or {}
	count_days = _fold_days(counts) if isinstance(counts, dict) else {}
	points = []
	invoice_count = 0
	for day in days or []:
		key = chart_day(day) or str(day)[:10]
		count = int(count_days.get(key) or 0) if isinstance(counts, dict) else 0
		invoice_count += count
		points.append(
			{
				"date": key,
				"primary": money(primary_days.get(key)),
				"secondary": money(secondary_days.get(key)),
				"invoices": count,
			}
		)
	if not isinstance(counts, dict):
		invoice_count = int(counts or 0)
	primary_total = round(sum(row["primary"] for row in points), 2)
	secondary_total = round(sum(row["secondary"] for row in points), 2)
	total = round(primary_total + secondary_total, 2)
	delta = None
	previous = None
	if previous_total is not None:
		previous = money(previous_total)
		delta = round((total - previous) / previous * 100, 1) if previous else (100.0 if total else 0.0)
	goal = money(target) if target not in (None, "") else 0.0
	target_pct = round(primary_total / goal * 100, 1) if goal else None
	return {
		"points": points,
		"primary_total": primary_total,
		"secondary_total": secondary_total,
		"total": total,
		"invoice_count": invoice_count,
		"previous_total": previous,
		"delta_pct": delta,
		"target": goal or None,
		"target_pct": target_pct,
	}


def _fold_days(bucket) -> dict:
	found = {}
	for key, value in (bucket or {}).items():
		day = chart_day(key)
		if not day:
			continue
		found[day] = money(found.get(day, 0) + money(value))
	return found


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
				"docstatus": int(row.get("docstatus") or 0),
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


# A rupee or less left on a submitted bill is treated as paid. Paise dust stays off the panel.
PAID_DUST = 1.0


def record_payment_plan(outstanding, received=0, mode="Cash", fully_paid=False, split_amount=0, split_mode="") -> dict:
	"""What Save Payment may file against a submitted invoice. Nothing is saved.

	Mark as Fully Paid takes the whole balance due. A split is a second Payment
	Entry. The total cannot pass the outstanding amount.
	"""
	due = money(outstanding)
	empty = {"ok": False, "error": "", "legs": [], "received": 0.0, "balance": max(due, 0.0), "outstanding": due}
	if due <= PAID_DUST:
		empty["error"] = "This invoice is already paid."
		return empty
	if flag(fully_paid):
		first, second = due, 0.0
	else:
		first, second = money(received), money(split_amount)
	if first < 0 or second < 0:
		empty["error"] = "Amount cannot be negative."
		return empty
	if first <= 0 and second <= 0:
		empty["error"] = "Enter the amount received."
		return empty
	if second > 0 and not clean(split_mode):
		empty["error"] = "Choose a split mode."
		return empty
	total = round(first + second, 2)
	if total - due > 0.009:
		empty["error"] = "That is more than the balance due."
		return empty
	legs = []
	if first > 0:
		legs.append({"mode": clean(mode) or "Cash", "amount": first})
	if second > 0:
		legs.append({"mode": clean(split_mode), "amount": second})
	return {
		"ok": True,
		"error": "",
		"legs": legs,
		"received": total,
		"balance": round(due - total, 2),
		"outstanding": due,
	}


def hisab_destination(doctype, name="") -> dict:
	"""Where a tap in Hisab 360 should land. A Sales Invoice stays the fast form.

	Customers and suppliers open Parties & Khata. Payments open Cash & Bank.
	Anything without a Hisab page stays on its own form.
	"""
	kind = clean(doctype)
	label = clean(name)
	if kind in {"Customer", "Supplier"}:
		return {"route": ["parties-khata"], "options": {"party": label, "party_type": kind}}
	if kind == "Payment Entry":
		return {"route": ["cash-bank"], "options": {"voucher": label}}
	if kind == "Sales Invoice":
		return {"route": ["Form", "Sales Invoice", label], "options": {"melliflous_fast": 1}}
	if kind:
		return {"route": ["Form", kind, label], "options": {}}
	return {"route": [], "options": {}}


def hisab_report(report) -> dict:
	"""Known books open Smart Reports. A report this desk does not replace stays classic."""
	text = clean(report).casefold()
	if any(word in text for word in ("receivable", "payable", "ageing", "aging")):
		return {"route": ["smart-reports"], "options": {"tab": "ageing"}}
	if "stock" in text:
		return {"route": ["smart-reports"], "options": {"tab": "stock"}}
	if "profit" in text:
		return {"route": ["smart-reports"], "options": {"tab": "profit"}}
	if "general ledger" in text or text == "gl":
		return {"route": ["cash-bank"], "options": {}}
	if text:
		return {"route": ["query-report", clean(report)], "options": {}}
	return {"route": [], "options": {}}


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


def resolve_unit_cost(incoming_rate=0, bin_rate=0, valuation_rate=0, last_purchase_rate=0, price_list_rate=0) -> float:
	"""First positive rate wins: invoice incoming, bin, item valuation, last purchase, buying price list."""
	for value in (incoming_rate, bin_rate, valuation_rate, last_purchase_rate, price_list_rate):
		amount = money(value)
		if amount > 0:
			return amount
	return 0.0


def bill_profit(rows) -> list:
	found = []
	for row in rows or []:
		revenue = money(row.get("revenue"))
		cost = money(row.get("cost"))
		# A zero cost is missing data, not a 100% margin.
		missing = bool(revenue > 0 and cost <= 0)
		if row.get("cost_set") is True:
			missing = False
		elif row.get("cost_set") is False and cost <= 0:
			missing = True
		profit = None if missing else round(revenue - cost, 2)
		margin = None if missing or not revenue else round(profit / revenue * 100, 1)
		found.append(
			{
				"name": clean(row.get("name")),
				"party": clean(row.get("party")),
				"revenue": revenue,
				"cost": None if missing else cost,
				"cost_label": "Cost not set" if missing else "",
				"profit": profit,
				"margin": margin,
				"margin_label": "—" if missing else "",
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


GST_REPORT_CANDIDATES = (
	("GST Sales Register", "GST Sales Register"),
	("GST Purchase Register", "GST Purchase Register"),
	("GSTR-1", "GSTR-1"),
	("GSTR-3B", "GSTR-3B"),
	("GSTR-3B Details", "GSTR-3B Details"),
	("GST Itemised Sales Register", "GST Itemised Sales Register"),
	("HSN-wise-summary of outward supplies", "HSN-wise-summary of outward supplies"),
	("Sales Register", "Sales Register"),
	("Purchase Register", "Purchase Register"),
)


def gst_exports(existing=None) -> list:
	"""Only reports that exist on this site. Missing names are not links."""
	have = {clean(name) for name in existing or [] if clean(name)}
	return [{"label": label, "report": report} for label, report in GST_REPORT_CANDIDATES if report in have]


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


def skipped_tile(doctype, reason="no read permission") -> dict:
	"""A tile the home page omits. Nothing is raised."""
	return {"doctype": clean(doctype), "skipped": True, "reason": reason or "no read permission"}


def _note_tile_failure(tile_name) -> None:
	"""Error Log for a tile that failed to load. A broken logger still leaves the skip."""
	try:
		import frappe

		frappe.log_error(
			title=f"Hisab home tile failed: {tile_name}",
			message=frappe.get_traceback(),
		)
	except Exception:
		return


def tile_or_skip(doctype, can_read, load) -> dict:
	"""Run one tile. No permission stays quiet. Any other failure is logged, then skipped."""
	kind = clean(doctype)
	if kind and not can_read(kind):
		return skipped_tile(kind)
	try:
		value = load()
	except Exception as exc:
		if exc.__class__.__name__ == "PermissionError":
			return skipped_tile(kind)
		_note_tile_failure(kind)
		return skipped_tile(kind, "could not load")
	return {"doctype": kind, "skipped": False, "value": value}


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
