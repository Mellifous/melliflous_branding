# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Receive-payment rules. No Frappe import.

Cash is applied to the oldest open invoice first. Anything left over stays
unallocated on the payment. The customer's outstanding afterwards is what was
open minus what this payment allocated.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

MODES: tuple[str, ...] = ("Cash", "UPI", "Bank", "Cheque")
MODE_CANDIDATES = {
	"Cash": ("Cash",),
	"UPI": ("UPI", "Wire Transfer", "Bank"),
	"Bank": ("Bank", "Wire Transfer"),
	"Cheque": ("Cheque", "Check"),
}
CENTS = Decimal("0.01")


def clean(value) -> str:
	return " ".join(str(value or "").split())


def fold(value) -> str:
	return clean(value).casefold()


def money(value) -> float:
	quantized = Decimal(str(0 if value is None or value == "" else value)).quantize(
		CENTS, rounding=ROUND_HALF_UP
	)
	return float(quantized)


def resolve_payment_company(home, hinted, allowed) -> str:
	"""Company on the payment. The screen's company wins when the user may use it.

	The customer's own company is the fallback. A company outside `allowed`
	is never returned, which is how the company wall stays in force.
	"""
	allowed_names = {clean(name) for name in (allowed or []) if clean(name)}
	hint = clean(hinted)
	own = clean(home)
	if hint and hint in allowed_names:
		return hint
	if own and own in allowed_names:
		return own
	return ""


def match_mode(mode, names) -> str | None:
	"""A Mode of Payment already on the site. UPI can use Wire Transfer."""
	candidates = MODE_CANDIDATES.get(clean(mode))
	if not candidates:
		return None
	folded = {}
	for name in names or []:
		text = clean(name)
		if text:
			folded.setdefault(fold(text), text)
	for candidate in candidates:
		found = folded.get(fold(candidate))
		if found:
			return found
	return None


def payment_accounts(payment_type, party_account, money_account) -> dict:
	"""v16 account fields. Receive debits the party (`paid_from`) and credits cash or bank (`paid_to`).

	Pay is the reverse. `party_account` is not a Payment Entry field in v16, and HRMS's
	EmployeePaymentEntry raises if something reads it.
	"""
	kind = clean(payment_type) or "Receive"
	party = clean(party_account)
	money_acc = clean(money_account)
	if kind == "Pay":
		return {"paid_from": money_acc, "paid_to": party}
	return {"paid_from": party, "paid_to": money_acc}


def apply_payment_accounts(doc, party_account, money_account) -> dict:
	"""Write paid_from / paid_to. Never reads party_account."""
	accounts = payment_accounts(getattr(doc, "payment_type", None), party_account, money_account)
	if accounts["paid_from"]:
		doc.paid_from = accounts["paid_from"]
	if accounts["paid_to"]:
		doc.paid_to = accounts["paid_to"]
	shadow = accounts["paid_to"] if clean(getattr(doc, "payment_type", None)) == "Pay" else accounts["paid_from"]
	try:
		getattr(doc, "party_account")
	except AttributeError:
		try:
			object.__setattr__(doc, "party_account", shadow or "")
		except Exception:
			pass
	return accounts


def check_allocations(amount, invoices, allocations) -> dict:
	"""Each allocation stays within that invoice. The sum stays within the amount paid."""
	paid, problem = _amount(amount)
	if problem or paid is None:
		return {"ok": False, "error": problem or "Enter an amount.", "references": [], "allocated": 0.0, "unallocated": 0.0}
	if paid < 0:
		return {"ok": False, "error": "Amount has to be greater than zero.", "references": [], "allocated": 0.0, "unallocated": 0.0}
	book = {}
	for row in invoices or []:
		name = clean((row or {}).get("name") or (row or {}).get("invoice"))
		if name:
			book[name] = row or {}
	references = []
	total = Decimal("0")
	for raw in allocations or []:
		raw = raw or {}
		name = clean(raw.get("name") or raw.get("invoice") or raw.get("reference_name"))
		if not name:
			continue
		try:
			alloc = Decimal(str(money(raw.get("allocated") if raw.get("allocated") not in (None, "") else raw.get("allocated_amount"))))
		except Exception:
			return {"ok": False, "error": "Allocation has to be a number.", "references": [], "allocated": 0.0, "unallocated": 0.0}
		if alloc == 0:
			continue
		invoice = book.get(name)
		if not invoice:
			return {"ok": False, "error": f"Invoice {name} is not open.", "references": [], "allocated": 0.0, "unallocated": 0.0}
		outstanding = Decimal(str(money(invoice.get("outstanding"))))
		doctype = clean(invoice.get("doctype") or raw.get("reference_doctype") or "Sales Invoice")
		if outstanding >= 0 and (alloc < 0 or alloc > outstanding):
			return {"ok": False, "error": f"{name} can take at most {money(outstanding)}.", "references": [], "allocated": 0.0, "unallocated": 0.0}
		if outstanding < 0 and (alloc > 0 or alloc < outstanding):
			return {"ok": False, "error": f"{name} can take at most {money(outstanding)}.", "references": [], "allocated": 0.0, "unallocated": 0.0}
		total += alloc
		references.append(
			{"reference_doctype": doctype, "reference_name": name, "allocated_amount": money(alloc)}
		)
	if total > Decimal(str(paid)):
		return {"ok": False, "error": "That is more than the amount.", "references": [], "allocated": money(total), "unallocated": 0.0}
	return {
		"ok": True,
		"error": "",
		"references": references,
		"allocated": money(total),
		"unallocated": money(Decimal(str(paid)) - total),
	}


