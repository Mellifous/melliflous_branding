# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Load the distributor pipeline from ERPNext documents and draft a delivery note.

Stages are not stored. Delivery Notes created here stay drafts.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import getdate

from melliflous_branding.pipeline import (
	DETAIL_TO_FIELD,
	DISPATCH_FIELD_DEFS,
	GOODS_READY_FIELD,
	ORDER_TRACK_FIELDS,
	PIPELINE_STAGE_FIELD,
	PIPELINE_STAGE_ON_FIELD,
	WATCHED_DOCTYPES,
	apply_dispatch_cleaning,
	apply_known_profiles,
	board_customers,
	build_pipeline,
	clean_dispatch_details,
	delivery_note_draft,
	dispatch_sources,
	lookback_start,
	money,
	build_invoice_payment_details,
	order_timeline,
	persists_before_dialog,
	secondary_figures,
	eway_defaults,
	stage_transition,
)
from melliflous_branding.targets import as_date, clean_text, month_bounds


def note_pipeline_document(doc, method=None):
	"""Keep dispatch text tidy. The pipeline is read from the documents, not copied onto a stage."""
	if not doc or clean_text(getattr(doc, "doctype", "")) != "Delivery Note":
		return
	payload = {"doctype": "Delivery Note"}
	for field in DETAIL_TO_FIELD.values():
		payload[field] = doc.get(field)
	for field, value in apply_dispatch_cleaning(payload).items():
		if doc.meta.get_field(field):
			doc.set(field, value)


