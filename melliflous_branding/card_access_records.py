# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Save card access, hide what a person cannot open, and mirror Manager rights.

Owners are never locked out. Company permission rows are not created here.
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from melliflous_branding.card_access import (
	CARDS,
	CARD_KEYS,
	LEVELS,
	SYNC_ROLE,
	can_access,
	card_for_doctype,
	held_level,
	is_owner,
	match_request,
	normalize_level,
	ptype_level,
	role_rights,
	seed_rules,
	tier_of,
)

PERM_BITS = (
	"read",
	"write",
	"create",
	"delete",
	"submit",
	"cancel",
	"amend",
	"report",
	"export",
	"print",
	"email",
	"share",
	"import",
)


def guard_request() -> None:
	"""Block a direct URL or a whitelisted method for a card the user cannot open."""
	try:
		user = frappe.session.user
	except Exception:
		return
	if not user or user == "Guest":
		return
	request = getattr(frappe.local, "request", None)
	path = getattr(request, "path", "") if request is not None else ""
	cmd = ""
	form = {}
	try:
		cmd = frappe.form_dict.get("cmd") or ""
		form = frappe.form_dict
	except Exception:
		form = {}
	if (path or "").rstrip("/") == "/desk/access":
		if not _owner(user):
			frappe.throw(_("Not permitted"), frappe.PermissionError)
		return
	found = match_request(path, cmd, form)
	if not found:
		return
	card, level = found
	if not _can(card, level, user):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def boot_access(user=None) -> dict:
	user = user or getattr(frappe.session, "user", None)
	if not user or user == "Guest":
		return {"owner": False, "tier": "Employee", "cards": {}}
	email, roles = _identity(user)
	rules, people = _stored()
	cards = {}
	for key in CARD_KEYS:
		level = held_level(key, user, email, roles, rules, people)
		if level:
			cards[key] = level
	return {"owner": is_owner(user, email, roles), "tier": tier_of(user, email, roles), "cards": cards}


@frappe.whitelist()
def access_board() -> dict:
	_require_owner()
	rules, people = _stored()
	logs = []
	if frappe.db.table_exists("Card Access Log"):
		logs = frappe.get_all(
			"Card Access Log",
			fields=["card", "actor", "detail", "happened"],
			order_by="creation desc",
			limit=20,
		)
	board = {
		"cards": [
			{
				"key": card["key"],
				"label": card["label"],
				"owner": "Full",
				"manager": rules[card["key"]].get("Manager") or "",
				"employee": rules[card["key"]].get("Employee") or "",
				"people": [{"user": user, "level": level} for user, level in (people.get(card["key"]) or {}).items()],
			}
			for card in CARDS
		],
		"levels": list(LEVELS),
		"users": _desk_users(),
		"logs": logs,
	}
	from melliflous_branding.bundle_records import bundle_payload

	board.update(bundle_payload())
	return board


@frappe.whitelist()
def save_card_access(card, manager_level, employee_level, people=None) -> dict:
	"""One card. Owner stays Full. The log records the before and after."""
	actor = _require_owner()
	key = (card or "").strip()
	if key not in CARD_KEYS:
		frappe.throw(_("That card is not on the home screen."))
	rules, grants = _stored()
	before = {"manager": rules[key].get("Manager") or "", "employee": rules[key].get("Employee") or "", "people": grants.get(key) or {}}
	manager = normalize_level(manager_level)
	employee = normalize_level(employee_level)
	cleaned = _clean_people(people)
	_write_card(key, manager, employee, cleaned)
	after = {"manager": manager, "employee": employee, "people": cleaned}
	if before != after:
		_log(key, actor, before, after)
	sync_manager_perms()
	return {"card": key, "manager": manager, "employee": employee, "people": [{"user": user, "level": level} for user, level in cleaned.items()]}


def ensure_card_access() -> None:
	"""Seed Full for every tier on every card. Existing choices are left alone."""
	if not frappe.db.table_exists("Card Access"):
		return
	seeded = seed_rules()
	for card in CARDS:
		if frappe.db.exists("Card Access", card["key"]):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Card Access",
				"card": card["key"],
				"label": card["label"],
				"owner_level": "Full",
				"manager_level": seeded[card["key"]]["Manager"],
				"employee_level": seeded[card["key"]]["Employee"],
			}
		)
		doc.insert(ignore_permissions=True)
	sync_manager_perms()


