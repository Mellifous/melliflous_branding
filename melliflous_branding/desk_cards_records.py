# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Put the landing cards on the desktop, and keep the old Home workspace hidden."""

from __future__ import annotations

from melliflous_branding.desk_cards import (
	HISAB_TITLE,
	LANDING_CARDS,
	is_legacy_home_icon,
	is_legacy_home_workspace,
	legacy_home_icon_plan,
	legacy_home_updates,
)

# Desktop Icon.link_type on Frappe v16. "Page" and "Workspace" fail insert.
DESK_ICON_LINK_TYPES = ("Workspace Sidebar", "External")


def ensure_landing_cards() -> None:
	"""Safe to run more than once. Missing Desktop Icon on an older bench is a no-op."""
	import frappe

	hide_legacy_home_workspace()
	if not frappe.db.table_exists("Desktop Icon"):
		return
	fields = _fieldnames("Desktop Icon")
	if "label" not in fields:
		return
	listed = [
		field
		for field in ("name", "label", "link", "link_to", "link_type", "hidden")
		if field in fields or field == "name"
	]
	existing = frappe.get_all("Desktop Icon", fields=listed, limit=0)
	if _sync_visible_home(existing, fields):
		existing = frappe.get_all("Desktop Icon", fields=listed, limit=0)
	by_label = {}
	changed = False
	for row in existing:
		by_label.setdefault(_fold(row.label), row)
		if is_legacy_home_icon(row) and "hidden" in fields and not int(row.hidden or 0):
			frappe.db.set_value("Desktop Icon", row.name, "hidden", 1, update_modified=False)
			changed = True
	for index, card in enumerate(LANDING_CARDS, start=1):
		current = by_label.get(_fold(card["label"]))
		if current:
			if _fill_missing(current.name, card, fields):
				changed = True
			continue
		doc = frappe.get_doc(landing_icon_payload(card, fields, index))
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
		changed = True
	if changed:
		_clear_icon_cache()


def hide_legacy_home_workspace() -> None:
	import frappe

	if not frappe.db.table_exists("Workspace"):
		return
	rows = frappe.get_all("Workspace", fields=["name", "label", "is_hidden"], limit=0)
	for row in legacy_home_updates(rows):
		frappe.db.set_value("Workspace", row["name"], "is_hidden", 1, update_modified=False)
	for row in rows:
		if is_legacy_home_workspace(row) and int(row.is_hidden or 0) != 1:
			frappe.db.set_value("Workspace", row.name, "is_hidden", 1, update_modified=False)


def desk_icon_link(route) -> str:
	"""Desk path a card opens. A bare route is joined onto the origin and does not resolve."""
	slug = str(route or "").strip().strip("/")
	if not slug:
		return ""
	return "/desk/" + slug


def landing_icon_payload(card, fields, index) -> dict:
	"""Values doc.insert() accepts on a Frappe v16 Desktop Icon.

	Distributor 360 and the other app cards are stored as External with a
	/desk/... link. link_to stays unset: it is a Dynamic Link of link_type,
	and External is not a DocType. Workspace Sidebar would look for a sidebar
	document Frappe no longer keeps, so that insert only passes with
	ignore_links. The icon grid prefixes the site origin onto this relative
	link and then opens http hrefs in a new tab. command_home.js cancels that
	and routes in the same tab.
	"""
	payload = {"doctype": "Desktop Icon", "label": card["label"]}
	if "icon_type" in fields:
		# Link, not App. An App icon inherits the first add_to_apps_screen
		# permission, which is Distributor 360, and would hide this card.
		payload["icon_type"] = "Link"
	if "app" in fields and _fold(card.get("label")) == _fold(HISAB_TITLE):
		payload["app"] = "melliflous_branding"
	if "parent_icon" in fields and _fold(card.get("label")) == _fold(HISAB_TITLE):
		# A parent files the card inside a folder. The grid hides it unless that
		# folder is itself on screen. Hisab 360 stays a top-level card.
		payload["parent_icon"] = None
	if "link_type" in fields:
		payload["link_type"] = "External"
	if "link" in fields:
		payload["link"] = desk_icon_link(card.get("route"))
	if "icon" in fields:
		payload["icon"] = card.get("icon")
	if "hidden" in fields:
		payload["hidden"] = 0 if card.get("visible", True) else 1
	if "standard" in fields:
		payload["standard"] = 1
	if "idx" in fields:
		payload["idx"] = index
	return payload