def ensure_dispatch_fields() -> None:
	if not frappe.db.exists("DocType", "Custom Field"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	specs = {}
	stage_fields = [dict(PIPELINE_STAGE_FIELD), dict(PIPELINE_STAGE_ON_FIELD)]
	for doctype, anchor in (
		("Quotation", "party_name"),
		("Sales Order", "customer"),
		("Sales Invoice", "customer"),
	):
		if not frappe.db.table_exists(doctype):
			continue
		rows = []
		for field in stage_fields:
			spec = dict(field)
			spec["insert_after"] = anchor
			rows.append(spec)
		if doctype == "Sales Invoice":
			ready = dict(GOODS_READY_FIELD)
			ready["insert_after"] = "customer"
			rows.append(ready)
		specs[doctype] = rows
	if frappe.db.table_exists("Sales Order"):
		specs["Sales Order"] = [dict(GOODS_READY_FIELD)] + [dict(row) for row in ORDER_TRACK_FIELDS] + specs.get("Sales Order", [])
	if frappe.db.table_exists("Delivery Note"):
		specs["Delivery Note"] = [dict(row) for row in DISPATCH_FIELD_DEFS]
	if specs:
		create_custom_fields(specs, update=True)


@frappe.whitelist()
def distributor_pipeline(company=None, territory=None, month=None, stage=None, division=None):
	"""The All distributors board. Every open quotation, order, and invoice is counted.

	A customer with a Distributor profile is included, and so is any customer
	with a non-cancelled quotation, sales order, or sales invoice for this
	company and division. Missing a profile does not hide the documents.
	"""
	from melliflous_branding.branding import resolve_desk_company
	from melliflous_branding.companies import get_permitted_companies
	from melliflous_branding.company_records import refuse_company
	from melliflous_branding.distributor_records import _require_360, _visible_profiles
	from melliflous_branding.target_records import company_currency

	_require_360()
	saved = None
	permitted = []
	try:
		saved = frappe.defaults.get_user_default("company")
	except Exception:
		saved = None
	try:
		permitted = get_permitted_companies()
	except Exception:
		permitted = []
	company = resolve_desk_company(company, saved, permitted)
	if not company:
		frappe.throw(_("Pick a company."))
	refuse_company(company)
	if division is None:
		division = frappe.defaults.get_user_default("division")
	division = clean_text(division)
	today = getdate(frappe.utils.today())
	start, end = _month(month, today)
	territory = clean_text(territory)
	profiles = _visible_profiles(company)
	selling = _selling_customers(company, division)
	merged = apply_known_profiles(board_customers(profiles, selling), _profile_customers())
	territories = sorted({clean_text(row.get("territory")) for row in merged if clean_text(row.get("territory"))})
	if territory:
		merged = [row for row in merged if clean_text(row.get("territory")) == territory]
	customers = []
	for row in merged:
		customer = clean_text(row.get("customer"))
		if customer and customer not in customers:
			customers.append(customer)
	orders = _order_facts(customers, company, start, end, today, division)
	primary_target = _primary_targets(customers, company, start)
	primary_done = _primary_achieved(customers, company, start, end)
	secondary = _secondary(customers, company, start, end)
	built = []
	for row in merged:
		customer = clean_text(row.get("customer"))
		if not customer:
			continue
		second = secondary.get(customer) or {}
		built.append(
			{
				"customer": customer,
				"customer_name": clean_text(row.get("customer_name")) or customer,
				"company": company,
				"territory": clean_text(row.get("territory")),
				"has_profile": bool(row.get("has_profile")),
				"primary_achieved": primary_done.get(customer, 0),
				"primary_target": primary_target.get(customer),
				"secondary_achieved": second.get("achieved", 0),
				"secondary_target": second.get("target"),
				"orders": orders.get(customer) or [],
			}
		)
	board = build_pipeline(built, today, start, end, stage)
	board["company"] = company
	board["currency"] = company_currency(company)
	board["territory"] = territory
	board["division"] = division
	board["territories"] = territories
	board["can_dispatch"] = _may_dispatch()
	board["watched"] = list(WATCHED_DOCTYPES)
	return board


def profile_dispatch(customer, company, user=None) -> dict:
	"""Order timeline and dispatch sources for one distributor profile."""
	customer = clean_text(customer)
	company = clean_text(company)
	today = getdate(frappe.utils.today())
	start, end = month_bounds(today)
	orders = []
	if customer and company:
		orders = (_order_facts([customer], company, start, end, today).get(customer)) or []
	return {
		"order_timeline": order_timeline(orders, today),
		"dispatch_sources": dispatch_sources(orders, today),
		"can_dispatch": _may_dispatch(user),
	}


@frappe.whitelist()
def make_dispatch_note(source_doctype, source_name, details=None):
	"""Create a draft Delivery Note from a submitted Sales Order or Sales Invoice."""
	from melliflous_branding.company_records import assert_customer_visible, refuse_company
	from melliflous_branding.distributor_records import _require_360

	user = _require_360()
	if not _may_dispatch(user):
		frappe.throw(_("Dispatch needs Create & Edit on Distributor 360."), frappe.PermissionError)
	if not frappe.has_permission("Delivery Note", "create", user=user):
		frappe.throw(_("You cannot create a Delivery Note."), frappe.PermissionError)
	source_doctype = clean_text(source_doctype)
	source_name = clean_text(source_name)
	if source_doctype not in {"Sales Order", "Sales Invoice"}:
		frappe.throw(_("Dispatch starts from a Sales Order or a Sales Invoice."))
	if not source_name or not frappe.db.exists(source_doctype, source_name):
		frappe.throw(_("That document was not found."))
	if isinstance(details, str):
		details = json.loads(details) if details else {}
	details = details or {}
	source = frappe.get_doc(source_doctype, source_name)
	if int(source.docstatus or 0) != 1:
		frappe.throw(_("Submit the {0} before dispatch. This does not submit it for you.").format(source_doctype))
	refuse_company(source.company, user)
	assert_customer_visible(source.customer, user)
	note = _mapped_note(source)
	for field, value in clean_dispatch_details(details).items():
		if note.meta.get_field(field):
			note.set(field, value)
	note.docstatus = 0
	note.flags.ignore_permissions = False
	note.insert()
	if int(note.docstatus or 0) != 0:
		frappe.throw(_("The delivery note was not left as a draft."))
	return {"doctype": "Delivery Note", "name": note.name, "docstatus": 0}


@frappe.whitelist()
def make_pipeline_move(
	source_doctype,
	source_name,
	target=None,
	goods_ready_date=None,
	scheduled_date=None,
	dispatch_date=None,
	eway_bill=None,
	vehicle_no=None,
):
	"""Move one document to another pipeline stage and draft the next record.

	The source is not submitted again. A new Sales Order, Sales Invoice, or
	Delivery Note is left as a draft. Payments does not write here: the receive
	dialog creates the Payment Entry only after the user submits it.
	"""
	from melliflous_branding.company_records import assert_customer_visible, refuse_company
	from melliflous_branding.distributor_records import _require_360

	user = _require_360()
	if not _may_dispatch(user):
		frappe.throw(_("Moving a stage needs Create & Edit on Distributor 360."), frappe.PermissionError)
	source_doctype = clean_text(source_doctype)
	source_name = clean_text(source_name)
	if source_doctype not in {"Quotation", "Sales Order", "Sales Invoice"}:
		frappe.throw(_("Move a quotation, sales order, or sales invoice."))
	if not source_name or not frappe.db.exists(source_doctype, source_name):
		frappe.throw(_("That document was not found."))
	source = frappe.get_doc(source_doctype, source_name)
	if int(source.docstatus or 0) == 2:
		frappe.throw(_("This document is cancelled."))
	refuse_company(getattr(source, "company", None), user)
	customer = source.get("customer") or (source.get("party_name") if source_doctype == "Quotation" else "")
	if customer:
		assert_customer_visible(customer, user)
	current = clean_text(source.get("custom_pipeline_stage"))
	if not current:
		current = {"Quotation": "quotation", "Sales Order": "sales_order", "Sales Invoice": "invoiced"}[source_doctype]
	try:
		plan = stage_transition(
			{
				"doctype": source_doctype,
				"name": source.name,
				"stage": current,
				"customer": customer,
				"company": source.get("company"),
				"outstanding": source.get("outstanding_amount"),
				"goods_ready": source.get("custom_goods_ready"),
				"goods_ready_date": goods_ready_date or source.get("custom_goods_ready_date"),
				"scheduled_date": scheduled_date,
				"dispatch_date": dispatch_date or source.get("custom_dispatch_date"),
				"eway_bill": eway_bill if eway_bill is not None else source.get("custom_eway_bill_no"),
				"vehicle_no": vehicle_no if vehicle_no is not None else source.get("custom_vehicle_no"),
				"has_submitted_invoice": _submitted_invoice_linked(source_doctype, source),
			},
			target,
			getdate(frappe.utils.today()),
		)
	except ValueError as exc:
		frappe.throw(str(exc))
	# Receive payment, and any other dialog, must not write on open. Cancel
	# then leaves the sales invoice and sales order untouched.
	if not persists_before_dialog(plan):
		return _move_result(plan, None)
	# Submitted invoices are not writable. The stage marker is the only field
	# updated here, and only after the Distributor 360 edit check above.
	source.flags.ignore_permissions = True
	for field, value in plan["fields"].items():
		if source.meta.get_field(field):
			source.db_set(field, value, update_modified=True)
	source.flags.ignore_permissions = False
	created = _draft_next(source, plan["create"], user)
	_copy_dispatch_onto_invoice(source, plan)
	return _move_result(plan, created)


def _move_result(plan, created) -> dict:
	return {
		"target": plan["target"],
		"target_label": plan["target_label"],
		"action": plan["action"],
		"customer": plan["customer"],
		"company": plan["company"],
		"outstanding": plan["outstanding"],
		"archived": plan.get("archived") or False,
		"offer_invoice": plan.get("offer_invoice") or False,
		"created": created,
		"docstatus": 0,
	}


@frappe.whitelist()
def draft_sales_invoice(source_doctype, source_name):
	"""Open a prefilled sales invoice draft. This does not move the pipeline card."""
	from melliflous_branding.distributor_records import _require_360

	user = _require_360()
	doctype = clean_text(source_doctype)
	name = clean_text(source_name)
	if doctype not in {"Sales Order", "Quotation"} or not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("That order was not found."))
	if not frappe.has_permission(doctype, "read", user=user) or not frappe.has_permission("Sales Invoice", "create", user=user):
		frappe.throw(_("You cannot create a sales invoice."))
	source = frappe.get_doc(doctype, name)
	return _draft_next(source, "Sales Invoice", user)


