# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One payload for the Distributor 360 home. Drafts are never submitted."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_months, getdate, today

from melliflous_branding.access import require_desk_user
from melliflous_branding.companies import has_floor_role
from melliflous_branding.distributor_home import (
	ageing,
	average_days,
	beat_coverage,
	can_settle_claim,
	credit_limit_for,
	credit_position,
	month_growth,
	rating,
	safe_block,
	stock_rotation,
	target_gap,
)

_EMPTY_AGEING = {"0_30": 0.0, "31_60": 0.0, "61_90": 0.0, "90_plus": 0.0, "total": 0.0, "overdue": 0.0}

AREAS = (
	"overview",
	"orders",
	"targets",
	"ledger",
	"stock",
	"schemes",
	"beats",
	"visits",
	"tasks",
	"complaints",
	"documents",
	"scorecard",
)


@frappe.whitelist()
def distributor_home(customer, company=None) -> dict:
	"""Summary strip and the twelve areas for one distributor."""
	customer, company = _guard(customer, company)
	day = getdate(today())
	invoices = _block(lambda: _invoices(customer, company), [])
	outstanding_rows = [row for row in invoices if float(row.get("outstanding_amount") or 0) > 0]
	aged = _block(
		lambda: ageing(
			[{"outstanding": row.outstanding_amount, "due_date": row.due_date, "posting_date": row.posting_date} for row in outstanding_rows],
			day,
		),
		dict(_EMPTY_AGEING),
	)
	limit = _block(lambda: _credit_limit(customer, company), 0.0)
	credit = credit_position(aged.get("total"), limit)
	months = _block(lambda: _month_totals(invoices, day), [])
	growth = month_growth(months)
	pay_days = _block(lambda: average_days(_payment_days(customer, company)), None)
	statement = _block(lambda: _latest_statement(customer, company), None)
	rotation = None
	if statement:
		rotation = stock_rotation(statement.get("opening_qty"), statement.get("receipt_qty"), statement.get("closing_qty"))
	score = _block(_score_settings, {})
	grade = rating(growth, pay_days, rotation, score)
	history = _block(lambda: _target_history(customer, company, invoices, day), [])
	current = _current_from_history(history, day)
	progress = current or {"target_amount": 0, "achieved": 0, "achievement_pct": 0, "tone": "neutral"}
	gap = target_gap(progress.get("target_amount"), progress.get("achieved"))
	orders = _block(lambda: _orders(customer, company), [])
	deliveries = _block(lambda: _named("Delivery Note", {"customer": customer, "company": company, "docstatus": ["!=", 2]}, ["name", "posting_date", "status", "docstatus"]), [])
	visits = _block(lambda: _named("Distributor Visit", {"distributor": customer}, ["name", "visit_date", "sales_person", "next_follow_up", "order_amount"], "visit_date desc"), [])
	complaints = _block(lambda: _named("Distributor Complaint", {"distributor": customer}, ["name", "subject", "status", "complaint_date"], "complaint_date desc"), [])
	tasks = _block(lambda: _named("Field Task", {"distributor": customer}, ["name", "title", "status", "priority", "progress", "due_date", "assigned_to"], "modified desc"), [])
	follows = _block(lambda: _named("Payment Follow-up", {"distributor": customer}, ["name", "promised_date", "amount", "utr", "follow_up_status", "note"], "promised_date desc"), [])
	claims = _block(lambda: _named("Scheme Claim", {"distributor": customer}, ["name", "claim_type", "claim_status", "amount", "scheme", "settlement_ref"], "modified desc"), [])
	schemes = _block(lambda: _schemes(customer), [])
	beats = _block(lambda: _beats(customer, company, day), [])
	profile = _block(lambda: _profile(customer), {})
	open_tasks = sum(1 for row in tasks if row.get("status") in ("Open", "In Progress"))
	open_complaints = sum(1 for row in complaints if (row.get("status") or "Open") not in ("Closed", "Resolved"))
	open_claims = sum(1 for row in claims if row.get("claim_status") in ("Draft", "Approved"))
	return {
		"customer": customer,
		"company": company,
		"can_settle": can_settle_claim(frappe.session.user, frappe.get_roles()),
		"summary": {
			"target": gap["target"],
			"achieved": gap["achieved"],
			"gap": gap["gap"],
			"percent": progress.get("achievement_pct") or 0,
			"target_tone": progress.get("tone") or "neutral",
			"target_source": progress.get("target_source") or current.get("status"),
			"outstanding": credit["outstanding"],
			"overdue": aged["overdue"],
			"credit_limit": credit["limit"],
			"credit_status": credit["status"],
			"credit_crossed": credit["crossed"],
			"rating": grade,
			"open_tasks": open_tasks,
			"open_complaints": open_complaints,
			"open_claims": open_claims,
		},
		"ageing": aged,
		"trend": months,
		"growth": growth,
		"pay_days": pay_days,
		"rotation": rotation,
		"orders": [_order_row(row) for row in orders],
		"deliveries": [_doc_row(row, "posting_date", "status", "Delivery Note") for row in deliveries],
		"targets": history,
		"ledger": _ledger_rows(customer, company, outstanding_rows, follows),
		"stock": [_stock_row(statement)] if statement else [],
		"schemes": [_scheme_row(row) for row in schemes],
		"claims": [_doc_row(row, "claim_type", "claim_status", "Scheme Claim") for row in claims],
		"beats": beats,
		"visits": [_doc_row(row, "visit_date", "sales_person", "Distributor Visit") for row in visits],
		"tasks": [_doc_row(row, "due_date", "status", "Field Task") for row in tasks],
		"complaints": [_doc_row(row, "complaint_date", "status", "Distributor Complaint") for row in complaints],
		"documents": profile,
		"scorecard": {
			"rating": grade,
			"growth": growth,
			"pay_days": pay_days,
			"rotation": rotation,
			"trend": months,
		},
	}