def auto_allocate(amount, invoices) -> list:
	"""Oldest invoice first. Credit notes (negative outstanding) are taken in full first."""
	paid, problem = _amount(amount)
	if problem or paid is None or paid < 0:
		paid = 0.0
	ordered = sorted(
		[row or {} for row in (invoices or [])],
		key=lambda row: (clean(row.get("date") or row.get("posting_date")) or "9999-99-99", clean(row.get("name"))),
	)
	credits = [row for row in ordered if money(row.get("outstanding")) < 0 and clean(row.get("name"))]
	debits = [row for row in ordered if money(row.get("outstanding")) > 0 and clean(row.get("name"))]
	chosen = []
	for row in credits:
		chosen.append(_alloc_row(row, money(row.get("outstanding"))))
	left = Decimal(str(paid)) - sum(Decimal(str(row["allocated"])) for row in chosen)
	for row in debits:
		due = Decimal(str(money(row.get("outstanding"))))
		take = due if due <= left else left
		if take < 0:
			take = Decimal("0")
		left -= take
		chosen.append(_alloc_row(row, money(take)))
	return chosen


def _alloc_row(row, allocated) -> dict:
	return {
		"name": clean(row.get("name")),
		"doctype": clean(row.get("doctype") or "Sales Invoice"),
		"date": clean(row.get("date") or row.get("posting_date")),
		"outstanding": money(row.get("outstanding")),
		"allocated": money(allocated),
	}


def keep_cash_movement(row) -> bool:
	"""Cash & Bank lists money, not quotations or unpaid bills."""
	kind = clean((row or {}).get("doctype"))
	if kind in {"Payment Entry", "Journal Entry", "Cash Transfer"}:
		return True
	if kind == "Sales Invoice":
		return _flag((row or {}).get("is_pos")) or _flag((row or {}).get("is_paid"))
	return False


def _flag(value) -> bool:
	return clean(value).casefold() in {"1", "true", "yes", "y"}


def money_account_spec(company, account_name, kind, bank_parent, cash_parent) -> dict:
	"""A ledger account under Bank Accounts or Cash In Hand. Nothing is inserted here."""
	label = clean(account_name)
	folded = fold(kind)
	if folded not in {"bank", "cash", "upi"}:
		return {"ok": False, "error": "Choose Bank, Cash, or UPI."}
	if not label:
		return {"ok": False, "error": "Enter the account name."}
	if not clean(company):
		return {"ok": False, "error": "Choose a company."}
	parent = clean(cash_parent) if folded == "cash" else clean(bank_parent)
	if not parent:
		return {"ok": False, "error": "This company has no Bank Accounts or Cash In Hand group."}
	return {
		"ok": True,
		"error": "",
		"account_name": label,
		"company": clean(company),
		"parent_account": parent,
		"account_type": "Cash" if folded == "cash" else "Bank",
		"is_group": 0,
		"root_type": "Asset",
	}


def validate_receipt(payload) -> list[str]:
	"""Reasons this payment cannot be saved yet. Empty means the amount can be allocated."""
	payload = payload or {}
	errors = []
	if not clean(payload.get("customer")):
		errors.append("Choose a customer.")
	if not clean(payload.get("company")):
		errors.append("Choose a company.")
	amount, problem = _amount(payload.get("amount"))
	if problem:
		errors.append(problem)
	elif amount is not None and amount <= 0:
		errors.append("Amount has to be greater than zero.")
	mode = clean(payload.get("mode"))
	if mode not in MODES:
		errors.append("Choose Cash, UPI, Bank, or Cheque.")
	elif mode != "Cash" and not clean(payload.get("reference_no")):
		errors.append("Enter the reference number.")
	return errors


def allocate_oldest(invoices, amount) -> dict:
	"""Apply `amount` to open invoices, oldest posting date first.

	Each row keeps what was outstanding, what this payment takes, and what is
	left on that invoice. A payment larger than the book leaves the extra
	unallocated. Outstanding after is the open book minus what was allocated.
	"""
	paid, problem = _amount(amount)
	if problem or paid is None:
		paid = 0.0
	if paid < 0:
		paid = 0.0
	remaining = Decimal(str(paid))
	ordered = sorted(
		[row or {} for row in (invoices or [])],
		key=lambda row: (
			clean(row.get("posting_date")) or "9999-99-99",
			clean(row.get("due_date")) or "9999-99-99",
			clean(row.get("name")),
		),
	)
	rows = []
	outstanding = Decimal("0")
	allocated = Decimal("0")
	for row in ordered:
		due = Decimal(str(money(row.get("outstanding"))))
		if due <= 0 or not clean(row.get("name")):
			continue
		outstanding += due
		take = due if due <= remaining else remaining
		remaining -= take
		allocated += take
		rows.append(
			{
				"invoice": clean(row.get("name")),
				"posting_date": clean(row.get("posting_date")),
				"due_date": clean(row.get("due_date")),
				"outstanding": money(due),
				"allocated": money(take),
				"left": money(due - take),
			}
		)
	return {
		"rows": rows,
		"allocated": money(allocated),
		"unallocated": money(remaining),
		"outstanding_before": money(outstanding),
		"outstanding_after": money(outstanding - allocated),
	}


def _amount(value):
	if value is None or clean(value) == "":
		return None, "Enter an amount."
	try:
		return money(value), None
	except Exception:
		return None, "Amount has to be a number."
