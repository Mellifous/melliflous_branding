# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Party ledger for the payment screens. One SQL statement, then the pure pager."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.payment_history import history_sql, party_history
from melliflous_branding.payment_voucher import PRINT_FORMAT, build_voucher_context, render_voucher_html
from melliflous_branding.targets import clean_text


@frappe.whitelist()
def party_ledger(party_type=None, party=None, company=None, date_from=None, date_to=None, page=1, page_size=20) -> dict:
	from melliflous_branding.company_records import refuse_company

	kind = party_type if party_type in {"Customer", "Supplier"} else "Customer"
	name = clean_text(party)
	book = clean_text(company) or frappe.defaults.get_user_default("company")
	if not name:
		frappe.throw(_("Choose a party."))
	if not book:
		frappe.throw(_("Pick a company."))
	refuse_company(book)
	if not frappe.has_permission("Payment Entry", "read"):
		frappe.throw(_("You cannot read payments."), frappe.PermissionError)
	rows = []
	if _tables_ready(kind):
		rows = frappe.db.sql(
			history_sql(kind),
			{"party": name, "party_type": kind, "company": book},
			as_dict=True,
		)
	result = party_history(rows, date_from or "", date_to or "", page, page_size)
	result["party_type"] = kind
	result["party"] = name
	result["company"] = book
	return result


def payment_voucher(doc, method=None):
	"""Jinja entry for the Payment Receipt print format."""
	from markupsafe import Markup

	if not doc:
		return ""
	if doc.get("name") and not frappe.has_permission("Payment Entry", "read", doc.name):
		frappe.throw(_("You cannot print this voucher."), frappe.PermissionError)
	return Markup(render_voucher_html(_context(doc)))


def ensure_payment_voucher() -> None:
	if not frappe.db.exists("DocType", "Print Format") or not frappe.db.exists("DocType", "Payment Entry"):
		return
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	name = PRINT_FORMAT
	if frappe.db.exists("Print Format", name):
		fmt = frappe.get_doc("Print Format", name)
	else:
		fmt = frappe.new_doc("Print Format")
		fmt.name = name
	fmt.doc_type = "Payment Entry"
	fmt.module = "Melliflous Branding"
	fmt.standard = "No"
	fmt.custom_format = 1
	fmt.print_format_type = "Jinja"
	fmt.html = "{{ payment_voucher(doc) }}"
	fmt.disabled = 0
	fmt.save(ignore_permissions=True)
	make_property_setter(
		"Payment Entry",
		"",
		"default_print_format",
		name,
		"Data",
		for_doctype=True,
		validate_fields_for_doctype=False,
	)
	frappe.clear_cache(doctype="Payment Entry")


def _tables_ready(kind) -> bool:
	invoice = "Sales Invoice" if kind == "Customer" else "Purchase Invoice"
	return frappe.db.table_exists(invoice) and frappe.db.table_exists("Payment Entry")


def _context(doc) -> dict:
	data = doc.as_dict() if hasattr(doc, "as_dict") else dict(doc or {})
	lines = []
	for row in data.get("references") or []:
		outstanding = row.get("outstanding_amount")
		allocated = row.get("allocated_amount")
		balance = None
		if outstanding not in (None, ""):
			balance = round(float(outstanding or 0) - float(allocated or 0), 2)
		lines.append(
			{
				"invoice": row.get("reference_name"),
				"date": row.get("posting_date") or "",
				"invoice_amount": outstanding,
				"allocated": allocated,
				"balance": balance,
			}
		)
	seller = {"name": data.get("company") or ""}
	party = {"name": data.get("party_name") or data.get("party") or ""}
	balance_after = data.get("unallocated_amount")
	try:
		balance_after = _party_balance(data.get("party_type"), data.get("party"), data.get("company"))
	except Exception:
		balance_after = data.get("unallocated_amount")
	return build_voucher_context(data, seller=seller, party=party, lines=lines, balance_after=balance_after)


def _party_balance(party_type, party, company):
	if party_type != "Customer" or not party or not frappe.db.table_exists("Sales Invoice"):
		return None
	row = frappe.db.sql(
		"""
		select ifnull(sum(outstanding_amount), 0) as balance
		from `tabSales Invoice`
		where docstatus = 1 and customer = %s and company = %s
		""",
		(party, company),
	)
	return row[0][0] if row else 0