@frappe.whitelist(methods=["POST"])
def quick_create(customer, company=None, kind=None, values=None) -> dict:
	"""Create one draft for the open tab. Nothing here is submitted."""
	customer, company = _guard(customer, company)
	kind = (kind or "").strip()
	values = frappe.parse_json(values) if isinstance(values, str) else (values or {})
	if kind == "order":
		name = _draft_order(customer, company)
		return {"doctype": "Sales Order", "name": name}
	if kind == "follow_up":
		doc = _insert("Payment Follow-up", {"distributor": customer, "company": company, "promised_date": values.get("promised_date") or today(), "amount": values.get("amount") or 0, "utr": values.get("utr") or "", "note": values.get("note") or "", "follow_up_status": "Open"})
		return {"doctype": doc.doctype, "name": doc.name}
	if kind == "claim":
		doc = _insert("Scheme Claim", {"distributor": customer, "company": company, "claim_type": values.get("claim_type") or "Scheme", "scheme": values.get("scheme") or "", "amount": values.get("amount") or 0, "note": values.get("note") or "", "claim_status": "Draft"})
		return {"doctype": doc.doctype, "name": doc.name}
	if kind == "scheme":
		doc = _insert("Trade Scheme", {"scheme_name": values.get("scheme_name") or _("Scheme for {0}").format(customer), "company": company, "from_date": values.get("from_date") or today(), "to_date": values.get("to_date"), "scheme_type": values.get("scheme_type") or "% discount", "rate": values.get("rate") or 0, "distributors": [{"distributor": customer}]})
		return {"doctype": doc.doctype, "name": doc.name}
	if kind == "beat":
		base = (values.get("beat_name") or f"{customer} {values.get('weekday') or 'Monday'}").strip()[:120]
		beat_name = base
		suffix = 2
		while frappe.db.exists("Van Beat", beat_name):
			beat_name = f"{base} {suffix}"[:140]
			suffix += 1
		doc = _insert("Van Beat", {"beat_name": beat_name, "distributor": customer, "company": company, "salesman": values.get("salesman") or "", "weekday": values.get("weekday") or "Monday", "van": values.get("van") or ""})
		return {"doctype": doc.doctype, "name": doc.name}
	if kind == "visit":
		return {"doctype": "Distributor Visit", "name": "", "route": True}
	if kind == "complaint":
		return {"doctype": "Distributor Complaint", "name": "", "route": True}
	if kind == "task":
		return {"doctype": "Field Task", "name": "", "route": True}
	if kind == "statement":
		return {"doctype": "Distributor Stock Statement", "name": "", "route": True}
	if kind == "target":
		return {"doctype": "Customer Primary Target", "name": "", "route": True}
	frappe.throw(_("That action is not on this page."))


