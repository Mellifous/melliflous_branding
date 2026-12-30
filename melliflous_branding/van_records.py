# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Load vans once per request and apply the rules in vans.py."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, getdate, today

from melliflous_branding.divisions import MIMT_COMPANY
from melliflous_branding.vans import (
	SEED_OWNER_EMAIL,
	VAN_EDITOR_EMAIL,
	VAN_READER_EMAIL,
	SK_DIVISION,
	VanError,
	add_secondary_qty,
	beat_status,
	build_report_views,
	can_open_vans_360,
	cash_balances,
	summarize_van_cash,
	clean,
	collections_summary,
	exceptions,
	fleet_overview,
	line_amount,
	map_fa_lines,
	material_issue_payload,
	may_delete,
	show_owner_banner,
	may_edit,
	parse_fa_csv,
	parse_fa_xlsx,
	period_bounds,
	place_vans_360_app,
	plain_row,
	assemble_dashboard,
	build_monthly_sales_report,
	can_set_van_targets,
	duplicate_target_problem,
	empty_monthly_sales_report,
	month_start,
	prepare_monthly_target_row,
	previous_month_start,
	target_sheet_rows,
	report_action_allowed,
	report_sees_every_company,
	report_figures,
	report_name,
	report_table,
	monthly_report_export,
	reported_vs_invoiced,
	rows_to_csv,
	rows_to_html,
	seed_vans,
	should_prefill_worked_by,
	van_is_hidden,
	sees_division,
	sr_leaderboard,
	stock_action,
	transfer_payload,
	validate_report,
	van_access,
)

VAN_FIELDS = {
	"Quotation": [
		{
			"fieldname": "custom_van",
			"label": "Van",
			"fieldtype": "Link",
			"options": "Van",
			"insert_after": "party_name",
			"search_index": 1,
		}
	],
	"Sales Order": [
		{
			"fieldname": "custom_van",
			"label": "Van",
			"fieldtype": "Link",
			"options": "Van",
			"insert_after": "customer",
			"search_index": 1,
		}
	],
	"Sales Invoice": [
		{
			"fieldname": "custom_van",
			"label": "Van",
			"fieldtype": "Link",
			"options": "Van",
			"insert_after": "customer",
			"search_index": 1,
			"hidden": 1,
		}
	],
	"Payment Entry": [
		{
			"fieldname": "custom_van",
			"label": "Van",
			"fieldtype": "Link",
			"options": "Van",
			"insert_after": "party",
			"search_index": 1,
		}
	],
}

ROLES = (
	{"role_name": "Van Manager", "desk_access": 1},
	{"role_name": "Van Editor", "desk_access": 1},
	{"role_name": "Van Reader", "desk_access": 1},
)


def ensure_vans() -> None:
	"""Roles, the Van field, and the seven seeded vans. Safe to run again."""
	if not frappe.db.exists("DocType", "Role"):
		return
	for row in ROLES:
		if not frappe.db.exists("Role", row["role_name"]):
			frappe.get_doc({"doctype": "Role", **row}).insert(ignore_permissions=True)
	_ensure_van_fields()
	_allow_van_rename()
	_grant_named_users()
	hide_retired_links()


def _allow_van_rename() -> None:
	"""Turn on the standard Rename action. Merge stays off in Van.before_rename."""
	if not frappe.db.exists("DocType", "Van"):
		return
	current = frappe.db.get_value("DocType", "Van", ["allow_rename", "title_field"], as_dict=True) or {}
	values = {}
	if not cint(current.get("allow_rename")):
		values["allow_rename"] = 1
	if current.get("title_field") != "code":
		values["title_field"] = "code"
	if not values:
		return
	frappe.db.set_value("DocType", "Van", values, update_modified=False)
	frappe.clear_cache(doctype="Van")


