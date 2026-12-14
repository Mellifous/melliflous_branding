# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Apply the Hisab-only desk. Safe to run on every migrate."""

from __future__ import annotations

from melliflous_branding.hisab_only_desk import plan_hide_standard_workspaces, visible_apps


def ensure_hisab_only_desk() -> dict:
	"""Hide standard workspaces again. ERPNext updates that unhide them are undone."""
	import frappe

	hidden = []
	if frappe.db.table_exists("Workspace") and frappe.db.has_column("Workspace", "is_hidden"):
		fields = ["name", "label", "is_hidden"]
		if frappe.db.has_column("Workspace", "module"):
			fields.append("module")
		rows = frappe.get_all("Workspace", fields=fields, limit=0)
		hidden = plan_hide_standard_workspaces(rows)
		for row in hidden:
			frappe.db.set_value("Workspace", row["name"], "is_hidden", 1, update_modified=False)
	if frappe.db.table_exists("User") and frappe.db.has_column("User", "default_workspace"):
		users = frappe.get_all("User", fields=["name", "default_workspace"], limit=0)
		for user in users:
			current = str(user.get("default_workspace") or "").strip()
			if not current:
				continue
			if current in {row["name"] for row in hidden} or _standard_name(current):
				frappe.db.set_value("User", user.name, "default_workspace", "", update_modified=False)
	if hidden:
		frappe.clear_cache()
	return {"hidden": [row["name"] for row in hidden]}


def _standard_name(name) -> bool:
	from melliflous_branding.hisab_only_desk import workspace_is_standard

	return workspace_is_standard({"name": name, "label": name})


def apply_hisab_boot(bootinfo) -> None:
	"""Landing is Hisab 360. The apps grid keeps our cards. Admins get the escape flag."""
	import frappe

	user = getattr(frappe.session, "user", None) or ""
	try:
		roles = set(frappe.get_roles(user) or [])
	except Exception:
		roles = set()
	escape = user == "Administrator" or "System Manager" in roles
	branding = getattr(bootinfo, "melliflous_branding", None) or {}
	if not isinstance(branding, dict):
		branding = {}
	branding["desk_escape"] = escape
	branding["home_page"] = "command-home"
	bootinfo.melliflous_branding = branding
	try:
		bootinfo.home_page = "command-home"
	except Exception:
		pass
	bootinfo.app_data = visible_apps(getattr(bootinfo, "app_data", None))
