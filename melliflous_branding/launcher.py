# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The card screen after login. No document is saved here.

A card is shown only when ERP Access gives the user that key.
Team follows sees_team instead, and a missing card map still hides it.
ERP Access itself is Owner only. Cards do not carry numbers.
"""

from __future__ import annotations

# how, target, extra. "doc" goes through open_plan. "new" is a fast bill.
LAUNCHER_CARDS = (
	{"key": "hisaab", "label": "Hisaab 360", "open": ("doc", "command-home", "")},
	{"key": "distributor", "label": "Distributor 360", "open": ("doc", "distributor-360", "")},
	{"key": "vans", "label": "Vans 360", "open": ("doc", "vans-360", "")},
	{"key": "payment", "label": "Payments", "open": ("pay", "in", "")},
	{"key": "sell", "label": "Sell", "open": ("new", "Sales Invoice", {"melliflous_fast": 1})},
	{"key": "purchases", "label": "Purchases", "open": ("new", "Purchase Invoice", {"melliflous_fast": 1})},
	{"key": "stock", "label": "Stock", "open": ("doc", "smart-reports", "stock")},
	{"key": "reports", "label": "Reports", "open": ("doc", "smart-reports", "")},
	{"key": "attendance", "label": "Attendance", "open": ("doc", "check-in", "")},
	{"key": "team", "label": "Team", "open": ("doc", "team", ""), "team": True},
	{"key": "access", "label": "ERP Access", "open": ("doc", "access", ""), "owner": True},
)


# Cards whose target page must also be on the boot list. Vans is not gated here.
_GATED_PAGE = {"distributor": "distributor-360"}


def visible_launcher_cards(held, is_owner=False, open_pages=None, sees_team=False) -> list:
	"""Keys the user may see. A missing card map shows only Attendance.

	open_pages is the boot list. None means it was not built, so Distributor 360
	stays. A list that does not include distributor-360 drops that card.
	Team follows sees_team, not the card map. A missing card map still hides it.
	"""
	if not isinstance(held, dict):
		return ["attendance"]
	allowed = None if open_pages is None else {_page_name(name) for name in open_pages}
	shown = []
	for card in LAUNCHER_CARDS:
		if card.get("owner"):
			if is_owner:
				shown.append(card["key"])
			continue
		if card.get("team"):
			if sees_team:
				shown.append(card["key"])
			continue
		if card["key"] not in held:
			continue
		if not _launcher_page_open(card["key"], allowed):
			continue
		shown.append(card["key"])
	return shown


def _launcher_page_open(key, allowed) -> bool:
	page = _GATED_PAGE.get(key)
	if not page or allowed is None:
		return True
	return page in allowed


def _page_name(name) -> str:
	return " ".join(str(name or "").split())
