# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Access bundles. No Frappe import.

A bundle sets the home-card levels and the roles this screen is allowed to
add or remove. System Manager is never one of those roles. Owner is not a
bundle that can be saved onto someone else.
"""

from __future__ import annotations

from melliflous_branding.card_access import CARD_KEYS, clean, level_covers, normalize_level

BUNDLES = ("Field staff", "Office/Backend", "Accountant", "Sales Manager")
DEFAULT_BUNDLE = "Field staff"
OWNER_BUNDLE = "Owner"
EDIT = "Create & Edit"
SCOPES = ("All in companies", "Specific")
DEFAULT_SCOPE = "All in companies"
MANAGED_ROLES = (
	"Sales User",
	"Sales Manager",
	"Distributor Editor",
	"Van Editor",
	"Van Reader",
	"Van Manager",
	"Accounts User",
	"Accounts Manager",
	"Stock User",
)


class BundleError(ValueError):
	pass


def clean_bundle(value) -> str:
	text = clean(value).casefold()
	for name in BUNDLES:
		if text == name.casefold():
			return name
	if text == OWNER_BUNDLE.casefold():
		return OWNER_BUNDLE
	return ""


def clean_scope(value) -> str:
	text = clean(value).casefold()
	for name in SCOPES:
		if text == name.casefold():
			return name
	return DEFAULT_SCOPE


def sales_level_for(bundle, sales_level) -> str:
	"""Only a Sales Manager bundle can be Full. Everyone else is Create & Edit."""
	if clean_bundle(bundle) != "Sales Manager":
		return EDIT
	level = normalize_level(sales_level)
	if level == "Full":
		return "Full"
	return EDIT


def bundle_roles(bundle, sales_level=EDIT) -> list:
	"""Roles this bundle should hold. System Manager is never included."""
	name = clean_bundle(bundle)
	if name == "Office/Backend":
		return ["Sales Manager", "Distributor Editor", "Van Editor"]
	if name == "Accountant":
		return ["Accounts User", "Accounts Manager", "Sales User", "Stock User"]
	if name == "Sales Manager":
		roles = ["Sales Manager", "Distributor Editor", "Van Editor"]
		if sales_level_for(name, sales_level) == "Full":
			roles.append("Van Manager")
		return roles
	return []


def bundle_card_levels(bundle, sales_level=EDIT) -> dict:
	"""A level for every home card. Blank means the person cannot open it."""
	name = clean_bundle(bundle)
	levels = {key: "" for key in CARD_KEYS}
	if name == "Field staff":
		levels["attendance"] = EDIT
		levels["my_desk"] = EDIT
	elif name == "Office/Backend":
		levels["attendance"] = EDIT
		levels["my_desk"] = EDIT
		levels["distributor"] = EDIT
		levels["vans"] = EDIT
	elif name == "Accountant":
		for key in ("quotation", "sales_order", "invoice", "payment", "stock", "my_desk", "attendance"):
			levels[key] = EDIT
	elif name == "Sales Manager":
		level = sales_level_for(name, sales_level)
		levels["attendance"] = EDIT
		levels["my_desk"] = EDIT
		levels["distributor"] = level
		levels["vans"] = level
	return levels


def role_changes(current, wanted) -> tuple[list, list]:
	"""Managed roles to add and to remove. Any other role, including System Manager, stays."""
	held = {clean(role) for role in current or []}
	need = {clean(role) for role in wanted or []} & set(MANAGED_ROLES)
	managed = set(MANAGED_ROLES)
	add = sorted(need - held)
	remove = sorted((held & managed) - need)
	return add, remove


def company_changes(current, wanted) -> tuple[list, list]:
	held = []
	for name in current or []:
		text = clean(name)
		if text and text not in held:
			held.append(text)
	need = []
	for name in wanted or []:
		text = clean(name)
		if text and text not in need:
			need.append(text)
	held_set = set(held)
	need_set = set(need)
	return [name for name in need if name not in held_set], [name for name in held if name not in need_set]


def distributor_limit(scope, names) -> list | None:
	"""None means every distributor in the ticked companies. A list is only those names."""
	if clean_scope(scope) != "Specific":
		return None
	found = []
	for name in names or []:
		text = clean(name)
		if text and text not in found:
			found.append(text)
	return found


def sees_every_distributor(roles, card_level) -> bool:
	"""Create & Edit or Full on Distributor 360 is not limited to assigned profiles."""
	held = {clean(role) for role in roles or []}
	if "System Manager" in held or "Sales Manager" in held or "Sales User" not in held:
		return True
	return level_covers(card_level, EDIT)


def bundle_plan(bundle, sales_level=EDIT, companies=None, scope=DEFAULT_SCOPE, distributors=None) -> dict:
	name = clean_bundle(bundle)
	if name == OWNER_BUNDLE:
		raise BundleError("Owner stays with AJ. Pick another bundle.")
	if name not in BUNDLES:
		raise BundleError("Pick Field staff, Office/Backend, Accountant, or Sales Manager.")
	level = sales_level_for(name, sales_level)
	return {
		"bundle": name,
		"sales_level": level,
		"roles": bundle_roles(name, level),
		"levels": bundle_card_levels(name, level),
		"companies": company_changes([], companies)[0],
		"scope": clean_scope(scope),
		"distributors": distributor_limit(scope, distributors),
	}

