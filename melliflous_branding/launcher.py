# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""The card screen after login. No document is saved here.

A card is shown only when ERP Access gives the user that key.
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
	{"key": "access", "label": "ERP Access", "open": ("doc", "access", ""), "owner": True},
)


def visible_launcher_cards(held, is_owner=False) -> list:
	"""Keys the user may see. A missing card map shows only Attendance."""
	if not isinstance(held, dict):
		return ["attendance"]
	shown = []
	for card in LAUNCHER_CARDS:
		if card.get("owner"):
			if is_owner:
				shown.append(card["key"])
			continue
		if card["key"] in held:
			shown.append(card["key"])
	return shown
