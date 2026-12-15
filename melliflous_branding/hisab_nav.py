# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hisab 360 sidebar. Hisab pages win. Missing reports and forbidden doctypes are left out."""

from __future__ import annotations

HISAB_ROUTES = frozenset(
	{
		"command-home",
		"launcher",
		"parties-khata",
		"cash-bank",
		"smart-reports",
		"bill-scanner",
		"distributor-360",
		"vans-360",
	}
)
STANDARD_ROOTS = frozenset({"list", "form", "query-report", "tree", "report"})
APP_PAGES = HISAB_ROUTES | frozenset({"check-in"})

# What daily accounting already does inside Hisab 360, and what stays a standard screen.
ACCOUNTING_SCOPE = {
	"hisab": (
		"Party ledger with PDF statement and WhatsApp reminder on Parties & Khata",
		"Receivable ageing on Smart Reports",
		"Quick payment in and out on Fast Billing, Cash & Bank, and Khata",
		"Credit notes and debit notes as return invoices",
		"Expense from Cash & Bank, with Journal Entry when you need a voucher",
		"Bill-wise profit, low stock, and expiry on Smart Reports",
		"Day book of cash and bank on Cash & Bank",
	),
	"erpnext": (
		"General Ledger, Trial Balance, Profit and Loss, Balance Sheet, Cash Flow",
		"Chart of Accounts and Bank Reconciliation Statement",
		"Stock Balance, Stock Ledger, Stock Entry, and Batches",
		"GSTR-1, GSTR-3B, GSTR-2B reconciliation, and HSN summary when india_compliance has them",
		"e-Way Bills and e-Invoices",
		"Sales Register, Purchase Register, item-wise sales, and party-wise sales",
	),
}

DOCTYPES = (
	"Sales Invoice",
	"Purchase Invoice",
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Purchase Order",
	"Purchase Receipt",
	"Payment Entry",
	"Journal Entry",
	"Customer",
	"Supplier",
	"Item",
	"Item Price",
	"Account",
	"Company",
	"User",
	"Print Format",
	"Stock Entry",
	"Batch",
	"Van",
	"Van Daily Report",
	"Employee Checkin",
	"Attendance",
	"e-Waybill Log",
	"e-Waybill",
	"e-Invoice Log",
	"GST Settings",
)
REPORTS = (
	"GSTR-1",
	"GSTR-3B",
	"GSTR-2B",
	"HSN-wise-summary of outward supplies",
	"HSN-wise Summary of Outward Supplies",
	"Sales Register",
	"GST Sales Register",
	"Purchase Register",
	"GST Purchase Register",
	"Item-wise Sales Register",
	"Sales Analytics",
	"Customer Ledger Summary",
	"General Ledger",
	"Bank Reconciliation Statement",
	"Trial Balance",
	"Profit and Loss Statement",
	"Balance Sheet",
	"Cash Flow",
	"Accounts Receivable",
	"Accounts Payable",
	"Gross Profit",
	"Customer Credit Balance",
	"Stock Balance",
	"Stock Ledger",
	"Batch Item Expiry Status",
	"Day Book",
)
PAGES = (
	"command-home",
	"launcher",
	"parties-khata",
	"cash-bank",
	"smart-reports",
	"bill-scanner",
	"distributor-360",
	"vans-360",
	"check-in",
	"purchase-reconciliation",
	"purchase-reconciliation-tool",
	"gst-settings",
)


def _clean(value) -> str:
	if value is None:
		return ""
	return " ".join(str(value).split())


def _fold(value) -> str:
	return _clean(value).casefold()


def shell_for_route(route) -> str:
	"""'hisab' on a Hisab page, 'standard' on a list, form, or report, blank on the apps landing."""
	parts = [_fold(part) for part in (route or []) if _fold(part)]
	if not parts:
		return ""
	if parts[0] in {"desktop", "desk", "workspaces", "app"}:
		return ""
	if parts[0] in HISAB_ROUTES:
		return "hisab"
	if parts[0] in STANDARD_ROOTS:
		return "standard"
	return ""


def active_section(sections, route) -> str:
	"""The section that contains the page the user is on. Blank when none match."""
	for section in sections or []:
		for link in (section or {}).get("links") or []:
			if link_is_active(link, route):
				return _clean((section or {}).get("label"))
	return ""