@frappe.whitelist()
def dispatch_hints(source_doctype, source_name):
	"""e-Way bill and vehicle already stored on the linked sales invoice."""
	from melliflous_branding.distributor_records import _require_360

	user = _require_360()
	doctype = clean_text(source_doctype)
	name = clean_text(source_name)
	if not doctype or not name or not frappe.db.exists(doctype, name):
		return {"eway_bill": "", "vehicle_no": ""}
	if not frappe.has_permission(doctype, "read", user=user):
		frappe.throw(_("You cannot read that order."))
	invoice_name = ""
	if doctype == "Sales Invoice":
		invoice_name = name
	elif doctype == "Sales Order" and frappe.db.table_exists("Sales Invoice Item"):
		try:
			rows = frappe.db.sql(
				"""
				select si.name
				from `tabSales Invoice Item` item
				inner join `tabSales Invoice` si on si.name = item.parent
				where item.sales_order = %s and si.docstatus = 1
				order by si.posting_date desc
				limit 1
				""",
				name,
			)
			invoice_name = rows[0][0] if rows else ""
		except Exception:
			invoice_name = ""
	if not invoice_name or not frappe.db.exists("Sales Invoice", invoice_name):
		return {"eway_bill": "", "vehicle_no": ""}
	columns = _columns("Sales Invoice")
	wanted = [field for field in ("ewaybill", "e_waybill", "eway_bill_no", "vehicle_no") if field in columns]
	invoice = {}
	if wanted:
		invoice = frappe.db.get_value("Sales Invoice", invoice_name, wanted, as_dict=True) or {}
	log = _eway_log(invoice_name)
	return eway_defaults(invoice, log)


def _eway_log(invoice_name) -> dict:
	if not frappe.db.table_exists("e-Waybill Log"):
		return {}
	columns = _columns("e-Waybill Log")
	reference = "reference_name" if "reference_name" in columns else ""
	if not reference:
		return {}
	wanted = [field for field in ("ewaybill", "e_waybill", "eway_bill_no", "vehicle_no", "vehicle") if field in columns]
	if not wanted:
		return {}
	filters = {reference: invoice_name}
	if "reference_doctype" in columns:
		filters["reference_doctype"] = "Sales Invoice"
	try:
		return frappe.db.get_value("e-Waybill Log", filters, wanted, as_dict=True) or {}
	except Exception:
		return {}


def _profile_customers() -> list:
	if not frappe.db.table_exists("Distributor Profile"):
		return []
	try:
		return (
			frappe.get_all(
				"Distributor Profile",
				fields=["name", "customer", "customer_name"],
				limit_page_length=0,
				ignore_permissions=True,
			)
			or []
		)
	except Exception:
		return []


def _submitted_invoice_linked(doctype, source) -> bool:
	if doctype == "Sales Invoice":
		return int(getattr(source, "docstatus", 0) or 0) == 1
	if doctype != "Sales Order" or not frappe.db.table_exists("Sales Invoice Item"):
		return False
	try:
		rows = frappe.db.sql(
			"""
			select si.name
			from `tabSales Invoice Item` item
			inner join `tabSales Invoice` si on si.name = item.parent
			where item.sales_order = %s and si.docstatus = 1
			limit 1
			""",
			source.name,
		)
	except Exception:
		return False
	return bool(rows)


def _copy_dispatch_onto_invoice(source, plan) -> None:
	"""Fill empty e-way and vehicle on a submitted invoice. Do not amend it."""
	if plan.get("target") != "dispatched" or getattr(source, "doctype", "") != "Sales Order":
		return
	try:
		rows = frappe.db.sql(
			"""
			select si.name
			from `tabSales Invoice Item` item
			inner join `tabSales Invoice` si on si.name = item.parent
			where item.sales_order = %s and si.docstatus = 1
			limit 1
			""",
			source.name,
		)
	except Exception:
		return
	if not rows:
		return
	invoice = frappe.get_doc("Sales Invoice", rows[0][0])
	for field, key in (("ewaybill", "custom_eway_bill_no"), ("vehicle_no", "custom_vehicle_no")):
		if not invoice.meta.get_field(field) or invoice.get(field) or not source.get(key):
			continue
		if not invoice.meta.get_field(field).get("allow_on_submit"):
			continue
		invoice.db_set(field, source.get(key), update_modified=False)


@frappe.whitelist()
def invoice_payment_details(invoice):
	"""Payments and credit notes for one sales invoice. Read-only."""
	from melliflous_branding.company_records import assert_customer_visible, refuse_company
	from melliflous_branding.distributor_records import _require_360

	user = _require_360()
	name = clean_text(invoice)
	if not name or not frappe.db.exists("Sales Invoice", name):
		frappe.throw(_("That invoice was not found."))
	columns = _columns("Sales Invoice")
	wanted = [
		"name",
		"customer",
		"customer_name",
		"posting_date",
		"due_date",
		"company",
		"outstanding_amount",
		"grand_total",
		"rounded_total",
		"net_total",
		"base_net_total",
	]
	fields = [field for field in wanted if field in columns or field == "name"]
	row = frappe.db.get_value("Sales Invoice", name, fields, as_dict=True) or {}
	refuse_company(row.get("company"), user)
	if row.get("customer"):
		assert_customer_visible(row.customer, user)
	payments = _invoice_payments(name)
	credits = _invoice_credit_notes(name)
	return build_invoice_payment_details(row, payments, credits)


def _invoice_payments(invoice) -> list:
	if not frappe.db.table_exists("Payment Entry") or not frappe.db.table_exists("Payment Entry Reference"):
		return []
	try:
		return frappe.db.sql(
			"""
			select pe.name as name, pe.posting_date as posting_date, pe.mode_of_payment as mode_of_payment,
				pe.reference_no as reference_no, per.allocated_amount as allocated,
				ifnull(money.account_type, '') as account_type
			from `tabPayment Entry Reference` per
			inner join `tabPayment Entry` pe on pe.name = per.parent
			left join `tabAccount` money on money.name = pe.paid_to
			where per.reference_doctype = 'Sales Invoice' and per.reference_name = %s
				and pe.docstatus = 1
			order by pe.posting_date, pe.name
			""",
			(invoice,),
			as_dict=True,
		)
	except Exception:
		return []


def _invoice_credit_notes(invoice) -> list:
	if not frappe.db.table_exists("Sales Invoice"):
		return []
	columns = _columns("Sales Invoice")
	if "return_against" not in columns or "is_return" not in columns:
		return []
	rounded_sql = "`rounded_total`" if "rounded_total" in columns else "0"
	grand_sql = "`grand_total`" if "grand_total" in columns else rounded_sql
	try:
		return frappe.db.sql(
			f"""
			select name, posting_date, {rounded_sql} as rounded_total, {grand_sql} as grand_total, {grand_sql} as amount
			from `tabSales Invoice`
			where docstatus = 1 and ifnull(is_return, 0) = 1 and return_against = %s
			order by posting_date, name
			""",
			(invoice,),
			as_dict=True,
		)
	except Exception:
		return []


