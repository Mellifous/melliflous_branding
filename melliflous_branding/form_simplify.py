# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Shorter lists and plain words on the daily doctypes. Fields stay in the form."""

from __future__ import annotations

# Column fieldname, plain header. The title column is the document name and is not repeated.
LIST_COLUMNS: dict[str, tuple[tuple[str, str], ...]] = {
	"Sales Invoice": (
		("customer", "Customer"),
		("posting_date", "Date"),
		("grand_total", "Total"),
		("outstanding_amount", "Due"),
		("status", "Status"),
	),
	"Purchase Invoice": (
		("supplier", "Supplier"),
		("posting_date", "Date"),
		("grand_total", "Total"),
		("outstanding_amount", "Due"),
		("status", "Status"),
	),
	"Payment Entry": (
		("party", "Party"),
		("posting_date", "Date"),
		("payment_type", "In / Out"),
		("paid_amount", "Amount"),
		("status", "Status"),
	),
	"Customer": (
		("customer_name", "Name"),
		("customer_group", "Group"),
		("mobile_no", "Phone"),
	),
	"Supplier": (
		("supplier_name", "Name"),
		("supplier_group", "Group"),
		("mobile_no", "Phone"),
	),
	"Item": (
		("item_name", "Item"),
		("item_group", "Group"),
		("stock_uom", "UOM"),
		("gst_hsn_code", "HSN"),
	),
	"Journal Entry": (
		("posting_date", "Date"),
		("voucher_type", "Type"),
		("total_debit", "Amount"),
		("user_remark", "Note"),
	),
}

FORM_HINTS: tuple[tuple[str, str, str], ...] = (
	(
		"Sales Invoice",
		"naming_series",
		"Invoice number. GST and e-invoice use this same number.",
	),
	(
		"Sales Invoice",
		"update_stock",
		"Leave this off for a normal bill. Tick it only when the bill itself should move stock.",
	),
	(
		"Sales Invoice",
		"is_return",
		"Tick this for a credit note (sales return). The bill still saves if you leave the batch blank.",
	),
	(
		"Purchase Invoice",
		"is_return",
		"Tick this for a debit note (purchase return).",
	),
	(
		"Purchase Invoice",
		"update_stock",
		"Tick this only when the bill should also receive stock.",
	),
	(
		"Payment Entry",
		"payment_type",
		"Receive is money in. Pay is money out. Internal Transfer moves cash between your own accounts.",
	),
	(
		"Payment Entry",
		"party_type",
		"Customer when you collect. Supplier when you pay.",
	),
	(
		"Journal Entry",
		"voucher_type",
		"Use a Journal Entry for an expense or an adjustment. Debit and credit must match.",
	),
	(
		"Customer",
		"credit_limits",
		"How much this party can buy on credit.",
	),
	(
		"Item",
		"has_batch_no",
		"Tick if stock tracks batches. You can still type a batch on the bill without this.",
	),
	(
		"Item",
		"gst_hsn_code",
		"HSN or SAC printed on the tax invoice.",
	),
)

# Section labels collapsed on open. The fields stay on the form.
COLLAPSE_LABELS: dict[str, tuple[str, ...]] = {
	"Sales Invoice": (
		"Accounting Dimensions",
		"Subscription",
		"Print Settings",
		"Printing Settings",
		"Sales Team",
		"Loyalty Points",
		"Time Sheets",
		"More Information",
		"Terms and Conditions",
		"Address and Contact",
		"Payment Schedule",
		"Advances",
		"Sales Partner",
	),
	"Purchase Invoice": (
		"Accounting Dimensions",
		"Subscription",
		"More Information",
		"Terms and Conditions",
		"Address and Contact",
		"Payment Schedule",
		"Advances",
	),
	"Payment Entry": (
		"Accounting Dimensions",
		"Subscription",
		"More Information",
		"Deductions or Loss",
		"Print Settings",
	),
	"Customer": (
		"More Information",
		"Sales Team",
		"Address and Contact",
	),
	"Supplier": (
		"More Information",
		"Address and Contact",
	),
	"Item": (
		"Description",
		"Inventory Settings",
		"Manufacturing",
		"Website",
		"Purchasing",
	),
	"Journal Entry": (
		"Accounting Dimensions",
		"More Information",
		"Reference",
		"Printing Settings",
	),
}

KEEP_OPEN: frozenset[str] = frozenset(
	{
		"customer",
		"supplier",
		"items",
		"items and taxes",
		"taxes",
		"taxes and charges",
		"currency and price list",
		"additional discount",
		"discount",
		"e-way bill",
		"eway bill",
		"gst",
		"gst details",
		"india compliance",
		"payment",
		"accounts",
	}
)


def list_columns(doctype, available) -> list[tuple[str, str]]:
	"""Key columns that exist on this doctype. Missing fields are left out."""
	have = {str(name) for name in (available or [])}
	return [pair for pair in LIST_COLUMNS.get(doctype, ()) if pair[0] in have]


def hints_by_doctype() -> dict[str, list[dict[str, str]]]:
	grouped: dict[str, list[dict[str, str]]] = {}
	for doctype, fieldname, description in FORM_HINTS:
		grouped.setdefault(doctype, []).append({"fieldname": fieldname, "description": description})
	return grouped


def sections_to_collapse(fields, labels, keep_open=None) -> list[str]:
	"""Section Break fieldnames whose label is in the collapse list and not kept open."""
	wanted = {" ".join(str(label).split()).casefold() for label in (labels or [])}
	keep = {str(label).casefold() for label in (keep_open if keep_open is not None else KEEP_OPEN)}
	found = []
	for field in fields or []:
		if (field.get("fieldtype") or "") != "Section Break":
			continue
		label = " ".join(str(field.get("label") or "").split()).casefold()
		fieldname = str(field.get("fieldname") or "")
		if not label or not fieldname or label in keep or label not in wanted:
			continue
		found.append(fieldname)
	return found
