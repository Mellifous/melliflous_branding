# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Dispatch pipeline for Distributor 360. No Frappe import.

The stage is read from the selling and stock documents. Nothing here stores a
stage, and nothing here submits a document.
"""

from __future__ import annotations

from datetime import date, timedelta

from melliflous_branding.desk_ux import effective_total
from melliflous_branding.distributors import secondary_from_lines
from melliflous_branding.targets import as_date, clean_text, month_bounds

STUCK_ORDER_DAYS = 3
# A bill is not "stuck" the day after it is raised. Two days flagged every
# invoiced distributor who had not typed a delivery note, including paid ones.
STUCK_INVOICE_DAYS = 7
LOOKBACK_DAYS = 180
STAGE_FLOW = ("quotation", "sales_order", "goods_ready", "invoiced", "dispatched", "payment")

STAGES = (
	{"key": "none", "label": "No activity yet", "colour": "slate", "hex": "#94a3b8", "tint": "#f8fafc"},
	{"key": "quotation", "label": "Quotations", "colour": "slate", "hex": "#64748b", "tint": "#f1f5f9"},
	{"key": "sales_order", "label": "Sales Order", "colour": "blue", "hex": "#2563eb", "tint": "#eff6ff"},
	{"key": "goods_ready", "label": "Goods Ready", "colour": "amber", "hex": "#d97706", "tint": "#fffbeb"},
	{"key": "invoiced", "label": "Invoiced", "colour": "indigo", "hex": "#4f46e5", "tint": "#eef2ff"},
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

GOODS_READY_DATE_FIELD = {
	"fieldname": "custom_goods_ready_date",
	"label": "Goods Ready Date",
	"fieldtype": "Date",
	"insert_after": "custom_goods_ready",
	"allow_on_submit": 1,
	"description": "The day the goods were ready. This does not submit the order.",
}

GOODS_READY_SCHEDULED_FIELD = {
	"fieldname": "custom_goods_ready_scheduled_date",
	"label": "Goods Ready Scheduled",
	"fieldtype": "Date",
	"insert_after": "custom_goods_ready_date",
	"allow_on_submit": 1,
	"description": "A future day the goods are planned to be ready. The card stays in process until that day.",
}

ORDER_TRACK_FIELDS = (
	GOODS_READY_DATE_FIELD,
	GOODS_READY_SCHEDULED_FIELD,
	{
		"fieldname": "custom_dispatch_date",
		"label": "Dispatch Date",
		"fieldtype": "Date",
		"insert_after": "custom_goods_ready_scheduled_date",
		"allow_on_submit": 1,
	},
	{
		"fieldname": "custom_eway_bill_no",
		"label": "e-Way Bill No",
		"fieldtype": "Data",
		"insert_after": "custom_dispatch_date",
		"allow_on_submit": 1,
	},
	{
		"fieldname": "custom_vehicle_no",
		"label": "Vehicle No",
		"fieldtype": "Data",
		"insert_after": "custom_eway_bill_no",
		"allow_on_submit": 1,
	},
)

GOODS_READY_FIELD = {
	"fieldname": "custom_goods_ready",
	"label": "Goods Ready",
	"fieldtype": "Check",
	"insert_after": "delivery_date",
	"allow_on_submit": 1,
	"description": "Tick when the goods are packed and waiting to go. This does not submit the order.",
}

PIPELINE_STAGE_FIELD = {
	"fieldname": "custom_pipeline_stage",
	"label": "Pipeline Stage",
	"fieldtype": "Select",
	"options": "\nquotation\nsales_order\ngoods_ready\ninvoiced\ndispatched\npayment\narchived",
	"allow_on_submit": 1,
	"hidden": 1,
	"read_only": 1,
	"no_copy": 1,
}

PIPELINE_STAGE_ON_FIELD = {
	"fieldname": "custom_pipeline_stage_on",
	"label": "Pipeline Stage On",
	"fieldtype": "Date",
	"allow_on_submit": 1,
	"hidden": 1,
	"read_only": 1,
	"no_copy": 1,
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
	"archived": "archived",
	"settled": "archived",
}


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


SETTLED_WITHIN = 1.0


def settlement_figures(outstanding, rounded_total=None, grand_total=None, amount=None, payments=None, credit_notes=None) -> dict:
	"""Collected is payments plus credit notes. Pending is outstanding_amount.

	An outstanding within ₹1 of the effective total is unpaid, not a rounding
	sliver dressed up as a collection. Outstanding within ₹1 of zero is settled.
	"""
	total = effective_total(rounded_total, grand_total if money(grand_total) else amount)
	pending = money(outstanding)
	credits = money(credit_notes) if credit_notes is not None else None
	paid = money(payments) if payments is not None else None
	unpaid = bool(total > 0 and pending >= total - SETTLED_WITHIN)
	if paid is None and credits is None:
		# No payment rows were supplied. Do not treat grand-minus-outstanding as cash received.
		collected = 0.0
		credits = 0.0
		paid = 0.0
	else:
		collected = round((paid or 0) + (credits or 0), 2)
		if unpaid and collected <= SETTLED_WITHIN:
			collected = 0.0
	settled = pending <= SETTLED_WITHIN and not unpaid
	percent = 0
	if settled and (total > 0 or collected > 0):
		percent = 100
	elif total > 0:
		percent = int(round(min(100.0, collected / total * 100)))
	elif collected + pending > 0:
		percent = int(round(min(100.0, collected / (collected + pending) * 100)))
	return {
		"effective_total": total,
		"collected": collected,
		"pending": pending,
		"paid": paid or 0.0,
		"credit_notes": credits or 0.0,
		"percent": percent,
		"settled": settled,
		"unpaid": unpaid,
	}


def primary_from_documents(rows) -> float:
	"""Submitted Sales Invoices only. Drafts and quotations never count."""
	total = 0.0
	for row in rows or []:
		kind = clean_text((row or {}).get("doctype") or (row or {}).get("kind")).casefold().replace(" ", "_")
		if kind in {"quotation", "quote"}:
			continue
		if kind not in {"sales_invoice", "invoice"}:
			continue
		if int((row or {}).get("docstatus") or 0) != 1:
			continue
		total += effective_total(
			(row or {}).get("rounded_total"),
			(row or {}).get("grand_total") or (row or {}).get("grand") or (row or {}).get("amount"),
		)
	return money(total)


def build_invoice_payment_details(invoice, payments, credit_notes) -> dict:
	"""Modal payload: effective total, what was collected, and the vouchers behind it."""
	from melliflous_branding.payment_history import payment_mode_and_reference

	invoice = invoice or {}
	pay_rows = []
	paid = 0.0
	for row in payments or []:
		amount = money((row or {}).get("allocated") or (row or {}).get("allocated_amount") or (row or {}).get("amount"))
		paid += amount
		shown = payment_mode_and_reference(row)
		pay_rows.append(
			{
				"voucher": clean_text((row or {}).get("name") or (row or {}).get("voucher")),
				"date": str((row or {}).get("posting_date") or (row or {}).get("date") or "")[:10],
				"mode": shown["mode"],
				"reference": shown["reference"],
				"allocated": amount,
			}
		)
	credit_rows = []
	credits = 0.0
	for row in credit_notes or []:
		amount = effective_total((row or {}).get("rounded_total"), (row or {}).get("grand_total") or (row or {}).get("amount"))
		credits += amount
		credit_rows.append(
			{
				"voucher": clean_text((row or {}).get("name") or (row or {}).get("voucher")),
				"date": str((row or {}).get("posting_date") or (row or {}).get("date") or "")[:10],
				"amount": amount,
			}
		)
	figures = settlement_figures(
		invoice.get("outstanding_amount") if "outstanding_amount" in invoice or invoice.get("outstanding") is None else invoice.get("outstanding"),
		invoice.get("rounded_total"),
		invoice.get("grand_total") or invoice.get("grand"),
		invoice.get("amount"),
		paid,
		credits,
	)
	if figures["settled"] and figures["collected"] <= 0 and figures["effective_total"] > 0:
		figures = dict(figures)
		figures["collected"] = figures["effective_total"]
		figures["percent"] = 100
	return {
		"invoice": clean_text(invoice.get("name")),
		"customer": clean_text(invoice.get("customer_name") or invoice.get("customer")),
		"customer_id": clean_text(invoice.get("customer")),
		"company": clean_text(invoice.get("company")),
		"invoice_date": str(invoice.get("posting_date") or invoice.get("invoice_date") or "")[:10],
		"due_date": str(invoice.get("due_date") or "")[:10],
		"effective_total": figures["effective_total"],
		"net": money(invoice.get("net_total") or invoice.get("base_net_total")),
		"collected": figures["collected"],
		"credit_notes_total": credits,
		"pending": figures["pending"],
		"percent": figures["percent"],
		"settled": figures["settled"],
		"payments": pay_rows,
		"credit_notes": credit_rows,
	}


def payment_exit_error(stage, target, outstanding) -> str:
	"""Block leaving Payments while more than ₹1 is still outstanding."""
	if normalize_stage(stage) != "payment":
		return ""
	pending = money(outstanding)
	if pending <= SETTLED_WITHIN:
		return ""
	raw = clean_text(target).casefold()
	if raw in {"", "next", "payment", "payments"}:
		return ""
	wanted = normalize_stage(target)
	if raw != "clear" and wanted == "payment":
		return ""
	shown = f"₹{pending:,.2f}"
	return f"{shown} is still pending. Clear it with a Payment Entry or a Credit Note before leaving Payments."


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
	if normalize_stage(raw.get("pipeline_stage")) == "archived":
		return None
	if kind == "quotation":
		if status in CLOSED_QUOTATION:
			return None
		if docstatus > 1:
			return None
		stage = "quotation"
		override = normalize_stage(raw.get("pipeline_stage"))
		if override and override != "none":
			stage = override
		since = as_date(raw.get("pipeline_stage_on")) if override and override != "none" else None
		return _present(
			raw,
			today,
			stage=stage,
			doctype="Quotation",
			stage_since=since or as_date(raw.get("date")) or today,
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
	bill_total = effective_total(
		raw.get("rounded_total"),
		raw.get("grand") or raw.get("invoice_amount") or raw.get("amount"),
	)
	paid_hint = raw.get("payments")
	if paid_hint is None and raw.get("paid") not in (None, ""):
		paid_hint = raw.get("paid")
	figures = settlement_figures(
		raw.get("outstanding"),
		raw.get("rounded_total"),
		raw.get("grand") or raw.get("invoice_amount"),
		raw.get("amount"),
		paid_hint,
		raw.get("credit_notes"),
	)
	outstanding = figures["pending"]
	paid = 0.0 if figures["unpaid"] else figures["collected"]
	if billed and figures["settled"] and paid <= 0:
		paid = bill_total
		figures["collected"] = bill_total
		figures["percent"] = 100 if bill_total else figures["percent"]
	due = as_date(raw.get("due_date"))
	overdue = outstanding > SETTLED_WITHIN and due is not None and due < today
	payment_status = ""
	complete = False
	# Money received moves the order on, even when nobody has saved a delivery note.
	# That missing note was marking paid distributors such as Anil Traders as stuck.
	# Outstanding within ₹1 of the rounded bill is still unpaid, not part-paid.
	paid_off = billed and figures["settled"] and not figures["unpaid"]
	part_paid = billed and outstanding > SETTLED_WITHIN and paid > 0 and not figures["unpaid"]
	if paid_off:
		stage = "payment"
		payment_status = "paid"
		complete = True
	elif part_paid:
		stage = "payment"
		payment_status = "overdue" if overdue else "part_paid"
	elif dispatched:
		if overdue:
			stage = "payment"
			payment_status = "overdue"
		else:
			stage = "dispatched"
	elif billed or kind == "invoice":
		stage = "invoiced"
	elif goods_ready:
		stage = "goods_ready"
	else:
		stage = "sales_order"
	override = normalize_stage(raw.get("pipeline_stage"))
	if override and override != "none":
		stage = override
		if stage != "payment":
			complete = False
			payment_status = ""
		elif paid_off:
			payment_status = "paid"
			complete = True
		elif part_paid:
			payment_status = "overdue" if overdue else "part_paid"
			complete = False
		elif overdue:
			payment_status = "overdue"
			complete = False
		else:
			payment_status = ""
			complete = False

	if override and override != "none":
		stage_since = as_date(raw.get("pipeline_stage_on")) or today
	elif stage == "goods_ready":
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
	presented = _present(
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
	presented["amount"] = bill_total or presented["amount"]
	presented["effective_total"] = figures["effective_total"] or presented["amount"]
	presented["net"] = money(raw.get("net") or raw.get("base_net_total") or raw.get("net_total"))
	presented["collected"] = figures["collected"]
	presented["pending"] = figures["pending"]
	presented["percent"] = figures["percent"]
	presented["settled"] = figures["settled"]
	presented["credit_notes"] = figures["credit_notes"]
	if figures["settled"] and payment_status == "paid":
		presented["payment_status"] = "paid"
	return presented


def _present(raw, today, stage, doctype, stage_since, complete, payment_status, dispatched=False, goods_ready=False, billed=False, overdue=False) -> dict:
	meta = stage_meta(stage)
	reset = bool(normalize_stage(raw.get("pipeline_stage")))
	if reset:
		stage_since = as_date(raw.get("pipeline_stage_on")) or stage_since
	days = _days_between(today, stage_since)
	invoice_days = days if reset else _days_between(today, raw.get("invoice_date") or stage_since)
	stuck = False
	reason = ""
	if payment_status == "paid":
		stuck = False
	elif stage == "sales_order" and days > STUCK_ORDER_DAYS:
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
		"goods_ready_date": as_date(raw.get("goods_ready_date")),
		"scheduled_date": as_date(raw.get("scheduled_date")),
		"eway_bill": clean_text(raw.get("eway_bill")),
		"eway_pending": bool(dispatched and not clean_text(raw.get("eway_bill"))),
		"scheduled_overdue": bool(as_date(raw.get("scheduled_date")) and as_date(raw.get("scheduled_date")) < today and not goods_ready),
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
		"effective_total": order.get("effective_total", order.get("amount")),
		"net": order.get("net") or 0,
		"collected": order.get("collected", 0),
		"pending": order.get("pending", 0),
		"percent": order.get("percent", 0),
		"settled": bool(order.get("settled")),
		"credit_notes": order.get("credit_notes") or 0,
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
		"has_profile": bool(distributor.get("has_profile", True)),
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
	stuck_rows = [order for order in orders if order.get("stuck")]
	amount = round(sum(money(order.get("amount")) for order in orders), 2)
	return {
		"customer": clean_text(distributor.get("customer")),
		"customer_name": clean_text(distributor.get("customer_name")) or clean_text(distributor.get("customer")),
		"territory": clean_text(distributor.get("territory")),
		"company": clean_text(distributor.get("company")),
		"has_profile": bool(distributor.get("has_profile", True)),
		"stage": latest["stage"],
		"stage_label": latest["stage_label"],
		"colour": latest["colour"],
		"hex": latest["hex"],
		"tint": latest["tint"],
		"order_no": latest["name"],
		"order_doctype": latest["doctype"],
		"amount": amount,
		"days": latest["days"],
		"stuck": bool(stuck_rows),
		"stuck_reason": stuck_rows[0]["stuck_reason"] if stuck_rows else "",
		"payment_status": latest["payment_status"],
		"dispatch_text": latest["dispatch_text"],
		"primary": primary,
		"secondary": secondary,
		"document_count": len(nested),
		"documents": nested,
		"orders": nested if len(nested) > 1 else [],
	}


def documents_for_order(raw, today) -> list:
	"""Every invoice on an order, plus the order itself when some of it is still unbilled.

	A sales order used to keep only its latest invoice, so three bills became one card.
	"""
	raw = raw or {}
	kind = clean_text(raw.get("kind")).casefold().replace(" ", "_")
	invoices = [row for row in (raw.get("invoices") or []) if clean_text((row or {}).get("name"))]
	if kind != "sales_order" or not invoices:
		order = derive_order(raw, today)
		return [order] if order else []
	docs = []
	covered = 0.0
	for row in invoices:
		covered += money(row.get("amount"))
		shaped = {
			"kind": "invoice",
			"name": row.get("name"),
			"customer": raw.get("customer"),
			"date": row.get("date") or row.get("posting_date") or raw.get("date"),
			"amount": row.get("rounded_total") or row.get("grand") or row.get("amount"),
			"rounded_total": row.get("rounded_total"),
			"grand": row.get("grand"),
			"net": row.get("net"),
			"status": row.get("status") or "",
			"docstatus": row.get("docstatus") or 1,
			"billed": 1,
			"invoice_name": row.get("name"),
			"invoice_date": row.get("date") or row.get("posting_date"),
			"invoice_amount": row.get("amount"),
			"outstanding": row.get("outstanding"),
			"paid": row.get("paid"),
			"due_date": row.get("due_date"),
			"goods_ready": row.get("goods_ready", raw.get("goods_ready")),
			"goods_ready_on": row.get("goods_ready_on") or raw.get("goods_ready_on"),
			"dispatched": row.get("dispatched", raw.get("dispatched")),
			"dn_docstatus": row.get("dn_docstatus", raw.get("dn_docstatus")),
			"dn_name": row.get("dn_name") or raw.get("dn_name"),
			"dispatch_date": row.get("dispatch_date") or raw.get("dispatch_date"),
			"vehicle": row.get("vehicle") or raw.get("vehicle"),
			"pipeline_stage": row.get("pipeline_stage") or "",
			"pipeline_stage_on": row.get("pipeline_stage_on"),
		}
		order = derive_order(shaped, today)
		if order:
			docs.append(order)
	per = money(raw.get("per_billed"))
	status = clean_text(raw.get("status")).casefold()
	fully = per >= 99.9 or status in {"completed", "closed"} or covered + 0.05 >= money(raw.get("amount"))
	remainder = round(money(raw.get("amount")) - covered, 2)
	if not fully and remainder > 0.05:
		left = dict(raw)
		left["invoices"] = []
		left["billed"] = 0
		left["invoice_name"] = ""
		left["invoice_date"] = ""
		left["per_billed"] = 0
		left["outstanding"] = 0
		left["paid"] = 0
		left["amount"] = remainder
		left["dispatched"] = 0
		left["goods_ready"] = 0
		order = derive_order(left, today)
		if order:
			docs.append(order)
	return docs


def next_stage(stage) -> str:
	key = normalize_stage(stage)
	if key not in STAGE_FLOW:
		return ""
	index = STAGE_FLOW.index(key)
	if index + 1 >= len(STAGE_FLOW):
		return "payment"
	return STAGE_FLOW[index + 1]


def eway_defaults(invoice=None, log=None) -> dict:
	"""e-Way bill and vehicle from a sales invoice, then from its e-Waybill log."""
	invoice = invoice or {}
	log = log or {}
	eway = clean_text(
		invoice.get("ewaybill")
		or invoice.get("e_waybill")
		or invoice.get("eway_bill_no")
		or log.get("ewaybill")
		or log.get("e_waybill")
		or log.get("eway_bill_no")
	)
	vehicle = clean_text(invoice.get("vehicle_no") or log.get("vehicle_no") or log.get("vehicle"))
	return {"eway_bill": eway, "vehicle_no": vehicle}


def validate_stage_move(source, target) -> dict:
	"""Refuse a forward move that skips a step or lacks its document. Backward is allowed."""
	source = source or {}
	current = normalize_stage(source.get("stage") or source.get("kind"))
	raw = clean_text(target).casefold()
	if raw == "clear":
		return {"ok": True, "error": "", "offer_invoice": False, "backward": False, "target": current}
	wanted = normalize_stage(target) or next_stage(current)
	if wanted not in STAGE_FLOW:
		return {"ok": False, "error": "Pick a pipeline stage.", "offer_invoice": False, "backward": False, "target": ""}
	current_at = STAGE_FLOW.index(current) if current in STAGE_FLOW else -1
	wanted_at = STAGE_FLOW.index(wanted)
	if current_at >= 0 and wanted_at < current_at:
		return {"ok": True, "error": "", "offer_invoice": False, "backward": True, "target": wanted}
	steps = STAGE_FLOW[current_at + 1 : wanted_at + 1] if current_at >= 0 else (wanted,)
	for step in steps:
		problem = _stage_requirement(step, source, current_at)
		if problem:
			problem["target"] = wanted
			return problem
	return {"ok": True, "error": "", "offer_invoice": False, "backward": False, "target": wanted}


def _stage_requirement(step, source, current_at) -> dict | None:
	ready = flag(source.get("goods_ready")) or bool(clean_text(source.get("goods_ready_date")))
	ready = ready or (current_at >= STAGE_FLOW.index("goods_ready"))
	if step == "goods_ready" and not clean_text(source.get("goods_ready_date")) and not clean_text(source.get("scheduled_date")):
		return {"ok": False, "error": "Enter the goods ready date.", "offer_invoice": False, "backward": False}
	if step == "invoiced":
		if not ready:
			return {"ok": False, "error": "Mark the goods ready before invoicing.", "offer_invoice": False, "backward": False}
		if not flag(source.get("has_submitted_invoice")):
			return {
				"ok": False,
				"error": "A submitted sales invoice has to be linked before this order is invoiced.",
				"offer_invoice": True,
				"backward": False,
			}
	if step == "dispatched" and not clean_text(source.get("dispatch_date")):
		return {"ok": False, "error": "Dispatch date is required.", "offer_invoice": False, "backward": False}
	return None


def persists_before_dialog(plan) -> bool:
	"""A dialog action is not saved until the user confirms it.

	Receive payment only opens a dialog. The Payment Entry is created when that
	dialog is submitted. Opening it, or cancelling it, writes nothing.
	"""
	return (plan or {}).get("action") != "receive_payment"


def stage_transition(source, target, today) -> dict:
	"""What one click writes. The next document stays a draft. Nothing here submits."""
	source = source or {}
	current = normalize_stage(source.get("stage") or source.get("kind"))
	raw_target = clean_text(target).casefold()
	checked = validate_stage_move(source, target)
	if not checked["ok"]:
		raise ValueError(checked["error"])
	blocked = payment_exit_error(current, target, source.get("outstanding"))
	if blocked:
		raise ValueError(blocked)
	archive = False
	if raw_target == "clear":
		wanted = current if current in STAGE_FLOW else "quotation"
		if current == "payment" and money(source.get("outstanding")) <= SETTLED_WITHIN:
			archive = True
	else:
		wanted = normalize_stage(target)
		if not wanted:
			wanted = next_stage(current)
	if wanted not in STAGE_FLOW:
		raise ValueError("Pick a pipeline stage.")
	doctype = clean_text(source.get("doctype"))
	create = ""
	action = ""
	if wanted == "clear":
		create = ""
	elif wanted == "sales_order" and doctype == "Quotation":
		create = "Sales Order"
	elif wanted == "invoiced" and doctype in {"Quotation", "Sales Order"}:
		create = ""
	elif wanted == "dispatched" and doctype in {"Sales Order", "Sales Invoice", "Quotation"}:
		create = "Delivery Note"
	elif wanted == "payment":
		action = "receive_payment"
	day = as_date(today) or date.today()
	if wanted == "goods_ready" and clean_text(source.get("scheduled_date")) and not clean_text(source.get("goods_ready_date")):
		wanted = current if current in STAGE_FLOW else "sales_order"
		create = ""
		fields = {
			"custom_pipeline_stage": wanted,
			"custom_pipeline_stage_on": day.isoformat(),
			"custom_goods_ready_scheduled_date": clean_text(source.get("scheduled_date")),
		}
	else:
		fields = {
			"custom_pipeline_stage": "archived" if archive else wanted,
			"custom_pipeline_stage_on": day.isoformat(),
		}
		if clean_text(source.get("goods_ready_date")):
			fields["custom_goods_ready_date"] = clean_text(source.get("goods_ready_date"))
			fields["custom_goods_ready"] = 1
		if wanted in {"goods_ready", "dispatched"}:
			fields["custom_goods_ready"] = 1
		if clean_text(source.get("dispatch_date")):
			fields["custom_dispatch_date"] = clean_text(source.get("dispatch_date"))
		if clean_text(source.get("eway_bill")):
			fields["custom_eway_bill_no"] = clean_text(source.get("eway_bill"))
		if clean_text(source.get("vehicle_no")):
			fields["custom_vehicle_no"] = clean_text(source.get("vehicle_no"))
	return {
		"source_doctype": doctype,
		"source_name": clean_text(source.get("name")),
		"target": wanted,
		"target_label": stage_meta(wanted)["label"],
		"create": create,
		"action": action,
		"fields": fields,
		"docstatus": 0,
		"customer": clean_text(source.get("customer") or source.get("party_name")),
		"company": clean_text(source.get("company")),
		"outstanding": money(source.get("outstanding")),
		"archived": archive,
		"offer_invoice": False,
		"dates": {
			"goods_ready": clean_text(source.get("goods_ready_date")),
			"scheduled": clean_text(source.get("scheduled_date")),
			"dispatch": clean_text(source.get("dispatch_date")),
			"eway_bill": clean_text(source.get("eway_bill")),
			"vehicle": clean_text(source.get("vehicle_no")),
		},
	}


_PROFILE_KEYS = ("owner", "visit_frequency", "account_manager", "salesman", "last_visit_date")


def board_customers(profiles, selling) -> list:
	"""Customers with a Distributor profile, plus anyone with a live selling document.

	`selling` rows are quotations, sales orders, and sales invoices. A cancelled
	row (docstatus 2) does not add a customer. Customers who only appear on a
	document are marked has_profile False so the board can say "No profile".
	"""
	chosen = []
	seen = set()
	for profile in profiles or []:
		customer = clean_text(profile.get("customer") or profile.get("name"))
		if not customer or customer in seen:
			continue
		seen.add(customer)
		explicit = profile.get("has_profile")
		if explicit in (True, False):
			has_profile = bool(explicit)
		else:
			has_profile = any(key in profile for key in _PROFILE_KEYS)
		chosen.append(
			{
				"customer": customer,
				"customer_name": clean_text(profile.get("customer_name")) or customer,
				"territory": clean_text(profile.get("territory")),
				"company": clean_text(profile.get("company")),
				"has_profile": has_profile,
			}
		)
	extras = {}
	for row in selling or []:
		if int(row.get("docstatus") or 0) == 2:
			continue
		customer = clean_text(row.get("customer"))
		if not customer or customer in seen or customer in extras:
			slot = extras.get(customer)
			if slot is not None:
				_fill_customer(slot, row)
			continue
		slot = {
			"customer": customer,
			"customer_name": "",
			"territory": "",
			"company": clean_text(row.get("company")),
			"has_profile": False,
		}
		_fill_customer(slot, row)
		extras[customer] = slot
	for customer in sorted(extras, key=lambda name: (extras[name]["customer_name"] or name).casefold()):
		row = extras[customer]
		if not row["customer_name"]:
			row["customer_name"] = customer
		chosen.append(row)
	return chosen


def _profile_key(value) -> str:
	text = clean_text(value)
	if " - " in text:
		head, tail = text.rsplit(" - ", 1)
		if tail.isdigit():
			return head.casefold()
	return text.casefold()


def apply_known_profiles(rows, profile_customers) -> list:
	"""A customer with a Distributor Profile is not missing one.

	The profile link may be the customer id or the shorter name without the
	' - 1' suffix ERPNext adds. The distributor page still opens either way.
	"""
	exact = set()
	keys = set()
	for item in profile_customers or []:
		values = [item] if isinstance(item, str) else [item.get("customer"), item.get("customer_name"), item.get("name")]
		for value in values:
			text = clean_text(value)
			if not text:
				continue
			exact.add(text)
			keys.add(_profile_key(text))
	updated = []
	for row in rows or []:
		copy = dict(row)
		customer = clean_text(copy.get("customer"))
		label = clean_text(copy.get("customer_name"))
		if customer in exact or label in exact or _profile_key(customer) in keys or _profile_key(label) in keys:
			copy["has_profile"] = True
		updated.append(copy)
	return updated


def _fill_customer(slot, row) -> None:
	name = clean_text(row.get("customer_name"))
	if name and not slot["customer_name"]:
		slot["customer_name"] = name
	territory = clean_text(row.get("territory"))
	if territory and not slot["territory"]:
		slot["territory"] = territory


def build_pipeline(distributors, today, month_start, month_end, stage="") -> dict:
	"""Every open quotation, order, and invoice, in the column of its own stage.

	A distributor with three invoices is three invoices, not one card for the latest.
	"""
	today = as_date(today) or date.today()
	start = as_date(month_start) or month_bounds(today)[0]
	end = as_date(month_end) or month_bounds(today)[1]
	wanted = normalize_stage(stage)
	columns = {key: [] for key in STAGE_KEYS}
	for distributor in distributors or []:
		derived = []
		for raw in distributor.get("orders") or []:
			for order in documents_for_order(raw, today):
				if not _in_month(order, start, end, today):
					continue
				derived.append(order)
		if not derived:
			if not wanted or wanted == "none":
				columns["none"].append(
					(
						_quiet_card(distributor),
						[
							{
								"doctype": "Customer",
								"name": clean_text(distributor.get("customer")) or clean_text(distributor.get("customer_name")),
							}
						],
					)
				)
			continue
		by_stage = {}
		for order in derived:
			by_stage.setdefault(order["stage"], []).append(order)
		for stage_key, orders in by_stage.items():
			if wanted and stage_key != wanted:
				continue
			latest = max(orders, key=lambda order: (order.get("date") or date.min, order["name"]))
			columns[stage_key].append(
				(_card(distributor, latest, orders), [_counted_document(order) for order in orders])
			)
	stages = []
	for meta in STAGES:
		entries = columns[meta["key"]]
		entries.sort(key=lambda entry: (not entry[0]["stuck"], -int(entry[0]["days"]), entry[0]["customer_name"].casefold()))
		cards = [entry[0] for entry in entries]
		documents = []
		for entry in entries:
			rows = entry[1] if isinstance(entry[1], list) else [entry[1]]
			documents.extend(rows)
		stages.append(
			{
				**meta,
				"count": len(documents),
				"total": round(sum(card["amount"] for card in cards), 2),
				"cards": cards,
				"list": column_list(documents, STAGE_LIST_DOCTYPE[meta["key"]]),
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
	rank = {key: index for index, key in enumerate(STAGE_FLOW)}
	best = {}
	ordered_keys = []
	for event in events:
		key = (clean_text(event.get("doctype")), clean_text(event.get("name")))
		if not key[1]:
			key = ("", str(id(event)))
		if key not in best:
			ordered_keys.append(key)
			best[key] = event
			continue
		# One row per invoice. The later stage in the flow replaces the earlier line.
		if rank.get(event.get("stage"), 0) >= rank.get(best[key].get("stage"), 0):
			best[key] = event
	collapsed = [best[key] for key in ordered_keys]
	collapsed.sort(key=lambda row: (row.get("date") or "", row.get("name") or ""), reverse=True)
	return collapsed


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