def _ensure_van_fields() -> None:
	if not frappe.db.exists("DocType", "Custom Field"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	specs = {}
	for doctype, fields in VAN_FIELDS.items():
		if frappe.db.exists("DocType", doctype):
			specs[doctype] = fields
	if specs:
		create_custom_fields(specs, update=True)


def _seed_van_rows() -> None:
	if not frappe.db.table_exists("Van"):
		return
	company = MIMT_COMPANY if frappe.db.exists("Company", MIMT_COMPANY) else None
	division = SK_DIVISION if frappe.db.exists("Division", SK_DIVISION) else None
	for row in seed_vans():
		if frappe.db.exists("Van", row["code"]):
			continue
		doc = frappe.get_doc({"doctype": "Van", **row})
		if company:
			doc.company = company
		if division:
			doc.division = division
		doc.insert(ignore_permissions=True)


def _grant_named_users() -> None:
	if not frappe.db.table_exists("User"):
		return
	for row in frappe.get_all("User", fields=["name", "email"]):
		blob = f"{row.name} {row.email or ''}".lower()
		email = (row.email or "").strip().lower()
		name = (row.name or "").strip().lower()
		if row.name == "Administrator" or SEED_OWNER_EMAIL in blob:
			_add_role(row.name, "Van Manager")
		elif email == VAN_EDITOR_EMAIL or name == VAN_EDITOR_EMAIL:
			_add_role(row.name, "Van Editor")
		elif email == VAN_READER_EMAIL or name == VAN_READER_EMAIL:
			_add_role(row.name, "Van Reader")


def _add_role(user, role) -> None:
	if not frappe.db.exists("User", user) or not frappe.db.exists("Role", role):
		return
	if frappe.db.exists("Has Role", {"parent": user, "role": role, "parenttype": "User"}):
		return
	frappe.get_doc("User", user).add_roles(role)


def prepare_report(doc) -> None:
	van = frappe.db.get_value("Van", doc.van, ["code", "company", "division", "daily_target", "dedicated_sr", "sales_officer"], as_dict=True) if doc.van else None
	if van:
		doc.company = van.company
		doc.division = van.division
		if not doc.target:
			doc.target = van.daily_target
		if should_prefill_worked_by(doc.is_new(), doc.date, today(), doc.worked_by) and van.dedicated_sr:
			doc.worked_by = van.dedicated_sr
		if not doc.sales_officer and van.sales_officer:
			doc.sales_officer = van.sales_officer
		code = van.code
	else:
		code = doc.van
	figures = report_figures(doc.sales, doc.cash, doc.online, doc.credit, doc.discount)
	doc.total_collected = figures["total_collected"]
	doc.mismatch = figures["mismatch"]
	for row in doc.get("items") or []:
		row.amount = line_amount(row.qty, row.rate)
	existing = 0
	if doc.van and doc.date and frappe.db.table_exists("Van Daily Report"):
		existing = frappe.db.count(
			"Van Daily Report",
			{"van": doc.van, "date": doc.date, "name": ["!=", doc.name or ""], "docstatus": ["!=", 2]},
		)
	try:
		validate_report(
			{
				"van": doc.van,
				"date": doc.date,
				"worked": doc.worked,
				"reason": doc.reason,
				"entry_mode": doc.entry_mode,
			},
			existing,
			enforce_unique=bool(doc.is_new()),
		)
	except VanError as exc:
		frappe.throw(_(str(exc)))
	if doc.is_new() and not doc.name:
		doc.name = report_name(code, doc.date, existing)


def post_report_stock(doc) -> None:
	"""Item lines stay on this report. They are not copied onto a stock statement."""
	if not doc.name:
		return
	frappe.db.set_value(
		"Van Daily Report",
		doc.name,
		{"stock_pending": 0, "stock_updated": 0},
		update_modified=False,
	)


def hide_retired_links() -> None:
	"""Take Stock Statements and Van Beat off the sidebar. The records stay."""
	if not frappe.db.exists("Sidebar", "Melliflous Branding"):
		return
	doc = frappe.get_doc("Sidebar", "Melliflous Branding")
	retired = {"Distributor Stock Statement", "Van Beat"}
	removed = [row for row in (doc.items or []) if row.link_to in retired]
	if not removed:
		return
	for row in removed:
		doc.remove(row)
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)


def _apply_secondary(distributor, company, day, items) -> None:
	if not distributor or not frappe.db.table_exists("Distributor Stock Statement"):
		return
	month = getdate(day).replace(day=1) if day else None
	name = frappe.db.get_value(
		"Distributor Stock Statement",
		{"distributor": distributor, "company": company, "docstatus": ["!=", 2]},
		"name",
		order_by="from_date desc",
	)
	if not name:
		return
	statement = frappe.get_doc("Distributor Stock Statement", name)
	if month and statement.get("from_date") and getdate(statement.from_date).replace(day=1) != month:
		return
	sales = {}
	for row in items:
		if row.get("item"):
			sales[row["item"]] = sales.get(row["item"], 0) + float(row.get("qty") or 0)
	current = [row.as_dict() for row in statement.get("items") or []]
	updated = add_secondary_qty(current, sales)
	statement.set("items", [])
	for row in updated:
		statement.append("items", row)
	statement.flags.ignore_permissions = True
	statement.save(ignore_permissions=True)


def has_van_permission(doc, ptype, user) -> bool:
	from melliflous_branding.company_records import doc_company_allowed, named_allowed

	email = frappe.db.get_value("User", user, "email") if user else ""
	roles = frappe.get_roles(user) if user else []
	access = van_access(user, email, roles)
	doctype = doc.get("doctype") if doc is not None and not isinstance(doc, str) and hasattr(doc, "get") else ""
	if doctype == "Van Daily Report":
		return _report_permission(doc, ptype, user, email, access)
	if ptype == "delete" and not may_delete(user, email, roles):
		return False
	if ptype in {"write", "create", "submit"} and not may_edit(user, email, roles):
		return False
	if isinstance(doc, str):
		for candidate in ("Van", "Van Daily Report", "Cash Transfer", "Van Beat"):
			if frappe.db.exists(candidate, doc):
				return named_allowed(candidate, doc, user)
		return False
	if not doc:
		return access != "none"
	if not doc_company_allowed(doc, user, "company"):
		return False
	division = doc.get("division") if isinstance(doc, dict) else getattr(doc, "division", "")
	company = doc.get("company") if isinstance(doc, dict) else getattr(doc, "company", "")
	return sees_division(user, email, roles, division, company)


