# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Bulk Invoice desk page. Draft Sales Invoices, one per customer.

Lists and inserts go through the signed-in user's permissions. System Manager
and AJ are not limited by Company or Customer User Permissions; everyone else
is. The document name is left blank so the existing invoice-number hook can
assign the next serial. Creating and submitting never pass ignore_permissions.
The sidebar link is saved on migrate the same way as the other desk links.
"""

from __future__ import annotations

import base64
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, flt

from melliflous_branding.access import require_desk_user
from melliflous_branding.branding import choose_company
from melliflous_branding.bulk_invoices import (
	clean,
	fold,
	index_customers,
	index_items,
	line_rate,
	money,
	progress_label,
	run_batch,
	sees_every_company,
	short_error,
	should_queue,
	template_csv,
	template_xlsx,
	validate_batch,
)
from melliflous_branding.bulk_invoices import read_upload as read_sheet
from melliflous_branding.customer_records import customer_billing
from melliflous_branding.invoices import (
	ITEM_TAX_5,
	InvoiceError,
	choose_company_taxes,
	exclusive_rate,
)

API_QUEUE = "long"
PAGE_LINK = "bulk-invoice"


class BulkInvoiceError(Exception):
	"""One invoice in the batch cannot be saved. The others still run."""


@frappe.whitelist()
def form_context() -> dict:
	"""Companies, price lists, vans, and whether this user may submit."""
	_require_read()
	companies = _companies()
	saved = frappe.defaults.get_user_default("company")
	company = choose_company(saved, companies) or ""
	options = _company_choices(company) if company else _empty_choices()
	return {
		"companies": companies,
		"company": company,
		"unrestricted": _unrestricted(),
		"can_create": bool(frappe.has_permission("Sales Invoice", "create")),
		"can_submit": bool(frappe.has_permission("Sales Invoice", "submit")),
		"customer_company_field": _linked_company_field("Customer"),
		**options,
	}


@frappe.whitelist()
def company_options(company=None) -> dict:
	"""Price lists, vans, and sales people for one company the user may bill."""
	_require_read()
	company = clean(company)
	_require_company_access(company)
	return {"company": company, **_company_choices(company)}


@frappe.whitelist()
def line_quote(item_code=None, price_list=None, customer=None, company=None, qty=1) -> dict:
	"""Rate before GST for one grid row. A missing price is reported, not thrown."""
	_require_read()
	item_code = clean(item_code)
	price_list = clean(price_list)
	company = clean(company)
	if company:
		_require_company_access(company)
	if not item_code or not _visible("Item", item_code):
		frappe.throw(_("That item is not on this site."))
	quoted = _quote(item_code, price_list, clean(customer), company, qty or 1)
	return {
		"item_code": quoted["item_code"],
		"item_name": quoted["item_name"],
		"rate": quoted["rate"],
		"uom": quoted["uom"],
		"missing": not quoted["rate"],
	}


@frappe.whitelist()
def last_invoice_items(customer=None, company=None) -> dict:
	"""Items and quantities from the customer's latest draft or submitted invoice."""
	_require_read()
	company = clean(company)
	_require_company_access(company)
	party = _require_customer(customer, company)
	rows = _permitted_list(
		"Sales Invoice",
		filters={"customer": party, "company": company, "docstatus": ["in", [0, 1]]},
		fields=["name", "posting_date"],
		order_by="posting_date desc, creation desc",
		limit=1,
	)
	if not rows:
		return {"customer": party, "invoice": None, "items": []}
	with _company_view():
		doc = frappe.get_doc("Sales Invoice", rows[0].name)
	items = []
	for row in doc.items or []:
		discount = flt(row.discount_percentage) if row.get("discount_percentage") else 0
		items.append(
			{
				"item_code": row.item_code,
				"qty": flt(row.qty),
				"discount": discount or None,
			}
		)
	return {"customer": party, "invoice": doc.name, "items": items}


@frappe.whitelist()
def template_file(kind="xlsx") -> dict:
	"""Excel or CSV template. Rate, discount, and invoice date are optional."""
	_require_read()
	if clean(kind).casefold() == "csv":
		payload = template_csv().encode("utf-8")
		filename = "bulk-invoice-template.csv"
		mime = "text/csv"
	else:
		payload = template_xlsx()
		filename = "bulk-invoice-template.xlsx"
		mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
	return {"filename": filename, "mime": mime, "data": base64.b64encode(payload).decode("ascii")}