def sync_manager_perms() -> None:
	"""Team Manager DocPerms follow the Manager column. System Manager is never edited."""
	if not frappe.db.table_exists("Custom DocPerm") or not frappe.db.exists("Role", SYNC_ROLE):
		return
	rules, _people = _stored()
	for card in CARDS:
		rights = role_rights(rules[card["key"]].get("Manager"))
		for doctype in card["doctypes"]:
			if not frappe.db.exists("DocType", doctype):
				continue
			_upsert_perm(doctype, rights)


def has_card_permission(doc, ptype="read", user=None, card="") -> bool:
	doctype = getattr(doc, "doctype", None) or (doc if isinstance(doc, str) else "")
	key = card or card_for_doctype(doctype)
	if not key:
		return True
	user = user or frappe.session.user
	if not _can(key, ptype_level(ptype), user):
		return False
	return True


def card_permission_query(user, card) -> str:
	user = user or frappe.session.user
	if not _can(card, "View", user):
		return "1=0"
	return ""


def _upsert_perm(doctype, rights) -> None:
	_copy_missing_standard_perms(doctype)
	name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": SYNC_ROLE, "permlevel": 0}, "name")
	if rights is None:
		if name:
			frappe.delete_doc("Custom DocPerm", name, ignore_permissions=True, force=True)
	elif name:
		payload = {bit: int(rights.get(bit) or 0) for bit in PERM_BITS}
		frappe.db.set_value("Custom DocPerm", name, payload, update_modified=False)
	else:
		payload = {bit: int(rights.get(bit) or 0) for bit in PERM_BITS}
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": SYNC_ROLE,
				"permlevel": 0,
				**payload,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)


def _copy_missing_standard_perms(doctype) -> None:
	"""Keep Sales User, the van roles, and the other DocType rows.

	One Custom DocPerm for Team Manager would otherwise be the only permission
	left, and the desk would not list Van Daily Report for anyone else.
	"""
	from melliflous_branding.card_access import missing_standard_perms
	from melliflous_branding.price_lists import copied_standard_perm

	if not frappe.db.table_exists("DocPerm") or not frappe.db.table_exists("Custom DocPerm"):
		return
	standard = frappe.get_all("DocPerm", filters={"parent": doctype}, fields=["*"]) or []
	custom = frappe.get_all(
		"Custom DocPerm",
		filters={"parent": doctype},
		fields=["role", "permlevel", "if_owner"],
	) or []
	columns = set(frappe.db.get_table_columns("Custom DocPerm") or [])
	for row in missing_standard_perms(standard, custom):
		payload = copied_standard_perm(row, doctype)
		if columns:
			payload = {key: value for key, value in payload.items() if key == "doctype" or key in columns}
		frappe.get_doc(payload).insert(ignore_permissions=True)


def _write_card(key, manager, employee, people) -> None:
	label = next(card["label"] for card in CARDS if card["key"] == key)
	if frappe.db.exists("Card Access", key):
		doc = frappe.get_doc("Card Access", key)
	else:
		doc = frappe.get_doc({"doctype": "Card Access", "card": key, "label": label})
	doc.label = label
	doc.owner_level = "Full"
	doc.manager_level = manager
	doc.employee_level = employee
	doc.people = []
	for user, level in people.items():
		doc.append("people", {"user": user, "level": level or "No access"})
	doc.save(ignore_permissions=True)


def _log(key, actor, before, after) -> None:
	if not frappe.db.table_exists("Card Access Log"):
		return
	label = next(card["label"] for card in CARDS if card["key"] == key)
	detail = "{0}: Manager {1} → {2}. Employee {3} → {4}. People {5}.".format(
		label,
		before["manager"] or "No access",
		after["manager"] or "No access",
		before["employee"] or "No access",
		after["employee"] or "No access",
		", ".join(f"{user} {level}" for user, level in sorted(after["people"].items())) or "none",
	)
	frappe.get_doc(
		{
			"doctype": "Card Access Log",
			"card": key,
			"actor": actor,
			"detail": detail[:1000],
			"happened": now_datetime(),
		}
	).insert(ignore_permissions=True)


