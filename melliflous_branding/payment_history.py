# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One date-ordered party ledger. The caller passes rows from a single query."""

from __future__ import annotations


def _money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def _day(value) -> str:
	return str(value or "")[:10]


def _shown_mode_reference(row) -> dict:
	"""Mode and reference for one ledger row. Invoices use Credit and the invoice number."""
	doctype = " ".join(str(row.get("doctype") or "").split())
	mode = " ".join(str(row.get("mode") or row.get("mode_of_payment") or "").split())
	reference = " ".join(str(row.get("reference_no") or row.get("reference") or "").split())
	name = " ".join(str(row.get("name") or "").split())
	if doctype in {"Sales Invoice", "Purchase Invoice"}:
		mode = "Credit" if int(row.get("is_return") or 0) != 1 else "-"
		reference = name or reference
	elif doctype == "Journal Entry":
		mode = mode or " ".join(str(row.get("voucher_type") or "").split()) or "Journal"
		reference = reference or name
	else:
		shown = payment_mode_and_reference(row)
		mode = shown["mode"]
		reference = shown["reference"]
	return {"mode": mode, "reference_no": reference}


def payment_mode_and_reference(row) -> dict:
	"""Mode from the payment, then the cash or bank account, then a dash. Reference falls back to the voucher."""
	row = row or {}
	mode = " ".join(str(row.get("mode") or row.get("mode_of_payment") or "").split())
	reference = " ".join(str(row.get("reference_no") or row.get("reference") or "").split())
	name = " ".join(str(row.get("name") or row.get("voucher") or "").split())
	account_type = " ".join(str(row.get("account_type") or "").split())
	if not mode and account_type in {"Cash", "Bank"}:
		mode = account_type
	return {"mode": mode or "-", "reference": reference or name}


def _kind(row) -> str:
	doctype = " ".join(str(row.get("doctype") or "").split())
	if doctype == "Sales Invoice":
		return "Credit note" if int(row.get("is_return") or 0) == 1 else "Invoice"
	if doctype == "Purchase Invoice":
		return "Debit note" if int(row.get("is_return") or 0) == 1 else "Invoice"
	if doctype == "Payment Entry":
		return "Payment"
	if doctype == "Journal Entry":
		return "JV"
	return doctype or "Entry"


def party_history(rows, date_from="", date_to="", page=1, page_size=20) -> dict:
	"""Newest first, with a running balance. Submitted rows only are expected."""
	start = _day(date_from)
	end = _day(date_to)
	prepared = []
	for row in rows or []:
		status = row.get("docstatus")
		if status is None:
			status = 1
		if int(status) != 1:
			continue
		day = _day(row.get("date") or row.get("posting_date"))
		shown = _shown_mode_reference(row)
		prepared.append(
			{
				"date": day,
				"doctype": row.get("doctype") or "",
				"name": row.get("name") or "",
				"type": _kind(row),
				"mode": shown["mode"],
				"reference_no": shown["reference_no"],
				"payment_type": row.get("payment_type") or "",
				"debit": _money(row.get("debit")),
				"credit": _money(row.get("credit")),
			}
		)
	prepared.sort(key=lambda row: (row["date"], row["doctype"], row["name"]))
	opening = 0.0
	in_range = []
	for row in prepared:
		if start and row["date"] < start:
			opening = round(opening + row["debit"] - row["credit"], 2)
			continue
		if end and row["date"] > end:
			continue
		in_range.append(row)
	balance = opening
	for row in in_range:
		balance = round(balance + row["debit"] - row["credit"], 2)
		row["balance"] = balance
	current = balance
	ordered = list(reversed(in_range))
	size = max(1, int(page_size or 20))
	index = max(1, int(page or 1))
	begin = (index - 1) * size
	pages = max(1, (len(ordered) + size - 1) // size)
	return {
		"balance": current,
		"opening": opening,
		"page": index,
		"pages": pages,
		"page_size": size,
		"total": len(ordered),
		"rows": ordered[begin : begin + size],
	}


def history_sql(party_type="Customer") -> str:
	"""One statement. Callers must not query once per row."""
	if party_type == "Supplier":
		invoice = "Purchase Invoice"
		party_field = "supplier"
		bill_debit = "case when ifnull(is_return, 0) = 1 then abs(ifnull(grand_total, 0)) else 0 end"
		bill_credit = "case when ifnull(is_return, 0) = 1 then 0 else abs(ifnull(grand_total, 0)) end"
	else:
		invoice = "Sales Invoice"
		party_field = "customer"
		bill_debit = "case when ifnull(is_return, 0) = 1 then 0 else abs(ifnull(grand_total, 0)) end"
		bill_credit = "case when ifnull(is_return, 0) = 1 then abs(ifnull(grand_total, 0)) else 0 end"
	return f"""
	select posting_date as date, '{invoice}' as doctype, name,
		ifnull(is_return, 0) as is_return,
		case when ifnull(is_return, 0) = 1 then '-' else 'Credit' end as mode,
		name as reference_no,
		{bill_debit} as debit,
		{bill_credit} as credit,
		1 as docstatus, {party_field} as party, company, '' as account_type, '' as payment_type
	from `tab{invoice}`
	where docstatus = 1 and {party_field} = %(party)s and company = %(company)s
	union all
	select pe.posting_date, 'Payment Entry', pe.name, 0, ifnull(pe.mode_of_payment, ''), ifnull(nullif(pe.reference_no, ''), pe.name),
		case when pe.payment_type = 'Pay' then ifnull(pe.paid_amount, 0) else 0 end,
		case when pe.payment_type = 'Receive' then ifnull(pe.paid_amount, 0) else 0 end,
		1, pe.party, pe.company, ifnull(money.account_type, ''), ifnull(pe.payment_type, '')
	from `tabPayment Entry` pe
	left join `tabAccount` money on money.name = pe.paid_to
	where pe.docstatus = 1 and pe.party_type = %(party_type)s and pe.party = %(party)s and pe.company = %(company)s
	union all
	select je.posting_date, 'Journal Entry', je.name, 0, ifnull(je.voucher_type, 'Journal'), je.name,
		ifnull(acc.debit, 0), ifnull(acc.credit, 0),
		1, acc.party, je.company, '', ''
	from `tabJournal Entry` je
	inner join `tabJournal Entry Account` acc on acc.parent = je.name
	where je.docstatus = 1 and acc.party_type = %(party_type)s and acc.party = %(party)s and je.company = %(company)s
	"""