@frappe.whitelist(methods=["POST"])
def read_upload(
	filename=None, data=None, company=None, posting_date=None, price_list=None, van=None, sales_person=None
) -> dict:
	"""Validate a sheet. Does not create invoices."""
	_require_read()
	parsed = read_sheet(filename, _decode(data))
	if parsed.get("errors") and not parsed.get("rows"):
		return _invalid(parsed["errors"])
	prepared = _prepare(
		{
			"company": company,
			"posting_date": posting_date,
			"price_list": price_list,
			"van": van,
			"sales_person": sales_person,
			"rows": parsed.get("rows") or [],
		}
	)
	prepared["rows"] = parsed.get("rows") or []
	return prepared


@frappe.whitelist(methods=["POST"])
def create_drafts(payload=None) -> dict:
	"""Validate, then insert draft Sales Invoices. More than 20 runs in the background."""
	user = _require_create()
	prepared = _prepare(_json(payload))
	if not prepared["ok"]:
		return prepared
	invoices = prepared["invoices"]
	if should_queue(len(invoices)):
		return _enqueue_create(user, prepared)
	result = _create_many(invoices, prepared["header"], commit=False)
	result.update(
		{"ok": True, "status": "finished", "queued": False, "job_id": None, "errors": [], "action": "create"}
	)
	return result


@frappe.whitelist(methods=["POST"])
def submit_selected(names=None, confirmed=0) -> dict:
	"""Submit drafts the user ticked. Refused without an explicit confirmation."""
	user = require_desk_user()
	if not frappe.has_permission("Sales Invoice", "submit"):
		frappe.throw(_("You are not allowed to submit a Sales Invoice."), frappe.PermissionError)
	if cint(confirmed) != 1:
		frappe.throw(_("Confirm submit before these invoices are filed."))
	chosen = _name_list(names)
	if not chosen:
		frappe.throw(_("Select an invoice first."))
	if should_queue(len(chosen)):
		return _enqueue_submit(user, chosen)
	result = _submit_many(chosen, commit=False)
	result.update(
		{"ok": True, "status": "finished", "queued": False, "job_id": None, "errors": [], "action": "submit"}
	)
	return result


@frappe.whitelist()
def job_status(job_id=None) -> dict:
	"""Progress for a bulk job this user started."""
	user = require_desk_user()
	job_id = clean(job_id)
	found = _read_progress(user, job_id)
	if not found:
		return {
			"ok": False,
			"status": "missing",
			"queued": False,
			"job_id": job_id,
			"done": 0,
			"total": 0,
			"created": [],
			"failed": [],
			"errors": [{"row": 0, "message": _("That job is no longer available.")}],
			"label": progress_label(0, 0),
		}
	return found


def run_create_job(owner, bulk_job, payload) -> None:
	"""Background worker. Runs as the user who asked, so their permissions still apply."""
	_become(owner)
	try:
		prepared = _prepare(payload)
		if not prepared["ok"]:
			_write_progress(
				owner, bulk_job, {**prepared, "status": "finished", "queued": False, "action": "create"}
			)
			return
		invoices = prepared["invoices"]
		_write_progress(
			owner,
			bulk_job,
			{
				"ok": True,
				"status": "running",
				"queued": True,
				"action": "create",
				"done": 0,
				"total": len(invoices),
				"created": [],
				"failed": [],
				"errors": [],
			},
		)

		def on_step(step):
			_write_progress(
				owner,
				bulk_job,
				{"ok": True, "status": "running", "queued": True, "action": "create", "errors": [], **step},
			)

		result = _create_many(invoices, prepared["header"], commit=True, on_step=on_step)
		_write_progress(
			owner,
			bulk_job,
			{"ok": True, "status": "finished", "queued": False, "action": "create", "errors": [], **result},
		)
	except Exception as exc:
		frappe.logger("melliflous_branding").exception("Bulk invoice job failed")
		_write_progress(
			owner,
			bulk_job,
			{
				"ok": False,
				"status": "finished",
				"queued": False,
				"done": 0,
				"total": 0,
				"created": [],
				"failed": [],
				"action": "create",
				"errors": [{"row": 0, "message": short_error(exc)}],
			},
		)
		_rollback_quietly()


def run_submit_job(owner, bulk_job, names) -> None:
	"""Submit a large selection as the user who confirmed it."""
	_become(owner)
	try:
		chosen = _name_list(names)
		_write_progress(
			owner,
			bulk_job,
			{
				"ok": True,
				"status": "running",
				"queued": True,
				"action": "submit",
				"done": 0,
				"total": len(chosen),
				"created": [],
				"failed": [],
				"errors": [],
			},
		)

		def on_step(step):
			_write_progress(
				owner,
				bulk_job,
				{"ok": True, "status": "running", "queued": True, "action": "submit", "errors": [], **step},
			)

		result = _submit_many(chosen, commit=True, on_step=on_step)
		_write_progress(
			owner,
			bulk_job,
			{"ok": True, "status": "finished", "queued": False, "action": "submit", "errors": [], **result},
		)
	except Exception as exc:
		frappe.logger("melliflous_branding").exception("Bulk submit job failed")
		_write_progress(
			owner,
			bulk_job,
			{
				"ok": False,
				"status": "finished",
				"queued": False,
				"action": "submit",
				"done": 0,
				"total": 0,
				"created": [],
				"failed": [],
				"errors": [{"row": 0, "message": short_error(exc)}],
			},
		)
		_rollback_quietly()