def _stored() -> tuple[dict, dict]:
	rules = seed_rules()
	people = {key: {} for key in CARD_KEYS}
	if not frappe.db.table_exists("Card Access"):
		return rules, people
	rows = frappe.get_all("Card Access", fields=["name", "card", "manager_level", "employee_level"], limit=0)
	for row in rows or []:
		key = row.get("card") or row.get("name")
		if key not in rules:
			continue
		rules[key]["Owner"] = "Full"
		rules[key]["Manager"] = normalize_level(row.get("manager_level"))
		rules[key]["Employee"] = normalize_level(row.get("employee_level"))
	if frappe.db.table_exists("Card Access Person"):
		grants = frappe.get_all("Card Access Person", fields=["parent", "user", "level"], limit=0)
		for grant in grants or []:
			key = grant.get("parent")
			user = (grant.get("user") or "").strip()
			if key in people and user and not _locked_user(user):
				people[key][user] = normalize_level(grant.get("level"))
	return rules, people


def _clean_people(raw) -> dict:
	if isinstance(raw, str) and raw.strip():
		try:
			raw = json.loads(raw)
		except json.JSONDecodeError:
			raw = []
	cleaned = {}
	for row in raw or []:
		if not isinstance(row, dict):
			continue
		user = (row.get("user") or "").strip()
		if "level" not in row:
			continue
		raw_level = row.get("level")
		explicit_none = str(raw_level or "").strip().casefold() in {"", "no access", "none"}
		level = "" if explicit_none else normalize_level(raw_level)
		if not user or (not level and not explicit_none) or _locked_user(user):
			continue
		if frappe.db.exists("User", user):
			cleaned[user] = level
	return cleaned


def _desk_users() -> list:
	if not frappe.db.table_exists("User"):
		return []
	rows = frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Guest", "Administrator"]]},
		fields=["name", "full_name", "email"],
		order_by="full_name asc",
		limit=200,
	)
	found = []
	for row in rows or []:
		if _locked_user(row.get("name"), row.get("email")):
			continue
		found.append({"user": row.get("name"), "label": row.get("full_name") or row.get("name")})
	return found


def _locked_user(user, email=None) -> bool:
	"""Administrator and AJ are owners. They are not a row that can be switched off."""
	name = (user or "").strip()
	if name in {"Administrator", "Guest"}:
		return True
	if email is None and name and frappe.db.exists("User", name):
		email = frappe.db.get_value("User", name, "email")
	blob = f"{name} {email or ''}".casefold()
	return "akash@skgourmetspices.com" in blob


def _can(card, level, user) -> bool:
	email, roles = _identity(user)
	rules, people = _stored()
	return can_access(card, level, user, email, roles, rules, people)


def _owner(user) -> bool:
	email, roles = _identity(user)
	return is_owner(user, email, roles)


def _require_owner() -> str:
	user = frappe.session.user
	if not user or user == "Guest" or not _owner(user):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return user


def _identity(user) -> tuple[str, list]:
	email = ""
	roles = []
	try:
		if user and frappe.db.exists("User", user):
			email = frappe.db.get_value("User", user, "email") or ""
		roles = frappe.get_roles(user) if user else []
	except Exception:
		roles = []
	return email, roles


def _wrap(card, original, doc, ptype, user):
	if not has_card_permission(doc, ptype, user, card=card):
		return False
	return original(doc, ptype, user)


def _query(card, original, user):
	blocked = card_permission_query(user, card)
	if blocked:
		return blocked
	return original(user)


def has_quotation_permission(doc, ptype="read", user=None):
	from melliflous_branding.company_records import has_linked_company_permission

	return _wrap("quotation", has_linked_company_permission, doc, ptype, user)


def quotation_permission_query(user=None):
	from melliflous_branding.company_records import quotation_permission_query as original

	return _query("quotation", original, user)


def has_payment_permission(doc, ptype="read", user=None):
	from melliflous_branding.company_records import has_linked_company_permission

	return _wrap("payment", has_linked_company_permission, doc, ptype, user)


def payment_permission_query(user=None):
	from melliflous_branding.company_records import payment_entry_permission_query as original

	return _query("payment", original, user)


def has_sales_order_permission(doc, ptype="read", user=None):
	from melliflous_branding.company_records import has_linked_company_permission

	return _wrap("sales_order", has_linked_company_permission, doc, ptype, user)