def _draft_next(source, create, user):
	if not create:
		return None
	if not frappe.has_permission(create, "create", user=user):
		return {"doctype": create, "name": "", "docstatus": 0, "error": f"You cannot create a {create}."}
	try:
		if create == "Delivery Note":
			if int(source.docstatus or 0) != 1:
				return {"doctype": create, "name": "", "docstatus": 0, "error": "Submit the order before a delivery note."}
			note = _mapped_note(source)
			note.docstatus = 0
			note.flags.ignore_permissions = False
			note.insert()
			return {"doctype": "Delivery Note", "name": note.name, "docstatus": 0}
		mapped = _mapped_selling(source, create)
		if mapped is None:
			return {"doctype": create, "name": "", "docstatus": 0, "error": f"Could not draft a {create}."}
		mapped.docstatus = 0
		mapped.flags.ignore_permissions = False
		mapped.insert()
		if int(mapped.docstatus or 0) != 0:
			frappe.throw(_("The next document was not left as a draft."))
		return {"doctype": create, "name": mapped.name, "docstatus": 0}
	except Exception as exc:
		frappe.log_error(title="Pipeline stage move")
		return {"doctype": create, "name": "", "docstatus": 0, "error": clean_text(getattr(exc, "message", None) or exc)}


def _mapped_selling(source, create):
	mapper = None
	try:
		if create == "Sales Order" and source.doctype == "Quotation":
			from erpnext.selling.doctype.quotation.quotation import make_sales_order as mapper
		elif create == "Sales Invoice" and source.doctype == "Sales Order":
			from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice as mapper
		elif create == "Sales Invoice" and source.doctype == "Quotation":
			from erpnext.selling.doctype.quotation.quotation import make_sales_invoice as mapper
	except Exception:
		mapper = None
	if not mapper:
		return None
	mapped = mapper(source.name)
	if isinstance(mapped, dict):
		mapped = frappe.get_doc(mapped)
	mapped.docstatus = 0
	return mapped


def _may_dispatch(user=None) -> bool:
	from melliflous_branding.card_access_records import _can

	user = user or getattr(frappe.session, "user", None)
	if not user or user == "Guest":
		return False
	return bool(_can("distributor", "Create & Edit", user))


def _month(month, today):
	picked = as_date(month) or today
	return month_bounds(picked)


def _order_facts(customers, company, start, end, today, division=None) -> dict:
	found = {customer: [] for customer in customers}
	if not customers:
		return found
	window_from = lookback_start(start, today)
	sales_orders = _sales_orders(customers, company, window_from, end, division)
	invoices = _invoices(customers, company, window_from, end, division)
	invoice_links = _child_links("Sales Invoice Item", [row.name for row in invoices], "sales_order")
	notes = _delivery_notes(customers, company, window_from, end, division)
	note_links = _delivery_links([row.name for row in notes])
	picks = _pick_lists(customers, company, window_from, end, division)
	quotes = _quotations(customers, company, window_from, end, division)

	invoices_for_order = {}
	linked_invoices = set()
	for invoice in invoices:
		for order_name in invoice_links.get(invoice.name) or []:
			invoices_for_order.setdefault(order_name, []).append(invoice)
			linked_invoices.add(invoice.name)
	notes_for_order = {}
	notes_for_invoice = {}
	for note in notes:
		for link in note_links.get(note.name) or []:
			if link.get("sales_order"):
				notes_for_order.setdefault(link["sales_order"], []).append(note)
			if link.get("sales_invoice"):
				notes_for_invoice.setdefault(link["sales_invoice"], []).append(note)
	picks_for_order = {}
	for pick in picks:
		if pick.get("sales_order"):
			picks_for_order.setdefault(pick["sales_order"], []).append(pick)

	for order in sales_orders:
		customer = clean_text(order.get("customer"))
		if customer not in found:
			continue
		related_invoices = invoices_for_order.get(order.name) or []
		related_notes = list(notes_for_order.get(order.name) or [])
		for invoice in related_invoices:
			related_notes.extend(notes_for_invoice.get(invoice.name) or [])
		found[customer].append(
			_sales_order_fact(order, related_invoices, related_notes, picks_for_order.get(order.name) or [])
		)

	for invoice in invoices:
		if invoice.name in linked_invoices or int(invoice.get("is_return") or 0) == 1:
			continue
		customer = clean_text(invoice.get("customer"))
		if customer not in found:
			continue
		found[customer].append(_invoice_fact(invoice, notes_for_invoice.get(invoice.name) or []))

	for quote in quotes:
		customer = clean_text(quote.get("customer"))
		if customer in found:
			found[customer].append(_quotation_fact(quote))
	return found