def ensure_bulk_invoice_link() -> None:
	"""One sidebar link. Safe to run again. Does not add a module."""
	if not frappe.db.table_exists("Sidebar Item") or not frappe.db.exists("Sidebar", "Melliflous Branding"):
		return
	if frappe.db.exists("Sidebar Item", {"parent": "Melliflous Branding", "link_to": PAGE_LINK}):
		return
	doc = frappe.get_doc("Sidebar", "Melliflous Branding")
	doc.append(
		"items",
		{
			"type": "Link",
			"label": "Bulk Invoice",
			"link_type": "Page",
			"link_to": PAGE_LINK,
			"icon": "files",
		},
	)
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)


def _prepare(payload) -> dict:
	payload = _json(payload) or {}
	header = {
		"company": clean(payload.get("company")),
		"posting_date": payload.get("posting_date"),
		"price_list": clean(payload.get("price_list")),
		"van": clean(payload.get("van")),
		"sales_person": clean(payload.get("sales_person")),
	}
	rows = [_entry(row) for row in (payload.get("rows") or [])]
	context = _validation_context(header, rows)
	checked = validate_batch(rows, context)
	checked["header"] = header
	checked["queued"] = False
	checked["job_id"] = None
	checked["created"] = []
	checked["failed"] = []
	checked["done"] = 0
	checked["total"] = checked.get("planned") or 0
	checked["label"] = ""
	if not checked["ok"]:
		checked["status"] = "invalid"
	return checked


def _validation_context(header, rows) -> dict:
	company = header["company"]
	unrestricted = _unrestricted()
	companies = _companies()
	customer_labels = _labels(rows, "customer")
	item_labels = _labels(rows, "item_code")
	customers, known = _customer_maps(customer_labels)
	items = _item_map(item_labels)
	prices = _price_map(header["price_list"], [row["item_code"] for row in items.values()])
	blocked = _blocked_customers(customers)
	van = _party_status("Van", header["van"])
	person = _party_status("Sales Person", header["sales_person"])
	price_found = True
	if header["price_list"]:
		price_found = fold(header["price_list"]) in {fold(name) for name in _price_list_names(company)}
	context = {
		"company": company,
		"posting_date": header["posting_date"],
		"price_list": header["price_list"],
		"van": header["van"],
		"sales_person": header["sales_person"],
		"permitted_companies": companies,
		"unrestricted": unrestricted,
		"company_found": (not company)
		or (not unrestricted)
		or fold(company) in {fold(name) for name in companies},
		"customers": customers,
		"known_customers": known,
		"items": items,
		"prices": prices,
		"blocked": blocked,
		"price_list_found": price_found,
		"van_found": van["found"],
		"van_company": van["company"],
		"sales_person_found": person["found"],
		"sales_person_company": person["company"],
	}
	return context


def _create_many(invoices, header, commit=False, on_step=None) -> dict:
	def create_one(invoice):
		name = _insert_invoice(invoice, header)
		if commit:
			frappe.db.commit()
		return name

	return run_batch(invoices, create_one, on_step=on_step)


def _submit_many(names, commit=False, on_step=None) -> dict:
	invoices = [{"name": name, "customer": "", "posting_date": ""} for name in names]

	def submit_one(invoice):
		name = _submit_one(invoice["name"])
		if commit:
			frappe.db.commit()
		return name

	return run_batch(invoices, submit_one, on_step=on_step)


def _insert_invoice(invoice, header) -> str:
	"""Insert one draft. The autoname hook assigns the sequential invoice number."""
	_savepoint("bulk_inv")
	try:
		with _company_view():
			lines = [
				_prepare_line(row, header["price_list"], invoice["customer"], header["company"])
				for row in (invoice.get("items") or [])
			]
			doc = _build_doc(invoice, header, lines)
			# Name stays blank. assign_invoice_number fills the next serial on insert.
			doc.insert()
			return doc.name
	except Exception:
		_clear_messages()
		_rollback_savepoint("bulk_inv")
		raise


