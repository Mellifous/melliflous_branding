# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Save the GST print formats and fill party, batch, and bank details at print time."""

from __future__ import annotations

from melliflous_branding.gst_invoice import (
	PRINT_FORMATS,
	PRINT_HTML,
	batch_field,
	build_print_context,
	pick_address,
	pick_bank,
	render_invoice_html,
)


def ensure_gst_invoice() -> None:
	"""Print formats, the default, and the free-text batch column. Safe to run again."""
	import frappe

	if not frappe.db.exists("DocType", "Print Format"):
		return
	_ensure_batch_field()
	for doctype, name in PRINT_FORMATS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		_upsert_format(name, doctype)
		_set_default(doctype, name)


def gst_tax_invoice(doc, method=None):
	"""Jinja entry. Returns HTML for the GST layout."""
	import frappe
	from markupsafe import Markup

	if not doc or not getattr(doc, "doctype", None):
		return ""
	if doc.get("name") and not frappe.has_permission(doc.doctype, "read", doc.name):
		frappe.throw(frappe._("You cannot print this document."), frappe.PermissionError)
	context = load_print_context(doc)
	return Markup(render_invoice_html(context))


def load_print_context(doc) -> dict:
	import frappe

	data = doc.as_dict() if hasattr(doc, "as_dict") else dict(doc or {})
	bundles = _bundles(data)
	extras = _item_extras(data, bundles)
	company_name = data.get("company")
	company = _company(company_name)
	return build_print_context(
		data,
		address_for=_address_map(data),
		company=company,
		company_address=_company_address(company_name),
		bank=_company_bank(company_name, company.get("default_bank_account")),
		bundles=bundles,
		item_extras=extras,
		previous_balance=_previous_balance(data),
	)


def _ensure_batch_field() -> None:
	import frappe

	if not frappe.db.exists("DocType", "Custom Field") or not frappe.db.exists("DocType", "Sales Invoice Item"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	has_link = frappe.get_meta("Sales Invoice Item").has_field("batch_no")
	create_custom_fields({"Sales Invoice Item": [batch_field(bool(has_link))]}, update=True)


def _upsert_format(name, doctype) -> None:
	import frappe

	if frappe.db.exists("Print Format", name):
		doc = frappe.get_doc("Print Format", name)
	else:
		doc = frappe.new_doc("Print Format")
		doc.name = name
	doc.doc_type = doctype
	doc.module = "Melliflous Branding"
	doc.standard = "No"
	doc.custom_format = 1
	doc.print_format_type = "Jinja"
	doc.html = PRINT_HTML
	doc.disabled = 0
	doc.save(ignore_permissions=True)


def _set_default(doctype, name) -> None:
	import frappe
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(
		doctype,
		"",
		"default_print_format",
		name,
		"Data",
		for_doctype=True,
		validate_fields_for_doctype=False,
	)
	frappe.clear_cache(doctype=doctype)


def _address_map(data) -> dict:
	import frappe

	names = []
	for key in ("customer_address", "supplier_address", "shipping_address_name"):
		if data.get(key):
			names.append(data.get(key))
	found = {}
	if not names or not frappe.db.exists("DocType", "Address"):
		return found
	for name in names:
		if frappe.db.exists("Address", name):
			found[name] = frappe.get_doc("Address", name).as_dict()
	return found


def _company(name) -> dict:
	import frappe

	if not name or not frappe.db.exists("Company", name):
		return {}
	return frappe.get_doc("Company", name).as_dict()


def _named_address(name) -> dict:
	import frappe

	if not name or not frappe.db.exists("Address", name):
		return {}
	return frappe.get_doc("Address", name).as_dict()


def _company_address(company) -> dict:
	import frappe

	if not company:
		return {}
	name = None
	try:
		from frappe.contacts.doctype.address.address import get_default_address

		name = get_default_address("Company", company)
	except Exception:
		name = None
	primary = _named_address(name)
	if primary:
		return primary
	if not frappe.db.exists("DocType", "Dynamic Link"):
		return {}
	links = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Company", "link_name": company, "parenttype": "Address"},
		fields=["parent"],
		limit=20,
	)
	rows = [row for row in (_named_address(link.parent) for link in links) if row]
	return pick_address(rows)


def _company_bank(company, default_account=None) -> dict:
	import frappe

	if not company or not frappe.db.exists("DocType", "Bank Account"):
		return {}
	meta = frappe.get_meta("Bank Account")
	fields = ["name"]
	for field in (
		"account_name",
		"bank",
		"bank_account_no",
		"account",
		"is_default",
		"is_company_account",
		"ifsc",
		"ifsc_code",
		"custom_ifsc",
		"custom_ifsc_code",
		"branch_code",
		"branch",
		"bank_branch",
		"custom_upi",
		"upi",
		"upi_id",
		"custom_upi_id",
	):
		if meta.has_field(field):
			fields.append(field)
	rows = frappe.get_all("Bank Account", filters={"company": company}, fields=fields, limit=20)
	return pick_bank(rows, default_account)


def _bundles(data) -> dict:
	import frappe

	names = []
	for item in data.get("items") or []:
		name = (item or {}).get("serial_and_batch_bundle")
		if name:
			names.append(name)
	if not names or not frappe.db.exists("DocType", "Serial and Batch Entry"):
		return {}
	rows = frappe.get_all(
		"Serial and Batch Entry",
		filters={"parent": ["in", names]},
		fields=["parent", "batch_no", "idx"],
		order_by="idx asc",
	)
	grouped: dict[str, list] = {}
	for row in rows:
		grouped.setdefault(row.parent, []).append(row)
	return grouped


def _item_extras(data, bundles) -> dict:
	import frappe

	codes = [row.get("item_code") for row in (data.get("items") or []) if row.get("item_code")]
	mrp = {}
	if codes and frappe.db.exists("DocType", "Item"):
		meta = frappe.get_meta("Item")
		field = "custom_mrp" if meta.has_field("custom_mrp") else "mrp" if meta.has_field("mrp") else ""
		if field:
			for row in frappe.get_all("Item", filters={"name": ["in", codes]}, fields=["name", field]):
				if row.get(field):
					mrp[row.name] = row.get(field)
	batch_names = []
	for rows in (bundles or {}).values():
		for row in rows:
			if row.get("batch_no"):
				batch_names.append(row.get("batch_no"))
	for item in data.get("items") or []:
		if item.get("batch_no"):
			batch_names.append(item.get("batch_no"))
		if item.get("custom_batch_no"):
			batch_names.append(item.get("custom_batch_no"))
	batches = {}
	if batch_names and frappe.db.exists("DocType", "Batch"):
		meta = frappe.get_meta("Batch")
		fields = ["name"]
		for field in ("expiry_date", "manufacturing_date", "batch_id"):
			if meta.has_field(field):
				fields.append(field)
		for row in frappe.get_all("Batch", filters={"name": ["in", list(set(batch_names))]}, fields=fields):
			batches[row.name] = row
			if row.get("batch_id"):
				batches[row.batch_id] = row
	return {"mrp": mrp, "batches": batches}


def _previous_balance(data):
	import frappe

	if data.get("doctype") != "Sales Invoice" or not data.get("customer"):
		return None
	try:
		row = frappe.db.sql(
			"""
			select sum(outstanding_amount)
			from `tabSales Invoice`
			where customer=%s and company=%s and docstatus=1 and name!=%s
			""",
			(data.get("customer"), data.get("company"), data.get("name") or ""),
		)
	except Exception:
		return None
	total = row[0][0] if row and row[0] else None
	if total in (None, ""):
		return None
	return total