def _sales_order_fact(order, invoices, notes, picks) -> dict:
	billed_rows = [row for row in invoices if int(row.get("is_return") or 0) != 1]
	outstanding = round(sum(money(row.get("outstanding")) for row in billed_rows), 2)
	paid = round(sum(max(0.0, money(row.get("grand")) - money(row.get("outstanding"))) for row in billed_rows), 2)
	latest = _latest(billed_rows, "posting_date")
	due_rows = [row for row in billed_rows if money(row.get("outstanding")) > 0 and row.get("due_date")]
	due = min((as_date(row.get("due_date")) for row in due_rows), default=None)
	submitted_notes = [row for row in notes if int(row.get("docstatus") or 0) == 1]
	note = _latest(submitted_notes, "posting_date")
	completed = clean_text(order.get("status")).casefold() == "completed"
	goods_ready = flag_row(order, "goods_ready") or bool(picks) or any(flag_row(row, "goods_ready") for row in notes)
	pick = _latest(picks, "posting_date")
	dispatched = bool(note) or completed
	goods_ready_on = None
	if pick and pick.get("posting_date"):
		goods_ready_on = pick.get("posting_date")
	elif flag_row(order, "goods_ready"):
		goods_ready_on = order.get("transaction_date")
	return {
		"kind": "sales_order",
		"name": order.get("name"),
		"customer": order.get("customer"),
		"date": order.get("transaction_date"),
		"amount": order.get("amount"),
		"status": order.get("status"),
		"docstatus": order.get("docstatus") or 1,
		"per_billed": order.get("per_billed") or 0,
		"billed": bool(billed_rows) or money(order.get("per_billed")) > 0 or completed,
		"invoice_name": (latest or {}).get("name") or "",
		"invoice_date": (latest or {}).get("posting_date"),
		"invoice_amount": round(sum(money(row.get("amount")) for row in billed_rows), 2),
		"outstanding": outstanding,
		"paid": paid,
		"due_date": due,
		"goods_ready": goods_ready or dispatched,
		"goods_ready_on": goods_ready_on,
		"goods_ready_date": order.get("goods_ready_date") or goods_ready_on,
		"scheduled_date": order.get("scheduled_date"),
		"eway_bill": order.get("order_eway") or (note or {}).get("eway_bill") or "",
		"dispatched": dispatched,
		"dn_docstatus": 1 if dispatched else 0,
		"dn_name": (note or {}).get("name") or "",
		"dispatch_date": order.get("order_dispatch_date") or (note or {}).get("dispatch_date") or (note or {}).get("posting_date"),
		"vehicle": order.get("order_vehicle") or (note or {}).get("vehicle") or "",
		"pipeline_stage": order.get("pipeline_stage") or "",
		"pipeline_stage_on": order.get("pipeline_stage_on"),
		"invoices": [
			{
				"name": row.get("name"),
				"date": row.get("posting_date"),
				"amount": row.get("rounded_total") or row.get("grand") or row.get("amount"),
				"rounded_total": row.get("rounded_total"),
				"grand": row.get("grand"),
				"net": row.get("net"),
				"outstanding": row.get("outstanding"),
				"paid": max(0.0, money(row.get("rounded_total") or row.get("grand") or row.get("amount")) - money(row.get("outstanding"))),
				"due_date": row.get("due_date"),
				"status": row.get("status"),
				"docstatus": row.get("docstatus") or 1,
				"pipeline_stage": row.get("pipeline_stage") or "",
				"pipeline_stage_on": row.get("pipeline_stage_on"),
				"goods_ready": row.get("goods_ready"),
				"dispatched": 0,
			}
			for row in billed_rows
		],
	}


def _invoice_fact(invoice, notes) -> dict:
	submitted = [row for row in notes if int(row.get("docstatus") or 0) == 1]
	note = _latest(submitted, "posting_date")
	drafts = [row for row in notes if int(row.get("docstatus") or 0) == 0]
	grand = money(invoice.get("grand") or invoice.get("amount"))
	outstanding = money(invoice.get("outstanding"))
	return {
		"kind": "invoice",
		"name": invoice.get("name"),
		"customer": invoice.get("customer"),
		"date": invoice.get("posting_date"),
		"amount": invoice.get("rounded_total") or invoice.get("grand") or invoice.get("amount"),
		"rounded_total": invoice.get("rounded_total"),
		"grand": invoice.get("grand"),
		"net": invoice.get("net"),
		"status": invoice.get("status"),
		"docstatus": 1,
		"billed": True,
		"invoice_name": invoice.get("name"),
		"invoice_date": invoice.get("posting_date"),
		"invoice_amount": invoice.get("amount"),
		"outstanding": outstanding,
		"paid": max(0.0, grand - outstanding),
		"due_date": invoice.get("due_date"),
		"goods_ready": bool(note) or flag_row(invoice, "goods_ready") or any(flag_row(row, "goods_ready") for row in drafts),
		"goods_ready_on": (note or {}).get("posting_date"),
		"dispatched": bool(note),
		"dn_docstatus": int((note or {}).get("docstatus") or 0),
		"dn_name": (note or {}).get("name") or "",
		"dispatch_date": (note or {}).get("dispatch_date") or (note or {}).get("posting_date"),
		"vehicle": (note or {}).get("vehicle") or "",
		"eway_bill": (note or {}).get("eway_bill") or "",
		"pipeline_stage": invoice.get("pipeline_stage") or "",
		"pipeline_stage_on": invoice.get("pipeline_stage_on"),
	}


def _quotation_fact(quote) -> dict:
	return {
		"kind": "quotation",
		"name": quote.get("name"),
		"customer": quote.get("customer"),
		"date": quote.get("transaction_date"),
		"amount": quote.get("amount"),
		"status": quote.get("status"),
		"docstatus": quote.get("docstatus") or 0,
		"pipeline_stage": quote.get("pipeline_stage") or "",
		"pipeline_stage_on": quote.get("pipeline_stage_on"),
	}


def flag_row(row, key) -> bool:
	value = row.get(key) if isinstance(row, dict) else None
	return str(value or "").strip().lower() in {"1", "true", "yes"}


def _latest(rows, field):
	chosen = None
	for row in rows or []:
		if chosen is None or str(row.get(field) or "") >= str(chosen.get(field) or ""):
			chosen = row
	return chosen


def _sales_orders(customers, company, start, end, division=None):
	if not frappe.db.table_exists("Sales Order"):
		return []
	columns = _columns("Sales Order")
	if "customer" not in columns or "transaction_date" not in columns:
		return []
	amount = _amount(columns)
	if not amount:
		return []
	goods = ", `custom_goods_ready` as goods_ready" if "custom_goods_ready" in columns else ", 0 as goods_ready"
	ready_on = _alias(columns, "custom_goods_ready_date", "goods_ready_date")
	scheduled = _alias(columns, "custom_goods_ready_scheduled_date", "scheduled_date")
	order_dispatch = _alias(columns, "custom_dispatch_date", "order_dispatch_date")
	order_eway = _alias(columns, "custom_eway_bill_no", "order_eway", "''")
	order_vehicle = _alias(columns, "custom_vehicle_no", "order_vehicle", "''")
	per_billed = ", `per_billed` as per_billed" if "per_billed" in columns else ", 0 as per_billed"
	status = ", `status` as status" if "status" in columns else ", '' as status"
	stage_sql = _stage_sql(columns)
	division_sql, division_params = _and_division(columns, division)
	rows = []
	for chunk in _chunks(customers):
		rows.extend(
			frappe.db.sql(
				f"""
				select `name`, `customer`, `transaction_date`, `docstatus`, {amount} as amount
					{status} {per_billed} {goods} {ready_on} {scheduled} {order_dispatch} {order_eway} {order_vehicle} {stage_sql}
				from `tabSales Order`
				where `docstatus` = 1 and `customer` in %s and `company` = %s
					and `transaction_date` between %s and %s
					{division_sql}
				""",
				(chunk, company, start, end, *division_params),
				as_dict=True,
			)
		)
	open_rows = []
	if "status" not in columns:
		return _unique(rows)
	for chunk in _chunks(customers):
		open_rows.extend(
			frappe.db.sql(
				f"""
				select `name`, `customer`, `transaction_date`, `docstatus`, {amount} as amount
					{status} {per_billed} {goods} {ready_on} {scheduled} {order_dispatch} {order_eway} {order_vehicle} {stage_sql}
				from `tabSales Order`
				where `docstatus` = 1 and `customer` in %s and `company` = %s
					and ifnull(`status`, '') not in ('Completed', 'Closed', 'Cancelled')
					and `transaction_date` >= %s
					{division_sql}
				""",
				(chunk, company, start, *division_params),
				as_dict=True,
			)
		)
	return _unique(rows + open_rows)