def _submit_one(name) -> str:
	if not frappe.has_permission("Sales Invoice", "submit"):
		raise BulkInvoiceError("You are not allowed to submit a Sales Invoice.")
	_savepoint("bulk_sub")
	try:
		with _company_view():
			if not _unrestricted() and not frappe.has_permission("Sales Invoice", "submit", name):
				raise BulkInvoiceError(f"You are not allowed to submit {name}.")
			doc = frappe.get_doc("Sales Invoice", name)
			status = int(doc.docstatus or 0)
			if status == 1:
				raise BulkInvoiceError(f"{name} is already submitted.")
			if status == 2:
				raise BulkInvoiceError(f"{name} is cancelled.")
			doc.submit()
			return doc.name
	except Exception:
		_clear_messages()
		_rollback_savepoint("bulk_sub")
		raise


def _prepare_line(row, price_list, customer, company) -> dict:
	"""Typed rate is stored as entered. A blank rate uses the price list.

	Classic 5 percent lists are GST-inclusive, so only the list price is
	divided by 1.05. A rate typed on the row is already the invoice rate.
	"""
	quoted = _quote(row.get("item_code"), price_list, customer, company, row.get("qty") or 1)
	override = row.get("rate")
	if override is None:
		if not quoted["rate"]:
			raise BulkInvoiceError(f"Item {row.get('item_code')} has no price on {price_list}. Enter a rate.")
		base = quoted["rate"]
	else:
		base = money(override)
	discount = row.get("discount")
	return {
		"item_code": quoted["item_code"] or row.get("item_code"),
		"qty": row.get("qty"),
		"uom": row.get("uom") or quoted["uom"],
		"base_rate": base,
		"discount": discount,
		"rate": line_rate(base, discount),
		"item_tax_template": row.get("item_tax_template") or quoted["item_tax_template"],
	}


def _build_doc(invoice, header, lines):
	company = header["company"]
	posting_date = invoice["posting_date"]
	price_list = header["price_list"]
	doc = frappe.new_doc("Sales Invoice")
	doc.company = company
	doc.customer = invoice["customer"]
	doc.posting_date = posting_date
	doc.due_date = posting_date
	doc.selling_price_list = price_list
	doc.update_stock = 0
	if doc.meta.has_field("set_posting_time"):
		doc.set_posting_time = 1
	if header.get("van") and doc.meta.has_field("custom_van"):
		doc.custom_van = header["van"]
	if hasattr(doc, "set_missing_values"):
		doc.set_missing_values()
	doc.company = company
	doc.customer = invoice["customer"]
	doc.posting_date = posting_date
	doc.selling_price_list = price_list
	doc.update_stock = 0
	if doc.meta.has_field("set_posting_time"):
		doc.set_posting_time = 1
	if not doc.get("due_date"):
		doc.due_date = posting_date
	if header.get("van") and doc.meta.has_field("custom_van"):
		doc.custom_van = header["van"]
	if doc.meta.has_field("ignore_pricing_rule"):
		doc.ignore_pricing_rule = 1
	doc.items = []
	for line in lines:
		child = {
			"item_code": line["item_code"],
			"qty": line["qty"],
			"rate": line["rate"],
			"price_list_rate": line["base_rate"],
			"uom": line["uom"] or None,
			"item_tax_template": line["item_tax_template"] or None,
		}
		if line.get("discount") not in (None, ""):
			child["discount_percentage"] = line["discount"]
		doc.append("items", child)
	if header.get("sales_person") and doc.meta.has_field("sales_team"):
		doc.sales_team = []
		doc.append(
			"sales_team",
			{"sales_person": header["sales_person"], "allocated_percentage": 100},
		)
	for child, line in zip(doc.items, lines, strict=True):
		child.rate = line["rate"]
		child.price_list_rate = line["base_rate"]
		if line.get("discount") not in (None, ""):
			child.discount_percentage = line["discount"]
		if line.get("item_tax_template"):
			child.item_tax_template = line["item_tax_template"]
	_apply_taxes(doc, [line.get("item_tax_template") for line in lines], company)
	if hasattr(doc, "calculate_taxes_and_totals"):
		doc.calculate_taxes_and_totals()
	return doc


def _apply_taxes(doc, templates, company) -> None:
	plan = choose_company_taxes(company, templates, _company_tax_template(company))
	doc.flags.melliflous_tax_missing = bool(plan.get("missing"))
	chosen = plan.get("template")
	if not chosen or not frappe.db.exists("Sales Taxes and Charges Template", chosen):
		return
	doc.taxes_and_charges = chosen
	try:
		from erpnext.controllers.accounts_controller import get_taxes_and_charges

		doc.taxes = []
		for tax in get_taxes_and_charges("Sales Taxes and Charges Template", chosen):
			doc.append("taxes", tax)
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not copy the tax template %s", chosen)


