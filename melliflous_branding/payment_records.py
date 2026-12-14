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
	apply_payment_accounts,
	check_allocations,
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
	mode = clean(payload.get("mode")) or "Cash"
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
	opened = _open_invoices(party["name"], company)
	explicit = payload.get("allocations")
	if explicit:
		checked = check_allocations(amount, _allocation_book(opened), explicit)
		if not checked["ok"]:
			frappe.throw(_(checked["error"]))
		plan = {
			"rows": [
				{
					"invoice": row["reference_name"],
					"allocated": row["allocated_amount"],
					"outstanding": next(
						(inv["outstanding"] for inv in opened if inv["name"] == row["reference_name"]),
						row["allocated_amount"],
					),
				}
				for row in checked["references"]
			],
			"allocated": checked["allocated"],
			"unallocated": checked["unallocated"],
			"outstanding_after": money(
				sum(inv["outstanding"] for inv in opened) - checked["allocated"]
			),
		}
	else:
		plan = allocate_oldest(opened, amount)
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


@frappe.whitelist()
def open_bills(party_type=None, party=None, company=None) -> dict:
	"""Balance, unallocated advance, and open invoices for the allocation table."""
	_require_create()
	kind = party_type if party_type in {"Customer", "Supplier"} else "Customer"
	name = clean(party)
	if not name:
		frappe.throw(_("Choose a party."))
	book = _company_for({"company": ""}, company) if company else _company_for({"company": ""}, frappe.defaults.get_user_default("company"))
	doctype = "Sales Invoice" if kind == "Customer" else "Purchase Invoice"
	rows = _party_invoices(kind, name, book)
	today = frappe.utils.today()
	invoices = []
	balance = 0.0
	for row in rows:
		outstanding = money(row.get("outstanding_amount"))
		if outstanding == 0:
			continue
		due = str(row.get("due_date") or "")
		late = 0
		if outstanding > 0 and due:
			try:
				late = (getdate(today) - getdate(due)).days
			except Exception:
				late = 0
			if late < 0:
				late = 0
		balance += outstanding
		invoices.append(
			{
				"name": row.get("name"),
				"doctype": doctype,
				"date": str(row.get("posting_date") or ""),
				"due": due,
				"overdue": late,
				"total": money(row.get("grand_total")),
				"outstanding": outstanding,
			}
		)
	return {
		"party_type": kind,
		"party": name,
		"company": book,
		"balance": money(balance),
		"advance": _advance(kind, name, book),
		"invoices": invoices,
	}


@frappe.whitelist(methods=["POST"])
def save_allocated_payment(payload=None) -> dict:
	"""Payment Entry with invoice references. The remainder stays unallocated."""
	_require_create()
	payload = _json(payload) or {}
	kind = payload.get("party_type") if payload.get("party_type") in {"Customer", "Supplier"} else "Customer"
	payment_type = "Pay" if clean(payload.get("direction")).casefold() in {"out", "pay", "gave"} else "Receive"
	party_name = clean(payload.get("party") or payload.get("customer"))
	if not party_name:
		frappe.throw(_("Choose a party."))
	company = _company_for({"company": ""}, payload.get("company") or frappe.defaults.get_user_default("company"))
	amount = money(payload.get("amount"))
	opened = _party_invoices(kind, party_name, company)
	book = [
		{
			"name": row.get("name"),
			"doctype": "Sales Invoice" if kind == "Customer" else "Purchase Invoice",
			"outstanding": money(row.get("outstanding_amount")),
		}
		for row in opened
		if money(row.get("outstanding_amount")) != 0
	]
	checked = check_allocations(amount, book, payload.get("allocations") or [])
	if not checked["ok"]:
		frappe.throw(_(checked["error"]))
	mode = clean(payload.get("mode") or "Cash")
	mode_name = match_mode(mode, _mode_names())
	if not mode_name:
		frappe.throw(_("Add a Mode of Payment named {0}, then take the payment.").format(mode))
	want_submit = cint(payload.get("submit")) == 1
	if want_submit and not frappe.has_permission("Payment Entry", "submit"):
		frappe.throw(_("You are not allowed to submit a Payment Entry."), frappe.PermissionError)
	rows = []
	outstanding_by_name = {row["name"]: row["outstanding"] for row in book}
	for ref in checked["references"]:
		rows.append(
			{
				"invoice": ref["reference_name"],
				"allocated": ref["allocated_amount"],
				"outstanding": outstanding_by_name.get(ref["reference_name"], ref["allocated_amount"]),
			}
		)
	doc = _build_payment(
		party_name,
		company,
		_date(payload.get("posting_date")),
		amount,
		mode_name,
		clean(payload.get("reference_no")),
		_date(payload.get("reference_date")) if clean(payload.get("reference_date")) else _date(payload.get("posting_date")),
		clean(payload.get("van")),
		clean(payload.get("collected_by")),
		rows,
		party_type=kind,
		payment_type=payment_type,
		reference_doctype="Sales Invoice" if kind == "Customer" else "Purchase Invoice",
	)
	if clean(payload.get("account")):
		apply_payment_accounts(doc, _lookup_party_account(kind, party_name, company), clean(payload.get("account")))
	doc.insert()
	if want_submit:
		doc.submit()
	balance = money(sum(money(row.get("outstanding_amount")) for row in _party_invoices(kind, party_name, company)))
	return {
		"name": doc.name,
		"doctype": "Payment Entry",
		"docstatus": int(doc.docstatus or 0),
		"balance": balance,
		"allocated": checked["allocated"],
		"unallocated": checked["unallocated"],
	}