def _report_permission(doc, ptype, user, email, access) -> bool:
	"""Create is allowed for a sales user. The 360 role may file any van.

	The form copies the desk company before save. With no Company User
	Permission, that company used to fail this check even though the role
	has create. Company still comes from the van when the form left it blank.
	"""
	from melliflous_branding.company_records import viewer

	if not doc:
		return access != "none"
	company = doc.get("company") if hasattr(doc, "get") else ""
	van_name = doc.get("van") if hasattr(doc, "get") else ""
	van = None
	if van_name and frappe.db.exists("Van", van_name):
		van = frappe.db.get_value("Van", van_name, ["company", "dedicated_sr", "sales_officer"], as_dict=True)
	if not company and van:
		company = van.company or ""
	view = viewer(user)
	people = []
	for field in ("worked_by", "sales_officer"):
		value = doc.get(field) if hasattr(doc, "get") else ""
		if value:
			people.append(value)
	if van:
		people.extend([van.dedicated_sr, van.sales_officer])
	owner = doc.get("owner") if hasattr(doc, "get") else ""
	return report_action_allowed(
		access,
		ptype,
		company,
		view["companies"],
		report_sees_every_company(view["all"], view["roles"]),
		owner,
		_user_aliases(user, email),
		people,
	)


def _user_aliases(user, email) -> list:
	names = [user, email]
	if user and frappe.db.exists("User", user):
		full = frappe.db.get_value("User", user, "full_name")
		if full:
			names.append(full)
	if user and frappe.db.table_exists("Employee"):
		row = frappe.db.get_value("Employee", {"user_id": user}, ["name", "employee_name"], as_dict=True)
		if row:
			names.extend([row.name, row.employee_name])
	if user and frappe.db.table_exists("Sales Person") and frappe.db.has_column("Sales Person", "employee"):
		employee = frappe.db.get_value("Employee", {"user_id": user}, "name") if frappe.db.table_exists("Employee") else None
		if employee:
			sales = frappe.db.get_value("Sales Person", {"employee": employee}, ["name", "sales_person_name"], as_dict=True)
			if sales:
				names.extend([sales.name, sales.sales_person_name])
	return names


def van_permission_query(user) -> str:
	return _division_query(user, "Van")


def report_permission_query(user) -> str:
	return _division_query(user, "Van Daily Report")


def beat_permission_query(user) -> str:
	return _division_query(user, "Van Beat")


def cash_permission_query(user) -> str:
	return _division_query(user, "Cash Transfer")


def _division_query(user, doctype) -> str:
	from melliflous_branding.company_records import doctype_condition, merge_conditions

	email = frappe.db.get_value("User", user, "email") if user else ""
	roles = frappe.get_roles(user) if user else []
	if van_access(user, email, roles) == "none":
		base = "1=0"
	else:
		base = ""
	# Hidden vans stay in the Van list so a manager can find one and unhide it.
	# Vans 360 and the van pickers leave hidden vans out themselves.
	return merge_conditions(base, doctype_condition(user, doctype))


FILING_ROLES = ("Sales User", "Sales Manager", "Van Editor", "Van Manager", "System Manager")


def ensure_van_report_create() -> None:
	"""Turn create back on for Sales User, and give that role to Anu Kumari if she lacks one.

	The DocType JSON already grants Sales User create. A site permission row can
	still be off. Her login is not stored in this app, so the match is her name.
	"""
	if frappe.db.table_exists("DocPerm"):
		_permit_sales_user("DocPerm")
	if frappe.db.table_exists("Custom DocPerm"):
		_permit_sales_user("Custom DocPerm")
	if not frappe.db.table_exists("User") or not frappe.db.exists("Role", "Sales User"):
		return
	for row in _anu_kumari_users():
		roles = set(frappe.get_roles(row.name) or [])
		if roles.intersection(FILING_ROLES):
			continue
		frappe.get_doc("User", row.name).add_roles("Sales User")


def _permit_sales_user(doctype) -> None:
	rows = frappe.get_all(
		doctype,
		filters={"parent": "Van Daily Report", "role": "Sales User", "permlevel": 0},
		pluck="name",
	)
	for name in rows:
		frappe.db.set_value(
			doctype,
			name,
			{"read": 1, "write": 1, "create": 1, "submit": 1},
			update_modified=False,
		)


def _anu_kumari_users() -> list:
	rows = frappe.db.sql(
		"select name, email, full_name from `tabUser` where enabled = 1",
		as_dict=True,
	)
	found = []
	for row in rows or []:
		blob = f"{row.full_name or ''} {row.name or ''} {row.email or ''}".casefold()
		if "anu" in blob and "kumari" in blob:
			found.append(row)
	return found


def place_vans_boot(app_data, user) -> list:
	email = ""
	roles = []
	if user:
		email = frappe.db.get_value("User", user, "email") or ""
		try:
			roles = frappe.get_roles(user)
		except Exception:
			roles = []
	rows = place_vans_360_app(app_data, user, email, roles)
	try:
		from melliflous_branding.card_access_records import boot_access

		access = boot_access(user)
		if not access.get("owner") and "vans" not in (access.get("cards") or {}):
			rows = [row for row in rows if not (isinstance(row, dict) and row.get("app_name") == "vans_360")]
	except Exception:
		pass
	return rows