def _saved_open(value) -> bool:
	return value in {1, True, "1", "true", "True", "open"}


def sections_open(sections, route, saved=None) -> list[str]:
	"""Accordion sections that should be expanded.

	Home is a single link, not a dropdown. The section for the current page is
	always open. Every other section stays closed unless the user left it open.
	"""
	saved = saved or {}
	current = active_section(sections, route)
	opened = []
	for section in sections or []:
		label = _clean((section or {}).get("label"))
		if not label or label == "Home":
			continue
		if label == current or _saved_open(saved.get(label)):
			opened.append(label)
	return opened


def match_sections(sections, query) -> list:
	"""Links whose label matches. A section with no matches is omitted. Matches stay open."""
	needle = _fold(query)
	if not needle:
		return [dict(section) for section in sections or []]
	found = []
	for section in sections or []:
		label = _clean((section or {}).get("label"))
		label_hit = needle in _fold(label)
		links = []
		for link in (section or {}).get("links") or []:
			if label_hit or needle in _fold((link or {}).get("label")):
				links.append(link)
		if not links:
			continue
		row = dict(section)
		row["links"] = links
		row["force_open"] = label != "Home"
		found.append(row)
	return found


def visible_sections(sections, can_read) -> list:
	"""Drop a section when every link is hidden for this user."""
	found = []
	for section in sections or []:
		links = []
		for link in (section or {}).get("links") or []:
			need = _clean((link or {}).get("read"))
			if need and not can_read(need):
				continue
			links.append(link)
		if not links:
			continue
		row = dict(section)
		row["links"] = links
		found.append(row)
	return found


def link_is_active(link, route) -> bool:
	route = [_fold(part) for part in (route or []) if _fold(part)]
	target = [_fold(part) for part in (link or {}).get("route") or [] if _fold(part)]
	kind = (link or {}).get("kind")
	if kind == "page":
		return bool(route and target) and route[0] == target[0]
	if kind == "new":
		doctype = _fold((link or {}).get("doctype"))
		return len(route) >= 3 and route[0] == "form" and route[1] == doctype and route[2] == "new"
	if kind == "list":
		if (link or {}).get("filters"):
			return False
		doctype = _fold((link or {}).get("doctype") or (target[1] if len(target) > 1 else ""))
		return len(route) >= 2 and route[0] == "list" and route[1] == doctype
	if kind == "report":
		name = _fold((link or {}).get("report") or (target[1] if len(target) > 1 else ""))
		return len(route) >= 2 and route[0] == "query-report" and route[1] == name
	if kind == "tree":
		doctype = _fold(target[1] if len(target) > 1 else "")
		return len(route) >= 2 and route[0] == "tree" and route[1] == doctype
	if kind == "form":
		return bool(target) and target == route[: len(target)]
	return target == route


def _page(label, page, read="", options=None):
	link = {"label": label, "kind": "page", "route": [page], "read": read}
	if options:
		link["options"] = options
	return link


def _doc_list(label, doctype, read=None, filters=None):
	link = {"label": label, "kind": "list", "doctype": doctype, "route": ["List", doctype], "read": read or doctype}
	if filters:
		link["filters"] = filters
	return link


def _report(label, name, read):
	return {"label": label, "kind": "report", "report": name, "route": ["query-report", name], "read": read}


def _form(label, doctype, read=None):
	return {"label": label, "kind": "form", "doctype": doctype, "route": ["Form", doctype], "read": read or doctype}


def _tree(label, doctype):
	return {"label": label, "kind": "tree", "route": ["Tree", doctype], "read": doctype}


def _new(label, doctype, options=None, values=None):
	link = {"label": label, "kind": "new", "doctype": doctype, "route": ["Form", doctype, "new"], "read": doctype}
	if options:
		link["options"] = options
	if values:
		link["values"] = values
	return link