def _guard(customer, company):
	user = require_desk_user()
	customer = " ".join(str(customer or "").split())
	if not customer:
		frappe.throw(_("Pick a distributor."))
	roles = frappe.get_roles(user) or []
	if not (user == "Administrator" or "System Manager" in roles or "Sales Manager" in roles or "Sales User" in roles or has_floor_role(roles)):
		frappe.throw(_("You cannot open Distributor 360."), frappe.PermissionError)
	company = " ".join(str(company or "").split()) or frappe.defaults.get_user_default("company") or ""
	from melliflous_branding.company_records import refuse_company

	if company:
		refuse_company(company, user)
	return customer, company


def _insert(doctype, values):
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	if int(doc.docstatus or 0):
		frappe.throw(_("{0} must stay a draft.").format(doctype))
	return doc


def _draft_order(customer, company) -> str:
	doc = frappe.new_doc("Sales Order")
	doc.customer = customer
	if company:
		doc.company = company
	doc.transaction_date = today()
	doc.delivery_date = today()
	doc.flags.ignore_validate = True
	doc.flags.ignore_mandatory = True
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	if int(doc.docstatus or 0):
		frappe.throw(_("The order must stay a draft."))
	return doc.name


def _ledger_rows(customer, company, outstanding_rows, follows) -> list:
	"""Outstanding invoices and GL entries for this distributor, then payment follow-ups."""
	rows = []
	for row in outstanding_rows or []:
		rows.append(
			{
				"name": row.get("name"),
				"doctype": "Sales Invoice",
				"title": row.get("name"),
				"date": str(row.get("posting_date") or ""),
				"status": "Outstanding",
				"detail": row.get("outstanding_amount"),
			}
		)
	if frappe.db.table_exists("GL Entry"):
		filters = {"party_type": "Customer", "party": customer, "is_cancelled": 0}
		if company:
			filters["company"] = company
		for row in frappe.get_all(
			"GL Entry",
			filters=filters,
			fields=["name", "posting_date", "voucher_type", "voucher_no", "debit", "credit", "account"],
			order_by="posting_date desc",
			limit_page_length=40,
		) or []:
			amount = row.get("debit") or row.get("credit") or 0
			rows.append(
				{
					"name": row.get("voucher_no") or row.get("name"),
					"doctype": row.get("voucher_type") or "GL Entry",
					"title": row.get("voucher_no") or row.get("name"),
					"date": str(row.get("posting_date") or ""),
					"status": row.get("account") or "Ledger",
					"detail": amount,
				}
			)
	for row in follows or []:
		rows.append(_doc_row(row, "promised_date", "follow_up_status", "Payment Follow-up"))
	return rows


def _invoices(customer, company):
	filters = {"customer": customer, "docstatus": 1}
	if company:
		filters["company"] = company
	fields = ["name", "posting_date", "due_date", "base_net_total", "net_total", "outstanding_amount", "is_return", "status"]
	for extra in ("rounded_total", "grand_total", "division", "owner"):
		if frappe.db.has_column("Sales Invoice", extra):
			fields.append(extra)
	return _named("Sales Invoice", filters, fields, "posting_date asc", 500)


def _month_totals(invoices, day):
	from melliflous_branding.sales_sync import invoice_total, rows_use_canonical

	start = add_months(getdate(day).replace(day=1), -5)
	today = getdate(day)
	totals = {}
	cursor = start
	for _index in range(6):
		totals[cursor.strftime("%Y-%m")] = 0.0
		cursor = add_months(cursor, 1)
	canonical = rows_use_canonical(invoices)
	for row in invoices:
		posted = getdate(row.posting_date) if row.posting_date else None
		if not posted:
			continue
		if posted > today:
			continue
		key = posted.strftime("%Y-%m")
		if key not in totals:
			continue
		plain = dict(row)
		if canonical:
			if int(plain.get("is_return") or 0):
				continue
			amount = invoice_total(plain)
		else:
			amount = float(plain.get("base_net_total") or plain.get("net_total") or 0)
			if int(plain.get("is_return") or 0):
				amount = -amount
		totals[key] += amount
	return [round(totals[key], 2) for key in totals]


