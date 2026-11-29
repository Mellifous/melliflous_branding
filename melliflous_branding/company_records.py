# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Apply company separation. Reads User Permission. Does not create any."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.companies import (
	COMPANY_FIELDS,
	clean,
	company_allowed,
	company_in_sql,
	company_names,
	customer_visible,
	plan_customer_companies,
	sees_all_companies,
)

CUSTOMER_COMPANY_FIELD = {
	"fieldname": "custom_company",
	"label": "Company",
	"fieldtype": "Link",
	"options": "Company",
	"insert_after": "customer_name",
	"in_standard_filter": 1,
	"in_list_view": 1,
	"ignore_user_permissions": 1,
	"description": (
		"Home company. People of that company can see this customer. "
		"Add a row under Also visible to when AJ wants another company to see the same customer."
	),
}
CUSTOMER_SHARE_FIELD = {
	"fieldname": "custom_also_companies",
	"label": "Also visible to",
	"fieldtype": "Table",
	"options": "Customer Company",
	"insert_after": "custom_company",
	"description": "Extra companies. Leave this empty unless the customer is shared.",
}


def viewer(user=None) -> dict:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return {"user": user or "", "email": "", "roles": [], "companies": [], "all": False}
	email = frappe.db.get_value("User", user, "email") or ""
	roles = frappe.get_roles(user) or []
	all_companies = sees_all_companies(user, email, roles)
	return {
		"user": user,
		"email": email,
		"roles": roles,
		"companies": [] if all_companies else assigned_companies(user),
		"all": all_companies,
	}


def assigned_companies(user) -> list:
	"""Company values already stored on User Permission. This does not add any."""
	if not user or not frappe.db.table_exists("User Permission"):
		return []
	rows = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["for_value"],
		limit_page_length=100,
		ignore_permissions=True,
	)
	return company_names(rows)


def invoice_wall(alias="", user=None) -> str:
	"""SQL added to every invoice total so another company's rows stay out."""
	view = viewer(user)
	return company_in_sql(view["companies"], view["all"], alias)


def refuse_company(company, user=None) -> None:
	"""Stop a page from loading a company the person was not given."""
	view = viewer(user)
	if company_allowed(company, view["companies"], view["all"]):
		return
	frappe.throw(_("You cannot open this company."), frappe.PermissionError)


def assert_customer_visible(customer, user=None) -> None:
	view = viewer(user)
	if view["all"]:
		return
	if not customer or not frappe.db.exists("Customer", customer):
		frappe.throw(_("You cannot open this customer."), frappe.PermissionError)
	home = ""
	if frappe.db.has_column("Customer", "custom_company"):
		home = frappe.db.get_value("Customer", customer, "custom_company")
	shared = _shared_companies(customer)
	if not customer_visible(home, shared, view["companies"], False):
		frappe.throw(_("You cannot open this customer."), frappe.PermissionError)


def doctype_condition(user, doctype) -> str:
	field = COMPANY_FIELDS.get(doctype)
	if not field:
		return ""
	view = viewer(user)
	if view["all"]:
		return ""
	if doctype == "Customer":
		return _customer_condition(view["companies"])
	if not view["companies"]:
		return "1=0"
	column = f"`tab{doctype}`.`{field}`"
	if not frappe.db.has_column(doctype, field):
		return "1=0"
	return _in(column, view["companies"])


def customer_permission_query(user=None) -> str:
	return doctype_condition(user, "Customer")


def sales_invoice_permission_query(user=None) -> str:
	return doctype_condition(user, "Sales Invoice")


def sales_order_permission_query(user=None) -> str:
	return doctype_condition(user, "Sales Order")


def quotation_permission_query(user=None) -> str:
	return doctype_condition(user, "Quotation")


def payment_entry_permission_query(user=None) -> str:
	return doctype_condition(user, "Payment Entry")


def has_customer_permission(doc, ptype="read", user=None) -> bool:
	if not doc:
		return True
	if isinstance(doc, str):
		return _named_customer(doc, user)
	return _doc_customer(doc, user)


def has_linked_company_permission(doc, ptype="read", user=None) -> bool:
	"""Sales Invoice, Sales Order, Quotation, and Payment Entry."""
	if not doc:
		return True
	if isinstance(doc, str):
		return True
	return _doc_company(doc, user, "company")


def named_allowed(doctype, name, user=None) -> bool:
	if not name:
		return True
	if doctype == "Customer":
		return _named_customer(name, user)
	view = viewer(user)
	if view["all"]:
		return True
	field = COMPANY_FIELDS.get(doctype, "company")
	if not frappe.db.has_column(doctype, field):
		return False
	return company_allowed(frappe.db.get_value(doctype, name, field), view["companies"], False)


def doc_company_allowed(doc, user=None, field="company") -> bool:
	if not doc or isinstance(doc, str):
		return True
	doctype = doc.get("doctype") if hasattr(doc, "get") else ""
	if doctype == "Customer":
		return _doc_customer(doc, user)
	return _doc_company(doc, user, field)


def merge_conditions(*parts) -> str:
	kept = [part for part in parts if part]
	if not kept:
		return ""
	if len(kept) == 1:
		return kept[0]
	return " and ".join(f"({part})" for part in kept)


def list_rows(doctype, **kwargs):
	"""Permission-aware read for company documents. Other doctypes stay unfiltered."""
	if doctype in COMPANY_FIELDS:
		kwargs["ignore_permissions"] = False
		return frappe.get_list(doctype, **kwargs)
	return frappe.get_all(doctype, **kwargs)


