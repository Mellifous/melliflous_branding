# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Distributor 360 home rules. No Frappe import.

Submitted invoices only. Ageing, credit, the scorecard, and claim approval
are decided here so the page can show them without the CRM app.
"""

from __future__ import annotations

from datetime import date, datetime

ACCOUNTS_ROLES = frozenset({"System Manager", "Accounts Manager", "Accounts User"})
CLAIM_STATUSES = ("Draft", "Approved", "Rejected", "Settled")
DEFAULT_SCORE = {
	"a_growth": 10.0,
	"b_growth": 0.0,
	"a_pay_days": 15.0,
	"b_pay_days": 45.0,
	"a_rotation": 1.5,
	"b_rotation": 0.8,
}


def clean(value) -> str:
	return " ".join(str(value or "").split())


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def as_day(value):
	if value is None or value == "":
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	text = str(value).strip()[:10]
	try:
		return datetime.strptime(text, "%Y-%m-%d").date()
	except ValueError:
		return None


def ageing_bucket(days) -> str:
	days = int(days or 0)
	if days <= 30:
		return "0_30"
	if days <= 60:
		return "31_60"
	if days <= 90:
		return "61_90"
	return "90_plus"


def ageing(rows, today) -> dict:
	"""Outstanding submitted invoices, split by days past the due date."""
	buckets = {"0_30": 0.0, "31_60": 0.0, "61_90": 0.0, "90_plus": 0.0, "total": 0.0, "overdue": 0.0}
	today_d = as_day(today)
	for row in rows or []:
		amount = money(row.get("outstanding"))
		if amount <= 0:
			continue
		due = as_day(row.get("due_date")) or as_day(row.get("posting_date")) or today_d
		days = (today_d - due).days if today_d and due else 0
		if days < 0:
			days = 0
		key = ageing_bucket(days)
		buckets[key] = money(buckets[key] + amount)
		buckets["total"] = money(buckets["total"] + amount)
		if days > 0:
			buckets["overdue"] = money(buckets["overdue"] + amount)
	return buckets


def credit_limit_for(rows, company) -> float:
	"""Limit for this company from Customer Credit Limit rows. 0 when none is set."""
	wanted = clean(company)
	if not wanted:
		return 0.0
	for row in rows or []:
		if clean(row.get("company")) == wanted:
			return money(row.get("credit_limit"))
	return 0.0


def credit_position(outstanding, limit) -> dict:
	outstanding = money(outstanding)
	limit = money(limit)
	crossed = bool(limit and outstanding > limit)
	return {
		"outstanding": outstanding,
		"limit": limit,
		"crossed": crossed,
		"status": "Over limit" if crossed else "Within limit" if limit else "No limit set",
	}


def safe_block(fn, default):
	"""One failed section must not take down the rest of the home."""
	try:
		return fn()
	except Exception:
		return default


def month_growth(amounts) -> float | None:
	"""Growth from the previous month to the latest. Amounts are oldest first."""
	numbers = [money(value) for value in amounts or []]
	if len(numbers) < 2 or not numbers[-2]:
		return None
	return round((numbers[-1] - numbers[-2]) / numbers[-2] * 100, 1)


def average_days(days) -> float | None:
	values = []
	for value in days or []:
		try:
			values.append(float(value))
		except (TypeError, ValueError):
			continue
	if not values:
		return None
	return round(sum(values) / len(values), 1)


def stock_rotation(opening, receipts, closing) -> float | None:
	"""Secondary sales over average stock. Secondary is opening + receipts - closing."""
	opening = money(opening)
	receipts = money(receipts)
	closing = money(closing)
	secondary = opening + receipts - closing
	average = (opening + closing) / 2
	if average <= 0:
		return None
	return round(secondary / average, 2)


def rating(growth, pay_days, rotation, settings=None) -> str:
	"""A, B, or C. Empty when there is nothing to score."""
	settings = {**DEFAULT_SCORE, **(settings or {})}
	if growth is None and pay_days is None and rotation is None:
		return ""

	def meets(growth_min, pay_max, rotation_min) -> bool:
		if growth is None or pay_days is None or rotation is None:
			return False
		return growth >= float(growth_min) and pay_days <= float(pay_max) and rotation >= float(rotation_min)

	if meets(settings["a_growth"], settings["a_pay_days"], settings["a_rotation"]):
		return "A"
	if meets(settings["b_growth"], settings["b_pay_days"], settings["b_rotation"]):
		return "B"
	return "C"


def beat_coverage(retailers, counters_visited) -> dict:
	"""Retailers on the beat against counters the van reported this month."""
	names = [clean(name) for name in retailers or [] if clean(name)]
	visited = max(0, int(counters_visited or 0))
	covered = min(visited, len(names))
	return {
		"retailers": len(names),
		"visited": covered,
		"not_visited": max(0, len(names) - covered),
		"names": names,
	}


def can_settle_claim(user, roles) -> bool:
	if clean(user) == "Administrator":
		return True
	return bool(ACCOUNTS_ROLES.intersection({clean(role) for role in roles or []}))


def claim_status_error(user, roles, previous, new) -> str:
	"""Claims stay Draft until Accounts approves. Nobody submits the document."""
	previous = clean(previous) or "Draft"
	new = clean(new) or "Draft"
	if new not in CLAIM_STATUSES:
		return "Choose Draft, Approved, Rejected, or Settled."
	if previous == new:
		return ""
	if not can_settle_claim(user, roles):
		return "Only Accounts can approve, reject, or settle a claim."
	return ""


def target_gap(target, achieved) -> dict:
	target = money(target)
	achieved = money(achieved)
	gap = money(target - achieved)
	percent = round(achieved / target * 100, 1) if target else 0.0
	return {"target": target, "achieved": achieved, "gap": gap, "percent": percent}