def _payment_days(customer, company):
	if not frappe.db.table_exists("Payment Entry Reference"):
		return []
	rows = frappe.db.sql(
		"""
		select datediff(pe.posting_date, si.posting_date) as days
		from `tabPayment Entry Reference` per
		inner join `tabPayment Entry` pe on pe.name = per.parent
		inner join `tabSales Invoice` si on si.name = per.reference_name
		where per.reference_doctype = 'Sales Invoice' and pe.docstatus = 1 and pe.party = %s
		and (%s = '' or pe.company = %s)
		""",
		(customer, company or "", company or ""),
		as_dict=True,
	)
	return [row.days for row in rows if row.days is not None]


def _credit_limit(customer, company) -> float:
	"""ERPNext stores the limit on Customer Credit Limit, per company. No row means no limit."""
	if not frappe.db.table_exists("Customer Credit Limit"):
		return 0.0
	rows = frappe.get_all(
		"Customer Credit Limit",
		filters={"parent": customer, "parenttype": "Customer", "company": company},
		fields=["company", "credit_limit"],
		limit_page_length=5,
	)
	return credit_limit_for(rows, company)


def _block(fn, default):
	def run():
		try:
			return fn()
		except Exception:
			frappe.logger("melliflous_branding").exception("Distributor home section failed")
			raise

	return safe_block(run, default)


def _target_history(customer, company, invoices, day) -> list:
	"""Same Customer Primary Target rows as Overview, scored from submitted invoices."""
	from melliflous_branding.distributors import target_history

	if not frappe.db.table_exists("Customer Primary Target"):
		return []
	filters = {"customer": customer, "period_type": "Monthly"}
	if company:
		filters["company"] = company
	rows = frappe.get_all(
		"Customer Primary Target",
		filters=filters,
		fields=[
			"name",
			"target_amount",
			"target_source",
			"from_date",
			"to_date",
			"target_month",
			"item_group",
			"brand",
			"period_type",
		],
		limit_page_length=200,
		ignore_permissions=True,
	)
	return target_history(rows, invoices, day)


def _current_from_history(history, day) -> dict:
	start = getdate(day).replace(day=1).isoformat()
	for row in history or []:
		if str(row.get("from_date") or "")[:10] == start:
			return row
	return {}


def _latest_statement(customer, company):
	filters = {"distributor": customer}
	if company:
		filters["company"] = company
	rows = _named("Distributor Stock Statement", filters, ["name", "from_date", "opening_qty", "receipt_qty", "closing_qty", "docstatus"], "from_date desc", 1)
	return rows[0] if rows else None


def _orders(customer, company):
	filters = {"customer": customer, "docstatus": ["!=", 2]}
	if company:
		filters["company"] = company
	return _named("Sales Order", filters, ["name", "transaction_date", "status", "docstatus", "grand_total", "per_delivered", "per_billed"], "transaction_date desc")


def _schemes(customer):
	if not frappe.db.table_exists("Trade Scheme"):
		return []
	names = []
	if frappe.db.table_exists("Scheme Distributor"):
		names = frappe.get_all("Scheme Distributor", filters={"distributor": customer}, pluck="parent")
	filters = {"name": ["in", names or ["__none__"]]} if names else {}
	rows = _named("Trade Scheme", filters if names else {}, ["name", "scheme_name", "scheme_type", "from_date", "to_date", "rate"], "from_date desc", 20)
	if names:
		return rows
	return []