def prepare_customer_company(doc, method=None) -> None:
	"""New customers take the user's default company. A blank company is refused on create."""
	if not hasattr(doc, "set"):
		return
	if not frappe.db.has_column("Customer", "custom_company") and doc.is_new():
		return
	if doc.is_new() and not clean(doc.get("custom_company")):
		doc.custom_company = clean(frappe.defaults.get_user_default("company"))
	if doc.is_new() and not clean(doc.get("custom_company")):
		frappe.throw(_("Pick a company for this customer."))
	if not doc.is_new() and doc.name and frappe.db.has_column("Customer", "custom_company"):
		previous = frappe.db.get_value("Customer", doc.name, "custom_company")
		if previous and not clean(doc.get("custom_company")):
			frappe.throw(_("Pick a company for this customer."))


def ensure_customer_company() -> dict:
	"""Add the fields and fill customers that clearly belong to one company."""
	_ensure_fields()
	return backfill_customer_companies()


def backfill_customer_companies() -> dict:
	if not frappe.db.table_exists("Customer") or not frappe.db.has_column("Customer", "custom_company"):
		return {"set": {}, "ambiguous": [], "unset": [], "already": []}
	customers = frappe.db.sql("select name, ifnull(custom_company, '') as current from `tabCustomer`", as_dict=True)
	invoices = {}
	if frappe.db.table_exists("Sales Invoice") and frappe.db.has_column("Sales Invoice", "company"):
		for row in frappe.db.sql(
			"""
			select customer, company
			from `tabSales Invoice`
			where docstatus < 2 and ifnull(customer, '') != '' and ifnull(company, '') != ''
			""",
			as_dict=True,
		):
			invoices.setdefault(row.customer, []).append(row.company)
	profiles = {}
	if frappe.db.table_exists("Distributor Profile") and frappe.db.has_column("Distributor Profile", "company"):
		for row in frappe.db.sql(
			"""
			select customer, company
			from `tabDistributor Profile`
			where ifnull(customer, '') != '' and ifnull(company, '') != ''
			""",
			as_dict=True,
		):
			profiles.setdefault(row.customer, []).append(row.company)
	planned_rows = []
	for row in customers:
		planned_rows.append(
			{
				"name": row.name,
				"current": row.current,
				"invoice_companies": invoices.get(row.name, []),
				"profile_companies": profiles.get(row.name, []),
			}
		)
	plan = plan_customer_companies(planned_rows)
	for name, company in plan["set"].items():
		frappe.db.set_value("Customer", name, "custom_company", company, update_modified=False)
	_write_report(plan)
	return plan


def _ensure_fields() -> None:
	if not frappe.db.exists("DocType", "Customer") or not frappe.db.exists("DocType", "Custom Field"):
		return
	if not frappe.db.exists("DocType", "Customer Company"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields({"Customer": [dict(CUSTOMER_COMPANY_FIELD), dict(CUSTOMER_SHARE_FIELD)]}, update=True)


def _write_report(plan) -> None:
	lines = ["Customers whose company was filled in:"]
	if plan["set"]:
		for name, company in sorted(plan["set"].items()):
			lines.append(f"- {name}: {company}")
	else:
		lines.append("- none")
	lines.append("Left blank because more than one company was found:")
	if plan["ambiguous"]:
		for row in plan["ambiguous"]:
			lines.append(f"- {row['customer']}: {', '.join(row['companies'])}")
	else:
		lines.append("- none")
	lines.append("Left blank because no invoice or distributor profile names a company:")
	if plan["unset"]:
		for name in plan["unset"]:
			lines.append(f"- {name}")
	else:
		lines.append("- none")
	text = "\n".join(lines)
	frappe.logger("melliflous_branding").info(text)
	if not frappe.db.table_exists("Note"):
		return
	title = "Customer companies"
	existing = frappe.db.get_value("Note", {"title": title}, "name")
	if existing:
		frappe.db.set_value("Note", existing, "content", text, update_modified=True)
		return
	note = frappe.get_doc({"doctype": "Note", "title": title, "public": 0, "content": text})
	note.flags.ignore_permissions = True
	note.insert(ignore_permissions=True)


def _customer_condition(companies) -> str:
	if not companies or not frappe.db.has_column("Customer", "custom_company"):
		return "1=0"
	home = _in("`tabCustomer`.custom_company", companies)
	if not frappe.db.table_exists("Customer Company"):
		return home
	shared = _in("`tabCustomer Company`.company", companies)
	return (
		f"({home} or `tabCustomer`.name in ("
		f"select parent from `tabCustomer Company` where parenttype = 'Customer' and {shared}))"
	)


def _in(column, values) -> str:
	escaped = ", ".join(frappe.db.escape(value) for value in company_names(values))
	if not escaped:
		return "1=0"
	return f"{column} in ({escaped})"


def _shared_companies(customer) -> list:
	if not customer or not frappe.db.table_exists("Customer Company"):
		return []
	return frappe.db.sql(
		"""
		select company from `tabCustomer Company`
		where parent = %s and parenttype = 'Customer' and ifnull(company, '') != ''
		""",
		customer,
		as_dict=True,
	)


def _named_customer(name, user) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	if not frappe.db.exists("Customer", name):
		return False
	home = ""
	if frappe.db.has_column("Customer", "custom_company"):
		home = frappe.db.get_value("Customer", name, "custom_company")
	return customer_visible(home, _shared_companies(name), view["companies"], False)


def _doc_customer(doc, user) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	shared = []
	for row in doc.get("custom_also_companies") or []:
		shared.append(row.get("company") if hasattr(row, "get") else row)
	if not shared and doc.get("name") and not doc.get("__islocal"):
		shared = _shared_companies(doc.get("name"))
	return customer_visible(doc.get("custom_company"), shared, view["companies"], False)


def _doc_company(doc, user, field) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	return company_allowed(doc.get(field) if hasattr(doc, "get") else "", view["companies"], False)
