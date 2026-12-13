# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Put the landing cards on the desktop, and keep the old Home workspace hidden."""

from __future__ import annotations

import frappe

from melliflous_branding.desk_cards import (
	LANDING_CARDS,
	is_legacy_home_icon,
	is_legacy_home_workspace,
	legacy_home_updates,
)


def ensure_landing_cards() -> None:
	"""Safe to run more than once. Missing Desktop Icon on an older bench is a no-op."""
	hide_legacy_home_workspace()
	if not frappe.db.table_exists("Desktop Icon"):
		return
	fields = _fieldnames("Desktop Icon")
	if "label" not in fields:
		return
	listed = [field for field in ("name", "label", "link", "link_to", "hidden") if field in fields or field == "name"]
	existing = frappe.get_all("Desktop Icon", fields=listed, limit=0)
	by_label = {}
	for row in existing:
		by_label.setdefault(_fold(row.label), row)
		if is_legacy_home_icon(row) and "hidden" in fields and not int(row.hidden or 0):
			frappe.db.set_value("Desktop Icon", row.name, "hidden", 1, update_modified=False)
	for index, card in enumerate(LANDING_CARDS, start=1):
		current = by_label.get(_fold(card["label"]))
		payload = _icon_payload(card, fields, index)
		if current:
			_fill_missing(current.name, payload, fields)
			continue
		doc = frappe.get_doc(payload)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)


def hide_legacy_home_workspace() -> None:
	if not frappe.db.table_exists("Workspace"):
		return
	rows = frappe.get_all("Workspace", fields=["name", "label", "is_hidden"], limit=0)
	for row in legacy_home_updates(rows):
		frappe.db.set_value("Workspace", row["name"], "is_hidden", 1, update_modified=False)
	for row in rows:
		if is_legacy_home_workspace(row) and int(row.is_hidden or 0) != 1:
			frappe.db.set_value("Workspace", row.name, "is_hidden", 1, update_modified=False)


def _icon_payload(card, fields, index) -> dict:
	payload = {"doctype": "Desktop Icon", "label": card["label"]}
	if "icon_type" in fields:
		payload["icon_type"] = "Link"
	if "link_type" in fields:
		payload["link_type"] = card["link_type"]
	if "link_to" in fields:
		payload["link_to"] = card["link_to"]
	if "link" in fields:
		payload["link"] = card["route"]
	if "icon" in fields:
		payload["icon"] = card["icon"]
	if "hidden" in fields:
		payload["hidden"] = 0
	if "standard" in fields:
		payload["standard"] = 1
	if "idx" in fields:
		payload["idx"] = index
	return payload


def _fill_missing(name, payload, fields) -> None:
	"""A card that already exists still needs a route, or a phone tap does nothing."""
	current = frappe.db.get_value("Desktop Icon", name, [field for field in ("link", "link_to", "link_type", "hidden") if field in fields], as_dict=True) or {}
	updates = {}
	if "link" in fields and not _fold(current.get("link")):
		updates["link"] = payload.get("link")
	if "link_to" in fields and not _fold(current.get("link_to")):
		updates["link_to"] = payload.get("link_to")
	if "link_type" in fields and not _fold(current.get("link_type")):
		updates["link_type"] = payload.get("link_type")
	if "hidden" in fields and int(current.get("hidden") or 0):
		updates["hidden"] = 0
	for field, value in updates.items():
		frappe.db.set_value("Desktop Icon", name, field, value, update_modified=False)


def _fieldnames(doctype) -> set:
	try:
		return {field.fieldname for field in frappe.get_meta(doctype).fields}
	except Exception:
		return set()


def _fold(value) -> str:
	return " ".join(str(value or "").split()).casefold()
