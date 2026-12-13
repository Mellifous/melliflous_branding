# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One definition of Primary and Secondary sales.

Primary sales are submitted Sales Invoices that are not returns. The amount is
the rounded total, or the grand total when the rounded total is zero.
Secondary sales are the Van Daily Report `sales` figure for vans in the company
and, when one is selected, the division. Drafts and submitted reports both
count. Cancelled reports do not. The report's own company is not required,
because Vans 360 selects the van first and then reads that van's days.

The two totals are never added together.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

# First non-zero column wins. base_grand_total is 0 on the live December invoices,
# which is why Command Home drew ₹0 while Smart Reports (base_net_total) showed ₹3,55,007.
AMOUNT_FIELDS = (
	"rounded_total",
	"grand_total",
	"base_rounded_total",
	"base_grand_total",
	"base_net_total",
	"net_total",
	"amount",
)

PRIMARY_TOTAL_LABEL = (
	"Primary sales are submitted Sales Invoices that are not returns. "
	"The amount is the rounded total, otherwise the grand total, otherwise the net total. "
	"A zero column is skipped."
)
SECONDARY_TOTAL_LABEL = (
	"Secondary sales are Van Daily Report sales for the vans in this company and division, "
	"drafts and submitted reports, on the report date. They are not added to primary."
)
UNASSIGNED = "Unassigned"


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def clean(value) -> str:
	return " ".join(str(value or "").split())


def as_date(value):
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


def period_bounds(preset, today) -> tuple:
	"""7d, 30d, this month (month-to-date, the same window as Vans 360), or 90d."""
	day = as_date(today) or date.today()
	name = clean(preset).casefold()
	if name in {"7d", "7", "7 days"}:
		return day - timedelta(days=6), day
	if name in {"30d", "30", "30 days"}:
		return day - timedelta(days=29), day
	if name in {"90d", "90", "90 days"}:
		return day - timedelta(days=89), day
	return day.replace(day=1), day


def each_day(start, end) -> list:
	start_d, end_d = as_date(start), as_date(end)
	if not start_d or not end_d or end_d < start_d:
		return []
	days = []
	cursor = start_d
	while cursor <= end_d:
		days.append(cursor.isoformat())
		cursor += timedelta(days=1)
	return days


def invoice_amount_sql(columns) -> str:
	"""First non-zero of rounded, grand, then net. A zero base_grand_total must not wipe the invoice."""
	names = set(columns or [])
	parts = [f"NULLIF(`{name}`, 0)" for name in AMOUNT_FIELDS if name in names and name != "amount"]
	if not parts:
		return "0"
	return "COALESCE(" + ", ".join(parts) + ", 0)"


def rows_use_canonical(rows) -> bool:
	for row in rows or []:
		if isinstance(row, dict) and ("rounded_total" in row or "grand_total" in row):
			return True
	return False


def invoice_total(row) -> float:
	"""First non-zero amount. Zero base_grand_total falls through to the net total."""
	row = row or {}
	for key in AMOUNT_FIELDS:
		if row.get(key) in (None, ""):
			continue
		number = money(row.get(key))
		if number:
			return number
	return 0.0


def _submitted(row) -> bool:
	status = (row or {}).get("docstatus")
	if status in (None, ""):
		return True
	try:
		return int(status) == 1
	except (TypeError, ValueError):
		return False


def _is_return(row) -> bool:
	value = (row or {}).get("is_return")
	if isinstance(value, bool):
		return value
	return clean(value).casefold() in {"1", "true", "yes", "y"}


def _in_span(day, start, end) -> bool:
	if day is None:
		return False
	if start and day < start:
		return False
	if end and day > end:
		return False
	return True


def _scope(row, company, division) -> bool:
	if company and clean(row.get("company")) != clean(company):
		return False
	# A blank division is still this company's sale. Only a different division is left out.
	# Requiring an exact division dropped SI/335–337 and drew Primary as ₹0.
	if division and "division" in row:
		booked = clean(row.get("division"))
		if booked and booked != clean(division):
			return False
	return True


def is_primary_invoice(row, company="", division="", start=None, end=None) -> bool:
	if not isinstance(row, dict) or not _submitted(row) or _is_return(row):
		return False
	if not _scope(row, company, division):
		return False
	return _in_span(as_date(row.get("posting_date")), as_date(start), as_date(end))


def team_person(row) -> str:
	"""Sales Team on the invoice, or a sales_person already stored on the row."""
	team = (row or {}).get("sales_team")
	if isinstance(team, list):
		for member in team:
			if isinstance(member, dict):
				person = clean(member.get("sales_person"))
			else:
				person = clean(member)
			if person:
				return person
	elif clean(team):
		return clean(team)
	return clean((row or {}).get("sales_person"))


def salesperson_for(row, customer_salesmen=None) -> str:
	"""Sales Team, then the customer's salesman, then the invoice owner.

	The whole invoice stays with one person, so the people still add up to the
	primary total. Nothing is dropped when the Sales Team table has no row.
	"""
	person = team_person(row)
	if person:
		return person
	customer = clean((row or {}).get("customer"))
	mapped = clean((customer_salesmen or {}).get(customer))
	if mapped:
		return mapped
	owner = clean((row or {}).get("owner"))
	if owner:
		return owner
	return UNASSIGNED