@frappe.whitelist()
def vans_dashboard(company=None, division=None, preset="MTD", start=None, end=None, van=None):
	"""One payload for the page. An empty fleet still returns zeros, not an error."""
	from melliflous_branding.company_records import refuse_company

	_require_reader()
	company = clean(company) if company else company
	if company:
		refuse_company(company)
	elif not _viewer_sees_every_van_company():
		from melliflous_branding.company_records import viewer

		if not viewer()["companies"]:
			frappe.throw(_("You cannot open this company."), frappe.PermissionError)
	day = today() if callable(today) else None
	start_d, end_d = period_bounds(preset or "MTD", day, start, end)
	try:
		vans = [plain_row(row) for row in _vans(company, division, van)]
	except Exception:
		vans = []
	try:
		_attach_territory(vans)
	except Exception:
		pass
	codes = [clean_code(row) for row in vans if clean_code(row)]
	try:
		reports = _reports(codes, start_d, end_d) if codes else []
	except Exception:
		reports = []
	try:
		lines = _report_lines(reports)
	except Exception:
		lines = []
	try:
		invoices = _invoices(codes, start_d, end_d) if codes else []
	except Exception:
		invoices = []
	try:
		beats = _beats(codes) if codes else []
	except Exception:
		beats = []
	try:
		transfers = _transfers(company, division, start_d, end_d)
	except Exception:
		transfers = []
	try:
		monthly_targets = _monthly_targets(company, start_d, end_d)
	except Exception:
		monthly_targets = []
	from melliflous_branding.vans import vans_for_period

	vans = vans_for_period(vans, reports, start_d, end_d)
	codes = [clean_code(row) for row in vans if clean_code(row)]
	payload = assemble_dashboard(vans, reports, invoices, beats, transfers, day, start_d, end_d, monthly_targets)
	try:
		cash_reports, cash_transfers = van_cash_rows(company, division, codes)
		snapshot = summarize_van_cash(cash_reports, cash_transfers, day)
		payload["cash"] = {
			"balances": snapshot["balances"],
			"transfers": (payload.get("cash") or {}).get("transfers") or [],
			"month": snapshot["month"],
			"all_time": snapshot["all_time"],
			"holders": snapshot["holders"],
		}
	except Exception:
		payload.setdefault("cash", {"balances": [], "transfers": [], "month": 0, "all_time": 0, "holders": 0})
	from melliflous_branding.vans import select_selling_documents, selling_documents, van_party_names

	try:
		payload["selling"] = selling_documents(
			select_selling_documents(
				_selling_rows(company, division, start_d, end_d),
				van,
				van_party_names(vans, van),
			)
		)
	except Exception:
		payload["selling"] = []
	try:
		payload["show_owner_banner"] = show_owner_banner(frappe.session.user, frappe.get_roles(frappe.session.user))
	except Exception:
		payload["show_owner_banner"] = False
	try:
		payload["stock"] = _stock(vans)
	except Exception:
		payload["stock"] = []
	try:
		payload["report"] = build_report_views(vans, reports, lines, start_d, end_d)
	except Exception:
		payload["report"] = {"van": {"rows": [], "totals": {}}, "employee": {"rows": [], "totals": {}}, "territory": {"rows": [], "totals": {}}}
	try:
		payload["monthly_report"] = build_monthly_sales_report(
			vans, reports, day, start_d, end_d, company or "", division or "", monthly_targets
		)
	except Exception:
		payload["monthly_report"] = empty_monthly_sales_report(day, start_d, end_d)
		payload["monthly_report"]["error"] = "Monthly report could not be built."
	try:
		email = frappe.db.get_value("User", frappe.session.user, "email") or ""
		payload["can_set_targets"] = can_set_van_targets(frappe.session.user, email, frappe.get_roles(frappe.session.user))
	except Exception:
		payload["can_set_targets"] = False
	return payload


def monthly_target_permission_query(user) -> str:
	from melliflous_branding.company_records import doctype_condition, merge_conditions

	email = frappe.db.get_value("User", user, "email") if user else ""
	roles = frappe.get_roles(user) if user else []
	if not can_set_van_targets(user, email, roles):
		return "1=0"
	return merge_conditions("", doctype_condition(user, "Van Monthly Target"))


def has_monthly_target_permission(doc, ptype, user) -> bool:
	from melliflous_branding.company_records import doc_company_allowed

	email = frappe.db.get_value("User", user, "email") if user else ""
	roles = frappe.get_roles(user) if user else []
	if not can_set_van_targets(user, email, roles):
		return False
	if not doc:
		return True
	return doc_company_allowed(doc, user, "company")


def _require_target_manager() -> None:
	user = frappe.session.user
	email = frappe.db.get_value("User", user, "email") if user else ""
	if not can_set_van_targets(user, email, frappe.get_roles(user)):
		frappe.throw(_("You cannot set van targets."), frappe.PermissionError)


