# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Server guards for submitted bills. The desk buttons are only a hint."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from melliflous_branding.bill_lock import (
	LOCKED_DOCTYPES,
	SEED_CANCEL_USER,
	amend_block,
	can_cancel_bills,
	cancel_block,
	cancel_log_text,
	clean,
	locked_update_block,
	submitted_rename_block,
)

SETTINGS = "Melliflous Settings"
CANCEL_CHILD = "Bill Cancel User"


def listed_bill_cancel_users() -> list:
	if not frappe.db.table_exists(CANCEL_CHILD):
		return []
	rows = frappe.db.sql(
		f"""select user from `tab{CANCEL_CHILD}`
		    where parent=%s
		    order by idx asc, name asc""",
		SETTINGS,
		as_dict=True,
	)
	return [clean(row.get("user")) for row in rows if clean(row.get("user"))]


def current_user() -> str:
	return clean(getattr(frappe.session, "user", None))


def may_cancel_now() -> bool:
	return can_cancel_bills(current_user(), listed_bill_cancel_users())


def apply_bill_lock_boot(bootinfo) -> None:
	try:
		bootinfo.melliflous_can_cancel_bill = 1 if may_cancel_now() else 0
	except Exception:
		bootinfo.melliflous_can_cancel_bill = 0
		frappe.logger("melliflous_branding").exception("Could not read Bill Cancel Users")


def _reason_from_request(doc) -> str:
	flagged = clean(getattr(frappe.flags, "bill_cancel_reason", None))
	if flagged:
		return flagged
	if doc is not None:
		stored = clean(doc.get("custom_cancel_reason") if hasattr(doc, "get") else "")
		if stored:
			return stored
	form = getattr(frappe.local, "form_dict", None) or {}
	return clean(form.get("reason") or form.get("cancel_reason"))


def guard_rename(doc, method=None, old=None, new=None, merge=False):
	if not doc or doc.doctype not in LOCKED_DOCTYPES:
		return
	message = submitted_rename_block(doc.get("docstatus") if hasattr(doc, "get") else getattr(doc, "docstatus", 0))
	if message:
		frappe.throw(_(message), frappe.PermissionError)


def guard_cancel(doc, method=None):
	if not doc or doc.doctype not in LOCKED_DOCTYPES:
		return
	reason = _reason_from_request(doc)
	message = cancel_block(current_user(), listed_bill_cancel_users(), reason)
	if message:
		frappe.throw(_(message), frappe.PermissionError)
	frappe.flags.bill_cancel_reason = reason


def log_cancel(doc, method=None):
	if not doc or doc.doctype not in LOCKED_DOCTYPES:
		return
	reason = clean(getattr(frappe.flags, "bill_cancel_reason", None) or _reason_from_request(doc))
	when = str(now_datetime())
	text = cancel_log_text(current_user(), when, reason)
	if frappe.db.has_column(doc.doctype, "custom_cancel_reason"):
		frappe.db.set_value(doc.doctype, doc.name, "custom_cancel_reason", reason, update_modified=False)
	try:
		doc.add_comment("Comment", text)
	except Exception:
		frappe.logger("melliflous_branding").exception("Could not log cancel for %s %s", doc.doctype, doc.name)
	frappe.flags.bill_cancel_reason = None


def guard_update_after_submit(doc, method=None):
	if not doc or doc.doctype not in LOCKED_DOCTYPES:
		return
	if int(doc.get("docstatus") or 0) != 1:
		return
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	if not before:
		return
	message = locked_update_block(doc.doctype, before.as_dict(), doc.as_dict())
	if message:
		frappe.throw(_(message), frappe.PermissionError)


def guard_amend(doc, method=None):
	if not doc or doc.doctype not in LOCKED_DOCTYPES:
		return
	if not clean(doc.get("amended_from") if hasattr(doc, "get") else ""):
		return
	message = amend_block(current_user(), listed_bill_cancel_users())
	if message:
		frappe.throw(_(message), frappe.PermissionError)


@frappe.whitelist()
def may_cancel_bill():
	return {"allowed": 1 if may_cancel_now() else 0}


@frappe.whitelist()
def cancel_bill(doctype=None, name=None, reason=None):
	"""Cancel one submitted bill. Allowed users must give a reason."""
	doctype = clean(doctype)
	name = clean(name)
	reason = clean(reason)
	if doctype not in LOCKED_DOCTYPES:
		frappe.throw(_("Choose a Sales Invoice, Purchase Invoice, or Payment Entry."))
	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("That bill was not found."))
	message = cancel_block(current_user(), listed_bill_cancel_users(), reason)
	if message:
		frappe.throw(_(message), frappe.PermissionError)
	doc = frappe.get_doc(doctype, name)
	if int(doc.docstatus or 0) != 1:
		frappe.throw(_("Only a submitted bill can be cancelled."))
	frappe.flags.bill_cancel_reason = reason
	doc.cancel()
	return {"name": doc.name, "reason": reason}


def ensure_bill_lock() -> None:
	"""Cancel-reason fields, and AJ on the cancel list when that user exists."""
	_ensure_cancel_fields()
	_seed_cancel_user()


def _ensure_cancel_fields() -> None:
	if not frappe.db.exists("DocType", "Custom Field"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	field = {
		"fieldname": "custom_cancel_reason",
		"label": "Cancel reason",
		"fieldtype": "Small Text",
		"read_only": 1,
		"allow_on_submit": 1,
		"no_copy": 1,
		"insert_after": "amended_from",
	}
	specs = {}
	for doctype in LOCKED_DOCTYPES:
		if frappe.db.table_exists(doctype):
			specs[doctype] = [dict(field)]
	if specs:
		create_custom_fields(specs, update=True)


def _seed_cancel_user() -> None:
	if not frappe.db.table_exists(CANCEL_CHILD) or not frappe.db.exists("DocType", SETTINGS):
		return
	existing = listed_bill_cancel_users()
	if existing:
		return
	user = ""
	if frappe.db.exists("User", SEED_CANCEL_USER):
		user = SEED_CANCEL_USER
	else:
		user = frappe.db.get_value("User", {"email": SEED_CANCEL_USER}, "name") or ""
	if not user:
		return
	settings = frappe.get_single(SETTINGS)
	settings.append("bill_cancel_users", {"user": user})
	settings.save(ignore_permissions=True)
