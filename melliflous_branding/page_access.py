# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Open a desk page from its roles, not from DocType permission on Page.

Frappe's desk loader reads the Page document as the signed-in user.
Page is readable by System Manager only, so that call throws "No permission
for Page" before the roles on the page (Sales Manager, Sales User, …) are
read. This loader reads those roles with ignore_permissions and loads the
page the same way.
"""

from __future__ import annotations

try:
	import frappe
except ImportError:  # unit tests run without the Frappe package
	frappe = None

from melliflous_branding.card_access import clean


def _desk_method(fn):
	if frappe is None:
		return fn
	return frappe.whitelist(allow_guest=True)(fn)


def page_is_open(user_roles, page_roles) -> bool:
	"""True when the page lists no role, or the person holds one of them.

	Administrator is allowed here. System Manager is allowed only when the
	page lists that role, which our pages do.
	"""
	held = {clean(role) for role in user_roles or [] if clean(role)}
	if "Administrator" in held:
		return True
	needed = {clean(role) for role in page_roles or [] if clean(role)}
	if not needed:
		return True
	return bool(held & needed)


def roles_for_page(name) -> list:
	"""Roles on the Page, including a Custom Role. Cached for this request."""
	import frappe

	name = clean(name)
	if not name:
		return []
	cached = getattr(frappe.local, "melliflous_page_roles", None)
	if isinstance(cached, dict) and name in cached:
		return cached[name]
	roles = _role_rows(name, "Page")
	custom = frappe.db.get_value("Custom Role", {"page": name}, "name") if frappe.db.exists("DocType", "Custom Role") else None
	if custom:
		roles.extend(_role_rows(custom, "Custom Role"))
	found = []
	for role in roles:
		text = clean(role)
		if text and text not in found:
			found.append(text)
	if not isinstance(cached, dict):
		cached = {}
		frappe.local.melliflous_page_roles = cached
	cached[name] = found
	return found


def user_can_open_page(user, name) -> bool:
	import frappe

	if clean(user) == "Administrator":
		return True
	try:
		roles = frappe.get_roles(user) if user and user != "Guest" else []
	except Exception:
		roles = []
	return page_is_open(roles, roles_for_page(name))


@_desk_method
def getpage(name: str):
	"""Replacement for frappe.desk.desk_page.getpage."""
	import frappe

	doc = load_page(name)
	if not getattr(frappe.response, "docs", None):
		frappe.response.docs = []
	frappe.response.docs.append(doc)


def load_page(name):
	"""The page document, after the role check. The document read ignores DocPerm."""
	import frappe
	from frappe import _

	name = clean(name)
	if not name or not frappe.db.exists("Page", name):
		frappe.throw(_("Page {0} not found").format(name), frappe.DoesNotExistError)
	if not user_can_open_page(frappe.session.user, name):
		frappe.response["403"] = 1
		raise frappe.PermissionError(f"No read permission for Page {name}")
	page = _read_page(name)
	page.load_assets()
	docs = frappe._dict(page.as_dict())
	if getattr(page, "_dynamic_page", None):
		docs["_dynamic_page"] = 1
	return docs


def _read_page(name):
	"""Load the Page without DocType permission. get_doc("Page") checks that first."""
	page = frappe.new_doc("Page")
	page.flags.ignore_permissions = True
	page.name = name
	page.load_from_db()
	page.__islocal = 0
	return page


def _role_rows(parent, parenttype) -> list:
	import frappe

	if not parent or not frappe.db.table_exists("Has Role"):
		return []
	return frappe.get_all(
		"Has Role",
		filters={"parent": parent, "parenttype": parenttype},
		pluck="role",
		ignore_permissions=True,
		limit=0,
	) or []