def _monthly_targets(company, month, end=None):
	"""Load stored monthly targets for the report. Readers see the figures, not the form."""
	if not frappe.db.table_exists("Van Monthly Target"):
		return []
	start = month_start(month)
	if not start:
		return []
	last = month_start(end or month) or start
	filters = {"month": ["between", [start.isoformat(), last.isoformat()]]}
	if company:
		filters["company"] = company
	try:
		# Readers may see the figures. The form permission stays with managers,
		# so this read stays get_all and is then cut to the viewer's companies.
		rows = [
			plain_row(row)
			for row in frappe.get_all(
				"Van Monthly Target",
				filters=filters,
				fields=["name", "company", "month", "target_kind", "van", "person", "amount", "unique_key"],
				limit=2000,
			)
		]
	except Exception:
		return []
	return _restrict_rows_to_viewer(rows, company)


def _sheet_people(vans, reports) -> list:
	names = []
	seen = set()
	for van in vans or []:
		for field in ("dedicated_sr", "sales_officer"):
			person = clean(van.get(field))
			if person and person.casefold() not in seen:
				seen.add(person.casefold())
				names.append(person)
	for row in reports or []:
		person = clean(row.get("worked_by"))
		if person and person.casefold() not in seen:
			seen.add(person.casefold())
			names.append(person)
	return names


@frappe.whitelist()
def van_target_sheet(company=None, month=None, division=None, copy_last=0):
	"""Month sheet for managers. Copy last month only pre-fills; it does not save."""
	from melliflous_branding.company_records import refuse_company

	_require_target_manager()
	company = clean(company)
	if not company:
		frappe.throw(_("Choose a company."))
	refuse_company(company)
	start = month_start(month or today())
	if not start:
		frappe.throw(_("Choose a month."))
	vans = [plain_row(row) for row in _vans(company, division, None) if not van_is_hidden(row)]
	codes = [clean_code(row) for row in vans if clean_code(row)]
	end = start.replace(day=calendar_days_in_month_safe(start))
	reports = []
	if codes and frappe.db.table_exists("Van Daily Report"):
		try:
			reports = _reports(codes, start, end)
		except Exception:
			reports = []
	current = _monthly_targets(company, start)
	previous = _monthly_targets(company, previous_month_start(start)) if cint(copy_last) else None
	sheet = target_sheet_rows(vans, _sheet_people(vans, reports), current, previous)
	sheet["company"] = company
	sheet["month"] = start.isoformat()
	sheet["previous_month"] = previous_month_start(start).isoformat()
	return sheet


def calendar_days_in_month_safe(value) -> int:
	from melliflous_branding.vans import calendar_days_in_month

	return calendar_days_in_month(value) or 28


@frappe.whitelist()
def save_van_monthly_targets(company=None, month=None, vans=None, people=None):
	"""Save one monthly amount per van or person. A blank amount clears the stored target."""
	from melliflous_branding.company_records import refuse_company

	_require_target_manager()
	company = clean(company)
	if not company:
		frappe.throw(_("Choose a company."))
	refuse_company(company)
	start = month_start(month or today())
	if not start:
		frappe.throw(_("Choose a month."))
	if isinstance(vans, str):
		vans = frappe.parse_json(vans)
	if isinstance(people, str):
		people = frappe.parse_json(people)
	rows = []
	for row in vans or []:
		if row.get("amount") in (None, ""):
			_clear_monthly_target(company, start, van=clean(row.get("van")))
			continue
		van_name = clean(row.get("van"))
		van_company = frappe.db.get_value("Van", van_name, "company") if van_name and frappe.db.exists("Van", van_name) else ""
		if van_company and van_company != company:
			frappe.throw(_("That van belongs to another company."))
		rows.append(
			{
				"company": company,
				"month": start.isoformat(),
				"target_kind": "Van",
				"van": row.get("van"),
				"amount": row.get("amount"),
			}
		)
	for row in people or []:
		if row.get("amount") in (None, ""):
			_clear_monthly_target(company, start, person=clean(row.get("person")))
			continue
		rows.append(
			{
				"company": company,
				"month": start.isoformat(),
				"target_kind": "Person",
				"person": row.get("person"),
				"amount": row.get("amount"),
			}
		)
	problem = duplicate_target_problem(rows)
	if problem:
		frappe.throw(_(problem))
	saved = []
	for row in rows:
		saved.append(_upsert_monthly_target(row))
	return {"saved": saved, "company": company, "month": start.isoformat()}


def _upsert_monthly_target(row) -> str:
	prepared = prepare_monthly_target_row(row)
	name = frappe.db.get_value("Van Monthly Target", {"unique_key": prepared["unique_key"]}, "name")
	if name:
		doc = frappe.get_doc("Van Monthly Target", name)
		doc.amount = prepared["amount"]
		doc.save()
		return doc.name
	doc = frappe.get_doc({"doctype": "Van Monthly Target", **prepared})
	doc.insert()
	return doc.name


def _clear_monthly_target(company, month, van="", person="") -> None:
	from melliflous_branding.vans import unique_target_key

	key = unique_target_key(company, month, van, person)
	name = frappe.db.get_value("Van Monthly Target", {"unique_key": key, "company": company}, "name")
	if name:
		frappe.delete_doc("Van Monthly Target", name)


def row_code(row) -> str:
	return clean_code(row)


def clean_code(row) -> str:
	return " ".join(str((row or {}).get("code") or (row or {}).get("name") or "").split())


def _iso(value) -> str:
	if value is None or value == "":
		return ""
	if hasattr(value, "isoformat") and callable(value.isoformat):
		return value.isoformat()[:10]
	return str(value)[:10]


