# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The desk opens on app cards. Command Home is one card, not the landing itself.

No Frappe import. Opening /desk or /app stays on this grid. The old Home
workspace, the one with the profit chart, stays hidden so it is not a second home.
"""

from __future__ import annotations

from melliflous_branding.desk import is_legacy_home_icon


def fold(value) -> str:
	return " ".join(str(value or "").split()).casefold()


# Page cards first, then the core ERPNext workspaces. Each route is what a click
# opens on a phone and on a wide desk.
LANDING_CARDS: tuple[dict, ...] = (
	{"label": "Command Home", "route": "command-home", "link_type": "Page", "link_to": "command-home", "icon": "home"},
	{"label": "Parties & Khata", "route": "parties-khata", "link_type": "Page", "link_to": "parties-khata", "icon": "users"},
	{"label": "Distributor 360", "route": "distributor-360", "link_type": "Page", "link_to": "distributor-360", "icon": "organization"},
	{"label": "Vans 360", "route": "vans-360", "link_type": "Page", "link_to": "vans-360", "icon": "truck"},
	{"label": "Cash & Bank", "route": "cash-bank", "link_type": "Page", "link_to": "cash-bank", "icon": "accounting"},
	{"label": "Smart Reports", "route": "smart-reports", "link_type": "Page", "link_to": "smart-reports", "icon": "report"},
	{"label": "Bill Scanner", "route": "bill-scanner", "link_type": "Page", "link_to": "bill-scanner", "icon": "scan"},
	{"label": "Selling", "route": "selling", "link_type": "Workspace", "link_to": "Selling", "icon": "selling"},
	{"label": "Buying", "route": "buying", "link_type": "Workspace", "link_to": "Buying", "icon": "buying"},
	{"label": "Stock", "route": "stock", "link_type": "Workspace", "link_to": "Stock", "icon": "stock"},
	{"label": "Accounting", "route": "accounting", "link_type": "Workspace", "link_to": "Accounting", "icon": "accounting"},
)

# Full page loads of these addresses land on /desk, which draws the card grid.
LANDING_REDIRECTS: tuple[dict, ...] = (
	{"source": "/app", "target": "/desk"},
	{"source": "/app/home", "target": "/desk"},
	{"source": "/desk/home", "target": "/desk"},
)


def card_by_label(label) -> dict | None:
	wanted = fold(label)
	for card in LANDING_CARDS:
		if fold(card["label"]) == wanted:
			return card
	if wanted == "accounts":
		return card_by_label("Accounting")
	return None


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