def _quote(item_code, price_list, customer, company, qty) -> dict:
	item_code = clean(item_code)
	details = {}
	if item_code and price_list and company:
		currency = frappe.db.get_value("Company", company, "default_currency") or "INR"
		args = {
			"item_code": item_code,
			"company": company,
			"customer": customer,
			"price_list": price_list,
			"qty": flt(qty) or 1,
			"doctype": "Sales Invoice",
			"currency": currency,
			"conversion_rate": 1,
			"plc_conversion_rate": 1,
			"update_stock": 0,
		}
		try:
			from erpnext.stock.get_item_details import get_item_details

			details = dict(get_item_details(args) or {})
		except Exception:
			_clear_messages()
			frappe.logger("melliflous_branding").exception("Bulk invoice price failed for %s", item_code)
	raw = flt(details.get("price_list_rate") or details.get("rate") or 0)
	if not raw:
		raw = _fallback_price(item_code, price_list, customer)
	template = clean(details.get("item_tax_template")) or _item_tax_template(item_code)
	percent = _tax_percent(template)
	try:
		rate = exclusive_rate(raw, price_list, percent) if raw else 0
	except InvoiceError:
		rate = 0
	uom = clean(details.get("uom") or details.get("stock_uom"))
	if not uom and item_code:
		uom = clean(frappe.db.get_value("Item", item_code, "stock_uom"))
	return {
		"item_code": item_code,
		"item_name": clean(details.get("item_name")) or item_code,
		"rate": rate,
		"uom": uom,
		"item_tax_template": template,
		"tax_percent": percent,
	}


def _fallback_price(item_code, price_list, customer) -> float:
	if not item_code or not price_list or not frappe.db.exists("DocType", "Item Price"):
		return 0
	rows = _permitted_list(
		"Item Price",
		filters={"item_code": item_code, "price_list": price_list, "selling": 1},
		fields=["price_list_rate", "customer"],
		limit=20,
	)
	specific = [
		flt(row.price_list_rate)
		for row in rows
		if clean(row.customer) == customer and flt(row.price_list_rate) > 0
	]
	if specific:
		return specific[0]
	general = [
		flt(row.price_list_rate) for row in rows if not clean(row.customer) and flt(row.price_list_rate) > 0
	]
	return general[0] if general else 0


def _item_tax_template(item_code) -> str:
	if not item_code or not frappe.db.exists("DocType", "Item Tax"):
		return ""
	try:
		rows = frappe.get_list(
			"Item Tax",
			filters={"parent": item_code},
			fields=["item_tax_template"],
			limit=5,
		)
	except Exception:
		return ""
	for row in rows:
		if fold(row.item_tax_template) == fold(ITEM_TAX_5):
			return row.item_tax_template
	return clean(rows[0].item_tax_template) if rows else ""


def _tax_percent(template):
	name = clean(template)
	if not name:
		return None
	if fold(name) == fold(ITEM_TAX_5):
		return 5
	if not frappe.db.exists("Item Tax Template", name):
		return None
	try:
		rows = frappe.get_list(
			"Item Tax Template Detail",
			filters={"parent": name},
			fields=["tax_rate"],
			limit=20,
		)
	except Exception:
		return None
	if not rows:
		return None
	return sum(flt(row.tax_rate) for row in rows)


def _customer_maps(labels):
	if not labels or not frappe.db.exists("DocType", "Customer"):
		return {}, {}
	company_field = _linked_company_field("Customer")
	fields = ["name", "customer_name"] + ([company_field] if company_field else [])
	rows = _permitted_list(
		"Customer",
		or_filters=[["name", "in", labels], ["customer_name", "in", labels]],
		fields=fields,
		limit=0,
	)
	shaped = [
		{
			"name": row.name,
			"customer_name": row.customer_name,
			"company": clean(row.get(company_field)) if company_field else "",
		}
		for row in rows
	]
	allowed = index_customers(shaped)
	known = {}
	if _unrestricted():
		return allowed, known
	for label in labels:
		if fold(label) in allowed:
			continue
		found = _customer_exists(label, company_field, fields)
		if not found:
			continue
		payload = {"name": found["name"], "company": found.get("company") or ""}
		known[fold(label)] = payload
		known.setdefault(fold(found["name"]), payload)
	return allowed, known


def _customer_exists(label, company_field, fields):
	"""Tell a missing customer from one this user is not allowed to bill.

	The row is not returned to the browser. Only the company name can appear
	in the validation error.
	"""
	row = frappe.db.get_value("Customer", label, fields, as_dict=True)
	if not row:
		row = frappe.db.get_value("Customer", {"customer_name": label}, fields, as_dict=True)
	if not row:
		return None
	return {
		"name": row.name,
		"company": clean(row.get(company_field)) if company_field else "",
	}


def _item_map(labels) -> dict:
	if not labels or not frappe.db.exists("DocType", "Item"):
		return {}
	rows = _permitted_list(
		"Item",
		or_filters=[["name", "in", labels], ["item_name", "in", labels]],
		fields=["name", "item_name", "disabled", "stock_uom"],
		limit=0,
	)
	return index_items(
		[
			{
				"item_code": row.name,
				"item_name": row.item_name,
				"disabled": row.disabled,
				"stock_uom": row.stock_uom,
				"rate": None,
			}
			for row in rows
		]
	)


