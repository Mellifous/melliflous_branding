# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Which Distributor 360 cards a payment should move. No document is written here."""

from __future__ import annotations


def _money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def _clean(value) -> str:
	return " ".join(str(value or "").split())


def payment_stage_updates(documents, receipts, today) -> list[dict]:
	"""Custom pipeline fields only.

	A submitted customer receipt that names a sales invoice, or an unallocated
	receipt for that customer, moves the customer's billed cards to Payments.
	Cancelling the last such receipt clears a Payments stamp so the card falls
	back to the document stage. Sales invoices and payment entries are not in
	the result.
	"""
	day = _clean(today)[:10]
	touched_invoices = set()
	open_customers = set()
	for receipt in receipts or []:
		if int(receipt.get("docstatus") or 0) != 1:
			continue
		if _clean(receipt.get("party_type") or "Customer") != "Customer":
			continue
		party = _clean(receipt.get("party") or receipt.get("customer"))
		if not party:
			continue
		refs = list(receipt.get("references") or [])
		named = False
		for ref in refs:
			if _clean(ref.get("reference_doctype") or "Sales Invoice") != "Sales Invoice":
				continue
			name = _clean(ref.get("reference_name"))
			if name and _money(ref.get("allocated_amount") or ref.get("allocated")) > 0:
				touched_invoices.add(name)
				named = True
		if _money(receipt.get("unallocated_amount")) > 0 or (not named and _money(receipt.get("paid_amount")) > 0):
			open_customers.add(party)
		if receipt.get("customer_credit"):
			open_customers.add(party)
	updates = []
	for doc in documents or []:
		doctype = _clean(doc.get("doctype"))
		name = _clean(doc.get("name"))
		if doctype not in {"Sales Invoice", "Sales Order"} or not name:
			continue
		customer = _clean(doc.get("customer"))
		invoices = {_clean(item) for item in (doc.get("invoice_names") or []) if _clean(item)}
		if doctype == "Sales Invoice":
			invoices.add(name)
		hit = bool(invoices & touched_invoices) or customer in open_customers
		current = _clean(doc.get("pipeline_stage")).casefold()
		if hit and current != "payment":
			updates.append(
				{
					"doctype": doctype,
					"name": name,
					"custom_pipeline_stage": "payment",
					"custom_pipeline_stage_on": day,
				}
			)
		elif not hit and current == "payment":
			updates.append(
				{
					"doctype": doctype,
					"name": name,
					"custom_pipeline_stage": "",
					"custom_pipeline_stage_on": day,
				}
			)
	return updates