def _require_reader() -> None:
	user = frappe.session.user
	email = frappe.db.get_value("User", user, "email") if user else ""
	if van_access(user, email, frappe.get_roles(user)) == "none":
		frappe.throw(_("You cannot open Vans 360."), frappe.PermissionError)


def _viewer_sees_every_van_company() -> bool:
	from melliflous_branding.company_records import viewer

	view = viewer()
	return report_sees_every_company(view["all"], view["roles"])


def _restrict_rows_to_viewer(rows, company, field="company"):
	"""Second company cut after a permission-checked read."""
	from melliflous_branding.companies import restrict_company_rows
	from melliflous_branding.company_records import viewer

	view = viewer()
	sees_all = report_sees_every_company(view["all"], view["roles"])
	return restrict_company_rows(rows, company, view["companies"], sees_all, field)


def _vans(company, division, van):
	filters = {}
	if company:
		filters["company"] = company
	if division:
		filters["division"] = division
	if van:
		filters["name"] = van
	if not frappe.db.table_exists("Van"):
		return []
	fields = ["name", "code", "area", "van_type", "status", "daily_target", "company", "division", "warehouse", "distributor"]
	if frappe.db.has_column("Van", "hidden"):
		fields.append("hidden")
	if frappe.db.has_column("Van", "dedicated_sr"):
		fields.append("dedicated_sr")
	if frappe.db.has_column("Van", "sales_officer"):
		fields.append("sales_officer")
	# get_list applies the Van permission query and user permissions.
	# Hidden vans stay in this read so a period with their sales can still show them
	# after the same company and user checks. Pickers filter hidden vans out.
	rows = frappe.get_list(
		"Van",
		filters=filters,
		fields=fields,
		limit=200,
	)
	return _restrict_rows_to_viewer(rows, company)


def _may_read(doctype) -> bool:
	"""False when this user cannot read the doctype. Never raises."""
	try:
		return bool(frappe.has_permission(doctype, "read"))
	except Exception:
		return False


def van_cash_rows(company, division=None, vans=None):
	"""Submitted cash movements for the shared van-cash total. No date window."""
	reports = []
	if frappe.db.table_exists("Van Daily Report") and _may_read("Van Daily Report"):
		filters = {"docstatus": 1}
		if vans:
			filters["van"] = ["in", list(vans)]
		elif company and frappe.db.has_column("Van Daily Report", "company"):
			filters["company"] = company
		if division and frappe.db.has_column("Van Daily Report", "division"):
			filters["division"] = division
		try:
			reports = frappe.get_list(
				"Van Daily Report",
				filters=filters,
				fields=["date", "cash", "cash_held_by", "van"],
				limit=5000,
			)
		except Exception:
			reports = []
	transfers = []
	if frappe.db.table_exists("Cash Transfer") and _may_read("Cash Transfer"):
		filters = {}
		if company:
			filters["company"] = company
		if division and frappe.db.has_column("Cash Transfer", "division"):
			filters["division"] = division
		try:
			transfers = frappe.get_list(
				"Cash Transfer",
				filters=filters,
				fields=["posting_date", "from_holder", "to_holder", "to_bank", "amount"],
				limit=2000,
			)
		except Exception:
			transfers = []
	return [plain_row(row) for row in reports], [plain_row(row) for row in transfers]


def _reports(vans, start, end):
	if not vans or not frappe.db.table_exists("Van Daily Report"):
		return []
	return frappe.get_list(
		"Van Daily Report",
		filters={
			"van": ["in", list(vans)],
			"date": ["between", [_iso(start), _iso(end)]],
			"docstatus": ["in", [0, 1]],
		},
		fields=[
			"name", "date", "van", "worked", "reason", "worked_by", "sales", "target", "cash", "online", "docstatus",
			"credit", "discount", "mismatch", "counters_visited", "productive_counters", "new_outlets",
			"cash_held_by", "beat", "modified", "entry_mode", "stock_updated",
		],
		limit=5000,
	)


def _list_or_empty(doctype, **kwargs):
	"""Linked lists on the van page. A Van Reader may not be allowed to read them.

	get_list raises when the role has no permission on that DocType. The page
	still opens, and that section stays empty.
	"""
	try:
		return frappe.get_list(doctype, **kwargs)
	except frappe.PermissionError:
		return []


def _attach_territory(vans) -> None:
	"""Customer territory, then the distributor profile. Company vans stay blank."""
	names = []
	for row in vans or []:
		party = clean(row.get("distributor"))
		if party and party not in names:
			names.append(party)
	found = {}
	if names and frappe.db.table_exists("Customer") and frappe.db.has_column("Customer", "territory"):
		for row in _list_or_empty("Customer", filters={"name": ["in", names]}, fields=["name", "territory"], limit=0):
			if row.territory:
				found[row.name] = row.territory
	missing = [name for name in names if name not in found]
	if missing and frappe.db.table_exists("Distributor Profile") and frappe.db.has_column("Distributor Profile", "territory"):
		for row in _list_or_empty(
			"Distributor Profile",
			filters={"customer": ["in", missing]},
			fields=["customer", "territory"],
			limit=0,
		):
			if row.territory and row.customer not in found:
				found[row.customer] = row.territory
	for row in vans or []:
		row["territory"] = found.get(clean(row.get("distributor")), "")