def _price_map(price_list, codes) -> dict:
	codes = [clean(code) for code in codes if clean(code)]
	if not codes or not price_list or not frappe.db.exists("DocType", "Item Price"):
		return {}
	rows = _permitted_list(
		"Item Price",
		filters={"price_list": price_list, "item_code": ["in", codes], "selling": 1},
		fields=["item_code", "price_list_rate", "customer"],
		limit=0,
	)
	prices = {}
	for row in rows:
		code = fold(row.item_code)
		rate = row.price_list_rate
		party = clean(row.customer)
		if party:
			key = (code, fold(party))
			if key not in prices or not _positive(prices[key]):
				prices[key] = rate
		elif code not in prices or not _positive(prices.get(code)):
			prices[code] = rate
	return prices


def _positive(value) -> bool:
	try:
		return flt(value) > 0
	except Exception:
		return False


def _blocked_customers(customers) -> dict:
	blocked = {}
	for payload in (customers or {}).values():
		name = payload.get("name")
		if not name or fold(name) in blocked:
			continue
		info = customer_billing(name)
		if info.get("message"):
			blocked[fold(name)] = info["message"]
	return blocked


def _companies() -> list[str]:
	if not frappe.db.exists("DocType", "Company"):
		return []
	if _unrestricted():
		return _permitted_list("Company", pluck="name", order_by="name asc", limit=0) or []
	from melliflous_branding.companies import get_permitted_companies

	return get_permitted_companies()


def _company_choices(company) -> dict:
	names = _price_list_names(company)
	preferred = "Standard Selling"
	selected = next((name for name in names if fold(name) == fold(preferred)), names[0] if names else "")
	tax = _tax_note(company)
	return {
		"price_lists": names,
		"price_list": selected,
		"vans": _option_names("Van", company),
		"sales_persons": _sales_persons(company),
		"tax_template": tax["template"],
		"tax_warning": tax["warning"],
	}


def _company_tax_template(company) -> str:
	if not company or not frappe.db.exists("DocType", "Sales Taxes and Charges Template"):
		return ""
	rows = frappe.get_list(
		"Sales Taxes and Charges Template",
		filters={"company": company, "disabled": 0},
		fields=["name", "is_default"],
		limit=20,
	)
	for row in rows:
		if row.is_default:
			return row.name
	return rows[0].name if rows else ""


def _tax_note(company) -> dict:
	template = _company_tax_template(company)
	if template or not company:
		return {"template": template, "warning": ""}
	return {
		"template": "",
		"warning": _(
			"{0} has no Sales Taxes template. Invoices are saved without GST until one is set."
		).format(company),
	}


def _empty_choices() -> dict:
	return {"price_lists": [], "price_list": "", "vans": [], "sales_persons": []}


def _price_list_names(company) -> list[str]:
	if not frappe.db.exists("DocType", "Price List"):
		return []
	company_field = _linked_company_field("Price List")
	fields = ["name"] + ([company_field] if company_field else [])
	filters = {"selling": 1}
	if "enabled" in _columns("Price List"):
		filters["enabled"] = 1
	rows = _permitted_list("Price List", filters=filters, fields=fields, order_by="name asc", limit=0)
	names = []
	for row in rows:
		if company_field and company and clean(row.get(company_field)):
			if fold(row.get(company_field)) != fold(company):
				continue
		names.append(row.name)
	return names


def _option_names(doctype, company) -> list[str]:
	if not frappe.db.exists("DocType", doctype):
		return []
	company_field = _linked_company_field(doctype)
	filters = {}
	if company_field and company:
		filters[company_field] = company
	if "enabled" in _columns(doctype):
		filters["enabled"] = 1
	elif "disabled" in _columns(doctype):
		filters["disabled"] = 0
	return _permitted_list(doctype, filters=filters, pluck="name", order_by="name asc", limit=0) or []


def _sales_persons(company) -> list[dict]:
	if not frappe.db.exists("DocType", "Sales Person"):
		return []
	company_field = _linked_company_field("Sales Person")
	fields = ["name", "sales_person_name"] + ([company_field] if company_field else [])
	filters = {}
	if "enabled" in _columns("Sales Person"):
		filters["enabled"] = 1
	rows = _permitted_list("Sales Person", filters=filters, fields=fields, order_by="name asc", limit=0)
	people = []
	for row in rows:
		if company_field and company and clean(row.get(company_field)):
			if fold(row.get(company_field)) != fold(company):
				continue
		label = clean(row.sales_person_name) or row.name
		people.append({"name": row.name, "label": label})
	return people


