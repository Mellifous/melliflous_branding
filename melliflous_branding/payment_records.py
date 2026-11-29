# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Receive a customer payment and allocate it to the oldest open invoices.

Lists and inserts use the signed-in user's permissions. The company has to be
one get_permitted_companies already allows, so the company wall from the
separate company-separation change applies here without a second copy of it.
The payment is a draft unless the user can submit and has confirmed.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, getdate

from melliflous_branding.access import require_desk_user
from melliflous_branding.payments import (
	MODES,
	allocate_oldest,
	clean,
	match_mode,
	money,
	resolve_payment_company,
	validate_receipt,
)


@frappe.whitelist()
def payment_form() -> dict:
	"""What the dialog may offer this user."""
	_require_create()
	return {
		"modes": list(MODES),
		"can_create": True,
		"can_submit": bool(frappe.has_permission("Payment Entry", "submit")),
		"customer_company_field": _customer_company_field(),
	}


@frappe.whitelist()
def payment_preview(customer=None, company=None, amount=None, posting_date=None) -> dict:
	"""Allocation against the oldest open invoices. Nothing is saved."""
	_require_create()
	party = _customer(customer)
	book = _company_for(party, company)
	when = _date(posting_date)
	plan = allocate_oldest(_open_invoices(party["name"], book), amount)
	return {
		"customer": party["name"],
		"customer_name": party["customer_name"],
		"company": book,
		"posting_date": when,
		"can_submit": bool(frappe.has_permission("Payment Entry", "submit")),
		**plan,
	}


@frappe.whitelist(methods=["POST"])
def receive_payment(payload=None) -> dict:
	"""Save a Receive payment. Submit only when the user confirms and is allowed to."""
	_require_create()
	payload = _json(payload) or {}
	party = _customer(payload.get("customer"))
	company = _company_for(party, payload.get("company"))
	posting_date = _date(payload.get("posting_date"))
	mode = clean(payload.get("mode"))
	body = {
		"customer": party["name"],
		"company": company,
		"amount": payload.get("amount"),
		"mode": mode,
		"reference_no": payload.get("reference_no"),
	}
	errors = validate_receipt(body)
	if errors:
		frappe.throw(_(errors[0]))
	amount = money(payload.get("amount"))
	plan = allocate_oldest(_open_invoices(party["name"], company), amount)
	mode_name = match_mode(mode, _mode_names())
	if not mode_name:
		frappe.throw(_("Add a Mode of Payment named {0}, then take the payment.").format(mode))
	want_submit = cint(payload.get("submit")) == 1
	if want_submit and cint(payload.get("confirmed")) != 1:
		frappe.throw(_("Confirm submit before this payment is filed."))
	if want_submit and not frappe.has_permission("Payment Entry", "submit"):
		frappe.throw(_("You are not allowed to submit a Payment Entry."), frappe.PermissionError)
	doc = _build_payment(
		party["name"],
		company,
		posting_date,
		amount,
		mode_name,
		clean(payload.get("reference_no")),
		_date(payload.get("reference_date")) if clean(payload.get("reference_date")) else posting_date,
		clean(payload.get("van")),
		clean(payload.get("collected_by")),
		plan["rows"],
	)
	doc.insert()
	submit_error = ""
	if want_submit:
		try:
			doc.submit()
		except Exception as exc:
			_clear_messages()
			submit_error = clean(getattr(exc, "message", None) or exc) or _(
				"The draft was saved. It could not be submitted."
			)
	outstanding_after = plan["outstanding_after"]
	if int(doc.docstatus or 0) == 1:
		outstanding_after = allocate_oldest(_open_invoices(party["name"], company), 0)["outstanding_before"]
	return {
		"name": doc.name,
		"doctype": "Payment Entry",
		"docstatus": int(doc.docstatus or 0),
		"company": company,
		"customer": party["name"],
		"allocated": plan["allocated"],
		"unallocated": plan["unallocated"],
		"outstanding_after": outstanding_after,
		"submit_error": submit_error,
		"message": _saved_message(doc.name, int(doc.docstatus or 0), outstanding_after, submit_error),
	}