def _invoices(customers, company, start, end, division=None):
	if not frappe.db.table_exists("Sales Invoice"):
		return []
	columns = _columns("Sales Invoice")
	if "customer" not in columns or "posting_date" not in columns:
		return []
	amount = _amount(columns)
	if not amount:
		return []
	outstanding = "`outstanding_amount`" if "outstanding_amount" in columns else "0"
	due = "`due_date`" if "due_date" in columns else "null"
	is_return = "`is_return`" if "is_return" in columns else "0"
	grand = "`grand_total`" if "grand_total" in columns else amount
	rounded = "`rounded_total`" if "rounded_total" in columns else "0"
	net = "`base_net_total`" if "base_net_total" in columns else ("`net_total`" if "net_total" in columns else "0")
	status = "`status`" if "status" in columns else "''"
	stage_sql = _stage_sql(columns)
	goods = ", `custom_goods_ready` as goods_ready" if "custom_goods_ready" in columns else ""
	division_sql, division_params = _and_division(columns, division)
	rows = []
	for chunk in _chunks(customers):
		rows.extend(
			frappe.db.sql(
				f"""
				select `name`, `customer`, `posting_date`, `docstatus`,
					{amount} as amount, {grand} as grand, {rounded} as rounded_total, {net} as net,
					{outstanding} as outstanding,
					{due} as due_date, {is_return} as is_return, {status} as status
					{goods} {stage_sql}
				from `tabSales Invoice`
				where `docstatus` = 1 and `customer` in %s and `company` = %s
					and (
						`posting_date` between %s and %s
						or ifnull({outstanding}, 0) > 0
					)
					{division_sql}
				""",
				(chunk, company, start, end, *division_params),
				as_dict=True,
			)
		)
	return _unique(rows)


def _delivery_notes(customers, company, start, end, division=None):
	if not frappe.db.table_exists("Delivery Note"):
		return []
	columns = _columns("Delivery Note")
	if "customer" not in columns or "posting_date" not in columns:
		return []
	goods = ", `custom_goods_ready` as goods_ready" if "custom_goods_ready" in columns else ", 0 as goods_ready"
	dispatch_date = ", `custom_dispatch_date` as dispatch_date" if "custom_dispatch_date" in columns else ", null as dispatch_date"
	vehicle = ", `custom_vehicle_no` as vehicle" if "custom_vehicle_no" in columns else ", '' as vehicle"
	eway = _alias(columns, "custom_eway_bill_no", "eway_bill", "''")
	division_sql, division_params = _and_division(columns, division)
	rows = []
	for chunk in _chunks(customers):
		rows.extend(
			frappe.db.sql(
				f"""
				select `name`, `customer`, `posting_date`, `docstatus`
					{goods} {dispatch_date} {vehicle} {eway}
				from `tabDelivery Note`
				where `docstatus` < 2 and `customer` in %s and `company` = %s
					and `posting_date` between %s and %s
					{division_sql}
				""",
				(chunk, company, start, end, *division_params),
				as_dict=True,
			)
		)
	return rows


def _quotations(customers, company, start, end, division=None):
	if not frappe.db.table_exists("Quotation"):
		return []
	columns = _columns("Quotation")
	party = "party_name" if "party_name" in columns else ""
	if not party or "transaction_date" not in columns:
		return []
	amount = _amount(columns)
	if not amount:
		return []
	company_sql = "and `company` = %s" if "company" in columns else ""
	who = "and ifnull(`quotation_to`, 'Customer') = 'Customer'" if "quotation_to" in columns else ""
	stage_sql = _stage_sql(columns)
	division_sql, division_params = _and_division(columns, division)
	rows = []
	for chunk in _chunks(customers):
		params = [chunk, start, end]
		if company_sql:
			params.insert(1, company)
		params.extend(division_params)
		rows.extend(
			frappe.db.sql(
				f"""
				select `name`, `{party}` as customer, `transaction_date`, `docstatus`, `status`,
					{amount} as amount {stage_sql}
				from `tabQuotation`
				where `docstatus` < 2 and `{party}` in %s
					{company_sql} {who}
					and `transaction_date` between %s and %s
					and ifnull(`status`, '') not in ('Lost', 'Ordered', 'Expired', 'Cancelled')
					{division_sql}
				""",
				tuple(params),
				as_dict=True,
			)
		)
	return rows


def _pick_lists(customers, company, start, end, division=None):
	if not frappe.db.table_exists("Pick List") or not frappe.db.table_exists("Pick List Item"):
		return []
	item_columns = _columns("Pick List Item")
	head_columns = _columns("Pick List")
	if "sales_order" not in item_columns or "customer" not in head_columns:
		return []
	when = "pl.`date`" if "date" in head_columns else "pl.`creation`"
	company_sql = "and pl.`company` = %s" if "company" in head_columns else ""
	division_sql, division_params = _and_division(head_columns, division, "pl")
	rows = []
	for chunk in _chunks(customers):
		params = [chunk, start, end]
		if company_sql:
			params.insert(1, company)
		params.extend(division_params)
		rows.extend(
			frappe.db.sql(
				f"""
				select item.`sales_order` as sales_order, item.`parent` as name,
					{when} as posting_date, pl.`customer` as customer, pl.`docstatus` as docstatus
				from `tabPick List Item` item
				inner join `tabPick List` pl on pl.`name` = item.`parent`
				where pl.`docstatus` = 1 and pl.`customer` in %s
					{company_sql}
					and {when} between %s and %s
					and ifnull(item.`sales_order`, '') != ''
					{division_sql}
				""",
				tuple(params),
				as_dict=True,
			)
		)
	return rows