def _party_status(doctype, name) -> dict:
	name = clean(name)
	if not name:
		return {"found": True, "company": ""}
	if not frappe.db.exists("DocType", doctype):
		return {"found": False, "company": ""}
	company_field = _linked_company_field(doctype)
	fields = ["name"] + ([company_field] if company_field else [])
	rows = _permitted_list(doctype, filters={"name": name}, fields=fields, limit=1)
	if not rows:
		return {"found": False, "company": ""}
	return {
		"found": True,
		"company": clean(rows[0].get(company_field)) if company_field else "",
	}


def _require_customer(customer, company) -> str:
	label = clean(customer)
	allowed, known = _customer_maps([label] if label else [])
	found = allowed.get(fold(label))
	if not found:
		if known.get(fold(label)):
			frappe.throw(_("You cannot bill {0} for {1}.").format(label, company), frappe.PermissionError)
		frappe.throw(_("That customer is not on this site."))
	other = clean(found.get("company"))
	if other and company and fold(other) != fold(company):
		frappe.throw(_("{0} belongs to {1}, not {2}.").format(found["name"], other, company))
	return found["name"]


def _require_company_access(company) -> None:
	company = clean(company)
	if not company:
		frappe.throw(_("Choose a company."))
	allowed = {fold(name) for name in _companies()}
	if fold(company) not in allowed:
		frappe.throw(_("You cannot bill for {0}.").format(company), frappe.PermissionError)


def _visible(doctype, name) -> bool:
	if not name or not frappe.db.exists("DocType", doctype):
		return False
	return bool(_permitted_list(doctype, filters={"name": name}, pluck="name", limit=1))


def _enqueue_create(user, prepared) -> dict:
	job_id = frappe.generate_hash(length=16)
	total = len(prepared["invoices"])
	body = {
		"ok": True,
		"status": "queued",
		"queued": True,
		"job_id": job_id,
		"done": 0,
		"total": total,
		"created": [],
		"failed": [],
		"errors": [],
		"action": "create",
		"label": progress_label(0, total),
	}
	_write_progress(user, job_id, body)
	payload = {
		"company": prepared["header"]["company"],
		"posting_date": prepared["header"]["posting_date"],
		"price_list": prepared["header"]["price_list"],
		"van": prepared["header"]["van"],
		"sales_person": prepared["header"]["sales_person"],
		"rows": _serial_rows(prepared),
	}
	_enqueue("melliflous_branding.bulk_invoice_records.run_create_job", user, job_id, payload=payload)
	return body


def _serial_rows(prepared) -> list[dict]:
	rows = []
	for invoice in prepared["invoices"]:
		for item in invoice.get("items") or []:
			rows.append(
				{
					"row": item.get("row"),
					"customer": invoice.get("customer"),
					"item_code": item.get("item_code"),
					"qty": item.get("qty"),
					"rate": item.get("rate"),
					"discount": item.get("discount"),
					"invoice_date": invoice.get("posting_date"),
				}
			)
	return rows


def _enqueue_submit(user, names) -> dict:
	job_id = frappe.generate_hash(length=16)
	total = len(names)
	body = {
		"ok": True,
		"status": "queued",
		"queued": True,
		"job_id": job_id,
		"done": 0,
		"total": total,
		"created": [],
		"failed": [],
		"errors": [],
		"action": "submit",
		"label": progress_label(0, total),
	}
	_write_progress(user, job_id, body)
	_enqueue("melliflous_branding.bulk_invoice_records.run_submit_job", user, job_id, names=names)
	return body


def _enqueue(method, user, job_id, **kwargs) -> None:
	try:
		frappe.enqueue(
			method,
			queue=API_QUEUE,
			timeout=1800,
			enqueue_after_commit=True,
			job_name=f"bulk-invoice-{job_id}",
			owner=user,
			bulk_job=job_id,
			**kwargs,
		)
	except Exception as exc:
		_write_progress(
			user,
			job_id,
			{
				"ok": False,
				"status": "finished",
				"queued": False,
				"done": 0,
				"total": 0,
				"created": [],
				"failed": [],
				"errors": [{"row": 0, "message": short_error(exc)}],
			},
		)
		raise


def _permitted_list(doctype, **kwargs):
	"""Role permissions always apply. User Permissions apply unless this is AJ or a System Manager."""
	kwargs.pop("ignore_permissions", None)
	with _company_view():
		return frappe.get_list(doctype, **kwargs)


@contextmanager
def _company_view():
	if not _unrestricted():
		yield
		return
	previous = bool(getattr(frappe.flags, "ignore_user_permissions", False))
	frappe.flags.ignore_user_permissions = True
	try:
		yield
	finally:
		frappe.flags.ignore_user_permissions = previous


