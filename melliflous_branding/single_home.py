# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One desk home. The standard Home workspace is hidden, not deleted.

Command Home is a Page, so User.default_workspace cannot point at it. A pin
of the standard Home workspace is cleared. /desk and /desk/home then open
through the desk script, which sends them to /desk/command-home. The Home
row stays in the database so Frappe boot can still find it.
"""

from __future__ import annotations

HOME_WORKSPACE = "Home"
COMMAND_HOME = "command-home"


def _parts(path: str) -> list[str]:
	clean = str(path or "").split("?")[0].split("#")[0]
	if len(clean) > 1:
		clean = clean.rstrip("/")
	return [part for part in clean.split("/") if part]


def _route_parts(route) -> list[str]:
	return [str(part or "").strip() for part in (route or [])]


def _is_command_home(path: str, route) -> bool:
	blob = " ".join([str(path or ""), *_route_parts(route)]).casefold()
	return COMMAND_HOME in blob


def _workspace_home(path: str, route) -> bool:
	folded = [part.casefold() for part in _route_parts(route)]
	if folded and folded[0] in {"form", "list", "query-report", "tree", "report"}:
		return False
	parts = _parts(path)
	if parts and parts[0] in {"desk", "app"} and len(parts) == 2 and parts[1].casefold() == "home":
		return True
	if (
		len(parts) == 3
		and parts[0] in {"desk", "app"}
		and parts[2].casefold() == "home"
		and parts[1].casefold() not in {"form", "list", "query-report", "command-home"}
	):
		return True
	if not folded:
		return False
	if folded[0] == "home":
		return True
	return folded[0] == "workspaces" and "private" not in folded and folded[-1] == "home"


def _desktop_home(path: str, route) -> bool:
	parts = _parts(path)
	folded = [part.casefold() for part in _route_parts(route)]
	named = [part for part in folded if part]
	if named and named[0] not in {"desktop", "desk"}:
		return False
	if named and named[0] in {"desktop", "desk"}:
		return True
	if not named and (not parts or (len(parts) == 1 and parts[0] in {"desk", "app"})):
		return True
	return False


def standard_home_kind(path="", route=None) -> str:
	"""'workspace' for /desk/home and /app/home, 'desktop' for /desk and /app.

	Empty when the route is Command Home or any other desk page. Private
	workspaces named Home are left alone.
	"""
	if _is_command_home(path, route):
		return ""
	if _workspace_home(path, route):
		return "workspace"
	if _desktop_home(path, route):
		return "desktop"
	return ""


def is_standard_home(path="", route=None) -> bool:
	return bool(standard_home_kind(path, route))


def hide_home_workspace(rows) -> list[dict]:
	"""Hide the standard Home workspace. Every other row stays as it is."""
	updates = []
	seen = set()
	for row in rows or []:
		name = str((row or {}).get("name") or "").strip()
		if name != HOME_WORKSPACE or name in seen:
			continue
		seen.add(name)
		if str((row or {}).get("is_hidden") or "").strip() in {"1", "True", "true"}:
			continue
		updates.append({"name": name, "is_hidden": 1})
	return updates


def home_default_updates(users) -> list[dict]:
	"""Unpin users whose default workspace is the standard Home workspace."""
	updates = []
	seen = set()
	for row in users or []:
		name = str((row or {}).get("name") or "").strip()
		current = str((row or {}).get("default_workspace") or "").strip()
		if not name or name in seen or current != HOME_WORKSPACE:
			continue
		seen.add(name)
		updates.append({"name": name, "default_workspace": ""})
	return updates


def ensure_single_home() -> dict:
	"""Apply the hide and the default-workspace unpin. Safe to run more than once."""
	import frappe

	hidden = []
	defaults = []
	if frappe.db.table_exists("Workspace") and frappe.db.has_column("Workspace", "is_hidden"):
		rows = frappe.get_all("Workspace", filters={"name": HOME_WORKSPACE}, fields=["name", "label", "is_hidden"])
		hidden = hide_home_workspace(rows)
		for row in hidden:
			frappe.db.set_value("Workspace", row["name"], "is_hidden", 1, update_modified=False)
	if frappe.db.table_exists("User") and frappe.db.has_column("User", "default_workspace"):
		users = frappe.get_all(
			"User",
			filters={"default_workspace": HOME_WORKSPACE},
			fields=["name", "default_workspace"],
		)
		defaults = home_default_updates(users)
		for row in defaults:
			frappe.db.set_value("User", row["name"], "default_workspace", "", update_modified=False)
	if hidden or defaults:
		frappe.clear_cache()
	return {
		"hidden": [row["name"] for row in hidden],
		"defaults": [row["name"] for row in defaults],
	}