def _child_links(child_doctype, parents, order_field):
	links = {}
	if not parents or not frappe.db.table_exists(child_doctype):
		return links
	columns = _columns(child_doctype)
	if order_field not in columns:
		return links
	for chunk in _chunks(parents):
		for row in frappe.db.sql(
			f"""
			select parent, `{order_field}` as sales_order
			from `tab{child_doctype}`
			where parent in %s and ifnull(`{order_field}`, '') != ''
			""",
			(chunk,),
			as_dict=True,
		):
			links.setdefault(row.parent, [])
			if row.sales_order not in links[row.parent]:
				links[row.parent].append(row.sales_order)
	return links


def _delivery_links(parents):
	links = {}
	if not parents or not frappe.db.table_exists("Delivery Note Item"):
		return links
	columns = _columns("Delivery Note Item")
	order_field = "against_sales_order" if "against_sales_order" in columns else ""
	invoice_field = "against_sales_invoice" if "against_sales_invoice" in columns else ""
	if not order_field and not invoice_field:
		return links
	order_sql = f"`{order_field}`" if order_field else "''"
	invoice_sql = f"`{invoice_field}`" if invoice_field else "''"
	for chunk in _chunks(parents):
		for row in frappe.db.sql(
			f"""
			select parent, {order_sql} as sales_order, {invoice_sql} as sales_invoice
			from `tabDelivery Note Item`
			where parent in %s
			""",
			(chunk,),
			as_dict=True,
		):
			links.setdefault(row.parent, [])
			links[row.parent].append({"sales_order": row.sales_order or "", "sales_invoice": row.sales_invoice or ""})
	return links


def _primary_targets(customers, company, start) -> dict:
	found = {}
	if not customers or not frappe.db.table_exists("Customer Primary Target"):
		return found
	for chunk in _chunks(customers):
		for row in frappe.db.sql(
			"""
			select customer, target_amount, item_group, brand
			from `tabCustomer Primary Target`
			where company = %s and period_type = 'Monthly' and from_date = %s and customer in %s
			""",
			(company, start, chunk),
			as_dict=True,
		):
			whole = not clean_text(row.item_group) and not clean_text(row.brand)
			if row.customer in found and not whole:
				continue
			found[row.customer] = row.target_amount
	return found


def _primary_achieved(customers, company, start, end) -> dict:
	from melliflous_branding.distributor_records import _column, _signed_amount_sql, _wall

	found = {customer: 0.0 for customer in customers}
	if not customers or not frappe.db.table_exists("Sales Invoice"):
		return found
	columns = set(frappe.db.get_table_columns("Sales Invoice") or [])
	from melliflous_branding.desk_ux import effective_total_sql

	rounded = _column(columns, "rounded_total", "base_rounded_total", fallback="")
	grand = _column(columns, "grand_total", "base_grand_total", "base_net_total", "net_total", fallback=None)
	if not grand or grand == "null" or "posting_date" not in columns:
		return found
	amount = effective_total_sql(rounded if rounded and rounded != "null" else "", grand)
	signed = _signed_amount_sql(amount, _column(columns, "is_return", fallback="0"))
	company_sql = "and company = %s" if "company" in columns else ""
	for chunk in _chunks(customers):
		params = [start, end, chunk]
		if company_sql:
			params.append(company)
		for row in frappe.db.sql(
			f"""
			select customer, coalesce(sum({signed}), 0) as amount
			from `tabSales Invoice`
			where docstatus = 1 and posting_date between %s and %s and customer in %s
				{company_sql} {_wall()}
			group by customer
			""",
			tuple(params),
			as_dict=True,
		):
			found[row.customer] = money(row.amount)
	return found


def _secondary(customers, company, start, end) -> dict:
	found = {customer: {"achieved": 0.0, "target": None} for customer in customers}
	if not customers or not frappe.db.table_exists("Van") or not frappe.db.table_exists("Van Daily Report"):
		return found
	days = (end - start).days + 1 if start and end else 0
	van_columns = _columns("Van")
	if "distributor" not in van_columns:
		return found
	company_sql = "and company = %s" if "company" in van_columns else ""
	type_sql = "and ifnull(van_type, '') = 'Distributor Van'" if "van_type" in van_columns else ""
	daily_sql = "ifnull(daily_target, 0)" if "daily_target" in van_columns else "0"
	params = [tuple(customers)]
	if company_sql:
		params.append(company)
	vans = frappe.db.sql(
		f"""
		select name, distributor, {daily_sql} as daily_target
		from `tabVan`
		where distributor in %s {type_sql}
			{company_sql}
		""",
		tuple(params),
		as_dict=True,
	)
	if not vans:
		return found
	by_van = {row.name: row.distributor for row in vans}
	daily = {}
	for row in vans:
		daily[row.distributor] = money(daily.get(row.distributor)) + money(row.daily_target)
	report_columns = _columns("Van Daily Report")
	report_company = "and company = %s" if "company" in report_columns else ""
	report_params = [tuple(by_van), start, end]
	if report_company:
		report_params.append(company)
	reports = frappe.db.sql(
		f"""
		select name, van, date, docstatus, ifnull(sales, 0) as sales, ifnull(target, 0) as target,
			ifnull(entry_mode, '') as entry_mode
		from `tabVan Daily Report`
		where docstatus = 1 and van in %s and date between %s and %s
			{report_company}
		""",
		tuple(report_params),
		as_dict=True,
	)
	by_distributor_reports = {customer: [] for customer in customers}
	report_names = []
	for row in reports:
		owner = by_van.get(row.van)
		if owner in by_distributor_reports:
			by_distributor_reports[owner].append(row)
			report_names.append(row.name)
	lines_by_report = _van_lines(report_names)
	for customer, rows in by_distributor_reports.items():
		lines = []
		for row in rows:
			for line in lines_by_report.get(row.name) or []:
				lines.append(
					{
						"date": row.date,
						"entry_mode": row.entry_mode,
						"docstatus": 1,
						"qty": line.get("qty"),
						"rate": line.get("rate"),
						"amount": line.get("amount"),
					}
				)
		figure = secondary_figures(lines, rows, [daily.get(customer, 0)], days)
		found[customer] = {"achieved": figure["achieved"], "target": figure["target"]}
	return found


