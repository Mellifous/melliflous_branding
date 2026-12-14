# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Move Distributor 360 cards when a payment is submitted, cancelled, or amended.

Only custom_pipeline_stage and custom_pipeline_stage_on are written. The
Payment Entry and the Sales Invoice are left as ERPNext saved them.
"""

from __future__ import annotations

import frappe

from melliflous_branding.payment_sync import payment_stage_updates
from melliflous_branding.targets import clean_text


def sync_party_payment(doc, method=None):
	"""Payment Entry and Journal Entry. Drafts do not move a card."""
	if not doc:
		return
	doctype = clean_text(getattr(doc, "doctype", ""))
	if doctype not in {"Payment Entry", "Journal Entry"}:
		return
	if int(getattr(doc, "docstatus", 0) or 0) == 0 and method not in {"on_cancel", "on_trash"}:
		return
	customers = _customers(doc)
	if not customers:
		return
	today = frappe.utils.today()
	documents = _documents(customers)
	receipts = _receipts(customers)
	updates = payment_stage_updates(documents, receipts, today)
	for row in updates:
		if not frappe.db.exists(row["doctype"], row["name"]):
			continue
		meta = frappe.get_meta(row["doctype"])
		for field in ("custom_pipeline_stage", "custom_pipeline_stage_on"):
			if meta.has_field(field):
				frappe.db.set_value(row["doctype"], row["name"], field, row[field], update_modified=False)
	frappe.publish_realtime("hisab_payment", {"customers": customers}, after_commit=True)


def backfill_payment_stages() -> dict:
	"""Recompute the pipeline stamp from submitted receipts. Does not save a PE or SI."""
	if not frappe.db.table_exists("Sales Invoice"):
		return {"updated": 0}
	customers = []
	rows = frappe.db.sql(
		"""
		select distinct customer from `tabSales Invoice` where docstatus = 1 and ifnull(customer, '') != ''
		""",
		as_dict=True,
	)
	customers = [clean_text(row.get("customer")) for row in rows if clean_text(row.get("customer"))]
	if not customers:
		return {"updated": 0}
	updates = payment_stage_updates(_documents(customers), _receipts(customers), frappe.utils.today())
	count = 0
	for row in updates:
		meta = frappe.get_meta(row["doctype"])
		for field in ("custom_pipeline_stage", "custom_pipeline_stage_on"):
			if meta.has_field(field):
				frappe.db.set_value(row["doctype"], row["name"], field, row[field], update_modified=False)
				count += 1
	return {"updated": count}


def _stage_sql(doctype, alias="") -> str:
	prefix = f"{alias}." if alias else ""
	if frappe.db.has_column(doctype, "custom_pipeline_stage"):
		return f"ifnull({prefix}`custom_pipeline_stage`, '')"
	return "''"


def _customers(doc) -> list[str]:
	found = []
	party_type = clean_text(doc.get("party_type"))
	party = clean_text(doc.get("party"))
	if party and party_type in {"", "Customer"}:
		found.append(party)
	for row in doc.get("accounts") or []:
		if clean_text(row.get("party_type")) == "Customer" and clean_text(row.get("party")):
			found.append(clean_text(row.get("party")))
	ordered = []
	for name in found:
		if name not in ordered:
			ordered.append(name)
	return ordered


def _documents(customers) -> list[dict]:
	if not customers:
		return []
	documents = []
	if frappe.db.table_exists("Sales Invoice"):
		stage = _stage_sql("Sales Invoice")
		rows = frappe.db.sql(
			f"""
			select name, customer, {stage} as pipeline_stage
			from `tabSales Invoice`
			where docstatus = 1 and customer in %(customers)s
			""",
			{"customers": customers},
			as_dict=True,
		)
		for row in rows:
			documents.append(
				{
					"doctype": "Sales Invoice",
					"name": row.get("name"),
					"customer": row.get("customer"),
					"pipeline_stage": row.get("pipeline_stage"),
				}
			)
	if frappe.db.table_exists("Sales Order") and frappe.db.table_exists("Sales Invoice Item"):
		stage = _stage_sql("Sales Order", "so")
		orders = frappe.db.sql(
			f"""
			select so.name, so.customer, {stage} as pipeline_stage,
				si.name as invoice_name
			from `tabSales Order` so
			left join `tabSales Invoice Item` item on item.sales_order = so.name
			left join `tabSales Invoice` si on si.name = item.parent and si.docstatus = 1
			where so.docstatus = 1 and so.customer in %(customers)s
			""",
			{"customers": customers},
			as_dict=True,
		)
		grouped = {}
		for row in orders:
			slot = grouped.setdefault(
				row.get("name"),
				{
					"doctype": "Sales Order",
					"name": row.get("name"),
					"customer": row.get("customer"),
					"pipeline_stage": row.get("pipeline_stage"),
					"invoice_names": [],
				},
			)
			if row.get("invoice_name") and row.get("invoice_name") not in slot["invoice_names"]:
				slot["invoice_names"].append(row.get("invoice_name"))
		documents.extend(grouped.values())
	return documents


def _receipts(customers) -> list[dict]:
	receipts = []
	if frappe.db.table_exists("Payment Entry"):
		rows = frappe.db.sql(
			"""
			select name, party, party_type, docstatus, paid_amount, unallocated_amount
			from `tabPayment Entry`
			where docstatus = 1 and party_type = 'Customer' and party in %(customers)s
			""",
			{"customers": customers},
			as_dict=True,
		)
		refs = []
		if rows and frappe.db.table_exists("Payment Entry Reference"):
			names = [row.get("name") for row in rows]
			refs = frappe.db.sql(
				"""
				select parent, reference_doctype, reference_name, allocated_amount
				from `tabPayment Entry Reference`
				where parent in %(names)s
				""",
				{"names": names},
				as_dict=True,
			)
		by_parent = {}
		for ref in refs:
			by_parent.setdefault(ref.get("parent"), []).append(ref)
		for row in rows:
			row["references"] = by_parent.get(row.get("name")) or []
			receipts.append(row)
	if frappe.db.table_exists("Journal Entry") and frappe.db.table_exists("Journal Entry Account"):
		lines = frappe.db.sql(
			"""
			select je.name, acc.party, acc.credit, acc.debit
			from `tabJournal Entry` je
			inner join `tabJournal Entry Account` acc on acc.parent = je.name
			where je.docstatus = 1 and acc.party_type = 'Customer' and acc.party in %(customers)s
			""",
			{"customers": customers},
			as_dict=True,
		)
		for line in lines:
			if float(line.get("credit") or 0) <= 0:
				continue
			receipts.append(
				{
					"party": line.get("party"),
					"party_type": "Customer",
					"docstatus": 1,
					"paid_amount": line.get("credit"),
					"unallocated_amount": line.get("credit"),
					"references": [],
					"customer_credit": True,
				}
			)
	return receipts