def landing_icon_updates(current, card, fields) -> dict:
	"""Fix a card that is already saved.

	Page and Workspace are not legal link types, so they become External with
	/desk/<route>, and link_to is cleared before the next save. A Workspace
	Sidebar row Frappe already seeded (Selling, Stock, and the rest) stays.
	"""
	current = current or {}
	updates = {}
	current_type = " ".join(str(current.get("link_type") or "").split())
	route = str(card.get("route") or "").strip().strip("/")
	invalid = "link_type" in fields and current_type not in DESK_ICON_LINK_TYPES
	if invalid:
		updates["link_type"] = "External"
	bare = _external_link_is_bare(current_type, current.get("link"), route)
	if "link" in fields and (invalid or bare):
		updates["link"] = desk_icon_link(route)
	if "link_to" in fields and updates.get("link_type") == "External" and current.get("link_to"):
		updates["link_to"] = None
	if "hidden" in fields:
		want_hidden = 0 if card.get("visible", True) else 1
		if int(current.get("hidden") or 0) != want_hidden:
			updates["hidden"] = want_hidden
	if _fold(card.get("label")) == _fold(HISAB_TITLE):
		if "parent_icon" in fields and current.get("parent_icon"):
			updates["parent_icon"] = None
		if "app" in fields and _fold(current.get("app")) != "melliflous_branding":
			updates["app"] = "melliflous_branding"
		if "icon_type" in fields and current.get("icon_type") not in {"Link", ""}:
			updates["icon_type"] = "Link"
	return updates


def _sync_visible_home(existing, fields) -> bool:
	"""The saved label Command Home becomes Hisab 360. The document name follows the label."""
	import frappe

	labels = [getattr(row, "label", "") or "" for row in existing or []]
	plan = legacy_home_icon_plan(labels)
	if not plan.get("action"):
		return False
	legacy = next(row for row in existing if _fold(getattr(row, "label", "")) == "command home")
	if plan["action"] == "hide":
		if "hidden" not in fields or int(getattr(legacy, "hidden", 0) or 0):
			return False
		frappe.db.set_value("Desktop Icon", legacy.name, "hidden", 1, update_modified=False)
		return True
	try:
		frappe.rename_doc("Desktop Icon", legacy.name, plan["to"], force=True)
		return True
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not rename the Command Home card")
		if "hidden" in fields and not int(getattr(legacy, "hidden", 0) or 0):
			frappe.db.set_value("Desktop Icon", legacy.name, "hidden", 1, update_modified=False)
			return True
		return False


def _external_link_is_bare(link_type, link, route) -> bool:
	if link_type != "External":
		return False
	text = str(link or "").strip()
	if not text:
		return True
	return text in {route, "/" + route, "desk/" + route}


def _fill_missing(name, card, fields) -> bool:
	"""A card that already exists still needs a route, or a phone tap does nothing."""
	import frappe

	wanted = [
		field
		for field in ("link", "link_to", "link_type", "hidden", "parent_icon", "app", "icon_type")
		if field in fields
	]
	if not wanted:
		return False
	current = frappe.db.get_value("Desktop Icon", name, wanted, as_dict=True) or {}
	updates = landing_icon_updates(current, card, fields)
	for field, value in updates.items():
		frappe.db.set_value("Desktop Icon", name, field, value, update_modified=False)
	return bool(updates)


def _clear_icon_cache() -> None:
	import frappe

	try:
		frappe.cache.delete_key("desktop_icons")
		frappe.cache.delete_key("bootinfo")
	except Exception:
		return


def _fieldnames(doctype) -> set:
	import frappe

	try:
		return {field.fieldname for field in frappe.get_meta(doctype).fields}
	except Exception:
		return set()


def _fold(value) -> str:
	return " ".join(str(value or "").split()).casefold()