def _van_lines(reports):
	found = {}
	if not reports or not frappe.db.table_exists("Van Daily Report Item"):
		return found
	for chunk in _chunks(reports):
		for row in frappe.db.sql(
			"""
			select parent, qty, rate, amount
			from `tabVan Daily Report Item`
			where parent in %s and parenttype = 'Van Daily Report'
			""",
			(chunk,),
			as_dict=True,
		):
			found.setdefault(row.parent, []).append(row)
	return found


def _mapped_note(source):
	mapper = None
	try:
		if source.doctype == "Sales Order":
			from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note as mapper
		else:
			from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_delivery_note as mapper
	except Exception:
		mapper = None
	if mapper:
		mapped = mapper(source.name)
		if isinstance(mapped, dict):
			mapped = frappe.get_doc(mapped)
		mapped.docstatus = 0
		return mapped
	return frappe.get_doc(delivery_note_draft(_plain_source(source), {}, getdate(frappe.utils.today())))


def _plain_source(doc) -> dict:
	items = []
	for row in doc.get("items") or []:
		items.append(
			{
				"item_code": row.get("item_code"),
				"item_name": row.get("item_name"),
				"qty": row.get("qty"),
				"rate": row.get("rate"),
				"warehouse": row.get("warehouse"),
				"uom": row.get("uom"),
				"so_detail": row.get("name") if doc.doctype == "Sales Order" else row.get("so_detail"),
				"si_detail": row.get("name") if doc.doctype == "Sales Invoice" else row.get("si_detail"),
				"against_sales_order": doc.name if doc.doctype == "Sales Order" else row.get("sales_order"),
				"against_sales_invoice": doc.name if doc.doctype == "Sales Invoice" else row.get("sales_invoice"),
			}
		)
	return {
		"doctype": doc.doctype,
		"name": doc.name,
		"customer": doc.get("customer"),
		"company": doc.get("company"),
		"items": items,
	}


def selling_customer_names(company, division=None) -> list:
	"""Customers with a non-cancelled quotation, order, or invoice for this company."""
	names = []
	for row in _selling_customers(company, division):
		customer = clean_text(row.get("customer"))
		if customer and customer not in names:
			names.append(customer)
	return names


def _selling_customers(company, division) -> list:
	"""One row per non-cancelled selling document in this company and division."""
	rows = []
	specs = (
		("Quotation", "party_name"),
		("Sales Order", "customer"),
		("Sales Invoice", "customer"),
	)
	for doctype, party in specs:
		if not frappe.db.table_exists(doctype):
			continue
		columns = _columns(doctype)
		if party not in columns:
			continue
		name_sql = "doc.`customer_name`" if "customer_name" in columns else "''"
		territory_sql = "doc.`territory`" if "territory" in columns else "''"
		params = []
		company_sql = ""
		if company and "company" in columns:
			company_sql = "and doc.`company` = %s"
			params.append(company)
		division_sql = ""
		if division and "division" in columns:
			division_sql = "and doc.`division` = %s"
			params.append(division)
		who = ""
		if doctype == "Quotation" and "quotation_to" in columns:
			who = "and ifnull(doc.`quotation_to`, 'Customer') = 'Customer'"
		found = frappe.db.sql(
			f"""
			select doc.`{party}` as customer, {name_sql} as customer_name,
				{territory_sql} as territory, doc.`docstatus` as docstatus
			from `tab{doctype}` doc
			where doc.`docstatus` < 2 and ifnull(doc.`{party}`, '') != ''
				{company_sql} {division_sql} {who}
			""",
			tuple(params),
			as_dict=True,
		)
		for row in found or []:
			rows.append(
				{
					"customer": clean_text(row.customer),
					"customer_name": clean_text(row.customer_name),
					"territory": clean_text(row.territory),
					"company": company,
					"docstatus": row.docstatus,
					"doctype": doctype,
				}
			)
	return _label_customers(rows)


def _label_customers(rows) -> list:
	missing = []
	for row in rows:
		customer = clean_text(row.get("customer"))
		if customer and (not clean_text(row.get("customer_name")) or not clean_text(row.get("territory"))):
			if customer not in missing:
				missing.append(customer)
	labels = _customer_labels(missing)
	for row in rows:
		detail = labels.get(clean_text(row.get("customer"))) or {}
		if not clean_text(row.get("customer_name")):
			row["customer_name"] = clean_text(detail.get("customer_name"))
		if not clean_text(row.get("territory")):
			row["territory"] = clean_text(detail.get("territory"))
	return rows


def _customer_labels(names) -> dict:
	if not names or not frappe.db.table_exists("Customer"):
		return {}
	fields = ["name", "customer_name"]
	if frappe.db.has_column("Customer", "territory"):
		fields.append("territory")
	found = {}
	for chunk in _chunks(names):
		for row in frappe.get_list(
			"Customer",
			filters={"name": ["in", list(chunk)]},
			fields=fields,
			limit_page_length=len(chunk),
		):
			found[row.name] = row
	return found


def _and_division(columns, division, alias="") -> tuple:
	"""Qualified division predicate. Empty when this table has no division, or none is selected."""
	if not division or "division" not in (columns or []):
		return "", []
	column = f"{alias}.`division`" if alias else "`division`"
	return f"and {column} = %s", [division]


def _alias(columns, field, alias, blank="null") -> str:
	if field in columns:
		return f", `{field}` as {alias}"
	return f", {blank} as {alias}"


def _columns(doctype) -> set:
	return set(frappe.db.get_table_columns(doctype) or [])


def _stage_sql(columns) -> str:
	stage = ", `custom_pipeline_stage` as pipeline_stage" if "custom_pipeline_stage" in columns else ", '' as pipeline_stage"
	when = (
		", `custom_pipeline_stage_on` as pipeline_stage_on"
		if "custom_pipeline_stage_on" in columns
		else ", null as pipeline_stage_on"
	)
	return stage + when


def _amount(columns) -> str | None:
	for name in ("base_net_total", "net_total", "base_grand_total", "grand_total"):
		if name in columns:
			return f"`{name}`"
	return None


def _chunks(values, size=300):
	values = list(values or [])
	return [tuple(values[index : index + size]) for index in range(0, len(values), size)]


def _unique(rows):
	seen = set()
	chosen = []
	for row in rows:
		if row.name in seen:
			continue
		seen.add(row.name)
		chosen.append(row)
	return chosen
