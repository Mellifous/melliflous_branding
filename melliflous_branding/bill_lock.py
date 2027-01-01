# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Lock submitted bills. No Frappe import.

A submitted Sales Invoice, Purchase Invoice, or Payment Entry cannot be renamed
by anyone. Cancel and Amend stay with Administrator and the Bill Cancel Users
list. A cancel needs a reason. Drafts keep the earlier rename rules.
"""

from __future__ import annotations

LOCKED_DOCTYPES = ("Sales Invoice", "Purchase Invoice", "Payment Entry")
SEED_CANCEL_USER = "akash@skgourmetspices.com"

SUBMITTED_RENAME_DENIED = "A submitted bill cannot be renamed."
CANCEL_DENIED = "Only Administrator or a person allowed to cancel bills can cancel this."
AMEND_DENIED = "Only Administrator or a person allowed to cancel bills can amend this."
CANCEL_NEEDS_REASON = "Enter a reason for cancelling this bill."
LOCKED_UPDATE = "This submitted bill is locked. Only payment and system updates are allowed."

IGNORE_FIELDS = frozenset(
	{
		"modified",
		"modified_by",
		"_comments",
		"_assign",
		"_liked_by",
		"_seen",
		"_user_tags",
		"idx",
		"docstatus",
	}
)

SYSTEM_FIELDS = {
	"Sales Invoice": frozenset(
		{
			"outstanding_amount",
			"status",
			"total_advance",
			"paid_amount",
			"base_paid_amount",
			"irn",
			"einvoice_status",
			"ewaybill",
			"eway_bill_validity",
			"e_waybill_status",
			"eway_bill_cancelled",
			"qrcode_image",
			"custom_pipeline_stage",
			"custom_pipeline_stage_on",
			"custom_goods_ready",
			"custom_goods_ready_date",
			"custom_goods_ready_scheduled_date",
			"custom_eway_bill_no",
			"custom_vehicle_no",
			"custom_cancel_reason",
		}
	),
	"Purchase Invoice": frozenset(
		{
			"outstanding_amount",
			"status",
			"total_advance",
			"paid_amount",
			"custom_cancel_reason",
		}
	),
	"Payment Entry": frozenset(
		{
			"status",
			"unallocated_amount",
			"total_allocated_amount",
			"clearance_date",
			"custom_cancel_reason",
		}
	),
}

SCHEDULE_FIELDS = frozenset({"outstanding", "paid_amount", "base_outstanding", "base_paid_amount"})


def clean(value) -> str:
	return " ".join(str(value or "").split())


def can_cancel_bills(user, listed_users) -> bool:
	"""Administrator, or a user saved on Bill Cancel Users. A role alone is not enough."""
	name = clean(user)
	if not name or name == "Guest":
		return False
	if name == "Administrator":
		return True
	allowed = {clean(row) for row in listed_users or [] if clean(row)}
	return name in allowed


def submitted_rename_block(docstatus) -> str | None:
	if int(docstatus or 0) == 1:
		return SUBMITTED_RENAME_DENIED
	return None


def cancel_block(user, listed_users, reason) -> str | None:
	if not can_cancel_bills(user, listed_users):
		return CANCEL_DENIED
	if not clean(reason):
		return CANCEL_NEEDS_REASON
	return None


def amend_block(user, listed_users) -> str | None:
	if not can_cancel_bills(user, listed_users):
		return AMEND_DENIED
	return None


def cancel_log_text(user, when, reason) -> str:
	return f"Cancelled by {clean(user) or 'Unknown'} on {clean(when)}. Reason: {clean(reason)}"


def _plain(value):
	if isinstance(value, list):
		return [_plain(row) for row in value]
	if isinstance(value, dict):
		return {key: _plain(value[key]) for key in sorted(value)}
	if value is None:
		return ""
	return value


def _schedule_only_system(before, after) -> bool:
	old_rows = list(before or [])
	new_rows = list(after or [])
	if len(old_rows) != len(new_rows):
		return False
	for old, new in zip(old_rows, new_rows):
		old = old or {}
		new = new or {}
		keys = set(old) | set(new)
		for key in keys:
			if key in IGNORE_FIELDS or key in SCHEDULE_FIELDS or str(key).startswith("_"):
				continue
			if _plain(old.get(key)) != _plain(new.get(key)):
				return False
	return True


def locked_update_block(doctype, before, after) -> str | None:
	"""Refuse a submitted save that changes anything outside the system allowlist."""
	if doctype not in LOCKED_DOCTYPES:
		return None
	allowed = SYSTEM_FIELDS.get(doctype, frozenset())
	before = before or {}
	after = after or {}
	keys = set(before) | set(after)
	for key in keys:
		if key in IGNORE_FIELDS or str(key).startswith("_"):
			continue
		if key in allowed:
			continue
		if key == "payment_schedule" and doctype in {"Sales Invoice", "Purchase Invoice"}:
			if _schedule_only_system(before.get(key), after.get(key)):
				continue
			return LOCKED_UPDATE
		if _plain(before.get(key)) != _plain(after.get(key)):
			return LOCKED_UPDATE
	return None


def bill_is_locked(docstatus) -> bool:
	return int(docstatus or 0) == 1
