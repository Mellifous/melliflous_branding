# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Who may open a home card, and at which level.

No Frappe import. Owners (Administrator, System Manager, and AJ) always pass.
A listed person uses their own level. Everyone else uses their tier.
"""

from __future__ import annotations

from urllib.parse import unquote

OWNER_EMAIL = "akash@skgourmetspices.com"
TIERS = ("Owner", "Manager", "Employee")
LEVELS = ("View", "Create & Edit", "Full")
MANAGER_ROLE = "Team Manager"
SYNC_ROLE = MANAGER_ROLE

# The seven cards on the home when the invoice switch is off, plus New Invoice,
# which is the same row of cards when that switch is on.
CARDS = (
	{
		"key": "quotation",
		"label": "New Quotation",
		"doctypes": ("Quotation",),
		"paths": ("/desk/quotation",),
		"methods": (),
	},
	{
		"key": "payment",
		"label": "Payment Received",
		"doctypes": ("Payment Entry",),
		"paths": ("/desk/payment-entry",),
		"methods": ("melliflous_branding.payment_records.",),
	},
	{
		"key": "sales_order",
		"label": "New Sales Order",
		"doctypes": ("Sales Order",),
		"paths": ("/desk/sales-order",),
		"methods": (),
	},
	{
		"key": "stock",
		"label": "Stock Balance",
		"doctypes": (),
		"paths": ("/desk/query-report/stock balance", "/desk/query-report/stock%20balance"),
		"methods": (),
	},
	{
		"key": "distributor",
		"label": "Distributor 360",
		"doctypes": (
			"Distributor Profile",
			"Distributor Visit",
			"Distributor Stock Statement",
			"Distributor Complaint",
			"Distributor Benefit",
		),
		"paths": ("/desk/distributor-360",),
		"methods": (
			"melliflous_branding.distributor_records.",
			"melliflous_branding.pipeline_records.",
		),
	},
	{
		"key": "vans",
		"label": "Vans 360",
		"doctypes": ("Van", "Van Daily Report", "Cash Transfer", "Van Beat"),
		"paths": ("/desk/vans-360", "/desk/van"),
		"methods": ("melliflous_branding.van_records.",),
	},
	{
		"key": "attendance",
		"label": "Attendance",
		"doctypes": ("Daily Task Report", "Place Pin", "Checkin Request", "Employee Checkin", "Work Location"),
		"paths": ("/desk/team", "/desk/check-in", "/desk/employee-activity"),
		"methods": (
			"melliflous_branding.team_records.",
			"melliflous_branding.team.",
			"melliflous_branding.activity_records.",
		),
	},
	{
		"key": "my_desk",
		"label": "My Desk",
		"doctypes": ("Desk Note", "Meeting Minutes"),
		"paths": ("/desk/my-desk",),
		"methods": ("melliflous_branding.desk_home_records.",),
	},
	{
		"key": "invoice",
		"label": "New Invoice",
		"doctypes": ("Sales Invoice",),
		"paths": ("/desk/bulk-invoice", "/desk/quick-invoice", "/desk/sales-invoice"),
		"methods": ("melliflous_branding.bulk_invoice_records.", "melliflous_branding.invoice_records."),
	},
	# Launcher cards. No doctypes, so Team Manager DocPerm is not touched.
	{
		"key": "hisaab",
		"label": "Hisaab 360",
		"doctypes": (),
		"paths": (),
		"methods": (),
	},
	{
		"key": "sell",
		"label": "Sell",
		"doctypes": (),
		"paths": (),
		"methods": (),
	},
	{
		"key": "purchases",
		"label": "Purchases",
		"doctypes": (),
		"paths": (),
		"methods": (),
	},
	{
		"key": "reports",
		"label": "Reports",
		"doctypes": (),
		"paths": (),
		"methods": (),
	},
)

CARD_KEYS = tuple(card["key"] for card in CARDS)
PTYPE_LEVEL = {
	"read": "View",
	"select": "View",
	"print": "View",
	"report": "View",
	"export": "View",
	"email": "View",
	"share": "View",
	"write": "Create & Edit",
	"create": "Create & Edit",
	"submit": "Create & Edit",
	"import": "Create & Edit",
	"delete": "Full",
	"cancel": "Full",
	"amend": "Full",
}


def clean(value) -> str:
	return " ".join(str(value or "").split())


def perm_key(row) -> tuple:
	"""Role, level, and if-owner. Those three identify one permission row."""
	data = row if isinstance(row, dict) else {}
	role = clean(data.get("role") if isinstance(row, dict) else getattr(row, "role", ""))
	level = data.get("permlevel") if isinstance(row, dict) else getattr(row, "permlevel", 0)
	owner = data.get("if_owner") if isinstance(row, dict) else getattr(row, "if_owner", 0)
	try:
		level = int(level or 0)
	except (TypeError, ValueError):
		level = 0
	try:
		owner = int(owner or 0)
	except (TypeError, ValueError):
		owner = 0
	return role, level, owner


def missing_standard_perms(standard_rows, custom_rows) -> list:
	"""DocPerm rows still missing from Custom DocPerm.

	Frappe drops every DocPerm on a DocType as soon as one Custom DocPerm
	exists. The DocType's own roles have to be copied before Team Manager is added.
	"""
	have = {perm_key(row) for row in custom_rows or []}
	missing = []
	for row in standard_rows or []:
		key = perm_key(row)
		if not key[0] or key in have:
			continue
		have.add(key)
		missing.append(row)
	return missing


def seed_rules() -> dict:
	"""Every tier can do everything. Migrate must not take a card away."""
	return {card["key"]: {tier: "Full" for tier in TIERS} for card in CARDS}


def tier_of(user, email, roles) -> str:
	"""One tier. Owner wins over Manager. Anyone else is an Employee."""
	name = clean(user)
	if not name or name == "Guest":
		return "Employee"
	if name == "Administrator":
		return "Owner"
	held = {clean(role) for role in roles or []}
	if "System Manager" in held:
		return "Owner"
	blob = f"{name} {clean(email)}".casefold()
	if OWNER_EMAIL.casefold() in blob:
		return "Owner"
	if MANAGER_ROLE in held:
		return "Manager"
	return "Employee"


def is_owner(user, email, roles) -> bool:
	return tier_of(user, email, roles) == "Owner"


def normalize_level(value) -> str:
	text = clean(value).casefold()
	for level in LEVELS:
		if text == level.casefold():
			return level
	return ""


def level_covers(held, needed) -> bool:
	held = normalize_level(held)
	needed = normalize_level(needed)
	if not held or not needed:
		return False
	return LEVELS.index(held) >= LEVELS.index(needed)


def ptype_level(ptype) -> str:
	return PTYPE_LEVEL.get(clean(ptype).casefold(), "Full")


def held_level(card, user, email, roles, rules, people) -> str:
	"""The level this person has on the card, or nothing."""
	key = clean(card)
	if key not in CARD_KEYS:
		return ""
	if is_owner(user, email, roles):
		return "Full"
	# Create & Edit, not Full: no delete or cancel. A person row cannot turn this off.
	if key in {"distributor", "vans"} and "Distributor & Van Manager" in {clean(role) for role in roles or []}:
		return "Create & Edit"
	personal = _person_level(key, user, people)
	if personal is not None:
		return personal
	tier = tier_of(user, email, roles)
	# The Owner column cannot be turned off. A real owner already returned above.
	if tier == "Owner":
		return "Full"
	return normalize_level((rules or {}).get(key, {}).get(tier))


def can_access(card, level, user, email="", roles=None, rules=None, people=None) -> bool:
	"""True when this user may do this much on the card.

	`rules` maps a card to {tier: level}. `people` maps a card to {user: level}.
	Missing rules mean the seeded Full matrix, so a site that has not migrated
	does not hide cards.
	"""
	if rules is None:
		rules = seed_rules()
	return level_covers(held_level(card, user, email, roles, rules, people or {}), level)


def role_rights(level) -> dict | None:
	"""DocPerm bits for a tier. None means the card is closed to that tier."""
	level = normalize_level(level)
	if not level:
		return None
	base = {"read": 1, "report": 1, "export": 1, "print": 1, "email": 1, "share": 1}
	if level == "View":
		base.update({"write": 0, "create": 0, "submit": 0, "delete": 0, "cancel": 0, "amend": 0})
		return base
	base.update({"write": 1, "create": 1, "submit": 1, "import": 1})
	if level == "Full":
		base.update({"delete": 1, "cancel": 1, "amend": 1})
	else:
		base.update({"delete": 0, "cancel": 0, "amend": 0})
	return base


def card_for_doctype(doctype) -> str:
	name = clean(doctype)
	for card in CARDS:
		if name in card["doctypes"]:
			return card["key"]
	return ""


def match_request(path, cmd="", form=None) -> tuple[str, str] | None:
	"""The card and level a desk URL or whitelisted method needs, if it is one of ours."""
	text = unquote(path or "").split("?", 1)[0].rstrip("/").casefold()
	for card in CARDS:
		for prefix in card["paths"]:
			needle = prefix.casefold()
			if text == needle or text.startswith(needle + "/"):
				return card["key"], "View"
	method = clean(cmd)
	if "/api/method/" in text and not method:
		method = text.split("/api/method/", 1)[1]
	if method == "frappe.desk.query_report.run":
		report = clean((form or {}).get("report_name"))
		if report.casefold() == "stock balance":
			return "stock", "View"
	if not method:
		return None
	for card in CARDS:
		for prefix in card["methods"]:
			if method == prefix or method.startswith(prefix):
				return card["key"], _method_level(method)
	return None


def _method_level(method) -> str:
	name = method.rsplit(".", 1)[-1].casefold()
	if any(word in name for word in ("delete", "cancel", "approve", "reject")):
		return "Full"
	if any(word in name for word in ("save", "create", "punch", "submit", "insert", "make", "set_", "assign", "complete", "add_")):
		return "Create & Edit"
	return "View"


def _person_level(card, user, people):
	grants = (people or {}).get(card) or {}
	name = clean(user)
	if not name:
		return None
	if name in grants:
		return normalize_level(grants[name])
	folded = name.casefold()
	for key, level in grants.items():
		if clean(key).casefold() == folded:
			return normalize_level(level)
	return None