def _report_lines(reports):
	names = [clean(row.get("name")) for row in reports or [] if clean(row.get("name"))]
	if not names or not frappe.db.table_exists("Van Daily Report Item"):
		return []
	parents = {clean(row.get("name")): row for row in reports or []}
	items = frappe.get_all(
		"Van Daily Report Item",
		filters={"parent": ["in", names], "parenttype": "Van Daily Report"},
		fields=["parent", "qty", "rate", "amount"],
		limit=0,
	)
	lines = []
	for item in items:
		parent = parents.get(item.parent)
		if not parent:
			continue
		lines.append(
			{
				"report": item.parent,
				"entry_mode": parent.get("entry_mode"),
				"docstatus": parent.get("docstatus"),
				"qty": item.qty,
				"rate": item.rate,
				"amount": item.amount,
			}
		)
	return lines


def _selling_rows(company, division, start, end):
	"""Quotations, sales orders, and invoices in this company and period.

	A blank custom_van is kept. The van filter is applied afterwards, so All vans
	still lists bills that have not been tagged.
	"""
	rows = []
	specs = (
		("Quotation", "transaction_date", "party_name"),
		("Sales Order", "transaction_date", "customer"),
		("Sales Invoice", "posting_date", "customer"),
	)
	for doctype, date_field, party in specs:
		if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, date_field):
			continue
		fields = ["name", f"{date_field} as posting_date", "docstatus"]
		if frappe.db.has_column(doctype, "custom_van"):
			fields.append("custom_van as van")
		if frappe.db.has_column(doctype, party):
			fields.append(f"{party} as customer")
		if frappe.db.has_column(doctype, "grand_total"):
			fields.append("grand_total")
		if frappe.db.has_column(doctype, "status"):
			fields.append("status")
		filters = {date_field: ["between", [_iso(start), _iso(end)]], "docstatus": ["<", 2]}
		if company and frappe.db.has_column(doctype, "company"):
			filters["company"] = company
		if division and frappe.db.has_column(doctype, "division"):
			filters["division"] = division
		found = frappe.get_all(doctype, filters=filters, fields=fields, limit=1000)
		for row in found:
			rows.append(
				{
					"doctype": doctype,
					"name": row.get("name"),
					"van": row.get("van"),
					"customer": row.get("customer"),
					"posting_date": row.get("posting_date"),
					"grand_total": row.get("grand_total"),
					"status": row.get("status"),
					"docstatus": row.get("docstatus"),
				}
			)
	return rows


def _invoices(vans, start, end):
	"""Invoice totals for vans the caller may already see.

	get_list asks for Sales Invoice permission and pops an error for a sales
	user. The page has already checked van access, so the totals are read here
	without that permission. The role is not given Sales Invoice.
	"""
	if not vans or not frappe.db.has_column("Sales Invoice", "custom_van"):
		return []
	return frappe.get_all(
		"Sales Invoice",
		filters={"custom_van": ["in", list(vans)], "posting_date": ["between", [_iso(start), _iso(end)]], "docstatus": 1},
		fields=["name", "custom_van as van", "posting_date", "grand_total", "docstatus"],
		limit=5000,
	)


def _beats(vans):
	if not frappe.db.table_exists("Van Beat"):
		return []
	return frappe.get_list(
		"Van Beat",
		filters={"van": ["in", vans]},
		fields=["name", "beat_name", "van", "planned_counters", "every_n_days", "active"],
		limit=500,
	)


def _transfers(company, division, start=None, end=None):
	if not frappe.db.table_exists("Cash Transfer"):
		return []
	filters = {}
	if company:
		filters["company"] = company
	if division:
		filters["division"] = division
	if start and end:
		filters["posting_date"] = ["between", [_iso(start), _iso(end)]]
	return frappe.get_list(
		"Cash Transfer",
		filters=filters,
		fields=["name", "posting_date", "from_holder", "to_holder", "to_bank", "amount", "reference"],
		order_by="posting_date desc",
		limit=50,
	)


def _stock(vans):
	rows = []
	company_vans = [row for row in vans if row.get("van_type") == "Company Van" and row.get("warehouse")]
	if not company_vans or not frappe.db.table_exists("Bin"):
		return rows
	warehouses = [row.get("warehouse") for row in company_vans]
	bins = frappe.get_all(
		"Bin",
		filters={"warehouse": ["in", warehouses]},
		fields=["warehouse", "item_code", "actual_qty"],
		limit=2000,
	)
	by_warehouse = {}
	for row in bins:
		by_warehouse.setdefault(row.warehouse, []).append({"item": row.item_code, "qty": row.actual_qty})
	for van in company_vans:
		rows.append({"van": row_code(van), "warehouse": van.get("warehouse"), "items": by_warehouse.get(van.get("warehouse"), [])[:30]})
	return rows