def _beats(customer, company, day):
	filters = {"distributor": customer} if frappe.db.has_column("Van Beat", "distributor") else {}
	if not filters:
		return []
	rows = _named("Van Beat", filters, ["name", "beat_name", "van", "salesman", "weekday", "company"], "beat_name asc", 20)
	start = getdate(day).replace(day=1)
	out = []
	for row in rows:
		counters = 0
		if row.get("van") and frappe.db.table_exists("Van Daily Report"):
			total = frappe.db.sql(
				"""select coalesce(sum(counters_visited), 0) from `tabVan Daily Report`
				where van = %s and date >= %s and docstatus != 2""",
				(row.van, start),
			)
			counters = int(total[0][0] or 0) if total else 0
		retailers = []
		if frappe.db.table_exists("Beat Retailer"):
			retailers = frappe.get_all("Beat Retailer", filters={"parent": row.name}, pluck="retailer_name")
		covered = beat_coverage(retailers, counters)
		out.append({"name": row.name, "doctype": "Van Beat", "title": row.beat_name or row.name, "van": row.van or "", "weekday": row.weekday or "", "status": row.weekday or "Open", **covered})
	return out


def _profile(customer):
	if not frappe.db.exists("Distributor Profile", customer):
		return {}
	fields = [
		"name", "customer", "firm_name", "gstin", "fssai", "pan", "bank_name", "bank_account", "ifsc",
		"agreement", "noc", "security_cheque_no", "security_cheque_bank", "security_cheque_amount",
		"security_cheque_returned", "security_cheque_returned_on", "exit_date", "exit_reason", "settlement_note",
	]
	have = [field for field in fields if frappe.db.has_column("Distributor Profile", field)]
	row = frappe.db.get_value("Distributor Profile", customer, have, as_dict=True) or {}
	kyc = []
	if frappe.db.table_exists("Distributor KYC"):
		kyc = frappe.get_all("Distributor KYC", filters={"parent": customer}, fields=["document_name", "file"])
	row["kyc"] = kyc
	return row


def _score_settings() -> dict:
	from melliflous_branding.distributor_home import DEFAULT_SCORE

	found = dict(DEFAULT_SCORE)
	if not frappe.db.exists("DocType", "Distributor Settings"):
		return found
	for key in DEFAULT_SCORE:
		if frappe.db.has_column("Distributor Settings", key) or True:
			try:
				value = frappe.db.get_single_value("Distributor Settings", key)
			except Exception:
				value = None
			if value not in (None, ""):
				found[key] = value
	return found


def _order_row(row) -> dict:
	status = row.get("status") or ("Draft" if int(row.get("docstatus") or 0) == 0 else "Open")
	return {"name": row.name, "date": str(row.transaction_date or ""), "title": row.name, "status": status, "detail": row.grand_total, "doctype": "Sales Order"}


def _doc_row(row, date_field, status_field, doctype="") -> dict:
	return {
		"name": row.get("name"),
		"date": str(row.get(date_field) or "")[:10],
		"title": row.get("title") or row.get("subject") or row.get("scheme_name") or row.get("name"),
		"status": row.get(status_field) or row.get("status") or "",
		"detail": row.get("amount") or row.get("order_amount") or row.get("progress") or "",
		"doctype": doctype or row.get("doctype") or "",
	}


def _stock_row(row) -> dict:
	draft = int(row.get("docstatus") or 0) == 0
	return {
		"name": row.get("name"),
		"doctype": "Distributor Stock Statement",
		"title": row.get("name"),
		"date": str(row.get("from_date") or "")[:10],
		"status": "Draft" if draft else "Submitted",
	}


def _scheme_row(row) -> dict:
	return {
		"name": row.get("name"),
		"doctype": "Trade Scheme",
		"title": row.get("scheme_name") or row.get("name"),
		"date": str(row.get("from_date") or "")[:10],
		"status": row.get("scheme_type") or "Open",
		"detail": row.get("rate") or "",
	}


def _named(doctype, filters, fields, order="modified desc", limit=30):
	if not frappe.db.table_exists(doctype):
		return []
	try:
		return frappe.get_all(doctype, filters=filters, fields=fields, order_by=order, limit_page_length=limit)
	except Exception:
		frappe.logger("melliflous_branding").exception("Distributor home could not read %s", doctype)
		return []
