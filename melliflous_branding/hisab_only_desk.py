# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hide the standard ERP workspaces. Hisab 360 and our pages stay.

Nothing here deletes a workspace. A hidden row can be opened by a System
Manager with ?show_desk=1 on the workspace URL.
"""

from __future__ import annotations

OUR_MODULE = "melliflous branding"

# Pages and workspaces this app already gives AJ. The desk keeps these.
OUR_LABELS = frozenset(
	{
		"hisab 360",
		"command home",
		"parties & khata",
		"parties and khata",
		"distributor 360",
		"vans 360",
		"cash & bank",
		"cash and bank",
		"smart reports",
		"bill scanner",
		"access",
		"erp access",
		"recipes",
		"team",
		"team files",
		"check in",
		"my desk",
		"my tasks",
	}
)

OUR_PAGES = frozenset(
	{
		"command-home",
		"launcher",
		"parties-khata",
		"distributor-360",
		"vans-360",
		"cash-bank",
		"smart-reports",
		"bill-scanner",
		"access",
		"recipes",
		"convert-stock",
		"team",
		"team-files",
		"check-in",
		"my-desk",
		"my-tasks",
		"give-task",
		"employee-activity",
		"add-team-member",
		"bulk-invoice",
		"quick-invoice",
		"quick-lead",
		"van",
		"hsn-audit",
		"company-access",
	}
)

# Standard workspace names and the slug Frappe uses in /desk/<slug>.
STANDARD_WORKSPACES = frozenset(
	{
		"accounting",
		"selling",
		"buying",
		"stock",
		"manufacturing",
		"projects",
		"quality",
		"quality management",
		"support",
		"crm",
		"assets",
		"hr",
		"payroll",
		"website",
		"tools",
		"build",
		"integrations",
		"settings",
		"users",
		"home",
		"erpnext settings",
		"frappe hr",
		"hrms",
		"loans",
		"loan management",
		"subcontracting",
		"telephony",
		"edi",
		"india compliance",
		"gst india",
	}
)

DOC_ROOTS = frozenset({"form", "list", "query-report", "tree", "report", "print", "printview"})

OUR_APP_TITLES = frozenset({"hisab 360", "command home", "distributor 360", "vans 360"})

VISIBLE_CARDS = (
	"Hisab 360 (/desk/command-home)",
	"Parties & Khata (/desk/parties-khata)",
	"Distributor 360 (/desk/distributor-360)",
	"Vans 360 (/desk/vans-360)",
	"Cash & Bank (/desk/cash-bank)",
	"Smart Reports (/desk/smart-reports)",
	"Bill Scanner (/desk/bill-scanner)",
	"Access (/desk/access)",
	"Recipes workspace",
)


def _fold(value) -> str:
	return " ".join(str(value or "").split()).casefold()


def _slug(value) -> str:
	return _fold(value).replace(" ", "-").replace("&", "")


def workspace_is_ours(row) -> bool:
	row = row or {}
	module = _fold(row.get("module")).replace("_", " ")
	if module == OUR_MODULE:
		return True
	if _fold(row.get("label")) in OUR_LABELS or _fold(row.get("name")) in OUR_LABELS:
		return True
	return False


def workspace_is_standard(row) -> bool:
	row = row or {}
	if workspace_is_ours(row):
		return False
	name = _fold(row.get("name"))
	label = _fold(row.get("label"))
	for candidate in (name, label):
		if candidate in STANDARD_WORKSPACES:
			return True
		head = candidate.split("-", 1)[0].strip()
		if head in STANDARD_WORKSPACES:
			return True
	app = _fold(row.get("app") or row.get("module"))
	return app in {"erpnext", "frappe", "hrms", "india_compliance", "india compliance"}


def plan_hide_standard_workspaces(rows) -> list[dict]:
	"""Hide standard workspaces that are still visible. Ours stay as they are."""
	updates = []
	seen = set()
	for row in rows or []:
		name = str((row or {}).get("name") or "").strip()
		if not name or name in seen or not workspace_is_standard(row):
			continue
		seen.add(name)
		if str((row or {}).get("is_hidden") or "").strip() in {"1", "True", "true"}:
			continue
		updates.append({"name": name, "is_hidden": 1})
	return updates


def visible_apps(rows) -> list:
	"""Apps grid: Hisab 360, Distributor 360, and Vans 360. Other apps stay installed."""
	kept = []
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		title = _fold(row.get("app_title") or row.get("title"))
		if title in OUR_APP_TITLES:
			kept.append(row)
	return kept


def _parts(path) -> list[str]:
	clean = str(path or "").split("?")[0].split("#")[0]
	if len(clean) > 1:
		clean = clean.rstrip("/")
	return [part for part in clean.split("/") if part]


def redirect_to_hisab(path="", route=None, show_desk=False, is_manager=False) -> bool:
	"""True when this desk URL should open Hisab 360.

	Lists, forms, trees, and query reports stay. ?show_desk=1 skips the
	redirect for a System Manager or Administrator.
	"""
	if show_desk and is_manager:
		return False
	path_parts = [_slug(part) for part in _parts(path)]
	route_parts = [_slug(part) for part in (route or []) if _slug(part)]
	root = route_parts[0] if route_parts else ""
	if root in DOC_ROOTS:
		return False
	if len(path_parts) >= 2 and path_parts[0] in {"desk", "app"} and path_parts[1] in DOC_ROOTS:
		return False
	if root in OUR_PAGES or any(part in OUR_PAGES for part in path_parts):
		return False
	bare_path = not path_parts or (len(path_parts) == 1 and path_parts[0] in {"desk", "app"})
	bare_route = not route_parts or (len(route_parts) == 1 and route_parts[0] in {"desktop", "desk", "app"})
	if bare_path and (not route_parts or bare_route):
		return True
	if route_parts and route_parts[0] in {"desktop", "desk"} and len(route_parts) == 1 and bare_path:
		return True
	slug = ""
	if route_parts and route_parts[0] == "workspaces" and "private" not in route_parts:
		slug = route_parts[-1]
	elif route_parts and route_parts[0] not in DOC_ROOTS:
		slug = route_parts[0]
	elif len(path_parts) >= 2 and path_parts[0] in {"desk", "app"}:
		slug = path_parts[1]
	if slug in {"home"} or slug in {_slug(name) for name in STANDARD_WORKSPACES}:
		return True
	return False
