# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Read-only cancel preview. Confirming a cancel is a later step and is not done here."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.hisab_simple import cancel_plan


@frappe.whitelist()
def guided_cancel(invoice=None):
	name = " ".join(str(invoice or "").split())
	if not name or not frappe.db.exists("Sales Invoice", name):
		frappe.throw(_("That invoice was not found."))
	if not frappe.has_permission("Sales Invoice", "read", name):
		frappe.throw(_("You cannot read that invoice."), frappe.PermissionError)
	doc = frappe.get_doc("Sales Invoice", name)
	paid = 0
	try:
		paid = float(doc.get("grand_total") or 0) - float(doc.get("outstanding_amount") or 0)
	except (TypeError, ValueError):
		paid = 0
	return cancel_plan(
		{
			"paid": max(0, paid),
			"irn": doc.get("irn"),
			"irn_date": str(doc.get("einvoice_date") or "")[:10] or None,
			"eway_bill": doc.get("ewaybill"),
			"goods_ready": doc.get("custom_goods_ready"),
		},
		frappe.utils.today(),
	)