def _unrestricted() -> bool:
	cached = getattr(frappe.local, "melliflous_bulk_unrestricted", None)
	if cached is not None:
		return bool(cached)
	user = getattr(frappe.session, "user", None)
	roles = []
	full_name = ""
	email = ""
	if user and user != "Guest":
		try:
			roles = frappe.get_roles(user)
		except Exception:
			roles = []
		try:
			full_name, email = frappe.db.get_value("User", user, ["full_name", "email"]) or ("", "")
		except Exception:
			full_name, email = "", ""
	value = sees_every_company(user, roles, full_name or "", email or "")
	frappe.local.melliflous_bulk_unrestricted = value
	return value


def _become(owner) -> None:
	owner = clean(owner)
	if not owner or owner == "Guest":
		raise BulkInvoiceError("The bulk invoice job has no user.")
	frappe.set_user(owner)
	if hasattr(frappe.local, "melliflous_bulk_unrestricted"):
		delattr(frappe.local, "melliflous_bulk_unrestricted")


def _require_read() -> str:
	user = require_desk_user()
	if not frappe.has_permission("Sales Invoice", "read"):
		frappe.throw(_("You are not allowed to read a Sales Invoice."), frappe.PermissionError)
	return user


def _require_create() -> str:
	user = require_desk_user()
	if not frappe.has_permission("Sales Invoice", "create"):
		frappe.throw(_("You are not allowed to create a Sales Invoice."), frappe.PermissionError)
	return user


def _linked_company_field(doctype) -> str:
	columns = _columns(doctype)
	for name in ("company", "custom_company"):
		if name in columns:
			return name
	return ""


def _columns(doctype) -> set:
	try:
		return set(frappe.db.get_table_columns(doctype) or [])
	except Exception:
		return set()


def _labels(rows, key) -> list[str]:
	seen = []
	folded = set()
	for row in rows or []:
		label = clean((row or {}).get(key))
		if not label or fold(label) in folded:
			continue
		folded.add(fold(label))
		seen.append(label)
	return seen


def _entry(row) -> dict:
	row = row or {}
	return {
		"row": row.get("row"),
		"customer": row.get("customer"),
		"item_code": row.get("item_code") or row.get("item"),
		"qty": row.get("qty"),
		"rate": row.get("rate"),
		"discount": row.get("discount"),
		"invoice_date": row.get("invoice_date"),
	}


def _name_list(names) -> list[str]:
	names = _json(names)
	if isinstance(names, str):
		names = [names]
	chosen = []
	seen = set()
	for name in names or []:
		text = clean(name)
		if not text or fold(text) in seen:
			continue
		seen.add(fold(text))
		chosen.append(text)
	return chosen


def _json(value):
	if isinstance(value, str) and value:
		try:
			return frappe.parse_json(value)
		except Exception:
			return value
	return value


def _decode(data) -> bytes:
	text = str(data or "").strip()
	if text.lower().startswith("data:") and "," in text:
		text = text.split(",", 1)[1]
	try:
		return base64.b64decode(text, validate=False)
	except Exception:
		frappe.throw(_("That file could not be read."))


def _invalid(errors) -> dict:
	return {
		"ok": False,
		"status": "invalid",
		"queued": False,
		"job_id": None,
		"errors": errors,
		"created": [],
		"failed": [],
		"done": 0,
		"total": 0,
		"planned": 0,
		"label": "",
		"rows": [],
	}


def _job_key(user, job_id) -> str:
	return f"melliflous-bulk-invoice:{user}:{clean(job_id)}"


def _cache():
	cache = getattr(frappe, "cache", None)
	if cache is None:
		return None
	return cache() if callable(cache) else cache


def _write_progress(user, job_id, payload) -> None:
	cache = _cache()
	if cache is None or not hasattr(cache, "set_value"):
		return
	body = dict(payload)
	body["job_id"] = job_id
	body["label"] = progress_label(body.get("done"), body.get("total"))
	cache.set_value(_job_key(user, job_id), body, expires_in_sec=6 * 60 * 60)


def _read_progress(user, job_id):
	cache = _cache()
	if cache is None or not hasattr(cache, "get_value"):
		return None
	return cache.get_value(_job_key(user, job_id))


def _savepoint(name) -> None:
	frappe.db.sql(f"savepoint {name}")


def _rollback_savepoint(name) -> None:
	try:
		frappe.db.sql(f"rollback to savepoint {name}")
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not roll back %s", name)


def _rollback_quietly() -> None:
	try:
		frappe.db.rollback()
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not roll back the bulk invoice job")


def _clear_messages() -> None:
	try:
		frappe.clear_messages()
	except Exception:
		if hasattr(frappe.local, "message_log"):
			frappe.local.message_log = []