def _party_invoices(party_type, party, company) -> list:
	doctype = "Sales Invoice" if party_type == "Customer" else "Purchase Invoice"
	field = "customer" if party_type == "Customer" else "supplier"
	if not frappe.db.exists("DocType", doctype):
		return []
	return frappe.get_list(
		doctype,
		filters={field: party, "company": company, "docstatus": 1},
		fields=["name", "posting_date", "due_date", "grand_total", "outstanding_amount", "is_return"],
		order_by="posting_date asc, name asc",
		limit=0,
	)


def _advance(party_type, party, company) -> float:
	if not frappe.db.table_exists("Payment Entry") or not frappe.db.has_column("Payment Entry", "unallocated_amount"):
		return 0.0
	try:
		row = frappe.db.sql(
			"""
			select coalesce(sum(unallocated_amount), 0)
			from `tabPayment Entry`
			where party_type=%s and party=%s and company=%s and docstatus=1
			""",
			(party_type, party, company),
		)
	except Exception:
		return 0.0
	return money(row[0][0] if row else 0)


def compat_payment_accounts(doc, method=None):
	"""HRMS EmployeePaymentEntry has no party_account. v16 uses paid_from and paid_to."""
	if not doc or getattr(doc, "doctype", "") != "Payment Entry":
		return
	party_account = _lookup_party_account(doc.get("party_type"), doc.get("party"), doc.get("company"))
	money_account = doc.get("paid_to") if doc.get("payment_type") == "Receive" else doc.get("paid_from")
	if doc.get("payment_type") == "Receive" and not doc.get("paid_to"):
		money_account = money_account or _lookup_money_account(doc.get("company"), doc.get("mode_of_payment"))
	if doc.get("payment_type") == "Pay" and not doc.get("paid_from"):
		money_account = money_account or _lookup_money_account(doc.get("company"), doc.get("mode_of_payment"))
	apply_payment_accounts(doc, party_account, money_account or "")


def _build_payment(
	customer,
	company,
	posting_date,
	amount,
	mode_name,
	reference_no,
	reference_date,
	van,
	collected_by,
	rows,
	party_type="Customer",
	payment_type="Receive",
	reference_doctype="Sales Invoice",
):
	doc = frappe.new_doc("Payment Entry")
	doc.payment_type = payment_type if payment_type in {"Receive", "Pay"} else "Receive"
	doc.party_type = party_type if party_type in {"Customer", "Supplier"} else "Customer"
	doc.party = customer
	doc.company = company
	doc.posting_date = posting_date
	doc.mode_of_payment = mode_name or "Cash"
	if reference_no:
		doc.reference_no = reference_no
		doc.reference_date = reference_date or posting_date
	party_account = _lookup_party_account(doc.party_type, customer, company)
	money_account = _lookup_money_account(company, mode_name)
	apply_payment_accounts(doc, party_account, money_account)
	_safe_missing_values(doc)
	apply_payment_accounts(doc, party_account, money_account)
	# set_missing_values can clear the mode. Put it back before insert.
	doc.mode_of_payment = mode_name or doc.mode_of_payment or "Cash"
	doc.company = company
	doc.party_type = doc.party_type
	doc.party = customer
	doc.payment_type = doc.payment_type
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
				"reference_doctype": reference_doctype,
				"reference_name": row["invoice"],
				"allocated_amount": row["allocated"],
				"outstanding_amount": row.get("outstanding"),
			},
		)
	return doc


def _allocation_book(opened) -> list:
	return [
		{"name": row["name"], "doctype": "Sales Invoice", "outstanding": row["outstanding"]}
		for row in opened or []
	]


def _safe_missing_values(doc) -> None:
	"""ERPNext's set_missing_values reads party_account, which HRMS's class does not have."""
	fn = getattr(doc, "set_missing_values", None)
	if not fn:
		return
	try:
		fn()
	except AttributeError as exc:
		if "party_account" not in str(exc):
			raise


def _lookup_party_account(party_type, party, company) -> str:
	if not party_type or not party or not company:
		return ""
	try:
		from erpnext.accounts.party import get_party_account

		return get_party_account(party_type, party, company) or ""
	except Exception:
		return ""


def _lookup_money_account(company, mode_name) -> str:
	if not company:
		return ""
	try:
		if mode_name and frappe.db.exists("DocType", "Mode of Payment Account"):
			rows = frappe.get_all(
				"Mode of Payment Account",
				filters={"parent": mode_name, "company": company},
				fields=["default_account"],
				limit=1,
			)
			if rows and rows[0].get("default_account"):
				return rows[0].get("default_account")
	except Exception:
		pass
	account_type = "Bank" if clean(mode_name).casefold() in {"upi", "bank", "cheque", "wire transfer"} else "Cash"
	try:
		return frappe.db.get_value(
			"Account", {"company": company, "account_type": account_type, "is_group": 0}, "name"
		) or ""
	except Exception:
		return ""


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
