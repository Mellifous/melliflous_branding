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
