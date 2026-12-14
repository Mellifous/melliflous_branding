# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The desk opens on app cards. Hisab 360 is one card, not the landing itself.

No Frappe import. Opening /desk or /app stays on this grid. The old Home
workspace, the one with the profit chart, stays hidden so it is not a second home.
The page route stays /desk/command-home. Only the visible label is Hisab 360.
"""

from __future__ import annotations

from melliflous_branding.desk import is_legacy_home_icon


def fold(value) -> str:
	return " ".join(str(value or "").split()).casefold()


# Visible name on the desk. The Page document and the URL stay command-home.
HISAB_TITLE = "Hisab 360"
HISAB_ROUTE = "/desk/command-home"
HISAB_APP = "hisab_360"
HISAB_LOGO = "/assets/melliflous_branding/images/melliflous_icon_512.png"
HISAB_SEQUENCE = 12

# Page cards first, then the core ERPNext workspaces. Each route is what a click
# opens on a phone and on a wide desk.
LANDING_CARDS: tuple[dict, ...] = (
	{"label": HISAB_TITLE, "route": "command-home", "link_type": "Page", "link_to": "command-home", "icon": "home"},
	{"label": "Parties & Khata", "route": "parties-khata", "link_type": "Page", "link_to": "parties-khata", "icon": "users"},
	{"label": "Distributor 360", "route": "distributor-360", "link_type": "Page", "link_to": "distributor-360", "icon": "organization"},
	{"label": "Vans 360", "route": "vans-360", "link_type": "Page", "link_to": "vans-360", "icon": "truck"},
	{"label": "Cash & Bank", "route": "cash-bank", "link_type": "Page", "link_to": "cash-bank", "icon": "accounting"},
	{"label": "Smart Reports", "route": "smart-reports", "link_type": "Page", "link_to": "smart-reports", "icon": "report"},
	{"label": "Bill Scanner", "route": "bill-scanner", "link_type": "Page", "link_to": "bill-scanner", "icon": "scan"},
	{"label": "Access", "route": "access", "link_type": "Page", "link_to": "access", "icon": "shield"},
	{"label": "Selling", "route": "selling", "link_type": "Workspace", "link_to": "Selling", "icon": "selling", "visible": False},
	{"label": "Buying", "route": "buying", "link_type": "Workspace", "link_to": "Buying", "icon": "buying", "visible": False},
	{"label": "Stock", "route": "stock", "link_type": "Workspace", "link_to": "Stock", "icon": "stock", "visible": False},
	{"label": "Accounting", "route": "accounting", "link_type": "Workspace", "link_to": "Accounting", "icon": "accounting", "visible": False},
)

# Full page loads of these addresses land on /desk, which draws the card grid.
LANDING_REDIRECTS: tuple[dict, ...] = (
	{"source": "/app", "target": "/desk/command-home"},
	{"source": "/app/home", "target": "/desk/command-home"},
	{"source": "/desk/home", "target": "/desk/command-home"},
	{"source": "/desk", "target": "/desk/command-home"},
)


def card_by_label(label) -> dict | None:
	wanted = fold(label)
	# The card used to be saved as Command Home. Clicks on that label still open it.
	if wanted == "command home":
		wanted = fold(HISAB_TITLE)
	for card in LANDING_CARDS:
		if fold(card["label"]) == wanted:
			return card
	if wanted == "accounts":
		return card_by_label("Accounting")
	return None


def hisab_360_boot_app() -> dict:
	"""One apps-screen row. /desk reads boot.app_data, not Desktop Icon."""
	return {
		"on_apps_screen": True,
		"sequence_id": HISAB_SEQUENCE,
		"app_name": HISAB_APP,
		"app_title": HISAB_TITLE,
		"app_route": HISAB_ROUTE,
		"desk_route": "",
		"app_logo_url": HISAB_LOGO,
		"dock": [],
	}


def _is_hisab_row(row) -> bool:
	if not isinstance(row, dict):
		return False
	title = fold(row.get("app_title") or row.get("title"))
	route = str(row.get("app_route") or row.get("route") or "").rstrip("/")
	return row.get("app_name") == HISAB_APP or title in {"hisab 360", "command home"} or route in {
		HISAB_ROUTE,
		"/app/command-home",
	}


def place_hisab_360_app(app_data) -> list:
	"""Hisab 360 on the apps grid, directly before Distributor 360.

	The live /desk grid is this list. ensure_landing_cards writes a Desktop Icon,
	and that row never reaches the grid: an Apps desktop does not read Desktop
	Icon, and a Link icon with no workspace sidebar is dropped. parent_icon stays
	empty so the card is not filed under a folder the grid then hides. Simple
	mode and Full desk both keep the row; this function does not look at the switch.
	Calling it again does not add a second copy. The route stays /desk/command-home.
	"""
	rest = [row for row in (app_data or []) if not _is_hisab_row(row)]
	tile = hisab_360_boot_app()
	for index, row in enumerate(rest):
		if isinstance(row, dict) and fold(row.get("app_title") or row.get("title")) == "distributor 360":
			return rest[:index] + [tile] + rest[index:]
	return [tile, *rest]


def legacy_home_icon_plan(labels) -> dict:
	"""Rename a saved Command Home icon to Hisab 360, or hide it when both exist."""
	folded = {fold(label) for label in labels or []}
	if "command home" not in folded:
		return {"action": ""}
	if "hisab 360" in folded:
		return {"action": "hide"}
	return {"action": "rename", "to": HISAB_TITLE}


def is_legacy_home_workspace(row) -> bool:
	if not isinstance(row, dict):
		return False
	name = fold(row.get("name"))
	label = fold(row.get("label"))
	if name == "command home" or label == "command home":
		return False
	return name == "home" or label == "home"


def legacy_home_updates(rows) -> list:
	"""Always hide the old Home workspace. This is not undone when simple mode is off."""
	updates = []
	for row in rows or []:
		if not is_legacy_home_workspace(row):
			continue
		name = str(row.get("name") or "")
		if not name:
			continue
		if int(row.get("is_hidden") or 0) != 1:
			updates.append({"name": name, "is_hidden": 1})
	return updates


def landing_routes() -> list:
	return [card["route"] for card in LANDING_CARDS]


def icon_click_route(icon) -> str:
	"""Where a card click goes. A saved link wins, then the label's card."""
	if not isinstance(icon, dict):
		return ""
	link = fold(icon.get("link") or "")
	if link and link not in {"home", "workspaces/home"}:
		return str(icon.get("link")).strip()
	card = card_by_label(icon.get("label"))
	if card:
		return card["route"]
	link_to = fold(icon.get("link_to"))
	if link_to and link_to != "home":
		return link_to.replace(" ", "-")
	return ""