def primary_picture(invoices, company="", division="", start=None, end=None, customer_salesmen=None) -> dict:
	by_day = {}
	by_person = {}
	total = 0.0
	for row in invoices or []:
		if not is_primary_invoice(row, company, division, start, end):
			continue
		amount = invoice_total(row)
		day = as_date(row.get("posting_date"))
		key = day.isoformat()
		by_day[key] = money(by_day.get(key, 0) + amount)
		person = salesperson_for(row, customer_salesmen)
		by_person[person] = money(by_person.get(person, 0) + amount)
		total = money(total + amount)
	return {"total": money(total), "by_day": by_day, "by_person": by_person}


def primary_total(invoices, company="", division="", start=None, end=None, customer_salesmen=None) -> float:
	return primary_picture(invoices, company, division, start, end, customer_salesmen)["total"]


def primary_for_customer(invoices, customer, company="", division="", start=None, end=None) -> float:
	wanted = clean(customer)
	rows = [row for row in invoices or [] if not wanted or clean(row.get("customer")) == wanted]
	return primary_total(rows, company, division, start, end)


def _report_is_live(row) -> bool:
	status = (row or {}).get("docstatus")
	if status in (None, ""):
		return True
	try:
		return int(status) in (0, 1)
	except (TypeError, ValueError):
		return False


def select_vans(vans, company="", division="") -> list:
	"""Same van wall Vans 360 uses: company, and division when one is selected."""
	chosen = []
	for van in vans or []:
		if not isinstance(van, dict):
			continue
		if company and "company" in van and clean(van.get("company")) != clean(company):
			continue
		if division and "division" in van and clean(van.get("division")) != clean(division):
			continue
		chosen.append(van)
	return chosen


def _van_index(vans) -> dict:
	found = {}
	for van in vans or []:
		if not isinstance(van, dict):
			continue
		for key in (van.get("code"), van.get("name")):
			text = clean(key)
			if text and text not in found:
				found[text] = van
	return found


def distributor_of(report, van, territory_owners=None) -> str:
	"""Report distributor, then report customer, then the van's distributor, then a single territory."""
	named = clean((report or {}).get("distributor")) or clean((report or {}).get("customer"))
	if named:
		return named
	named = clean((van or {}).get("distributor"))
	if named:
		return named
	area = clean((report or {}).get("territory")) or clean((van or {}).get("territory"))
	owners = []
	for owner in (territory_owners or {}).get(area) or []:
		text = clean(owner)
		if text and text not in owners:
			owners.append(text)
	if len(owners) == 1:
		return owners[0]
	return ""


def report_matches_distributor(report, van, customer, territory="") -> bool:
	wanted = clean(customer)
	if not wanted:
		return False
	named = distributor_of(report, van, {})
	if named:
		return named == wanted
	area = clean((report or {}).get("territory")) or clean((van or {}).get("territory"))
	return bool(clean(territory)) and area == clean(territory)


def secondary_picture(
	vans,
	reports,
	company="",
	division="",
	start=None,
	end=None,
	customer="",
	territory="",
	territory_owners=None,
) -> dict:
	start_d, end_d = as_date(start), as_date(end)
	index = _van_index(select_vans(vans, company, division))
	by_day = {}
	by_person = {}
	by_distributor = {}
	total = 0.0
	for row in reports or []:
		if not isinstance(row, dict) or not _report_is_live(row):
			continue
		day = as_date(row.get("date"))
		if not _in_span(day, start_d, end_d):
			continue
		van = index.get(clean(row.get("van")))
		if van is None:
			continue
		owner = distributor_of(row, van, territory_owners)
		if customer and not report_matches_distributor(row, van, customer, territory):
			continue
		amount = money(row.get("sales"))
		key = day.isoformat()
		by_day[key] = money(by_day.get(key, 0) + amount)
		person = clean(row.get("worked_by")) or UNASSIGNED
		by_person[person] = money(by_person.get(person, 0) + amount)
		slot = owner or ""
		by_distributor[slot] = money(by_distributor.get(slot, 0) + amount)
		total = money(total + amount)
	return {"total": money(total), "by_day": by_day, "by_person": by_person, "by_distributor": by_distributor}


def secondary_from_reports(reports, start=None, end=None) -> dict:
	"""Sum report sales already chosen for a fleet. A missing docstatus still counts."""
	vans = []
	seen = set()
	for row in reports or []:
		code = clean((row or {}).get("van") if isinstance(row, dict) else "")
		if not code or code in seen:
			continue
		seen.add(code)
		vans.append({"name": code, "code": code})
	return secondary_picture(vans, reports, start=start, end=end)


def people_rows(bucket) -> list:
	rows = [{"person": person, "amount": amount} for person, amount in (bucket or {}).items()]
	rows.sort(key=lambda row: (-row["amount"], row["person"].casefold()))
	return rows


def sales_by_person(primary, secondary) -> dict:
	primary_rows = people_rows((primary or {}).get("by_person"))
	secondary_rows = people_rows((secondary or {}).get("by_person"))
	return {
		"primary": primary_rows,
		"secondary": secondary_rows,
		"primary_total": money((primary or {}).get("total")),
		"secondary_total": money((secondary or {}).get("total")),
		"primary_basis": PRIMARY_TOTAL_LABEL,
		"secondary_basis": SECONDARY_TOTAL_LABEL,
	}