def build_sidebar(*, can_read, reports, doctypes, pages, is_admin) -> dict:
	"""Sections the user can open. A missing report or a doctype they cannot read is dropped."""
	reports = {_clean(name) for name in (reports or []) if _clean(name)}
	doctypes = {_clean(name) for name in (doctypes or []) if _clean(name)}
	pages = {_clean(name) for name in (pages or []) if _clean(name)}

	def readable(doctype) -> bool:
		return bool(doctype) and doctype in doctypes and bool(can_read(doctype))

	def keep(link):
		if not link:
			return None
		need = link.get("read") or ""
		if need and not readable(need):
			return None
		if link["kind"] == "page" and link["route"][0] not in pages:
			return None
		if link["kind"] == "list" and link.get("doctype") not in doctypes:
			return None
		if link["kind"] == "report" and link.get("report") not in reports:
			return None
		if link["kind"] == "form" and link.get("doctype") not in doctypes:
			return None
		if link["kind"] == "tree" and link["route"][1] not in doctypes:
			return None
		return link

	def first_report(label, names, read):
		for name in names:
			if name in reports:
				return keep(_report(label, name, read))
		return None

	def first_page(label, names, read="", options=None):
		for name in names:
			if name in pages:
				return keep(_page(label, name, read, options))
		return None

	def page_or_report(label, page_names, report_names, read, options=None):
		found = first_page(label, page_names, read, options)
		if found:
			return found
		return first_report(label, report_names, read)

	def first_list(label, names, filters=None):
		for name in names:
			if name in doctypes:
				return keep(_doc_list(label, name, name, filters))
		return None

	sections = []

	def add(title, tone, links):
		rows = [link for link in links if link]
		if rows:
			sections.append({"label": title, "tone": tone, "links": rows})

	add("Home", "home", [keep(_page("Home", "launcher"))])
	add(
		"Sales",
		"sales",
		[
			keep(_new("New Invoice", "Sales Invoice", {"melliflous_fast": 1})),
			keep(_doc_list("Sales Invoices", "Sales Invoice")),
			keep(_doc_list("Quotations", "Quotation")),
			keep(_doc_list("Sales Orders", "Sales Order")),
			keep(_doc_list("Delivery Notes", "Delivery Note")),
			keep(_doc_list("Credit Notes", "Sales Invoice", filters={"is_return": 1})),
			keep(_page("Payments Received", "cash-bank", "Payment Entry")),
			first_list("e-Way Bills", ("e-Waybill Log", "e-Waybill")),
			first_list("e-Invoices", ("e-Invoice Log",)),
		],
	)
	add(
		"Purchase",
		"purchase",
		[
			keep(_new("New Purchase Bill", "Purchase Invoice")),
			keep(_doc_list("Purchase Invoices", "Purchase Invoice")),
			keep(_doc_list("Purchase Orders", "Purchase Order")),
			keep(_doc_list("Purchase Receipts", "Purchase Receipt")),
			keep(_doc_list("Debit Notes", "Purchase Invoice", filters={"is_return": 1})),
			keep(_page("Payments Made", "cash-bank", "Payment Entry")),
			keep(_page("Bill Scanner", "bill-scanner")),
			keep(_doc_list("Suppliers", "Supplier")),
		],
	)
	add(
		"Accounts",
		"accounts",
		[
			keep(_page("Cash & Bank", "cash-bank", "Payment Entry")),
			keep(_doc_list("Payment Entry", "Payment Entry")),
			keep(_doc_list("Journal Entry", "Journal Entry")),
			keep(_new("Expenses", "Journal Entry", values={"voucher_type": "Journal Entry"})),
			keep(_tree("Chart of Accounts", "Account")),
			first_report("General Ledger", ("General Ledger",), "Account"),
			page_or_report(
				"Bank Reconciliation",
				(),
				("Bank Reconciliation Statement",),
				"Account",
			),
			page_or_report("Day Book", (), ("Day Book",), "Account"),
			first_report("Trial Balance", ("Trial Balance",), "Account"),
			first_report("Profit & Loss", ("Profit and Loss Statement",), "Account"),
			first_report("Balance Sheet", ("Balance Sheet",), "Account"),
			first_report("Cash Flow", ("Cash Flow",), "Account"),
			page_or_report(
				"Receivables",
				("smart-reports",),
				("Accounts Receivable",),
				"Sales Invoice",
				{"tab": "ageing"},
			),
			page_or_report(
				"Payables",
				("parties-khata",),
				("Accounts Payable",),
				"Purchase Invoice",
				{"tab": "pay"},
			),
		],
	)
	add(
		"Customers",
		"customers",
		[
			keep(_page("Parties & Khata", "parties-khata", "Customer")),
			keep(_doc_list("Customers", "Customer")),
			keep(_new("New Customer", "Customer")),
			first_report("Statements", ("Customer Ledger Summary",), "Customer"),
			keep(_page("Distributor 360", "distributor-360", "Customer")),
			first_report("Credit limits", ("Customer Credit Balance",), "Customer")
			or keep(_doc_list("Credit limits", "Customer")),
		],
	)
	price = first_report("Price Lists", ("Item-wise Price List", "Item Prices"), "Item")
	if price is None and "Item Price" in doctypes:
		price = keep(_doc_list("Price Lists", "Item Price"))
	add(
		"Items",
		"items",
		[
			keep(_doc_list("Items", "Item")),
			keep(_new("New Item", "Item")),
			price,
			first_report("Stock Balance", ("Stock Balance",), "Item"),
			first_report("Stock Ledger", ("Stock Ledger",), "Item"),
			keep(_doc_list("Stock Entry", "Stock Entry")),
			keep(_doc_list("Batches", "Batch")),
			page_or_report(
				"Low stock & expiry",
				("smart-reports",),
				("Batch Item Expiry Status",),
				"Item",
				{"tab": "stock", "filter": "low"},
			),
		],
	)
	gstr2 = page_or_report(
		"GSTR-2B reconciliation",
		("purchase-reconciliation", "purchase-reconciliation-tool"),
		("GSTR-2B",),
		"Purchase Invoice",
	)
	gst_settings = first_page("GST Settings", ("gst-settings",), "GST Settings") or keep(_form("GST Settings", "GST Settings"))
	add(
		"GST & Tax",
		"gst",
		[
			first_report("GSTR-1", ("GSTR-1",), "Sales Invoice"),
			first_report("GSTR-3B", ("GSTR-3B",), "Sales Invoice"),
			gstr2,
			first_report(
				"HSN summary",
				("HSN-wise-summary of outward supplies", "HSN-wise Summary of Outward Supplies"),
				"Sales Invoice",
			),
			gst_settings,
		],
	)
	add(
		"Reports",
		"accounts",
		[
			keep(_page("Smart Reports", "smart-reports", "Sales Invoice")),
			first_report("Sales Register", ("Sales Register", "GST Sales Register"), "Sales Invoice"),
			first_report("Purchase Register", ("Purchase Register", "GST Purchase Register"), "Purchase Invoice"),
			first_report("Item-wise Sales", ("Item-wise Sales Register",), "Sales Invoice"),
			first_report("Party-wise Sales", ("Sales Analytics", "Customer Ledger Summary"), "Customer"),
			page_or_report(
				"Bill-wise Profit",
				("smart-reports",),
				("Gross Profit",),
				"Sales Invoice",
				{"tab": "profit"},
			),
		],
	)
	attendance = first_page("Attendance", ("check-in",))
	if attendance is None:
		attendance = first_list("Attendance", ("Employee Checkin", "Attendance"))
	add(
		"Vans & Field",
		"items",
		[
			keep(_page("Vans 360", "vans-360", "Van")),
			keep(_doc_list("Van Daily Report", "Van Daily Report")),
			attendance,
		],
	)
	if is_admin:
		add(
			"Settings",
			"accounts",
			[
				keep(_doc_list("Company", "Company")),
				keep(_doc_list("Print settings", "Print Format")),
				keep(_doc_list("Users", "User")),
			],
		)
	create = [
		link
		for link in (
			keep(_new("Invoice", "Sales Invoice", {"melliflous_fast": 1})),
			keep(_new("Purchase Bill", "Purchase Invoice")),
			keep(_new("Payment In", "Payment Entry", values={"payment_type": "Receive", "party_type": "Customer"})),
			keep(_new("Payment Out", "Payment Entry", values={"payment_type": "Pay", "party_type": "Supplier"})),
			keep(_new("Expense", "Journal Entry", values={"voucher_type": "Journal Entry"})),
			keep(_new("Customer", "Customer")),
			keep(_new("Item", "Item")),
		)
		if link
	]
	return {"sections": sections, "create": create}