@frappe.whitelist()
def upload_fieldassist(report, filename=None, filedata=None):
	"""Parse a CSV or xlsx and return mapped lines plus SKUs that still need a map."""
	_require_reader()
	if not filedata:
		frappe.throw(_("Choose a file."))
	import base64

	raw = filedata
	if isinstance(raw, str) and "," in raw[:80]:
		raw = raw.split(",", 1)[-1]
	try:
		blob = base64.b64decode(raw)
	except Exception:
		blob = raw.encode() if isinstance(raw, str) else raw
	name = (filename or "").lower()
	try:
		if name.endswith(".xlsx"):
			parsed = parse_fa_xlsx(blob)
		else:
			parsed = parse_fa_csv(blob.decode("utf-8", errors="replace") if isinstance(blob, bytes) else blob)
	except VanError as exc:
		frappe.throw(_(str(exc)))
	item_map = {}
	if frappe.db.table_exists("FieldAssist Item Map"):
		for row in frappe.get_all("FieldAssist Item Map", fields=["fa_sku", "item"], limit=5000):
			item_map[row.fa_sku] = row.item
	mapped = map_fa_lines(parsed, item_map)
	mapped["report"] = report
	return mapped


@frappe.whitelist()
def catch_up_stock(report):
	"""Add stock for a report that was filed as an amount and later given SKU lines."""
	_require_reader()
	doc = frappe.get_doc("Van Daily Report", report)
	if cint(doc.docstatus) != 1:
		frappe.throw(_("Submit the report before updating stock."))
	post_report_stock(doc)
	return {"stock_updated": frappe.db.get_value("Van Daily Report", report, "stock_updated")}


@frappe.whitelist()
def move_van_stock(van, direction, items, posting_date=None, depot=None):
	"""direction load moves depot to the van. unload moves the van back to the depot."""
	_require_reader()
	record = frappe.get_doc("Van", van)
	if record.van_type != "Company Van":
		frappe.throw(_("Only a company van keeps stock in a warehouse."))
	if isinstance(items, str):
		items = frappe.parse_json(items)
	source, target = (depot, record.warehouse) if direction == "load" else (record.warehouse, depot)
	try:
		payload = transfer_payload(record.company, source, target, items, posting_date or today(), f"Van {record.code} {direction}")
	except VanError as exc:
		frappe.throw(_(str(exc)))
	entry = frappe.get_doc(payload)
	entry.insert(ignore_permissions=True)
	entry.submit()
	return {"stock_entry": entry.name}


@frappe.whitelist()
def van_report_download(kind="Detailed sales", company=None, division=None, preset="MTD", start=None, end=None, file_format="csv"):
	from melliflous_branding.company_records import refuse_company

	_require_reader()
	company = clean(company) if company else company
	if company:
		refuse_company(company)
	elif not _viewer_sees_every_van_company():
		from melliflous_branding.company_records import viewer

		if not viewer()["companies"]:
			frappe.throw(_("You cannot open this company."), frappe.PermissionError)
	start_d, end_d = period_bounds(preset, today(), start, end)
	vans = _vans(company, division, None)
	codes = [row.code for row in vans]
	reports = _reports(codes, start_d, end_d)
	for row in reports:
		row["items"] = frappe.get_all(
			"Van Daily Report Item",
			filters={"parent": row.name},
			fields=["item", "qty", "rate", "amount"],
		)
	beats = _beats(codes)
	transfers = _transfers(company, division, start_d, end_d)
	if clean(kind).lower() in {"monthly", "monthly report", "van 360"}:
		from melliflous_branding.vans import monthly_report_export, vans_for_period

		targets = _monthly_targets(company, start_d, end_d)
		visible = vans_for_period([plain_row(row) for row in vans], reports, start_d, end_d)
		report = build_monthly_sales_report(visible, reports, today(), start_d, end_d, company or "", division or "", targets)
		columns, data = monthly_report_export(report)
		title = f"{report.get('title')} · {report.get('period_label')}"
		if (file_format or "").lower() == "html":
			return {"filename": "vans-monthly.html", "body": rows_to_html(title, columns, data)}
		return {"filename": "vans-monthly.csv", "body": rows_to_csv(columns, data)}
	columns, data = report_table(kind, reports, vans, beats, transfers, today())
	if (file_format or "").lower() == "html":
		return {"filename": "vans.html", "body": rows_to_html(kind, columns, data)}
	return {"filename": "vans.csv", "body": rows_to_csv(columns, data)}


def report_execute(filters=None):
	filters = filters or {}
	user = frappe.session.user
	email = frappe.db.get_value("User", user, "email") if user else ""
	if not sees_division(user, email, frappe.get_roles(user), filters.get("division"), filters.get("company")):
		return [], []
	result = van_report_download(
		filters.get("kind") or "Detailed sales",
		filters.get("company"),
		filters.get("division"),
		filters.get("preset") or "MTD",
		filters.get("start"),
		filters.get("end"),
		"csv",
	)
	# The script report wants columns as dicts. Rebuild from the CSV header.
	import csv
	import io

	reader = csv.reader(io.StringIO(result["body"]))
	rows = list(reader)
	if not rows:
		return [], []
	columns = [{"label": name, "fieldname": name.lower().replace(" ", "_"), "fieldtype": "Data", "width": 120} for name in rows[0]]
	data = []
	for line in rows[1:]:
		data.append({column["fieldname"]: line[index] if index < len(line) else "" for index, column in enumerate(columns)})
	return columns, data
