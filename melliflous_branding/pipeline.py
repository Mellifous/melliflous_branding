# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Dispatch pipeline for Distributor 360. No Frappe import.

The stage is read from the selling and stock documents. Nothing here stores a
stage, and nothing here submits a document.
"""

from __future__ import annotations

from datetime import date, timedelta

from melliflous_branding.distributors import secondary_from_lines
from melliflous_branding.targets import as_date, clean_text, month_bounds

STUCK_ORDER_DAYS = 3
STUCK_INVOICE_DAYS = 2
LOOKBACK_DAYS = 180

STAGES = (
	{"key": "none", "label": "No activity yet", "colour": "slate", "hex": "#94a3b8", "tint": "#f8fafc"},
	{"key": "quotation", "label": "Quotations", "colour": "slate", "hex": "#64748b", "tint": "#f1f5f9"},
	{"key": "sales_order", "label": "Sales Order", "colour": "blue", "hex": "#2563eb", "tint": "#eff6ff"},
	{"key": "invoiced", "label": "Invoiced", "colour": "indigo", "hex": "#4f46e5", "tint": "#eef2ff"},
	{"key": "goods_ready", "label": "Goods Ready", "colour": "amber", "hex": "#d97706", "tint": "#fffbeb"},
	{"key": "dispatched", "label": "Dispatched", "colour": "teal", "hex": "#0f766e", "tint": "#f0fdfa"},
	{"key": "payment", "label": "Payments", "colour": "green", "hex": "#15803d", "tint": "#f0fdf4"},
)
STAGE_KEYS = tuple(row["key"] for row in STAGES)
STAGE_BY_KEY = {row["key"]: row for row in STAGES}
STAGE_LIST_DOCTYPE = {
	"none": "Customer",
	"quotation": "Quotation",
	"sales_order": "Sales Order",
	"invoiced": "Sales Invoice",
	"goods_ready": "Sales Order",
	"dispatched": "Delivery Note",
	"payment": "Sales Invoice",
}

PAYMENT_COLOURS = {
	"paid": {"colour": "green", "hex": "#15803d", "tint": "#f0fdf4"},
	"part_paid": {"colour": "light-green", "hex": "#16a34a", "tint": "#dcfce7"},
	"overdue": {"colour": "overdue", "hex": "#dc2626", "tint": "#fef2f2"},
}

WATCHED_DOCTYPES = (
	"Quotation",
	"Sales Order",
	"Sales Invoice",
	"Delivery Note",
	"Payment Entry",
	"Pick List",
)

CLOSED_QUOTATION = frozenset({"lost", "ordered", "expired", "cancelled"})
SKIPPED_ORDER = frozenset({"closed", "cancelled"})

DISPATCH_FIELD_DEFS = (
	{
		"fieldname": "custom_dispatch_section",
		"label": "Dispatch",
		"fieldtype": "Section Break",
		"insert_after": "customer_name",
		"collapsible": 1,
	},
	{
		"fieldname": "custom_goods_ready",
		"label": "Goods Ready",
		"fieldtype": "Check",
		"insert_after": "custom_dispatch_section",
		"description": "Tick when the goods are packed. Saving this does not submit the delivery note.",
	},
	{
		"fieldname": "custom_dispatch_date",
		"label": "Dispatch Date",
		"fieldtype": "Date",
		"insert_after": "custom_goods_ready",
	},
	{
		"fieldname": "custom_dispatch_time",
		"label": "Dispatch Time",
		"fieldtype": "Time",
		"insert_after": "custom_dispatch_date",
	},
	{
		"fieldname": "custom_vehicle_no",
		"label": "Vehicle No",
		"fieldtype": "Data",
		"insert_after": "custom_dispatch_time",
	},
	{
		"fieldname": "custom_column_dispatch",
		"fieldtype": "Column Break",
		"insert_after": "custom_vehicle_no",
	},
	{
		"fieldname": "custom_transporter",
		"label": "Transporter",
		"fieldtype": "Data",
		"insert_after": "custom_column_dispatch",
	},
	{
		"fieldname": "custom_driver_name",
		"label": "Driver Name",
		"fieldtype": "Data",
		"insert_after": "custom_transporter",
	},
	{
		"fieldname": "custom_driver_phone",
		"label": "Driver Phone",
		"fieldtype": "Data",
		"insert_after": "custom_driver_name",
		"description": "Driver mobile number.",
	},
	{
		"fieldname": "custom_lr_no",
		"label": "LR No",
		"fieldtype": "Data",
		"insert_after": "custom_driver_phone",
	},
	{
		"fieldname": "custom_eway_bill_no",
		"label": "e-Way Bill No",
		"fieldtype": "Data",
		"insert_after": "custom_lr_no",
		"description": "The e-way bill number written on this dispatch. Nothing here generates one.",
	},
	{
		"fieldname": "custom_no_of_boxes",
		"label": "No. of Boxes",
		"fieldtype": "Int",
		"insert_after": "custom_eway_bill_no",
	},
	{
		"fieldname": "custom_weight",
		"label": "Weight (kg)",
		"fieldtype": "Float",
		"insert_after": "custom_no_of_boxes",
	},
	{
		"fieldname": "custom_loaded_vehicle_photo",
		"label": "Loaded Vehicle Photo",
		"fieldtype": "Attach Image",
		"insert_after": "custom_weight",
	},
	{
		"fieldname": "custom_dispatch_remarks",
		"label": "Dispatch Remarks",
		"fieldtype": "Small Text",
		"insert_after": "custom_loaded_vehicle_photo",
	},
)

GOODS_READY_FIELD = {
	"fieldname": "custom_goods_ready",
	"label": "Goods Ready",
	"fieldtype": "Check",
	"insert_after": "delivery_date",
	"description": "Tick when the goods are packed and waiting to go. This does not submit the order.",
}

DETAIL_TO_FIELD = {
	"dispatch_date": "custom_dispatch_date",
	"dispatch_time": "custom_dispatch_time",
	"vehicle_no": "custom_vehicle_no",
	"transporter": "custom_transporter",
	"driver_name": "custom_driver_name",
	"driver_phone": "custom_driver_phone",
	"lr_no": "custom_lr_no",
	"eway_bill_no": "custom_eway_bill_no",
	"no_of_boxes": "custom_no_of_boxes",
	"weight": "custom_weight",
	"loaded_vehicle_photo": "custom_loaded_vehicle_photo",
	"dispatch_remarks": "custom_dispatch_remarks",
}

STAGE_ALIASES = {
	"quotations": "quotation",
	"quotation": "quotation",
	"sales order": "sales_order",
	"sales_order": "sales_order",
	"invoiced": "invoiced",
	"invoice": "invoiced",
	"goods ready": "goods_ready",
	"goods_ready": "goods_ready",
	"dispatched": "dispatched",
	"dispatch": "dispatched",
	"payment": "payment",
	"payments": "payment",
	"none": "none",
	"no activity yet": "none",
}


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def flag(value) -> bool:
	if isinstance(value, bool):
		return value
	text = clean_text(value).casefold()
	return text in {"1", "true", "yes", "y"}


def progress_tone(pct) -> str:
	"""Red under 50%, amber from 50% up to 90%, green from 90%."""
	if pct is None:
		return "neutral"
	number = float(pct)
	if number < 50:
		return "red"
	if number < 90:
		return "amber"
	return "green"


def target_progress(achieved, target) -> dict:
	done = money(achieved)
	if target in (None, "") or money(target) <= 0:
		return {"achieved": done, "target": None, "pct": None, "tone": "neutral"}
	goal = money(target)
	pct = round(done / goal * 100, 1) if goal else None
	return {"achieved": done, "target": goal, "pct": pct, "tone": progress_tone(pct)}


def secondary_achieved_amount(lines, reports=None) -> float:
	"""Item lines first. Header sales only when the lines were left blank."""
	total = sum(slot["amount"] for slot in secondary_from_lines(lines).values())
	if total:
		return round(total, 2)
	sales = 0.0
	for row in reports or []:
		if int(row.get("docstatus") or 0) != 1:
			continue
		if clean_text(row.get("entry_mode")).casefold() == "leave blank":
			continue
		sales += money(row.get("sales"))
	return round(sales, 2)


def secondary_target_amount(reports, daily_targets, days_in_month) -> float | None:
	"""A van-day target when one is saved, otherwise the daily target times the days in the month."""
	saved = 0.0
	for row in reports or []:
		if int(row.get("docstatus") or 0) != 1:
			continue
		saved += money(row.get("target"))
	if saved > 0:
		return round(saved, 2)
	daily = sum(money(value) for value in daily_targets or [])
	days = int(days_in_month or 0)
	if daily > 0 and days > 0:
		return round(daily * days, 2)
	return None


def secondary_figures(lines, reports, daily_targets, days_in_month) -> dict:
	return target_progress(
		secondary_achieved_amount(lines, reports),
		secondary_target_amount(reports, daily_targets, days_in_month),
	)


def stage_meta(key) -> dict:
	return STAGE_BY_KEY.get(key) or STAGE_BY_KEY["quotation"]


def normalize_stage(value) -> str:
	return STAGE_ALIASES.get(clean_text(value).casefold(), "")


def dispatch_caption(when, vehicle) -> str:
	day = as_date(when)
	plate = clean_text(vehicle).upper()
	if not day and not plate:
		return ""
	text = f"Dispatched on {day.strftime('%d-%m-%Y')}" if day else "Dispatched"
	if plate:
		text = f"{text}, {plate}"
	return text


def _days_between(today, start) -> int:
	start = as_date(start)
	today = as_date(today)
	if not start or not today:
		return 0
	return max(0, (today - start).days)


def derive_order(raw, today) -> dict | None:
	"""The current stage of one quotation or order. None when it is cancelled or lost."""
	raw = raw or {}
	today = as_date(today) or date.today()
	kind = clean_text(raw.get("kind")).casefold().replace(" ", "_")
	status = clean_text(raw.get("status")).casefold()
	docstatus = int(raw.get("docstatus") or 0)
	if docstatus == 2 or status == "cancelled":
		return None
	name = clean_text(raw.get("name"))
	if not name:
		return None
	if kind == "quotation":
		if status in CLOSED_QUOTATION:
			return None
		if docstatus > 1:
			return None
		return _present(
			raw,
			today,
			stage="quotation",
			doctype="Quotation",
			stage_since=as_date(raw.get("date")) or today,
			complete=False,
			payment_status="",
		)
	if kind == "sales_order" and docstatus != 1:
		return None
	if status in SKIPPED_ORDER:
		return None
	if kind not in {"sales_order", "invoice"}:
		return None

	billed = flag(raw.get("billed")) or kind == "invoice" or money(raw.get("per_billed")) > 0
	goods_ready = flag(raw.get("goods_ready"))
	dn_status = raw.get("dn_docstatus")
	if dn_status in (None, ""):
		dn_status = 1
	dispatched = flag(raw.get("dispatched")) and int(dn_status) == 1
	outstanding = money(raw.get("outstanding"))
	paid = money(raw.get("paid"))
	if billed and outstanding <= 0 and paid <= 0:
		paid = money(raw.get("invoice_amount") or raw.get("amount"))
	due = as_date(raw.get("due_date"))
	overdue = outstanding > 0 and due is not None and due < today
	payment_status = ""
	complete = False
	if dispatched:
		if outstanding <= 0 and billed:
			stage = "payment"
			payment_status = "paid"
			complete = True
		elif outstanding > 0 and paid > 0:
			stage = "payment"
			payment_status = "overdue" if overdue else "part_paid"
		elif overdue:
			stage = "payment"
			payment_status = "overdue"
		else:
			stage = "dispatched"
	elif goods_ready:
		stage = "goods_ready"
	elif billed:
		stage = "invoiced"
	elif kind == "invoice":
		stage = "invoiced"
	else:
		stage = "sales_order"

	if stage == "goods_ready":
		stage_since = as_date(raw.get("goods_ready_on")) or as_date(raw.get("invoice_date")) or as_date(raw.get("date"))
	elif stage == "invoiced":
		stage_since = as_date(raw.get("invoice_date")) or as_date(raw.get("date"))
	elif stage == "dispatched":
		stage_since = as_date(raw.get("dispatch_date")) or as_date(raw.get("date"))
	elif stage == "payment":
		stage_since = due if payment_status == "overdue" and due else as_date(raw.get("dispatch_date")) or as_date(raw.get("date"))
	else:
		stage_since = as_date(raw.get("date"))
	doctype = "Sales Invoice" if kind == "invoice" else "Sales Order"
	return _present(
		raw,
		today,
		stage=stage,
		doctype=doctype,
		stage_since=stage_since or today,
		complete=complete,
		payment_status=payment_status,
		dispatched=dispatched,
		goods_ready=goods_ready,
		billed=billed,
		overdue=overdue,
	)


def _present(raw, today, stage, doctype, stage_since, complete, payment_status, dispatched=False, goods_ready=False, billed=False, overdue=False) -> dict:
	meta = stage_meta(stage)
	days = _days_between(today, stage_since)
	invoice_days = _days_between(today, raw.get("invoice_date") or stage_since)
	stuck = False
	reason = ""
	if stage == "sales_order" and days > STUCK_ORDER_DAYS:
		stuck = True
		reason = f"Sales order not invoiced for {days} days"
	elif stage == "invoiced" and invoice_days > STUCK_INVOICE_DAYS:
		stuck = True
		reason = f"Invoiced and not dispatched for {invoice_days} days"
	elif stage == "goods_ready" and invoice_days > STUCK_INVOICE_DAYS:
		stuck = True
		reason = f"Goods ready and not dispatched for {invoice_days} days"
	elif payment_status == "overdue" or (stage == "payment" and overdue):
		stuck = True
		reason = "Payment overdue"
	pay = PAYMENT_COLOURS.get(payment_status) or {}
	vehicle = clean_text(raw.get("vehicle")).upper()
	dispatch_date = as_date(raw.get("dispatch_date"))
	caption = dispatch_caption(dispatch_date, vehicle) if dispatched else ""
	order_date = as_date(raw.get("date")) or stage_since
	events = _events(raw, doctype, stage, dispatched, goods_ready, billed, payment_status, caption)
	return {
		"kind": "quotation" if doctype == "Quotation" else ("invoice" if doctype == "Sales Invoice" else "sales_order"),
		"name": clean_text(raw.get("name")),
		"doctype": doctype,
		"customer": clean_text(raw.get("customer")),
		"date": order_date,
		"amount": money(raw.get("amount")),
		"stage": stage,
		"stage_label": meta["label"],
		"colour": pay.get("colour") or meta["colour"],
		"hex": pay.get("hex") or meta["hex"],
		"tint": pay.get("tint") or meta["tint"],
		"days": days,
		"stuck": stuck,
		"stuck_reason": reason,
		"payment_status": payment_status,
		"complete": complete,
		"invoice_date": as_date(raw.get("invoice_date")),
		"invoice_name": clean_text(raw.get("invoice_name")),
		"dispatch_date": dispatch_date,
		"vehicle": vehicle,
		"dispatch_text": caption,
		"dn_name": clean_text(raw.get("dn_name")),
		"events": events,
	}


def _events(raw, doctype, stage, dispatched, goods_ready, billed, payment_status, caption) -> list:
	events = []
	name = clean_text(raw.get("name"))
	if doctype == "Quotation":
		events.append(_event("quotation", raw.get("date"), "Quotation", name, name, raw.get("amount"), name))
		return events
	if doctype == "Sales Order":
		events.append(_event("sales_order", raw.get("date"), "Sales Order", name, name, raw.get("amount"), name))
	if billed or doctype == "Sales Invoice":
		invoice_name = clean_text(raw.get("invoice_name")) or (name if doctype == "Sales Invoice" else "")
		if invoice_name:
			events.append(
				_event(
					"invoiced",
					raw.get("invoice_date") or raw.get("date"),
					"Sales Invoice",
					invoice_name,
					invoice_name,
					raw.get("invoice_amount") or raw.get("amount"),
					"Invoiced",
				)
			)
	if goods_ready:
		events.append(
			_event(
				"goods_ready",
				raw.get("goods_ready_on") or raw.get("invoice_date") or raw.get("date"),
				doctype,
				name,
				name,
				raw.get("amount"),
				"Goods ready",
			)
		)
	if dispatched:
		dn_name = clean_text(raw.get("dn_name")) or name
		events.append(
			_event(
				"dispatched",
				raw.get("dispatch_date"),
				"Delivery Note",
				dn_name,
				dn_name,
				raw.get("amount"),
				caption or "Dispatched",
			)
		)
	if stage == "payment":
		label = {"paid": "Paid", "part_paid": "Part paid", "overdue": "Overdue"}.get(payment_status, "Payment")
		events.append(
			_event(
				"payment",
				raw.get("dispatch_date") or raw.get("due_date") or raw.get("date"),
				"Sales Invoice",
				clean_text(raw.get("invoice_name")) or name,
				clean_text(raw.get("invoice_name")) or name,
				raw.get("outstanding"),
				label,
			)
		)
	return events


def _event(stage, when, doctype, name, title, amount, text) -> dict:
	meta = stage_meta(stage)
	return {
		"stage": stage,
		"colour": meta["colour"],
		"hex": meta["hex"],
		"date": as_date(when),
		"doctype": doctype,
		"name": clean_text(name),
		"title": clean_text(title) or meta["label"],
		"text": clean_text(text),
		"amount": money(amount),
	}


def _counted_document(order) -> dict:
	"""The document this column counted. The header list uses this name, not a date window."""
	stage = clean_text(order.get("stage"))
	for event in reversed(order.get("events") or []):
		if clean_text(event.get("stage")) == stage and clean_text(event.get("name")) and clean_text(event.get("doctype")):
			return {"doctype": event["doctype"], "name": event["name"]}
	return {"doctype": clean_text(order.get("doctype")), "name": clean_text(order.get("name"))}


def column_list(documents, doctype="") -> dict:
	"""Desk list filters for exactly the documents a column placed.

	A month date range is not used. An open quotation from before the month
	stays in the list, because the column still counts it. An empty column
	opens that same document type with no rows.
	"""
	fallback = clean_text(doctype) or "Customer"
	rows = []
	seen = set()
	for doc in documents or []:
		kind = clean_text((doc or {}).get("doctype"))
		name = clean_text((doc or {}).get("name"))
		if not kind or not name or (kind, name) in seen:
			continue
		seen.add((kind, name))
		rows.append({"doctype": kind, "name": name})
	if not rows:
		return {"doctype": fallback, "filters": {"name": ["in", ["__none__"]]}}
	doctype = rows[0]["doctype"]
	names = [row["name"] for row in rows if row["doctype"] == doctype]
	listed = {"doctype": doctype, "filters": {"name": ["in", names]}}
	others = [row["doctype"] for row in rows if row["doctype"] != doctype]
	if others:
		groups = []
		for kind in dict.fromkeys(row["doctype"] for row in rows):
			groups.append({"doctype": kind, "filters": {"name": ["in", [row["name"] for row in rows if row["doctype"] == kind]]}})
		listed["groups"] = groups
	return listed


def _in_month(order, start, end, today) -> bool:
	anchors = (order.get("date"), order.get("invoice_date"), order.get("dispatch_date"))
	if any(day and start <= day <= end for day in anchors):
		return True
	return bool(start <= today <= end and not order.get("complete"))


def _iso(value) -> str:
	day = as_date(value)
	return day.isoformat() if day else ""


def _public_order(order) -> dict:
	return {
		"name": order["name"],
		"doctype": order["doctype"],
		"stage": order["stage"],
		"stage_label": order["stage_label"],
		"colour": order["colour"],
		"hex": order["hex"],
		"tint": order["tint"],
		"date": _iso(order.get("date")),
		"amount": order["amount"],
		"days": order["days"],
		"stuck": order["stuck"],
		"stuck_reason": order["stuck_reason"],
		"payment_status": order["payment_status"],
		"dispatch_text": order["dispatch_text"],
		"complete": order["complete"],
	}


def _quiet_card(distributor) -> dict:
	"""A distributor with no order in the selected month still has a card."""
	primary = target_progress(distributor.get("primary_achieved"), distributor.get("primary_target"))
	secondary = target_progress(distributor.get("secondary_achieved"), distributor.get("secondary_target"))
	return {
		"customer": clean_text(distributor.get("customer")),
		"customer_name": clean_text(distributor.get("customer_name")) or clean_text(distributor.get("customer")),
		"territory": clean_text(distributor.get("territory")),
		"company": clean_text(distributor.get("company")),
		"stage": "none",
		"stage_label": "No activity yet",
		"colour": "slate",
		"hex": "#94a3b8",
		"tint": "#f8fafc",
		"order_no": "",
		"order_doctype": "",
		"amount": 0,
		"days": 0,
		"stuck": False,
		"stuck_reason": "",
		"payment_status": "",
		"dispatch_text": "",
		"primary": primary,
		"secondary": secondary,
		"orders": [],
	}


def _card(distributor, latest, orders) -> dict:
	primary = target_progress(distributor.get("primary_achieved"), distributor.get("primary_target"))
	secondary = target_progress(distributor.get("secondary_achieved"), distributor.get("secondary_target"))
	nested = [_public_order(order) for order in sorted(orders, key=lambda row: (row.get("date") or date.min, row["name"]), reverse=True)]
	return {
		"customer": clean_text(distributor.get("customer")),
		"customer_name": clean_text(distributor.get("customer_name")) or clean_text(distributor.get("customer")),
		"territory": clean_text(distributor.get("territory")),
		"company": clean_text(distributor.get("company")),
		"stage": latest["stage"],
		"stage_label": latest["stage_label"],
		"colour": latest["colour"],
		"hex": latest["hex"],
		"tint": latest["tint"],
		"order_no": latest["name"],
		"order_doctype": latest["doctype"],
		"amount": latest["amount"],
		"days": latest["days"],
		"stuck": latest["stuck"],
		"stuck_reason": latest["stuck_reason"],
		"payment_status": latest["payment_status"],
		"dispatch_text": latest["dispatch_text"],
		"primary": primary,
		"secondary": secondary,
		"orders": nested if len(nested) > 1 else [],
	}


def build_pipeline(distributors, today, month_start, month_end, stage="") -> dict:
	"""One box per distributor, in the column of its latest open order."""
	today = as_date(today) or date.today()
	start = as_date(month_start) or month_bounds(today)[0]
	end = as_date(month_end) or month_bounds(today)[1]
	wanted = normalize_stage(stage)
	columns = {key: [] for key in STAGE_KEYS}
	for distributor in distributors or []:
		derived = []
		for raw in distributor.get("orders") or []:
			order = derive_order(raw, today)
			if not order:
				continue
			if not _in_month(order, start, end, today):
				continue
			derived.append(order)
		if not derived:
			if not wanted or wanted == "none":
				columns["none"].append(
					(
						_quiet_card(distributor),
						{
							"doctype": "Customer",
							"name": clean_text(distributor.get("customer")) or clean_text(distributor.get("customer_name")),
						},
					)
				)
			continue
		open_orders = [order for order in derived if not order["complete"]]
		pool = open_orders or derived
		latest = max(pool, key=lambda order: (order.get("date") or date.min, order["name"]))
		if wanted and latest["stage"] != wanted:
			continue
		columns[latest["stage"]].append((_card(distributor, latest, derived), _counted_document(latest)))
	stages = []
	for meta in STAGES:
		entries = columns[meta["key"]]
		entries.sort(key=lambda entry: (not entry[0]["stuck"], -int(entry[0]["days"]), entry[0]["customer_name"].casefold()))
		cards = [entry[0] for entry in entries]
		stages.append(
			{
				**meta,
				"count": len(cards),
				"total": round(sum(card["amount"] for card in cards), 2),
				"cards": cards,
				"list": column_list([entry[1] for entry in entries], STAGE_LIST_DOCTYPE[meta["key"]]),
			}
		)
	shown = sum(len(columns[key]) for key in STAGE_KEYS)
	return {
		"stages": stages,
		"profile_count": shown,
		"month": start.isoformat(),
		"month_end": end.isoformat(),
		"stage": wanted,
		"legend": [
			{"key": row["key"], "label": row["label"], "colour": row["colour"], "hex": row["hex"]}
			for row in STAGES
		],
		"payment_colours": {
			"part_paid": PAYMENT_COLOURS["part_paid"]["hex"],
			"overdue": PAYMENT_COLOURS["overdue"]["hex"],
			"paid": PAYMENT_COLOURS["paid"]["hex"],
		},
	}


def order_timeline(raw_orders, today) -> list:
	events = []
	for raw in raw_orders or []:
		order = derive_order(raw, today)
		if not order:
			continue
		for event in order["events"]:
			events.append({**event, "date": _iso(event.get("date")), "order_no": order["name"]})
	events.sort(key=lambda row: (row.get("date") or "", row.get("name") or ""), reverse=True)
	return events


def dispatch_sources(raw_orders, today) -> list:
	"""Submitted orders that do not yet have a submitted delivery note."""
	sources = []
	seen = set()
	for raw in raw_orders or []:
		order = derive_order(raw, today)
		if not order or order["doctype"] == "Quotation":
			continue
		if order.get("dn_name") and flag(raw.get("dispatched")):
			continue
		if int(raw.get("docstatus") or 0) != 1:
			continue
		key = (order["doctype"], order["name"])
		if key in seen:
			continue
		seen.add(key)
		sources.append(
			{
				"doctype": order["doctype"],
				"name": order["name"],
				"label": f"{order['name']} · {order['stage_label']}",
				"amount": order["amount"],
				"stage": order["stage"],
			}
		)
	return sources


def clean_dispatch_details(details) -> dict:
	"""Trim dispatch fields. The delivery note stays a draft: docstatus is never set."""
	details = details or {}
	cleaned = {}
	for key, field in DETAIL_TO_FIELD.items():
		raw = details.get(key, details.get(field))
		if raw in (None, ""):
			continue
		if key == "dispatch_date":
			day = as_date(raw)
			if day:
				cleaned[field] = day.isoformat()
			continue
		if key == "dispatch_time":
			text = clean_text(raw)
			if text:
				cleaned[field] = text[:8]
			continue
		if key == "driver_phone":
			text = "".join(ch for ch in str(raw) if ch.isdigit() or ch == "+")
			if text:
				cleaned[field] = text[:16]
			continue
		if key == "no_of_boxes":
			try:
				cleaned[field] = int(float(raw))
			except (TypeError, ValueError):
				continue
			continue
		if key == "weight":
			cleaned[field] = money(raw)
			continue
		if key == "vehicle_no":
			text = clean_text(raw).upper()
			if text:
				cleaned[field] = text[:32]
			continue
		text = clean_text(raw) if key != "dispatch_remarks" else str(raw or "").strip()
		if text:
			cleaned[field] = text[:140] if key != "dispatch_remarks" else text[:500]
	return cleaned


def delivery_note_draft(source, details, today) -> dict:
	"""A Delivery Note payload with docstatus 0. Callers must not submit it."""
	source = source or {}
	today = as_date(today) or date.today()
	items = []
	source_doctype = clean_text(source.get("doctype"))
	source_name = clean_text(source.get("name"))
	for row in source.get("items") or []:
		item_code = clean_text(row.get("item_code") or row.get("item"))
		if not item_code:
			continue
		against_order = clean_text(row.get("against_sales_order"))
		against_invoice = clean_text(row.get("against_sales_invoice"))
		so_detail = clean_text(row.get("so_detail"))
		si_detail = clean_text(row.get("si_detail"))
		if source_doctype == "Sales Order" and not against_order:
			against_order = source_name
		if source_doctype == "Sales Order" and not so_detail:
			so_detail = clean_text(row.get("name"))
		if source_doctype == "Sales Invoice" and not against_invoice:
			against_invoice = source_name
		if source_doctype == "Sales Invoice" and not si_detail:
			si_detail = clean_text(row.get("name"))
		items.append(
			{
				"item_code": item_code,
				"item_name": clean_text(row.get("item_name")) or item_code,
				"qty": money(row.get("qty")),
				"rate": money(row.get("rate")),
				"warehouse": clean_text(row.get("warehouse")),
				"against_sales_order": against_order,
				"against_sales_invoice": against_invoice,
				"so_detail": so_detail,
				"si_detail": si_detail,
				"uom": clean_text(row.get("uom")) or clean_text(row.get("stock_uom")),
			}
		)
	posted = as_date((details or {}).get("dispatch_date") or (details or {}).get("custom_dispatch_date")) or today
	payload = {
		"doctype": "Delivery Note",
		"docstatus": 0,
		"customer": clean_text(source.get("customer")),
		"company": clean_text(source.get("company")),
		"posting_date": posted.isoformat(),
		"items": items,
	}
	payload.update(clean_dispatch_details(details))
	payload["docstatus"] = 0
	return payload


def apply_dispatch_cleaning(doc) -> dict:
	"""Fields to tidy on a Delivery Note. An empty result means leave the document alone."""
	if clean_text((doc or {}).get("doctype")) != "Delivery Note":
		return {}
	return clean_dispatch_details(doc)


def lookback_start(month_start, today=None) -> date:
	start = as_date(month_start) or date.today()
	return start - timedelta(days=LOOKBACK_DAYS)