def sales_order_permission_query(user=None):
	from melliflous_branding.company_records import sales_order_permission_query as original

	return _query("sales_order", original, user)


def has_invoice_permission(doc, ptype="read", user=None):
	from melliflous_branding.company_records import has_linked_company_permission

	return _wrap("invoice", has_linked_company_permission, doc, ptype, user)


def invoice_permission_query(user=None):
	from melliflous_branding.company_records import sales_invoice_permission_query as original

	return _query("invoice", original, user)


def has_distributor_profile_permission(doc, ptype="read", user=None):
	from melliflous_branding.distributor_records import has_profile_permission

	return _wrap("distributor", has_profile_permission, doc, ptype, user)


def distributor_profile_query(user=None):
	from melliflous_branding.distributor_records import profile_permission_query

	return _query("distributor", profile_permission_query, user)


def has_distributor_visit_permission(doc, ptype="read", user=None):
	from melliflous_branding.distributor_records import has_visit_permission

	return _wrap("distributor", has_visit_permission, doc, ptype, user)


def distributor_visit_query(user=None):
	from melliflous_branding.distributor_records import visit_permission_query

	return _query("distributor", visit_permission_query, user)


def has_distributor_statement_permission(doc, ptype="read", user=None):
	from melliflous_branding.distributor_records import has_statement_permission

	return _wrap("distributor", has_statement_permission, doc, ptype, user)


def distributor_statement_query(user=None):
	from melliflous_branding.distributor_records import statement_permission_query

	return _query("distributor", statement_permission_query, user)


def has_distributor_complaint_permission(doc, ptype="read", user=None):
	from melliflous_branding.distributor_records import has_complaint_permission

	return _wrap("distributor", has_complaint_permission, doc, ptype, user)


def distributor_complaint_query(user=None):
	from melliflous_branding.distributor_records import complaint_permission_query

	return _query("distributor", complaint_permission_query, user)


def has_distributor_benefit_permission(doc, ptype="read", user=None):
	from melliflous_branding.distributor_records import has_benefit_permission

	return _wrap("distributor", has_benefit_permission, doc, ptype, user)


def distributor_benefit_query(user=None):
	from melliflous_branding.distributor_records import benefit_permission_query

	return _query("distributor", benefit_permission_query, user)


def has_van_card_permission(doc, ptype="read", user=None):
	from melliflous_branding.van_records import has_van_permission

	return _wrap("vans", has_van_permission, doc, ptype, user)


def van_card_query(user=None):
	from melliflous_branding.van_records import van_permission_query

	return _query("vans", van_permission_query, user)


def van_report_card_query(user=None):
	from melliflous_branding.van_records import report_permission_query

	return _query("vans", report_permission_query, user)


def cash_card_query(user=None):
	from melliflous_branding.van_records import cash_permission_query

	return _query("vans", cash_permission_query, user)


def beat_card_query(user=None):
	from melliflous_branding.van_records import beat_permission_query

	return _query("vans", beat_permission_query, user)


def has_task_card_permission(doc, ptype="read", user=None):
	from melliflous_branding.team_records import has_task_permission

	return _wrap("attendance", has_task_permission, doc, ptype, user)


def task_card_query(user=None):
	from melliflous_branding.team_records import task_permission_query

	return _query("attendance", task_permission_query, user)


def has_pin_card_permission(doc, ptype="read", user=None):
	from melliflous_branding.team_records import has_pin_permission

	return _wrap("attendance", has_pin_permission, doc, ptype, user)


def pin_card_query(user=None):
	from melliflous_branding.team_records import pin_permission_query

	return _query("attendance", pin_permission_query, user)


def has_checkin_card_permission(doc, ptype="read", user=None):
	from melliflous_branding.team_records import has_checkin_permission

	return _wrap("attendance", has_checkin_permission, doc, ptype, user)


def checkin_card_query(user=None):
	from melliflous_branding.team_records import checkin_permission_query

	return _query("attendance", checkin_permission_query, user)


def has_checkin_doctype_permission(doc, ptype="read", user=None):
	"""Employee Checkin has no older company rule. The card is the rule."""
	return has_card_permission(doc, ptype, user, card="attendance")


def has_work_location_permission(doc, ptype="read", user=None):
	return has_card_permission(doc, ptype, user, card="attendance")
