# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Create the Payment Entries typed on the Sales Invoice. The invoice itself is not submitted again."""

from __future__ import annotations

import frappe
from frappe.utils import cint, nowdate

from melliflous_branding.desk_ux import record_payment_plan
from melliflous_branding.inline_payment import INLINE_FIELDS, legs_to_collect, mode_name, plan_from_invoice
from melliflous_branding.payment_records import _build_payment
from melliflous_branding.payments import money


def ensure_inline_payment() -> None:
	if not frappe.db.exists("DocType", "Custom Field") or not frappe.db.table_exists("Sales Invoice"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields({"Sales Invoice": [dict(row) for row in INLINE_FIELDS]}, update=True)


def settle_on_submit(doc, method=None):
	"""After the invoice is submitted. A payment failure must not undo the invoice."""
	try:
		if not doc or getattr(doc, "doctype", "") != "Sales Invoice":
			return
		if int(getattr(doc, "docstatus", 0) or 0) != 1 or cint(doc.get("is_return")):
			return
		settle_invoice(doc.name, plan_from_invoice(doc))
	except Exception:
		frappe.log_error(title="Inline payment")


@frappe.whitelist()
def settle_invoice(name=None, plan=None):
	"""Idempotent. Calling it twice does not create a second payment for the same amount."""
	if not name or not frappe.db.exists("Sales Invoice", name):
		return {"created": []}
	if not frappe.has_permission("Sales Invoice", "read", name):
		frappe.throw("You cannot open this invoice.", frappe.PermissionError)
	invoice = frappe.get_doc("Sales Invoice", name)
	if int(invoice.docstatus or 0) != 1:
		return {"created": [], "pending": "Submit the invoice first."}
	if isinstance(plan, str):
		import json

		plan = json.loads(plan) if plan else None
	body = plan or plan_from_invoice(invoice)
	if "legs" not in body:
		body = plan_from_invoice(body if isinstance(body, dict) else invoice)
	already = _allocated(invoice.name)
	pending = legs_to_collect(body, already)
	if not pending:
		return {"created": [], "balance": money(invoice.outstanding_amount)}
	if not frappe.has_permission("Payment Entry", "create"):
		return {"created": [], "error": "You cannot create a Payment Entry."}
	modes = _mode_names()
	created = []
	for leg in pending:
		found = mode_name(leg["mode"], modes)
		if not found:
			created.append({"mode": leg["mode"], "error": f"Add a Mode of Payment named {leg['mode']}."})
			continue
		try:
			payment = _build_payment(
				invoice.customer,
				invoice.company,
				str(invoice.posting_date),
				leg["amount"],
				found,
				invoice.name,
				str(invoice.posting_date),
				invoice.get("custom_van") or "",
				"",
				[{"invoice": invoice.name, "allocated": leg["amount"], "outstanding": money(invoice.outstanding_amount)}],
			)
			payment.insert()
			if frappe.has_permission("Payment Entry", "submit"):
				payment.submit()
			created.append({"doctype": "Payment Entry", "name": payment.name, "docstatus": int(payment.docstatus or 0), "amount": leg["amount"]})
		except Exception as exc:
			frappe.log_error(title="Inline payment")
			created.append({"mode": leg["mode"], "error": str(getattr(exc, "message", None) or exc)})
	return {"created": created}


@frappe.whitelist(methods=["POST"])
def record_invoice_payment(name=None, amount=None, mode=None, fully_paid=0, split_amount=None, split_mode=None) -> dict:
	"""File one or two submitted Payment Entries against this Sales Invoice.

	The invoice stays submitted. Save Payment on a part-paid bill uses this,
	because the form fields themselves are locked after submit.
	"""
	if not name or not frappe.db.exists("Sales Invoice", name):
		frappe.throw("That invoice could not be found.")
	if not frappe.has_permission("Sales Invoice", "read", name):
		frappe.throw("You cannot open this invoice.", frappe.PermissionError)
	if not frappe.has_permission("Payment Entry", "create") or not frappe.has_permission("Payment Entry", "submit"):
		frappe.throw("You cannot submit a Payment Entry.", frappe.PermissionError)
	invoice = frappe.get_doc("Sales Invoice", name)
	if int(invoice.docstatus or 0) != 1 or cint(invoice.get("is_return")):
		frappe.throw("Record a payment on a submitted sales invoice.")
	plan = record_payment_plan(
		invoice.outstanding_amount,
		amount,
		mode or "Cash",
		fully_paid,
		split_amount,
		split_mode,
	)
	if not plan.get("ok"):
		frappe.throw(plan.get("error") or "Enter the amount received.")
	modes = _mode_names()
	outstanding = money(invoice.outstanding_amount)
	posting = str(nowdate())
	created = []
	for leg in plan["legs"]:
		if money(leg["amount"]) - outstanding > 0.009:
			frappe.throw("That is more than the balance due.")
		found = mode_name(leg["mode"], modes)
		if not found:
			frappe.throw(f"Add a Mode of Payment named {leg['mode']}.")
		payment = _build_payment(
			invoice.customer,
			invoice.company,
			posting,
			leg["amount"],
			found,
			invoice.name,
			posting,
			invoice.get("custom_van") or "",
			"",
			[{"invoice": invoice.name, "allocated": leg["amount"], "outstanding": outstanding}],
		)
		payment.insert()
		payment.submit()
		outstanding = round(outstanding - money(leg["amount"]), 2)
		created.append(
			{
				"doctype": "Payment Entry",
				"name": payment.name,
				"docstatus": int(payment.docstatus or 0),
				"amount": leg["amount"],
				"mode": leg["mode"],
			}
		)
	invoice.reload()
	balance = money(invoice.outstanding_amount)
	return {"created": created, "balance": balance, "receipts": _receipts(invoice.name)}


@frappe.whitelist()
def invoice_receipts(name=None) -> dict:
	"""Submitted payments already allocated to this invoice, for the Fully Paid summary."""
	if not name or not frappe.db.exists("Sales Invoice", name):
		return {"receipts": [], "balance": 0}
	if not frappe.has_permission("Sales Invoice", "read", name):
		frappe.throw("You cannot open this invoice.", frappe.PermissionError)
	balance = frappe.db.get_value("Sales Invoice", name, "outstanding_amount")
	return {"receipts": _receipts(name), "balance": money(balance)}


def _allocated(invoice) -> float:
	if not frappe.db.table_exists("Payment Entry Reference"):
		return 0.0
	row = frappe.db.sql(
		"""
		select coalesce(sum(per.allocated_amount), 0)
		from `tabPayment Entry Reference` per
		inner join `tabPayment Entry` pe on pe.name = per.parent
		where per.reference_doctype = 'Sales Invoice' and per.reference_name = %s and pe.docstatus = 1
		""",
		invoice,
	)
	return money(row[0][0] if row else 0)


def _receipts(invoice) -> list:
	if not frappe.db.table_exists("Payment Entry Reference"):
		return []
	rows = frappe.db.sql(
		"""
		select pe.name as name, pe.posting_date as posting_date,
			pe.mode_of_payment as mode_of_payment, per.allocated_amount as allocated_amount
		from `tabPayment Entry Reference` per
		inner join `tabPayment Entry` pe on pe.name = per.parent
		where per.reference_doctype = 'Sales Invoice' and per.reference_name = %s and pe.docstatus = 1
		order by pe.posting_date asc, pe.name asc
		""",
		invoice,
		as_dict=True,
	)
	return [
		{
			"name": row.name,
			"date": str(row.posting_date or ""),
			"mode": row.mode_of_payment or "",
			"amount": money(row.allocated_amount),
		}
		for row in rows or []
	]


def _mode_names() -> list:
	if not frappe.db.exists("DocType", "Mode of Payment"):
		return []
	return frappe.get_list("Mode of Payment", pluck="name", limit=0) or []