def _build_payment(
	customer, company, posting_date, amount, mode_name, reference_no, reference_date, van, collected_by, rows
):
	doc = frappe.new_doc("Payment Entry")
	doc.payment_type = "Receive"
	doc.party_type = "Customer"
	doc.party = customer
	doc.company = company
	doc.posting_date = posting_date
	doc.mode_of_payment = mode_name
	if reference_no:
		doc.reference_no = reference_no
		doc.reference_date = reference_date or posting_date
	if hasattr(doc, "set_missing_values"):
		doc.set_missing_values()
	doc.company = company
	doc.party_type = "Customer"
	doc.party = customer
	doc.payment_type = "Receive"
	doc.posting_date = posting_date
	doc.paid_amount = amount
	doc.received_amount = amount
	if van and doc.meta.has_field("custom_van"):
		doc.custom_van = van
	if collected_by:
		note = _("Collected by {0}").format(collected_by)
		current = clean(doc.get("remarks"))
		doc.remarks = f"{current}\n{note}".strip() if current else note
	doc.references = []
	for row in rows:
		if not row.get("allocated"):
			continue
		doc.append(
			"references",
			{
				"reference_doctype": "Sales Invoice",
				"reference_name": row["invoice"],
				"allocated_amount": row["allocated"],
				"outstanding_amount": row["outstanding"],
			},
		)
	return doc


def _open_invoices(customer, company) -> list[dict]:
	if not frappe.db.exists("DocType", "Sales Invoice"):
		return []
	rows = frappe.get_list(
		"Sales Invoice",
		filters={"customer": customer, "company": company, "docstatus": 1},
		fields=["name", "posting_date", "due_date", "outstanding_amount"],
		order_by="posting_date asc, due_date asc, name asc",
		limit=0,
	)
	opened = []
	for row in rows:
		outstanding = money(row.outstanding_amount)
		if outstanding <= 0:
			continue
		opened.append(
			{
				"name": row.name,
				"posting_date": str(row.posting_date or ""),
				"due_date": str(row.due_date or ""),
				"outstanding": outstanding,
			}
		)
	return opened


def _customer(name) -> dict:
	label = clean(name)
	if not label or not frappe.db.exists("DocType", "Customer"):
		frappe.throw(_("Choose a customer."))
	field = _customer_company_field()
	fields = ["name", "customer_name"] + ([field] if field else [])
	rows = frappe.get_list("Customer", filters={"name": label}, fields=fields, limit=1)
	if not rows:
		rows = frappe.get_list("Customer", filters={"customer_name": label}, fields=fields, limit=1)
	if not rows:
		frappe.throw(_("That customer is not available."), frappe.PermissionError)
	row = rows[0]
	return {
		"name": row.name,
		"customer_name": row.customer_name or row.name,
		"company": clean(row.get(field)) if field else "",
	}


def _company_for(party, hinted) -> str:
	from melliflous_branding.companies import get_permitted_companies

	allowed = get_permitted_companies()
	company = resolve_payment_company(party.get("company"), hinted, allowed)
	if not company:
		frappe.throw(_("You cannot take a payment for this company."), frappe.PermissionError)
	return company


def _customer_company_field() -> str:
	try:
		columns = set(frappe.db.get_table_columns("Customer") or [])
	except Exception:
		return ""
	for name in ("custom_company", "company"):
		if name in columns:
			return name
	return ""


def _mode_names() -> list[str]:
	if not frappe.db.exists("DocType", "Mode of Payment"):
		return []
	filters = {}
	try:
		if "enabled" in set(frappe.db.get_table_columns("Mode of Payment") or []):
			filters["enabled"] = 1
	except Exception:
		filters = {}
	return frappe.get_list("Mode of Payment", filters=filters, pluck="name", limit=0) or []


def _date(value) -> str:
	if not clean(value):
		return frappe.utils.today()
	try:
		return str(getdate(value))
	except Exception:
		frappe.throw(_("Enter a real date."))
		return ""


def _require_create() -> str:
	user = require_desk_user()
	if not frappe.has_permission("Payment Entry", "create"):
		frappe.throw(_("You are not allowed to create a Payment Entry."), frappe.PermissionError)
	return user


def _saved_message(name, docstatus, outstanding, submit_error) -> str:
	if submit_error:
		return _("Draft {0} saved. It was not submitted. Outstanding is now {1}.").format(name, outstanding)
	if docstatus == 1:
		return _("Payment {0} submitted. Outstanding is now {1}.").format(name, outstanding)
	return _(
		"Draft payment {0} saved. It is not submitted. Outstanding will be {1} once it is submitted."
	).format(name, outstanding)


def _json(value):
	if isinstance(value, str) and value:
		try:
			return frappe.parse_json(value)
		except Exception:
			return value
	return value


def _clear_messages() -> None:
	try:
		frappe.clear_messages()
	except Exception:
		if hasattr(frappe.local, "message_log"):
			frappe.local.message_log = []
