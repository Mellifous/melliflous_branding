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

import json
from pathlib import Path

try:
	import frappe
except ImportError:  # unit tests run without the Frappe package
	frappe = None

from melliflous_branding.card_access import clean

_PAGE_ROOT = Path(__file__).resolve().parent / "melliflous_branding" / "page"
_JSON_ROLES: dict[str, list] = {}
# Kept on the boot list when the catalog cannot be built. Sales, Van, and Owner.
_GUARDED_PAGES = (
	("distributor_360", "distributor-360"),
	("vans_360", "vans-360"),
)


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


DISTRIBUTOR_PAGE = "distributor-360"
_UNAVAILABLE = "Not available for your role"
_UNAVAILABLE_HTML = '<p class="melliflous-role-note">Not available for your role</p>'
_UNAVAILABLE_SCRIPT = """
try {
	var page = frappe.pages && frappe.pages["distributor-360"];
	if (page) {
		page.on_page_load = function (wrapper) {
			if (!wrapper || wrapper.querySelector(".melliflous-role-note")) return;
			var host = wrapper.querySelector(".layout-main-section") || wrapper;
			var line = document.createElement("p");
			line.className = "melliflous-role-note";
			line.textContent = "Not available for your role";
			host.appendChild(line);
		};
	}
} catch (e) {}
"""
_UNAVAILABLE_STYLE = """
.melliflous-role-note { margin: 16px 0; color: #1c1917; }
@media (max-width: 767.98px) {
	.melliflous-role-note { padding-bottom: var(--hisab-burger-clearance, 72px); }
}
"""


def unavailable_distributor_page(name, can_open):
	"""Quiet stub for distributor-360, or None so the normal loader runs.

	Other pages, and a person who may open Distributor 360, are None.
	The stub has the message only. It has no distributor data.
	"""
	if clean(name) != DISTRIBUTOR_PAGE or can_open:
		return None
	return {
		"doctype": "Page",
		"name": DISTRIBUTOR_PAGE,
		"page_name": DISTRIBUTOR_PAGE,
		"title": "Distributor 360",
		"module": "Melliflous Branding",
		"content": _UNAVAILABLE_HTML,
		"script": _UNAVAILABLE_SCRIPT,
		"style": _UNAVAILABLE_STYLE,
	}


@_desk_method
def getpage(name: str):
	"""Replacement for frappe.desk.desk_page.getpage.

	distributor-360 without a page role is a stub page, not a 403.
	Every other page still uses load_page, which raises PermissionError.
	"""
	import frappe

	stub = unavailable_distributor_page(name, _request_can_open(name))
	if stub is not None:
		_quiet_denied()
		_append_doc(stub)
		return
	_append_doc(load_page(name))


def _request_can_open(name) -> bool:
	import frappe

	try:
		return bool(user_can_open_page(getattr(getattr(frappe, "session", None), "user", None), name))
	except Exception:
		return False


def _quiet_denied() -> None:
	"""Drop a permission message so the stub response is HTTP 200 with no dialog."""
	import frappe

	clearer = getattr(frappe, "clear_messages", None)
	if clearer:
		try:
			clearer()
		except Exception:
			pass
	local = getattr(frappe, "local", None)
	if local is not None and hasattr(local, "message_log"):
		local.message_log = []
	response = getattr(frappe, "response", None)
	if response is None:
		return
	for key in ("403", "exc", "exc_type", "_server_messages"):
		try:
			response.pop(key, None)
		except Exception:
			try:
				del response[key]
			except Exception:
				pass


def _append_doc(doc) -> None:
	import frappe

	docs = getattr(frappe.response, "docs", None)
	if not docs:
		frappe.response.docs = []
		docs = frappe.response.docs
	docs.append(doc)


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


def bundled_page_catalog() -> list:
	"""(page name, roles) from the app's Page JSON. No database."""
	found = []
	for path in sorted(_PAGE_ROOT.glob("*/*.json")):
		payload = json.loads(path.read_text(encoding="utf-8"))
		if payload.get("doctype") != "Page":
			continue
		name = clean(payload.get("name"))
		if not name:
			continue
		roles = [clean(row.get("role")) for row in payload.get("roles") or [] if clean(row.get("role"))]
		found.append((name, roles))
	return found


def pages_for_boot(user, roles, catalog):
	"""Page names for boot, or None when the client must not hide links.

	None leaves the boot key unset (fail open). An empty list is a real denial.
	A failed or empty catalog must not come back empty for Sales, Van, or Owner.
	roles is None when the role list itself could not be read.
	"""
	if roles is None:
		return None
	if not catalog:
		if keeps_distributor_when_boot_fails(user, roles):
			return None
		return []
	names = []
	seen = set()
	for name, page_roles in _with_guarded_pages(catalog):
		text = clean(name)
		if not text or text in seen:
			continue
		if page_is_open(roles, page_roles):
			seen.add(text)
			names.append(text)
	if not names and keeps_distributor_when_boot_fails(user, roles):
		return None
	return names


def keeps_distributor_when_boot_fails(user, roles) -> bool:
	"""True for someone who already holds a Distributor 360 or Vans 360 role, or is Owner."""
	from melliflous_branding.card_access import is_owner

	held = roles or []
	if is_owner(user, user, held):
		return True
	for folder, _page in _GUARDED_PAGES:
		if page_is_open(held, _json_roles(folder)):
			return True
	return False


def attach_open_pages(bootinfo) -> None:
	"""Put melliflous_open_pages on boot. Leave it unset when the list must not hide links."""
	import frappe

	user = getattr(getattr(frappe, "session", None), "user", None)
	try:
		decided = pages_for_boot(user, _session_roles(user), _catalog_for_boot())
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not list the pages this user may open")
		return
	if decided is None:
		return
	bootinfo.melliflous_open_pages = decided


def _session_roles(user):
	import frappe

	if not user or user == "Guest":
		return []
	try:
		return list(frappe.get_roles(user) or [])
	except Exception:
		return None


def _catalog_for_boot():
	try:
		catalog = _live_page_catalog()
	except Exception:
		catalog = None
	if catalog:
		return catalog
	try:
		return bundled_page_catalog()
	except Exception:
		return None


def _live_page_catalog():
	import frappe
	from melliflous_branding.hisab_nav import PAGES

	if not getattr(frappe, "db", None) or not frappe.db.table_exists("Has Role"):
		return None
	bundled = {name: page_roles for name, page_roles in bundled_page_catalog()}
	rows = []
	for name in PAGES:
		roles = []
		try:
			if frappe.db.exists("Page", name):
				roles = roles_for_page(name)
		except Exception:
			return None
		if not roles and name in bundled:
			roles = list(bundled[name])
		rows.append((name, roles))
	return rows


def _with_guarded_pages(catalog):
	rows = list(catalog)
	have = {clean(name) for name, _page_roles in rows}
	for folder, page in _GUARDED_PAGES:
		if page in have:
			continue
		try:
			rows.append((page, _json_roles(folder)))
		except Exception:
			continue
	return rows


def _json_roles(folder: str) -> list:
	cached = _JSON_ROLES.get(folder)
	if cached is not None:
		return cached
	path = _PAGE_ROOT / folder / f"{folder}.json"
	payload = json.loads(path.read_text(encoding="utf-8"))
	roles = [clean(row.get("role")) for row in payload.get("roles") or [] if clean(row.get("role"))]
	_JSON_ROLES[folder] = roles
	return roles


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
