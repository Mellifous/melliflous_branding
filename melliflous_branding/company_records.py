# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Apply company separation. Reads User Permission. Does not create any."""

from __future__ import annotations

import frappe
from frappe import _

from melliflous_branding.companies import (
	COMPANY_FIELDS,
	SHARE_CHILDREN,
	clean,
	company_allowed,
	company_in_sql,
	company_names,
	customer_visible,
	floor_customer_permission,
	has_floor_role,
	plan_blank_companies,
	plan_customer_companies,
	sees_all_companies,
	skips_company_filter,
)
from melliflous_branding.divisions import MIMT_COMPANY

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
ITEM_COMPANY_FIELD = {
	"fieldname": "custom_company",
	"label": "Company",
	"fieldtype": "Link",
	"options": "Company",
	"insert_after": "item_name",
	"in_standard_filter": 1,
	"in_list_view": 1,
	"ignore_user_permissions": 1,
	"description": (
		"Home company. People of that company can see this item. "
		"Add a row under Also visible to when another company should see the same item."
	),
}
ITEM_SHARE_FIELD = {
	"fieldname": "custom_also_companies",
	"label": "Also visible to",
	"fieldtype": "Table",
	"options": "Item Company",
	"insert_after": "custom_company",
	"description": "Extra companies. Leave this empty unless the item is shared.",
}
SUPPLIER_COMPANY_FIELD = {
	"fieldname": "custom_company",
	"label": "Company",
	"fieldtype": "Link",
	"options": "Company",
	"insert_after": "supplier_name",
	"in_standard_filter": 1,
	"in_list_view": 1,
	"ignore_user_permissions": 1,
	"description": (
		"Home company. People of that company can see this supplier. "
		"Add a row under Also visible to when another company should see the same supplier."
	),
}
SUPPLIER_SHARE_FIELD = {
	"fieldname": "custom_also_companies",
	"label": "Also visible to",
	"fieldtype": "Table",
	"options": "Supplier Company",
	"insert_after": "custom_company",
	"description": "Extra companies. Leave this empty unless the supplier is shared.",
}
MASTER_COMPANY_FIELDS = {
	"Item": (ITEM_COMPANY_FIELD, ITEM_SHARE_FIELD),
	"Supplier": (SUPPLIER_COMPANY_FIELD, SUPPLIER_SHARE_FIELD),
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
	if view["all"] or has_floor_role(view["roles"]):
		return
	if company_allowed(company, view["companies"], view["all"]):
		return
	frappe.throw(_("You cannot open this company."), frappe.PermissionError)


def assert_customer_visible(customer, user=None) -> None:
	"""Who may open a customer from Distributor 360.

	The Customer form uses has_customer_permission. This is the same read rule.
	Distributor & Van Manager has no Company User Permission, so the home-company
	check used to refuse every customer here even after the form was fixed.
	That decision is in code. It does not wait for a permission patch.
	"""
	view = viewer(user)
	if view["all"]:
		return
	if floor_customer_permission(view["roles"], "read", False) is True:
		return
	if not customer or not frappe.db.exists("Customer", customer):
		frappe.throw(_("You cannot open this customer."), frappe.PermissionError)
	if frappe.has_permission("Customer", "read", doc=customer, user=view["user"]):
		return
	home = ""
	if frappe.db.has_column("Customer", "custom_company"):
		home = frappe.db.get_value("Customer", customer, "custom_company")
	shared = _shared_companies("Customer", customer)
	if not customer_visible(home, shared, view["companies"], False):
		frappe.throw(_("You cannot open this customer."), frappe.PermissionError)


def doctype_condition(user, doctype) -> str:
	field = COMPANY_FIELDS.get(doctype)
	if not field:
		return ""
	view = viewer(user)
	if skips_company_filter(view["roles"], doctype, view["all"]):
		return ""
	if doctype in SHARE_CHILDREN:
		return _master_condition(doctype, SHARE_CHILDREN[doctype], view["companies"])
	if not view["companies"]:
		return "1=0"
	column = f"`tab{doctype}`.`{field}`"
	if not frappe.db.has_column(doctype, field):
		return "1=0"
	return _in(column, view["companies"])


def customer_permission_query(user=None) -> str:
	return doctype_condition(user, "Customer")


def item_permission_query(user=None) -> str:
	return doctype_condition(user, "Item")


def supplier_permission_query(user=None) -> str:
	return doctype_condition(user, "Supplier")


def sales_invoice_permission_query(user=None) -> str:
	return doctype_condition(user, "Sales Invoice")


def sales_order_permission_query(user=None) -> str:
	return doctype_condition(user, "Sales Order")


def quotation_permission_query(user=None) -> str:
	return doctype_condition(user, "Quotation")


def payment_entry_permission_query(user=None) -> str:
	return doctype_condition(user, "Payment Entry")


def has_customer_permission(doc, ptype="read", user=None) -> bool:
	"""Document read for Customer. The list query is not this check.

	Distributor & Van Manager can open and edit every customer. Delete and
	cancel stay off. Everyone else still follows the home company.
	"""
	if not doc:
		return True
	view = viewer(user)
	floor = floor_customer_permission(view["roles"], ptype, view["all"])
	if floor is not None:
		return floor
	if isinstance(doc, str):
		return _named_master("Customer", doc, user)
	return _doc_master(doc, user, "Customer")


def has_item_permission(doc, ptype="read", user=None) -> bool:
	"""Item. A blank home company is visible only to Administrator, System Manager, and AJ."""
	return _has_shared_permission(doc, user, "Item")


def has_supplier_permission(doc, ptype="read", user=None) -> bool:
	"""Supplier. Same rule as Item."""
	return _has_shared_permission(doc, user, "Supplier")


def _has_shared_permission(doc, user, doctype) -> bool:
	if not doc:
		return True
	if isinstance(doc, str):
		return _named_master(doctype, doc, user)
	return _doc_master(doc, user, doctype)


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
	view = viewer(user)
	if skips_company_filter(view["roles"], doctype, view["all"]):
		return True
	if doctype in SHARE_CHILDREN:
		return _named_master(doctype, name, user)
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
	view = viewer(user)
	if skips_company_filter(view["roles"], doctype, view["all"]):
		return True
	if doctype in SHARE_CHILDREN:
		return _doc_master(doc, user, doctype)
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
	_prepare_master_company(doc, "Customer", "customer")


def prepare_item_company(doc, method=None) -> None:
	"""New items take the user's default company. A blank company is refused on create."""
	_prepare_master_company(doc, "Item", "item")


def prepare_supplier_company(doc, method=None) -> None:
	"""New suppliers take the user's default company. A blank company is refused on create."""
	_prepare_master_company(doc, "Supplier", "supplier")


def _prepare_master_company(doc, doctype, label) -> None:
	if not hasattr(doc, "set"):
		return
	if not frappe.db.has_column(doctype, "custom_company") and doc.is_new():
		return
	if doc.is_new() and not clean(doc.get("custom_company")):
		doc.custom_company = clean(frappe.defaults.get_user_default("company"))
	if doc.is_new() and not clean(doc.get("custom_company")):
		frappe.throw(_("Pick a company for this {0}.").format(label))
	if not doc.is_new() and doc.name and frappe.db.has_column(doctype, "custom_company"):
		previous = frappe.db.get_value(doctype, doc.name, "custom_company")
		if previous and not clean(doc.get("custom_company")):
			frappe.throw(_("Pick a company for this {0}.").format(label))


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


def ensure_master_company_fields() -> None:
	"""Item and Supplier home company, plus the Also visible to tables. Safe to run again."""
	_import_share_children()
	if not frappe.db.exists("DocType", "Custom Field"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	payload = {}
	for doctype, fields in MASTER_COMPANY_FIELDS.items():
		child = SHARE_CHILDREN.get(doctype)
		if not child or not frappe.db.exists("DocType", doctype) or not frappe.db.exists("DocType", child):
			continue
		payload[doctype] = [dict(field) for field in fields]
	if payload:
		create_custom_fields(payload, update=True)


def backfill_mimt_home_companies() -> dict:
	"""Set a blank home company to MIMT. A company already filled in is left alone.

	Current items, suppliers, and customers with no company are MIMT. Run once
	from the patch. A later blank stays blank so an admin-only record can exist.
	"""
	company = resolve_mimt_company()
	result = {"company": company, "set": {}}
	if not company:
		frappe.logger("melliflous_branding").info("MIMT was not found. Home companies were left blank.")
		return result
	for doctype in ("Item", "Supplier", "Customer"):
		names = _blank_home_names(doctype)
		plan = plan_blank_companies([{"name": name, "current": ""} for name in names], company)
		if plan["set"] and frappe.db.has_column(doctype, "custom_company"):
			frappe.db.sql(
				f"update `tab{doctype}` set custom_company = %s where ifnull(custom_company, '') = ''",
				company,
			)
		result["set"][doctype] = sorted(plan["set"])
	return result


def resolve_mimt_company() -> str:
	"""The MIMT company on this site. Blank when that company is not installed."""
	if frappe.db.exists("DocType", "Company") and frappe.db.exists("Company", MIMT_COMPANY):
		return MIMT_COMPANY
	if frappe.db.exists("DocType", "Company") and frappe.db.has_column("Company", "abbr"):
		found = frappe.db.get_value("Company", {"abbr": "MIMT"}, "name")
		if found:
			return found
	return ""


def _import_share_children() -> None:
	import os

	from frappe.modules.import_file import import_file_by_path

	module = os.path.join(frappe.get_app_path("melliflous_branding"), "melliflous_branding", "doctype")
	for folder, name in (("item_company", "Item Company"), ("supplier_company", "Supplier Company")):
		if frappe.db.exists("DocType", name):
			continue
		path = os.path.join(module, folder, f"{folder}.json")
		if os.path.exists(path):
			import_file_by_path(path, force=True, ignore_version=True)


def _blank_home_names(doctype) -> list:
	if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, "custom_company"):
		return []
	rows = frappe.db.sql(
		f"select name from `tab{doctype}` where ifnull(custom_company, '') = ''",
		as_dict=True,
	)
	return [row.name for row in rows or []]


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
	return _master_condition("Customer", "Customer Company", companies)


def _master_condition(doctype, child, companies) -> str:
	"""Home company, or a row on the Also visible to table. Blank matches nobody."""
	if doctype not in SHARE_CHILDREN or not companies or not frappe.db.has_column(doctype, "custom_company"):
		return "1=0"
	home = _in(f"`tab{doctype}`.custom_company", companies)
	if not child or not frappe.db.table_exists(child):
		return home
	shared = _in(f"`tab{child}`.company", companies)
	parenttype = frappe.db.escape(doctype)
	return (
		f"({home} or `tab{doctype}`.name in ("
		f"select parent from `tab{child}` where parenttype = {parenttype} and {shared}))"
	)


def _in(column, values) -> str:
	escaped = ", ".join(frappe.db.escape(value) for value in company_names(values))
	if not escaped:
		return "1=0"
	return f"{column} in ({escaped})"


def _shared_companies(doctype, name) -> list:
	child = SHARE_CHILDREN.get(doctype)
	if not name or not child or not frappe.db.table_exists(child):
		return []
	return frappe.db.sql(
		f"""
		select company from `tab{child}`
		where parent = %s and parenttype = %s and ifnull(company, '') != ''
		""",
		(name, doctype),
		as_dict=True,
	)


def _named_master(doctype, name, user) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	if doctype not in SHARE_CHILDREN or not frappe.db.exists(doctype, name):
		return False
	home = ""
	if frappe.db.has_column(doctype, "custom_company"):
		home = frappe.db.get_value(doctype, name, "custom_company")
	return customer_visible(home, _shared_companies(doctype, name), view["companies"], False)


def _doc_master(doc, user, doctype) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	shared = []
	for row in doc.get("custom_also_companies") or []:
		shared.append(row.get("company") if hasattr(row, "get") else row)
	if not shared and doc.get("name") and not doc.get("__islocal"):
		shared = _shared_companies(doctype, doc.get("name"))
	return customer_visible(doc.get("custom_company"), shared, view["companies"], False)


def _doc_company(doc, user, field) -> bool:
	view = viewer(user)
	if view["all"]:
		return True
	return company_allowed(doc.get(field) if hasattr(doc, "get") else "", view["companies"], False)


_FLOOR_RIGHTS = {
	"read": 1,
	"write": 1,
	"create": 1,
	"select": 1,
	"report": 1,
	"export": 1,
	"print": 1,
	"email": 1,
	"share": 1,
	"delete": 0,
	"cancel": 0,
	"amend": 0,
	"submit": 0,
	"import": 0,
}
# The company picker is a Link to Company. Read and select only. No write.
_COMPANY_RIGHTS = {
	"read": 1,
	"select": 1,
	"report": 1,
	"print": 1,
	"email": 0,
	"export": 0,
	"share": 0,
	"write": 0,
	"create": 0,
	"delete": 0,
	"cancel": 0,
	"amend": 0,
	"submit": 0,
	"import": 0,
}


def ensure_floor_access() -> None:
	"""Give Anu and Priti the 360 role. Safe to run again. Does not touch V04–V09."""
	from melliflous_branding.companies import FLOOR_DOCTYPES, FLOOR_EMAILS, FLOOR_PAGES, FLOOR_REPORTS, FLOOR_ROLE

	if not frappe.db.exists("Role", FLOOR_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": FLOOR_ROLE, "desk_access": 1}).insert(ignore_permissions=True)
	for doctype in FLOOR_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_upsert_role_perm("DocPerm", doctype, FLOOR_ROLE)
			if frappe.db.table_exists("Custom DocPerm") and frappe.db.exists("Custom DocPerm", {"parent": doctype}):
				_upsert_role_perm("Custom DocPerm", doctype, FLOOR_ROLE)
	if frappe.db.exists("DocType", "Company"):
		_upsert_role_perm("DocPerm", "Company", FLOOR_ROLE, _COMPANY_RIGHTS)
		if frappe.db.table_exists("Custom DocPerm") and frappe.db.exists("Custom DocPerm", {"parent": "Company"}):
			_upsert_role_perm("Custom DocPerm", "Company", FLOOR_ROLE, _COMPANY_RIGHTS)
	for page in FLOOR_PAGES:
		_ensure_child_role("Page", page, FLOOR_ROLE)
	for report in FLOOR_REPORTS:
		_ensure_child_role("Report", report, FLOOR_ROLE)
	for email in FLOOR_EMAILS:
		_grant_floor_user(email, FLOOR_ROLE)


def _upsert_role_perm(table, doctype, role, rights=None) -> None:
	if not frappe.db.table_exists(table):
		return
	rights = dict(rights or _FLOOR_RIGHTS)
	columns = set(frappe.db.get_table_columns(table) or [])
	rights = {key: value for key, value in rights.items() if key in columns}
	name = frappe.db.get_value(table, {"parent": doctype, "role": role, "permlevel": 0}, "name")
	if name:
		frappe.db.set_value(table, name, rights, update_modified=False)
		return
	frappe.get_doc(
		{
			"doctype": table,
			"parent": doctype,
			"parenttype": "DocType",
			"parentfield": "permissions",
			"role": role,
			"permlevel": 0,
			**rights,
		}
	).insert(ignore_permissions=True)


def _ensure_child_role(parenttype, parent, role) -> None:
	if not frappe.db.exists(parenttype, parent):
		return
	if frappe.db.exists("Has Role", {"parent": parent, "parenttype": parenttype, "role": role}):
		return
	frappe.get_doc(
		{
			"doctype": "Has Role",
			"parent": parent,
			"parenttype": parenttype,
			"parentfield": "roles",
			"role": role,
		}
	).insert(ignore_permissions=True)


def _grant_floor_user(email, role) -> None:
	name = email if frappe.db.exists("User", email) else frappe.db.get_value("User", {"email": email}, "name")
	if not name or name in {"Administrator", "Guest"}:
		return
	if "akash@skgourmetspices.com" in f"{name} {email}".casefold():
		return
	if frappe.db.has_column("User", "role_profile_name"):
		frappe.db.set_value("User", name, "role_profile_name", None, update_modified=False)
	if frappe.db.table_exists("User Role Profile"):
		frappe.db.delete("User Role Profile", {"parent": name, "parenttype": "User"})
	_ensure_child_role("User", name, role)
	_clear_van_list_filters(name)
	if not frappe.db.table_exists("User Permission"):
		return
	rows = frappe.get_all(
		"User Permission",
		filters={"user": name, "allow": "Company"},
		pluck="name",
		limit=0,
	)
	for row in rows or []:
		frappe.delete_doc("User Permission", row, ignore_permissions=True, force=True)


def _clear_van_list_filters(user) -> None:
	"""Drop a saved Van list filter so the list opens on the whole fleet."""
	previous = frappe.session.user
	try:
		frappe.set_user(user)
		from frappe.model.utils.user_settings import get_user_settings, save

		data = frappe.parse_json(get_user_settings("Van") or "{}") or {}
		changed = False
		for key in ("List", "list"):
			block = data.get(key)
			if isinstance(block, dict) and block.get("filters"):
				block["filters"] = []
				changed = True
		if changed:
			save("Van", frappe.as_json(data))
	except Exception:
		frappe.logger("melliflous_branding").info("Could not clear the Van list filter for %s", user)
	finally:
		if previous:
			frappe.set_user(previous)
