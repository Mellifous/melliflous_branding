# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Rules for distributor profiles, visits, stock, complaints, and follow-up.

No Frappe import. Invoice amounts use the same credit-note rule as targets:
a return subtracts, whether the stored number is negative or positive.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

from melliflous_branding.companies import active_flag, can_edit_distributor_profile
from melliflous_branding.customer_compliance import (
	ComplianceError,
	clean_billing_status,
	document_summary,
	present_documents,
)
from melliflous_branding.targets import MONTHS, as_date, as_flag, clean_text, month_bounds, signed_amount

VISIT_FREQUENCIES = ("Weekly", "Fortnightly", "Monthly")
COMPLAINT_TYPES = ("Quality", "Damage", "Short Supply", "Expiry", "Pricing", "Other")
COMPLAINT_STATUSES = ("Open", "In Progress", "Resolved", "Closed")
OPEN_COMPLAINTS = frozenset({"Open", "In Progress"})
EDIT_ROLES = frozenset({"System Manager", "Sales Manager", "Distributor & Van Manager"})
TILE_ROLES = frozenset({"System Manager", "Sales Manager", "Sales User", "Distributor & Van Manager"})
DISTRIBUTOR_360_APP = "distributor_360"
DISTRIBUTOR_360_ROUTE = "/desk/distributor-360"
DISTRIBUTOR_360_LOGO = "/assets/melliflous_branding/images/distributor_360.png"
DISTRIBUTOR_360_SEQUENCE = 13
READ_PTYPES = frozenset({"read", "report", "export", "print", "email", "select"})
WRITE_PTYPES = frozenset({"read", "write", "create", "report", "export", "print", "email", "select"})
VISIT_IDENTITY = ("owner", "salesman")
STATEMENT_IDENTITY = ("owner",)
COMPLAINT_IDENTITY = ("owner", "assigned_to")
BENEFIT_IDENTITY = ("owner",)
BENEFIT_TYPES = ("Gift", "Incentive", "Scheme", "Discount")
BENEFIT_STATUSES = ("Planned", "Given")
HISTORY_PRESETS = ("This month", "3M", "6M", "12M", "FY", "All")
COMPARE_PRICE_LISTS = ("Classic Distributor", "Classic Retailer", "Classic MRP", "Standard Selling")
GROWTH_DEFAULT = 10.0
GROWTH_FACTOR_DEFAULT = 1.10
DEFAULT_TARGET_AMOUNT = 0.0
DEFAULT_SILENCE_DAYS = 30
MIS_STALE_DAYS = 30
INACTIVE_GAP_DAYS = 90
ACHIEVEMENT_FLOOR = 70.0
RECENT_LIMIT = 12
TOP_PRODUCTS = 8
MIX_PRODUCTS = 5
CHART_MONTHS = 12

# Shortcuts on Quick Actions and the Melliflous Branding sidebar.
DISTRIBUTOR_LINKS = (
	{
		"label": "Distributor 360",
		"link_to": "distributor-360",
		"link_type": "Page",
		"icon": "users",
		"type": "Link",
	},
	{
		"label": "Distributor Visits",
		"link_to": "Distributor Visit",
		"link_type": "DocType",
		"icon": "map-pin",
		"type": "Link",
	},
	{
		"label": "Complaints",
		"link_to": "Distributor Complaint",
		"link_type": "DocType",
		"icon": "triangle-alert",
		"type": "Link",
	},
	{
		"label": "Distributor Follow-up",
		"link_to": "Distributor Follow-up",
		"link_type": "Report",
		"icon": "bell",
		"type": "Link",
		"report_ref_doctype": "Distributor Profile",
	},
)
DISTRIBUTOR_CARD = "Distributors"


class DistributorError(ValueError):
	"""A distributor record the user typed cannot be saved."""


def belongs_on_company_board(profile_company, home_company, linked, company) -> bool:
	"""True when this distributor is part of the selected company's board.

	The profile company, the customer's home company, or a target or visit for
	this company is enough. A distributor with no company at all still shows,
	so a blank company field does not drop them off every board.
	"""
	company = clean_text(company)
	if not company:
		return True
	if clean_text(profile_company) == company or clean_text(home_company) == company or linked:
		return True
	return not clean_text(profile_company) and not clean_text(home_company)


def profiles_for_board(profiles, homes, names, linked, company) -> list:
	"""The distributor rows for one company board.

	`linked` is the customers who have a target or a visit for this company,
	even when their profile names a different company or they have no profile.
	"""
	company = clean_text(company)
	homes = homes or {}
	names = names or {}
	linked_names = {clean_text(name) for name in linked or [] if clean_text(name)}
	chosen = []
	seen = set()
	for profile in profiles or []:
		customer = clean_text(_field(profile, "customer") or _field(profile, "name"))
		if not customer or customer in seen:
			continue
		if not belongs_on_company_board(
			_field(profile, "company"),
			homes.get(customer, ""),
			customer in linked_names,
			company,
		):
			continue
		chosen.append(profile)
		seen.add(customer)
	for customer in linked_names:
		if customer in seen:
			continue
		chosen.append(
			{
				"name": customer,
				"customer": customer,
				"customer_name": clean_text(names.get(customer)) or customer,
				"company": company,
				"is_active": 1,
			}
		)
		seen.add(customer)
	return chosen


def order_link_matches(rows, preferred) -> list:
	"""Board distributors first, then the other matches, each group by name.

	Frappe's link search returns one page of 10 in its own order. Nothing is
	removed here. Putting the current company's distributors first means that
	page starts with them.
	"""
	first = {clean_text(name).casefold() for name in preferred or [] if clean_text(name)}

	def sort_key(row):
		name = clean_text(_field(row, "name") or _field(row, "customer"))
		label = clean_text(_field(row, "customer_name") or name)
		return (0 if name.casefold() in first else 1, label.casefold(), name.casefold())

	return sorted(list(rows or []), key=sort_key)


def _field(doc, name):
	if isinstance(doc, dict):
		return doc.get(name)
	return getattr(doc, name, None)


def _number(value, label) -> float:
	if value is None or value == "":
		return 0.0
	try:
		return float(value)
	except (TypeError, ValueError):
		raise DistributorError(f"{label} has to be a number.")


def money(value) -> float:
	return round(_number(value, "Amount"), 2)


def qty(value) -> float:
	return round(_number(value, "Quantity"), 3)


def clean_count(value, label) -> int:
	if value is None or value == "":
		return 0
	try:
		number = int(float(value))
	except (TypeError, ValueError):
		raise DistributorError(f"{label} has to be a whole number.")
	if number < 0:
		raise DistributorError(f"{label} cannot be negative.")
	return number


def clean_growth(value, default=GROWTH_DEFAULT) -> float:
	if value is None or value == "":
		return float(default)
	number = _number(value, "Growth percent")
	if number < -50 or number > 200:
		raise DistributorError("Growth percent has to be between -50 and 200.")
	return round(number, 2)


def clean_days(value, default=DEFAULT_SILENCE_DAYS) -> int:
	"""Blank or zero uses the default. A typed number has to sit between 1 and 3650."""
	if value is None or value == "" or value == 0 or value == "0":
		return int(default)
	number = clean_count(value, "Days since the last order")
	if number < 1 or number > 3650:
		raise DistributorError("Days since the last order has to be between 1 and 3650.")
	return number


def add_months(day, count) -> date:
	"""Same day on another month. 31 January lands on the last day of February."""
	day = as_date(day)
	if not day:
		raise DistributorError("Pick a date.")
	month_index = day.month - 1 + int(count)
	year = day.year + month_index // 12
	month = month_index % 12 + 1
	if month == 12:
		last = 31
	else:
		last = (date(year, month + 1, 1) - timedelta(days=1)).day
	return date(year, month, min(day.day, last))


def trailing_months(today, count) -> list:
	"""First day of each calendar month in the window, oldest first. The last month is today's."""
	today = as_date(today)
	if not today:
		raise DistributorError("Today is missing.")
	cursor = add_months(date(today.year, today.month, 1), -(int(count) - 1))
	months = []
	for _ in range(int(count)):
		months.append(cursor)
		cursor = add_months(cursor, 1)
	return months


def month_label(day) -> str:
	day = as_date(day)
	if not day:
		return ""
	return f"{MONTHS[day.month - 1]} {day.year}"


def next_visit_due(last_visit, frequency, today):
	"""Last visit plus the frequency. No visit yet leaves the date empty."""
	frequency = clean_text(frequency) or "Monthly"
	if frequency not in VISIT_FREQUENCIES:
		raise DistributorError("Visit frequency must be Weekly, Fortnightly, or Monthly.")
	last = as_date(last_visit)
	if not last:
		return None
	if frequency == "Weekly":
		return last + timedelta(days=7)
	if frequency == "Fortnightly":
		return last + timedelta(days=14)
	return add_months(last, 1)


def profile_changes(current, incoming, customer, company, today) -> dict:
	"""Fields the edit dialog may change. The customer stays the one on the card."""
	current = current or {}
	incoming = dict(incoming or {})
	if "status" in incoming and "is_active" not in incoming:
		incoming["is_active"] = incoming.get("status")
	merged = {
		"customer": clean_text(customer) or clean_text(current.get("customer")),
		"company": clean_text(incoming.get("company")) or clean_text(company) or clean_text(current.get("company")),
		"visit_frequency": clean_text(incoming.get("visit_frequency")) or clean_text(current.get("visit_frequency")) or "Monthly",
		"counters": incoming.get("counters") if "counters" in incoming else current.get("counters"),
		"is_active": active_flag(
			incoming.get("is_active") if "is_active" in incoming else current.get("is_active"),
			default=1,
		),
		"area": incoming.get("area") if "area" in incoming else current.get("area"),
		"last_visit_date": current.get("last_visit_date"),
	}
	prepared = prepare_profile_values(merged, today)
	for field in (
		"account_manager",
		"sales_person",
		"salesman",
		"territory",
		"notes",
		"firm_name",
		"gstin",
		"fssai",
		"pan",
		"bank_name",
		"bank_account",
		"ifsc",
		"security_cheque_no",
		"security_cheque_bank",
		"exit_reason",
		"settlement_note",
	):
		raw = incoming.get(field) if field in incoming else current.get(field)
		kept = clean_text(raw)
		# A field the dialog did not send keeps the saved assignment.
		# A blank that was sent is an explicit clear.
		if field in ("account_manager", "sales_person", "salesman") and field not in incoming:
			kept = clean_text(current.get(field))
		prepared[field] = kept or None
	if prepared.get("is_active") and not current.get("name") and not prepared.get("account_manager"):
		raise DistributorError("A new active distributor needs an account manager.")
	for field in ("exit_date", "security_cheque_returned_on"):
		raw = incoming.get(field) if field in incoming else current.get(field)
		prepared[field] = as_date(raw)
	if "security_cheque_amount" in incoming or current.get("security_cheque_amount") not in (None, ""):
		raw = incoming.get("security_cheque_amount") if "security_cheque_amount" in incoming else current.get("security_cheque_amount")
		prepared["security_cheque_amount"] = money(raw)
	if "security_cheque_returned" in incoming or current.get("security_cheque_returned") not in (None, ""):
		raw = incoming.get("security_cheque_returned") if "security_cheque_returned" in incoming else current.get("security_cheque_returned")
		prepared["security_cheque_returned"] = 1 if as_flag(raw) else 0
	prepared["area"] = clean_text(prepared.get("area")) or None
	return prepared


def prepare_profile_values(row, today) -> dict:
	customer = clean_text(row.get("customer"))
	company = clean_text(row.get("company"))
	if not customer:
		raise DistributorError("Pick a customer.")
	if not company:
		raise DistributorError("Pick a company.")
	frequency = clean_text(row.get("visit_frequency")) or "Monthly"
	active = row.get("is_active")
	if active in (None, ""):
		active = 1
	return {
		"customer": customer,
		"company": company,
		"visit_frequency": frequency,
		"counters": clean_count(row.get("counters"), "Counters served"),
		"is_active": 1 if as_flag(active) or active in (1, "1") else 0,
		"area": clean_text(row.get("area")) or None,
		"next_visit_due": next_visit_due(row.get("last_visit_date"), frequency, today),
	}


def clean_stock_row(row) -> dict:
	item = clean_text(row.get("item"))
	if not item:
		raise DistributorError("Each stock row needs an item.")
	if row.get("qty") in (None, ""):
		raise DistributorError("Each stock row needs a quantity.")
	quantity = qty(row.get("qty"))
	if quantity < 0:
		raise DistributorError("Stock quantity cannot be negative.")
	return {
		"item": item,
		"qty": quantity,
		"uom": clean_text(row.get("uom")) or None,
		"batch_no": clean_text(row.get("batch_no")) or None,
	}


def clean_visit(row, stock_rows) -> list:
	if not clean_text(row.get("distributor")):
		raise DistributorError("Pick a distributor.")
	if not as_date(row.get("visit_date")):
		raise DistributorError("Pick a visit date.")
	if row.get("order_amount") not in (None, ""):
		amount = money(row.get("order_amount"))
		if amount < 0:
			raise DistributorError("Order amount cannot be negative.")
	if row.get("counters_visited") not in (None, ""):
		clean_count(row.get("counters_visited"), "Counters visited")
	return [clean_stock_row(stock) for stock in stock_rows or []]


def statement_period(month) -> tuple:
	start, end = month_bounds(month)
	return start, end


def statement_period_key(distributor, company, from_date) -> str:
	start = as_date(from_date)
	if not start:
		raise DistributorError("Pick a month.")
	return f"{clean_text(distributor)}|{clean_text(company)}|{start.isoformat()}"


def find_duplicate_statement(rows, distributor, company, from_date, current_name=None):
	"""One statement per distributor, company, and calendar month. Any day in the month matches."""
	start, _end = statement_period(from_date)
	for row in rows or []:
		name = row.get("name")
		if current_name and name == current_name:
			continue
		if clean_text(row.get("distributor")) != clean_text(distributor):
			continue
		if clean_text(row.get("company")) != clean_text(company):
			continue
		other = as_date(row.get("from_date"))
		if other and other.year == start.year and other.month == start.month:
			return row
	return None


def apply_statement_line(row, previous_closing, received_qty) -> dict:
	"""Closing is opening + primary received - secondary, unless the row keeps a typed closing.

	previous_closing is None when last month has no row for the item. Zero is a real opening.
	"""
	item = clean_text(row.get("item"))
	if not item:
		raise DistributorError("Each stock row needs an item.")
	if as_flag(row.get("opening_edited")) or previous_closing is None:
		opening = qty(row.get("opening_qty"))
	else:
		opening = qty(previous_closing)
	if opening < 0:
		raise DistributorError("Opening stock cannot be negative.")
	primary = qty(received_qty or 0)
	secondary = qty(row.get("secondary_qty"))
	if secondary < 0:
		raise DistributorError("Secondary sales cannot be negative.")
	formula = qty(opening + primary - secondary)
	edited = as_flag(row.get("closing_edited"))
	closing = qty(row.get("closing_qty")) if edited else formula
	rate = money(row.get("rate"))
	if rate < 0:
		raise DistributorError("Rate cannot be negative.")
	return {
		"item": item,
		"item_name": clean_text(row.get("item_name")),
		"uom": clean_text(row.get("uom")) or None,
		"opening_qty": opening,
		"opening_edited": 1 if as_flag(row.get("opening_edited")) else 0,
		"primary_qty": primary,
		"secondary_qty": secondary,
		"closing_qty": closing,
		"closing_edited": 1 if edited else 0,
		"rate": rate,
		"closing_value": money(closing * rate),
		"secondary_value": money(secondary * rate),
	}


def normalize_lines(entered, previous, received) -> tuple:
	"""previous maps item -> closing qty. received maps item -> net qty, credit notes already signed."""
	seen = set()
	lines = []
	for row in entered or []:
		item = clean_text(row.get("item"))
		if item and item in seen:
			raise DistributorError(f"{item} is on this statement twice.")
		if item:
			seen.add(item)
		previous_closing = None if not item or item not in (previous or {}) else (previous or {})[item]
		got = (received or {}).get(item, 0) if item else 0
		lines.append(apply_statement_line(row, previous_closing, got))
	totals = {
		"total_opening_qty": qty(sum(line["opening_qty"] for line in lines)),
		"total_primary_qty": qty(sum(line["primary_qty"] for line in lines)),
		"total_secondary_qty": qty(sum(line["secondary_qty"] for line in lines)),
		"total_secondary_value": money(sum(line["secondary_value"] for line in lines)),
		"total_closing_qty": qty(sum(line["closing_qty"] for line in lines)),
		"total_closing_value": money(sum(line["closing_value"] for line in lines)),
	}
	return lines, totals


def received_by_item(lines) -> dict:
	"""Net stock qty per item. A credit note subtracts."""
	totals = {}
	for line in lines or []:
		item = clean_text(line.get("item"))
		if not item:
			continue
		quantity = line.get("stock_qty")
		if quantity is None:
			quantity = line.get("qty")
		totals[item] = totals.get(item, 0) + signed_amount(quantity, line.get("is_return"))
	return {item: qty(amount) for item, amount in totals.items()}


def prefill_rows(previous_rows, invoice_lines) -> list:
	"""Opening from last month's closing, primary from this month's invoices.

	An item with a zero closing and nothing received this month is left off, so a sold-out
	range does not grow forever. A zero closing that still had stock last month stays.
	"""
	received = received_by_item(invoice_lines)
	opening = {}
	meta = {}
	for row in previous_rows or []:
		item = clean_text(row.get("item"))
		if not item:
			continue
		opening[item] = row
		meta.setdefault(item, row)
	for line in invoice_lines or []:
		item = clean_text(line.get("item"))
		if item:
			meta.setdefault(item, line)
	names = sorted(
		set(opening) | set(received),
		key=lambda item: (clean_text((meta.get(item) or {}).get("item_name")) or item).lower(),
	)
	rows = []
	for item in names:
		prev = opening.get(item) or {}
		had_stock = item in opening and qty(prev.get("closing_qty")) != 0
		moved = qty(received.get(item, 0)) != 0
		if not had_stock and not moved:
			continue
		info = meta.get(item) or {}
		opening_qty = qty(prev.get("closing_qty")) if item in opening else 0.0
		primary = qty(received.get(item, 0))
		rate = money(prev.get("rate") or 0)
		closing = qty(opening_qty + primary)
		rows.append(
			{
				"item": item,
				"item_name": clean_text(info.get("item_name") or prev.get("item_name")),
				"uom": clean_text(info.get("stock_uom") or info.get("uom") or prev.get("uom")) or None,
				"opening_qty": opening_qty,
				"opening_edited": 0,
				"primary_qty": primary,
				"secondary_qty": 0.0,
				"closing_qty": closing,
				"closing_edited": 0,
				"rate": rate,
				"closing_value": money(closing * rate),
				"secondary_value": 0.0,
			}
		)
	return rows


def clean_complaint(row, credit_note=None) -> dict:
	distributor = clean_text(row.get("distributor"))
	if not distributor:
		raise DistributorError("Pick a distributor.")
	if not as_date(row.get("complaint_date")):
		raise DistributorError("Pick a date.")
	complaint_type = clean_text(row.get("complaint_type"))
	if complaint_type not in COMPLAINT_TYPES:
		raise DistributorError("Pick a complaint type.")
	status = clean_text(row.get("status")) or "Open"
	if status not in COMPLAINT_STATUSES:
		raise DistributorError("Pick a complaint status.")
	if not clean_text(row.get("description")):
		raise DistributorError("Describe the complaint.")
	if row.get("qty") not in (None, ""):
		quantity = qty(row.get("qty"))
		if quantity < 0:
			raise DistributorError("Quantity cannot be negative.")
	note = clean_text(row.get("credit_note"))
	if note:
		if not credit_note:
			raise DistributorError("The credit note could not be found.")
		if not as_flag(credit_note.get("is_return")):
			raise DistributorError("The linked invoice has to be a credit note.")
		other = clean_text(credit_note.get("customer"))
		if other and other != distributor:
			raise DistributorError("That credit note is for a different customer.")
	return {"complaint_type": complaint_type, "status": status}


def can_open_distributor_360(user, roles) -> bool:
	"""Who sees the Distributor 360 tile on the v16 apps screen.

	Administrator is included because that user is the desk owner. A guest, or a
	desk user without a sales role, does not get the tile.
	"""
	if not user or user == "Guest":
		return False
	if user == "Administrator":
		return True
	return bool(set(roles or []).intersection(TILE_ROLES))


def distributor_360_boot_app() -> dict:
	"""One apps-screen row. The desk grid reads this shape from boot.app_data."""
	return {
		"on_apps_screen": True,
		"sequence_id": DISTRIBUTOR_360_SEQUENCE,
		"app_name": DISTRIBUTOR_360_APP,
		"app_title": "Distributor 360",
		"app_route": DISTRIBUTOR_360_ROUTE,
		"desk_route": "",
		"app_logo_url": DISTRIBUTOR_360_LOGO,
		"dock": [],
	}


def place_distributor_360_app(app_data, user, roles) -> list:
	"""Return the apps-screen list with one Distributor 360 row, or without it.

	Frappe's boot copies only the first add_to_apps_screen entry of each installed
	app into app_data. A cached boot can still carry the old Quick Actions tile,
	so that row is dropped here. Distributor 360 is added once. Calling this again
	does not add a second copy. A user who cannot open the page does not get the row.
	"""
	kept = []
	for row in app_data or []:
		if not isinstance(row, dict):
			kept.append(row)
			continue
		name = row.get("app_name")
		title = str(row.get("app_title") or row.get("title") or "").strip().lower()
		route = str(row.get("app_route") or row.get("route") or "").rstrip("/")
		if name == DISTRIBUTOR_360_APP or title == "quick actions" or route in {
			"/desk/quick-actions",
			"/app/quick-actions",
		}:
			continue
		kept.append(row)
	if can_open_distributor_360(user, roles):
		kept.append(distributor_360_boot_app())
	return kept


def is_manager(viewer) -> bool:
	viewer = viewer or {}
	if viewer.get("user") == "Administrator":
		return True
	return bool(set(viewer.get("roles") or []).intersection(EDIT_ROLES))


def can_see_profile(viewer, profile) -> bool:
	"""Sales User reads a profile they manage, sell, or cover as a Sales Person."""
	if is_manager(viewer):
		return True
	viewer = viewer or {}
	if "Sales User" not in set(viewer.get("roles") or []):
		return False
	user = viewer.get("user")
	if not user or not profile:
		return False
	if _field(profile, "account_manager") == user or _field(profile, "salesman") == user:
		return True
	person = _field(profile, "sales_person")
	return bool(person and person in set(viewer.get("sales_persons") or []))


def can_read_activity(viewer, doc, profile, identity_fields) -> bool:
	if is_manager(viewer):
		return True
	viewer = viewer or {}
	if "Sales User" not in set(viewer.get("roles") or []):
		return False
	user = viewer.get("user")
	for field in identity_fields:
		if user and _field(doc, field) == user:
			return True
	person = _field(doc, "sales_person")
	if person and person in set(viewer.get("sales_persons") or []):
		return True
	return bool(profile and can_see_profile(viewer, profile))


def can_file(viewer, profile, *, is_new, owner, distributor, previous_distributor=None) -> bool:
	"""Sales User files work for a distributor assigned to them.

	The owner of an existing record can still edit it after the profile moves, as long as
	the distributor on the record stays the same. A brand new record needs the assignment.
	"""
	if is_manager(viewer):
		return True
	viewer = viewer or {}
	if "Sales User" not in set(viewer.get("roles") or []):
		return False
	if not distributor:
		return True
	if profile and can_see_profile(viewer, profile):
		return True
	return bool(
		not is_new
		and owner
		and owner == viewer.get("user")
		and previous_distributor
		and previous_distributor == distributor
	)


def _in_company(row, company) -> bool:
	if not company:
		return True
	row_company = clean_text(row.get("company"))
	return not row_company or row_company == company


def _latest_sale(invoices):
	chosen = None
	for row in invoices or []:
		if as_flag(row.get("is_return")):
			continue
		posting = as_date(row.get("posting_date"))
		if not posting:
			continue
		if chosen is None or posting > chosen[0] or (posting == chosen[0] and clean_text(row.get("name")) > chosen[1]):
			chosen = (posting, clean_text(row.get("name")), row)
	return None if chosen is None else chosen[2]


def achievement_for_month(targets, today, company=None):
	"""Lowest current-month achievement. A whole-customer target wins over an item-group one."""
	start, _end = month_bounds(today)
	chosen = []
	for target in targets or []:
		if clean_text(target.get("period_type") or "Monthly") != "Monthly":
			continue
		if as_date(target.get("from_date")) != start:
			continue
		if company and clean_text(target.get("company")) and clean_text(target.get("company")) != clean_text(company):
			continue
		chosen.append(target)
	whole = [
		row for row in chosen if not clean_text(row.get("item_group")) and not clean_text(row.get("brand"))
	]
	pool = whole or chosen
	if not pool:
		return None
	return min(round(float(row.get("achievement_pct") or 0), 2) for row in pool)


def target_suggestion(chart, today, growth_pct) -> dict:
	"""Next month's target is the average primary of the last three calendar months, times growth.

	The three months include the month in progress. A quiet month counts as zero.
	"""
	growth = clean_growth(growth_pct)
	last = list(chart or [])[-3:]
	while len(last) < 3:
		last.insert(0, {"label": "", "year": None, "primary": 0})
	amounts = [money(row.get("primary")) for row in last]
	average = money(sum(amounts) / 3)
	start = add_months(date(as_date(today).year, as_date(today).month, 1), 1)
	end = month_bounds(start)[1]
	return {
		"months": [
			{"label": row.get("label") or "", "year": row.get("year"), "primary": money(row.get("primary"))}
			for row in last
		],
		"average": average,
		"growth_pct": growth,
		"amount": money(average * (1 + growth / 100)),
		"from_date": start,
		"to_date": end,
		"period_label": month_label(start),
	}


def _recent(rows, limit=RECENT_LIMIT) -> list:
	def key(row):
		return (as_date(row.get("date")) or date.min, clean_text(row.get("name")))

	return sorted(rows or [], key=key, reverse=True)[:limit]


def achievement_tone(pct) -> str:
	"""Green at 100% or more, amber from 70, red below that. No target stays neutral."""
	if pct is None or pct == "":
		return "neutral"
	shown = float(pct)
	if shown >= 100:
		return "green"
	if shown >= 70:
		return "amber"
	return "red"


def cover_tone(days) -> str:
	"""Days of stock cover. Green is 7 to 30. Amber is under 7 or 30 to 45. Red is 0 or over 45."""
	if days is None or days == "":
		return "neutral"
	shown = float(days)
	if shown <= 0 or shown > 45:
		return "red"
	if shown < 7 or shown > 30:
		return "amber"
	return "green"


def billing_tone(days) -> str:
	"""How long since the last submitted invoice. No invoice is red."""
	if days is None or days == "":
		return "red"
	shown = int(days)
	if shown <= 7:
		return "green"
	if shown <= 15:
		return "amber"
	return "red"


def visit_tone(due, today) -> str:
	"""Red when the visit is overdue or not scheduled, amber on the due day, green after that."""
	due_day = as_date(due)
	today_day = as_date(today)
	if not due_day or not today_day:
		return "red"
	delta = (due_day - today_day).days
	if delta < 0:
		return "red"
	if delta == 0:
		return "amber"
	return "green"


def overdue_tone(amount) -> str:
	return "red" if float(amount or 0) > 0 else "green"


def days_of_cover(closing_qty, secondary_qty, period_days) -> float | None:
	"""Closing stock divided by the daily secondary rate. No statement returns None."""
	if closing_qty is None or secondary_qty is None:
		return None
	closing = float(closing_qty)
	secondary = float(secondary_qty)
	if closing <= 0:
		return 0.0
	if secondary <= 0:
		return 999.0
	span = int(period_days or 0)
	if span < 1:
		span = 30
	return round(closing / (secondary / span), 1)


def product_pace(recent, prior) -> str:
	"""Fast when recent sales hold up, slow when they fall, no-movement when nothing sold lately."""
	if float(recent or 0) <= 0:
		return "no-movement"
	if float(prior or 0) <= 0 or float(recent) >= float(prior):
		return "fast"
	return "slow"


def worst_tone(*tones) -> str:
	rank = {"neutral": 0, "green": 1, "amber": 2, "red": 3}
	chosen = "neutral"
	for tone in tones:
		if rank.get(tone, 0) >= rank.get(chosen, 0):
			chosen = tone or "neutral"
	return chosen


def month_target_progress(primary_mtd, target) -> dict:
	"""This month's primary against the whole-customer target, when one is set."""
	target = target or {}
	name = clean_text(target.get("name")) or None
	raw = target.get("target_amount")
	if raw in (None, "") or float(raw or 0) <= 0:
		return {"name": name, "target_amount": None, "achievement_pct": None, "tone": "neutral", "achieved": money(primary_mtd)}
	amount = money(raw)
	pct = round(float(primary_mtd or 0) / amount * 100, 2) if amount else None
	return {
		"name": name,
		"target_amount": amount,
		"achievement_pct": pct,
		"tone": achievement_tone(pct),
		"achieved": money(primary_mtd),
		"target_source": clean_text(target.get("target_source")) or None,
	}


def choose_month_target(rows, month_start) -> dict | None:
	"""The target Overview shows for a month.

	The form stores whatever day was picked in target_month. from_date is the
	first of that month. Either date puts the row in the month. A target with
	no item group and no brand wins over a filtered one.
	"""
	start = as_date(month_start)
	if not start:
		return None
	start = start.replace(day=1)
	matches = []
	for row in rows or []:
		if clean_text(row.get("period_type") or "Monthly") not in ("", "Monthly"):
			continue
		from_date = as_date(row.get("from_date"))
		picked = as_date(row.get("target_month"))
		in_month = (from_date and (from_date.year, from_date.month) == (start.year, start.month)) or (
			picked and (picked.year, picked.month) == (start.year, start.month)
		)
		if in_month:
			matches.append(row)
	whole = [row for row in matches if not clean_text(row.get("item_group")) and not clean_text(row.get("brand"))]
	chosen = (whole or matches)[:1]
	if not chosen:
		return None
	row = chosen[0]
	return {
		"name": clean_text(row.get("name")),
		"target_amount": row.get("target_amount"),
		"target_source": clean_text(row.get("target_source")) or None,
		"from_date": as_date(row.get("from_date")) or start,
		"to_date": as_date(row.get("to_date")),
		"recommended_amount": row.get("recommended_amount"),
		"set_by": clean_text(row.get("set_by")) or None,
		"set_on": row.get("set_on"),
	}


def primary_for_month(invoices, month_start) -> float:
	"""Submitted sales for one calendar month.

	Rows that carry rounded_total or grand_total use the shared primary total:
	returns are left out, and the amount is the rounded total or else the grand
	total. Older bundles that only stored a net amount still subtract a credit note.
	"""
	start, end = month_bounds(month_start)
	if not start:
		return 0.0
	return primary_between(invoices, start, end)


def primary_between(invoices, start, end) -> float:
	from melliflous_branding.sales_sync import primary_total, rows_use_canonical

	start_d, end_d = as_date(start), as_date(end)
	if rows_use_canonical(invoices):
		return primary_total(invoices, start=start_d, end=end_d)
	total = 0.0
	for row in invoices or []:
		if int(row.get("docstatus") or 1) != 1:
			continue
		posted = as_date(row.get("posting_date"))
		if not posted or (start_d and posted < start_d) or (end_d and posted > end_d):
			continue
		raw = row.get("amount")
		if raw in (None, ""):
			raw = row.get("base_net_total")
		if raw in (None, ""):
			raw = row.get("net_total")
		total += signed_amount(raw, row.get("is_return"))
	return money(total)


def target_history(rows, invoices, today) -> list:
	"""Every monthly target, newest first, scored with the same helper as Overview."""
	months = {}
	for row in rows or []:
		anchor = as_date(row.get("from_date")) or as_date(row.get("target_month"))
		if not anchor:
			continue
		start = anchor.replace(day=1)
		months.setdefault(start, []).append(row)
	history = []
	for start in sorted(months, reverse=True):
		chosen = choose_month_target(months[start], start)
		if not chosen:
			continue
		_start, _end = month_bounds(start)
		today_d = as_date(today)
		if today_d and (_start.year, _start.month) == (today_d.year, today_d.month) and today_d < _end:
			_end = today_d
		achieved = primary_between(invoices, _start, _end)
		progress = month_target_progress(achieved, chosen)
		history.append(
			{
				"name": chosen.get("name"),
				"doctype": "Customer Primary Target",
				"title": f"{MONTHS[start.month - 1]} {start.year}",
				"date": start.isoformat(),
				"status": chosen.get("target_source") or "Target",
				"from_date": start.isoformat(),
				"to_date": chosen.get("to_date").isoformat() if chosen.get("to_date") else "",
				"target_amount": progress.get("target_amount"),
				"achieved": progress.get("achieved"),
				"achievement_pct": progress.get("achievement_pct"),
				"tone": progress.get("tone"),
				"percent": progress.get("achievement_pct"),
				"detail": progress.get("target_amount"),
			}
		)
	return history


def secondary_from_lines(rows) -> dict:
	"""Submitted van item lines by month. Leave blank is left out, not stored as zero."""
	blank = {"leave blank", "amount only"}
	totals = {}
	for row in rows or []:
		if clean_text(row.get("entry_mode")).casefold() in blank:
			continue
		if int(row.get("docstatus") or 1) != 1:
			continue
		day = as_date(row.get("date"))
		if not day:
			continue
		quantity = float(row.get("qty") or 0)
		amount = float(row.get("amount") or 0)
		if not amount:
			amount = quantity * float(row.get("rate") or 0)
		if quantity == 0 and amount == 0:
			continue
		key = (day.year, day.month)
		slot = totals.setdefault(key, {"amount": 0.0, "qty": 0.0})
		slot["amount"] += amount
		slot["qty"] += quantity
	return totals


def _vans_from_reports(reports, company="") -> list:
	"""A van row for each report, so the shared secondary total can see the link."""
	vans = []
	seen = set()
	for row in reports or []:
		code = clean_text(row.get("van"))
		if not code or code in seen:
			continue
		seen.add(code)
		van = {
			"name": code,
			"code": code,
			"distributor": row.get("distributor") or "",
			"territory": row.get("territory") or "",
		}
		booked = clean_text(row.get("company")) or clean_text(company)
		if booked:
			van["company"] = booked
		vans.append(van)
	return vans


def build_dashboard(bundle, today, growth_pct=GROWTH_DEFAULT, settings=None) -> dict:
	"""KPIs, the 12-month chart, the buying pattern, and the lists for Distributor 360."""
	bundle = bundle or {}
	today = as_date(today)
	company = clean_text(bundle.get("company"))
	customer = clean_text(bundle.get("customer"))
	months = trailing_months(today, CHART_MONTHS)
	window_start = months[0]
	window_end = month_bounds(months[-1])[1]
	invoices = [row for row in bundle.get("invoices") or [] if _in_company(row, company)]
	lines = [row for row in bundle.get("lines") or [] if _in_company(row, company)]
	statements = [row for row in bundle.get("statements") or [] if _in_company(row, company)]
	visits = [row for row in bundle.get("visits") or [] if not company or _in_company(row, company)]
	complaints = [row for row in bundle.get("complaints") or [] if _in_company(row, company)]
	payments = [row for row in bundle.get("payments") or [] if _in_company(row, company)]
	quotations = [row for row in bundle.get("quotations") or [] if _in_company(row, company)]
	sales_orders = [row for row in bundle.get("sales_orders") or [] if _in_company(row, company)]
	draft_invoices = [row for row in bundle.get("draft_invoices") or [] if _in_company(row, company)]

	primary = {}
	for start in months:
		_month_start, month_end = month_bounds(start)
		if today and (start.year, start.month) == (today.year, today.month) and today < month_end:
			month_end = today
		primary[(start.year, start.month)] = primary_between(invoices, _month_start, month_end)

	secondary = {}
	filed = set()
	van_lines = None
	linked_reports = bundle.get("van_reports") or []
	if linked_reports:
		from melliflous_branding.sales_sync import secondary_picture

		picture = secondary_picture(
			bundle.get("vans") or _vans_from_reports(linked_reports, company),
			linked_reports,
			company=company,
			customer=customer,
			territory=clean_text(bundle.get("territory")),
			start=window_start,
			end=window_end,
		)
		for day_text, amount in picture["by_day"].items():
			day = as_date(day_text)
			if not day:
				continue
			if today and (day.year, day.month) == (today.year, today.month) and day > today:
				continue
			key = (day.year, day.month)
			filed.add(key)
			secondary[key] = money(secondary.get(key, 0) + amount)
		van_lines = {}
	elif "van_sales" in bundle:
		van_lines = secondary_from_lines(bundle.get("van_sales"))
		for key, slot in van_lines.items():
			filed.add(key)
			secondary[key] = slot["amount"]
	else:
		for row in statements:
			start = as_date(row.get("from_date"))
			if not start:
				continue
			key = (start.year, start.month)
			filed.add(key)
			secondary[key] = secondary.get(key, 0) + float(row.get("total_secondary_value") or 0)

	chart = []
	for start in months:
		key = (start.year, start.month)
		chart.append(
			{
				"month": start,
				"label": MONTHS[start.month - 1],
				"year": start.year,
				"primary": money(primary.get(key, 0)),
				"secondary": money(secondary[key]) if key in filed else None,
			}
		)

	latest_statement = None
	for row in statements:
		start = as_date(row.get("from_date"))
		if not start:
			continue
		if latest_statement is None or start > latest_statement[0]:
			latest_statement = (start, row)

	last_sale = _latest_sale(invoices)
	profile = bundle.get("profile") or None
	last_visit = as_date(profile.get("last_visit_date")) if profile else None
	if last_visit is None:
		visit_dates = [as_date(row.get("visit_date")) for row in visits]
		visit_dates = [day for day in visit_dates if day]
		last_visit = max(visit_dates) if visit_dates else None

	if "outstanding" in bundle and bundle.get("outstanding") is not None:
		outstanding = money(bundle.get("outstanding"))
	else:
		outstanding = money(sum(float(row.get("outstanding") or 0) for row in invoices))
	if "overdue_amount" in bundle and bundle.get("overdue_amount") is not None:
		overdue_amount = money(bundle.get("overdue_amount"))
	else:
		overdue_amount = money(
			sum(
				float(row.get("outstanding") or 0)
				for row in invoices
				if float(row.get("outstanding") or 0) > 0
				and as_date(row.get("due_date"))
				and as_date(row.get("due_date")) < today
			)
		)
	if bundle.get("open_complaints") is not None:
		open_complaints = int(bundle.get("open_complaints") or 0)
	else:
		open_complaints = sum(1 for row in complaints if clean_text(row.get("status")) in OPEN_COMPLAINTS)

	line_months = {}
	products = {}
	for line in lines:
		posting = as_date(line.get("posting_date"))
		if not posting or posting < window_start or posting > window_end:
			continue
		item = clean_text(line.get("item"))
		if not item:
			continue
		amount = signed_amount(line.get("amount"), line.get("is_return"))
		quantity = signed_amount(
			line.get("stock_qty") if line.get("stock_qty") is not None else line.get("qty"),
			line.get("is_return"),
		)
		key = (posting.year, posting.month)
		line_months[key] = line_months.get(key, 0) + amount
		bucket = products.setdefault(item, {"item": item, "item_name": "", "qty": 0.0, "amount": 0.0, "months": {}})
		if clean_text(line.get("item_name")):
			bucket["item_name"] = clean_text(line.get("item_name"))
		bucket["qty"] += quantity
		bucket["amount"] += amount
		bucket["months"][key] = bucket["months"].get(key, 0) + amount

	ranked = sorted(
		(row for row in products.values() if row["amount"] > 0),
		key=lambda row: (-row["amount"], row["item"]),
	)
	line_total = sum(row["amount"] for row in ranked) or 0
	recent_keys = [(start.year, start.month) for start in months[-3:]]
	prior_keys = [(start.year, start.month) for start in months[-6:-3]]
	product_rows = []
	for row in ranked[:TOP_PRODUCTS]:
		recent_amount = sum(row["months"].get(key, 0) for key in recent_keys)
		prior_amount = sum(row["months"].get(key, 0) for key in prior_keys)
		product_rows.append(
			{
				"item": row["item"],
				"item_name": row["item_name"] or row["item"],
				"qty": qty(row["qty"]),
				"amount": money(row["amount"]),
				"share": round(row["amount"] / line_total * 100, 2) if line_total else 0.0,
				"recent_amount": money(recent_amount),
				"prior_amount": money(prior_amount),
				"pace": product_pace(recent_amount, prior_amount),
			}
		)
	mix_items = []
	for row in ranked[:MIX_PRODUCTS]:
		shares = []
		for start in months:
			key = (start.year, start.month)
			base = line_months.get(key) or 0
			if not base:
				shares.append(None)
			else:
				shares.append(round(row["months"].get(key, 0) / base * 100, 2))
		mix_items.append({"item": row["item"], "item_name": row["item_name"] or row["item"], "shares": shares})

	orders = []
	for row in invoices:
		if as_flag(row.get("is_return")):
			continue
		posting = as_date(row.get("posting_date"))
		if not posting or posting < window_start or posting > window_end:
			continue
		orders.append(row)
	orders.sort(key=lambda row: (as_date(row.get("posting_date")), clean_text(row.get("name"))))
	order_count = len(orders)
	order_total = sum(signed_amount(row.get("amount"), 0) for row in orders)
	if order_count >= 2:
		gaps = [
			(as_date(orders[index + 1].get("posting_date")) - as_date(orders[index].get("posting_date"))).days
			for index in range(order_count - 1)
		]
		average_gap = round(sum(gaps) / len(gaps), 1)
	else:
		average_gap = None

	currency = clean_text(bundle.get("currency"))
	statement_row = latest_statement[1] if latest_statement else None
	period_days = None
	if statement_row and statement_row.get("from_date") and statement_row.get("to_date"):
		period_days = (as_date(statement_row.get("to_date")) - as_date(statement_row.get("from_date"))).days + 1
	cover = None
	if statement_row is not None:
		cover = days_of_cover(
			statement_row.get("total_closing_qty"),
			statement_row.get("total_secondary_qty"),
			period_days,
		)
	primary_mtd = chart[-1]["primary"] if chart else 0.0
	target_progress = month_target_progress(primary_mtd, bundle.get("current_target"))
	settings = settings or {}
	recommendation = recommended_monthly_target(
		[row["primary"] for row in chart[-6:]],
		settings.get("growth_factor"),
		settings.get("default_amount"),
	)
	target_source = clean_text((bundle.get("current_target") or {}).get("target_source")) or None
	no_submitted = last_sale is None and money(sum(row["primary"] for row in chart)) == 0
	signals = {
		"primary_mtd": primary_mtd,
		"primary_tone": target_progress["tone"],
		"target_amount": target_progress["target_amount"],
		"target_name": target_progress["name"],
		"achievement_pct": target_progress["achievement_pct"],
		"recommended_amount": recommendation["amount"],
		"recommendation_basis": recommendation["basis"],
		"target_source": target_source,
		"target_source_tone": "blue" if target_source == "Manual" else "green" if target_source == "Recommended" else "neutral",
		"secondary_mtd": None if not chart else chart[-1]["secondary"],
		"cover_days": cover,
		"cover_tone": cover_tone(cover),
		"billing_tone": billing_tone(None if not last_sale else (today - as_date(last_sale.get("posting_date"))).days),
		"visit_tone": visit_tone(profile.get("next_visit_due") if profile else None, today),
		"overdue_tone": overdue_tone(overdue_amount),
		"no_submitted_invoices": no_submitted,
	}
	documents = present_documents(bundle.get("documents"), today)
	billing_status = clean_billing_status(bundle.get("billing_status") or "Active")
	return {
		"customer": customer,
		"customer_name": clean_text(bundle.get("customer_name")) or customer,
		"company": company,
		"currency": currency,
		"profile": _profile_view(profile),
		"last_billing": None
		if not last_sale
		else {
			"name": last_sale.get("name"),
			"posting_date": as_date(last_sale.get("posting_date")),
			"amount": money(signed_amount(last_sale.get("amount"), 0)),
		},
		"primary_mtd": primary_mtd,
		"signals": signals,
		"primary_3m": money(sum(row["primary"] for row in chart[-3:])),
		"primary_12m": money(sum(row["primary"] for row in chart)),
		"secondary_sales": (
			None if not chart or chart[-1]["secondary"] is None else chart[-1]["secondary"]
		)
		if van_lines is not None
		else (None if not statement_row else money(statement_row.get("total_secondary_value"))),
		"secondary_qty": (
			None
			if van_lines is None or not months or (months[-1].year, months[-1].month) not in van_lines
			else qty(van_lines[(months[-1].year, months[-1].month)]["qty"])
		)
		if van_lines is not None
		else (None if not statement_row else qty(statement_row.get("total_secondary_qty"))),
		"closing_qty": None if not statement_row else qty(statement_row.get("total_closing_qty")),
		"closing_value": None if not statement_row else money(statement_row.get("total_closing_value")),
		"statement_month": None if not latest_statement else latest_statement[0],
		"statement_name": None if not statement_row else statement_row.get("name"),
		"counters": None if not profile else clean_count(profile.get("counters"), "Counters served"),
		"last_visit": last_visit,
		"days_since_order": None
		if not last_sale
		else (today - as_date(last_sale.get("posting_date"))).days,
		"open_complaints": open_complaints,
		"outstanding": outstanding,
		"overdue_amount": overdue_amount,
		"billing_status": billing_status,
		"division": clean_text(bundle.get("customer_division")),
		"block_reason": "" if billing_status == "Active" else clean_text(bundle.get("block_reason")),
		"documents": documents,
		"document_summary": document_summary(documents),
		"chart": chart,
		"suggestion": target_suggestion(chart, today, growth_pct),
		"recommendation": recommendation,
		"products": product_rows,
		"mix": {
			"months": [{"label": MONTHS[start.month - 1], "year": start.year} for start in months],
			"items": mix_items,
		},
		"buying": {
			"order_count": order_count,
			"average_order_value": money(order_total / order_count) if order_count else 0.0,
			"average_days_between": average_gap,
			"orders_per_month": round(order_count / CHART_MONTHS, 2),
		},
		"quotations": summarize_quotations(quotations),
		"tabs": {
			"invoices": _recent([_invoice_tab(row) for row in invoices if not as_flag(row.get("is_return"))]),
			"draft_invoices": _recent(
				[_selling_tab(row, "Sales Invoice", "posting_date") for row in draft_invoices if not as_flag(row.get("is_return"))]
			),
			"credit_notes": _recent([_invoice_tab(row) for row in invoices if as_flag(row.get("is_return"))]),
			"payments": _recent([_payment_tab(row) for row in payments]),
			"quotations": _recent([_selling_tab(row, "Quotation") for row in quotations]),
			"sales_orders": _recent([_selling_tab(row, "Sales Order") for row in sales_orders]),
			"visits": _recent([_visit_tab(row) for row in visits]),
			"statements": _recent([_statement_tab(row) for row in statements]),
			"complaints": _recent([_complaint_tab(row) for row in complaints]),
		},
	}


def fill_assignments(profile, customer=None, sales_team=None) -> dict:
	"""Use the profile first. Empty fields fall back to the Customer."""
	row = dict(profile or {})
	customer = customer or {}
	team = [clean_text(name) for name in (sales_team or []) if clean_text(name)]
	if not clean_text(row.get("account_manager")):
		row["account_manager"] = clean_text(customer.get("account_manager"))
	if not clean_text(row.get("sales_person")) and team:
		row["sales_person"] = team[0]
	row["sales_team"] = team
	row["salesmen"] = []
	for name in [clean_text(row.get("sales_person")), clean_text(row.get("salesman"))] + team:
		if name and name not in row["salesmen"]:
			row["salesmen"].append(name)
	return row


def missing_account_manager(rows) -> list:
	return [row for row in rows or [] if not clean_text((row or {}).get("account_manager"))]


def address_lines(text) -> list:
	"""Split a stored address on <br> tags. Other markup stays plain text."""
	raw = str(text or "")
	parts = []
	cursor = 0
	lower = raw.casefold()
	while True:
		start = lower.find("<br", cursor)
		if start < 0:
			parts.append(raw[cursor:])
			break
		parts.append(raw[cursor:start])
		end = raw.find(">", start)
		cursor = len(raw) if end < 0 else end + 1
	return [part.strip() for part in parts if part.strip()]


def linked_vans(vans, beats, customer, company=None) -> list:
	"""Vans whose distributor is this customer, plus vans named on this customer's beats."""
	customer = clean_text(customer)
	company = clean_text(company)
	beat_vans = {
		clean_text(row.get("van"))
		for row in beats or []
		if clean_text(row.get("distributor")) == customer and clean_text(row.get("van"))
	}
	found = []
	seen = set()
	for van in vans or []:
		name = clean_text(van.get("name") or van.get("code"))
		code = clean_text(van.get("code"))
		if not name or name in seen:
			continue
		if str(van.get("hidden") or "").strip() in {"1", "True", "true"}:
			continue
		if company and clean_text(van.get("company")) and clean_text(van.get("company")) != company:
			continue
		if clean_text(van.get("distributor")) != customer and name not in beat_vans and code not in beat_vans:
			continue
		team = []
		for person in [van.get("sales_officer")] + list(van.get("team") or []):
			label = clean_text(person)
			if label and label not in team and label != clean_text(van.get("dedicated_sr")):
				team.append(label)
		found.append(
			{
				"name": name,
				"status": clean_text(van.get("status")),
				"dedicated_sr": clean_text(van.get("dedicated_sr")),
				"team": team,
			}
		)
		seen.add(name)
	return found


def people_with_van_team(people, vans) -> list:
	"""Add each van SR and team member once."""
	rows = []
	seen = set()
	for row in people or []:
		name = clean_text((row or {}).get("name"))
		if not name or name in seen:
			continue
		rows.append({"role": clean_text(row.get("role")), "name": name})
		seen.add(name)
	for van in vans or []:
		for role, name in [("Van SR", van.get("dedicated_sr"))] + [("Van team", person) for person in van.get("team") or []]:
			label = clean_text(name)
			if label and label not in seen:
				rows.append({"role": role, "name": label})
				seen.add(label)
	return rows


def profile_save_payload(doc) -> dict:
	"""What Save returns to Distributor 360. The card reloads, and still reads these fields."""
	data = doc.as_dict() if hasattr(doc, "as_dict") else doc
	if not isinstance(data, dict):
		return {"profile": None}
	return {"profile": _profile_view(data)}


def _profile_view(profile):
	if not profile:
		return None
	return {
		"name": profile.get("name") or profile.get("customer"),
		"company": clean_text(profile.get("company")),
		"account_manager": clean_text(profile.get("account_manager")),
		"sales_person": clean_text(profile.get("sales_person")),
		"salesman": clean_text(profile.get("salesman")),
		"sales_team": list(profile.get("sales_team") or []),
		"salesmen": list(profile.get("salesmen") or []),
		"territory": clean_text(profile.get("territory")),
		"area": clean_text(profile.get("area")),
		"counters": clean_count(profile.get("counters"), "Counters served"),
		"visit_frequency": clean_text(profile.get("visit_frequency")),
		"last_visit_date": as_date(profile.get("last_visit_date")),
		"next_visit_due": as_date(profile.get("next_visit_due")),
		"is_active": 1 if as_flag(profile.get("is_active", 1)) or profile.get("is_active") in (None, "") else 0,
		"notes": clean_text(profile.get("notes")),
		"firm_name": clean_text(profile.get("firm_name")),
		"gstin": clean_text(profile.get("gstin")),
		"fssai": clean_text(profile.get("fssai")),
		"pan": clean_text(profile.get("pan")),
		"bank_name": clean_text(profile.get("bank_name")),
		"bank_account": clean_text(profile.get("bank_account")),
		"ifsc": clean_text(profile.get("ifsc")),
		"security_cheque_no": clean_text(profile.get("security_cheque_no")),
		"security_cheque_bank": clean_text(profile.get("security_cheque_bank")),
		"security_cheque_amount": money(profile.get("security_cheque_amount")),
		"security_cheque_returned": 1 if as_flag(profile.get("security_cheque_returned")) else 0,
		"security_cheque_returned_on": as_date(profile.get("security_cheque_returned_on")),
		"exit_date": as_date(profile.get("exit_date")),
		"exit_reason": clean_text(profile.get("exit_reason")),
		"settlement_note": clean_text(profile.get("settlement_note")),
	}


def quote_tone(status, docstatus=1) -> str:
	"""Draft grey, Open blue, Ordered green, Lost and Expired red."""
	if int(docstatus or 0) == 0 or clean_text(status) in ("", "Draft"):
		return "grey"
	label = clean_text(status)
	if label in ("Lost", "Expired", "Cancelled"):
		return "red"
	if label == "Ordered":
		return "green"
	return "blue"


def summarize_quotations(rows) -> dict:
	"""Drafts and submitted quotations. Cancelled documents are left out. Value is the net total."""
	kept = []
	for row in rows or []:
		if int(row.get("docstatus") or 0) == 2:
			continue
		kept.append(row)
	counts = {}
	value = 0.0
	drafts = 0
	submitted = 0
	for row in kept:
		docstatus = int(row.get("docstatus") or 0)
		if docstatus == 0:
			drafts += 1
			label = "Draft"
		else:
			submitted += 1
			label = clean_text(row.get("status")) or "Open"
		counts[label] = counts.get(label, 0) + 1
		value += float(row.get("amount") or 0)
	order = ("Draft", "Open", "Replied", "Ordered", "Lost", "Expired", "Cancelled")
	pills = []
	seen = set()
	for label in list(order) + [label for label in counts if label not in order]:
		if label in seen or label not in counts:
			continue
		seen.add(label)
		pills.append(
			{
				"status": label,
				"count": counts[label],
				"tone": quote_tone(label, 0 if label == "Draft" else 1),
			}
		)
	return {
		"draft_count": drafts,
		"submitted_count": submitted,
		"count": len(kept),
		"total_value": money(value),
		"pills": pills,
	}


def _selling_tab(row, doctype, date_field="transaction_date") -> dict:
	docstatus = int(row.get("docstatus") or 0)
	status = clean_text(row.get("status"))
	text = status
	tone = ""
	if doctype == "Quotation":
		if docstatus == 0:
			status = "Draft"
		tone = quote_tone(status, docstatus)
		text = status
	elif doctype == "Sales Invoice" and docstatus == 0:
		text = "Draft — not counted"
		tone = "grey"
		status = "Draft"
	elif docstatus == 0 and not text:
		text = "Draft"
		status = "Draft"
	return {
		"doctype": doctype,
		"name": row.get("name"),
		"date": as_date(row.get(date_field) or row.get("posting_date")),
		"amount": money(row.get("amount")),
		"text": text,
		"status": status,
		"tone": tone,
	}


def _invoice_tab(row) -> dict:
	return {
		"doctype": "Sales Invoice",
		"name": row.get("name"),
		"date": as_date(row.get("posting_date")),
		"amount": money(signed_amount(row.get("amount"), row.get("is_return"))),
		"text": "",
	}


def _payment_tab(row) -> dict:
	draft = int(row.get("docstatus") or 1) == 0
	return {
		"doctype": "Payment Entry",
		"name": row.get("name"),
		"date": as_date(row.get("posting_date")),
		"amount": money(row.get("amount")),
		"text": "Draft" if draft else clean_text(row.get("status")),
		"status": "Draft" if draft else clean_text(row.get("status")),
		"tone": "grey" if draft else "green",
	}


def _visit_tab(row) -> dict:
	who = clean_text(row.get("salesman")) or clean_text(row.get("sales_person"))
	return {
		"doctype": "Distributor Visit",
		"name": row.get("name"),
		"date": as_date(row.get("visit_date")),
		"amount": money(row.get("order_amount")),
		"text": who,
	}


def _statement_tab(row) -> dict:
	return {
		"doctype": "Distributor Stock Statement",
		"name": row.get("name"),
		"date": as_date(row.get("from_date")),
		"amount": money(row.get("total_secondary_value")),
		"text": month_label(row.get("from_date")),
	}


def _complaint_tab(row) -> dict:
	return {
		"doctype": "Distributor Complaint",
		"name": row.get("name"),
		"date": as_date(row.get("complaint_date")),
		"amount": None,
		"text": " · ".join(
			part
			for part in (clean_text(row.get("complaint_type")), clean_text(row.get("status")), clean_text(row.get("item")))
			if part
		),
	}


def classify_distributor(profile, facts, today, no_order_days) -> list:
	"""Reasons this distributor belongs on the follow-up list. Empty means leave them off."""
	facts = facts or {}
	today = as_date(today)
	reasons = []
	active = as_flag(profile.get("is_active", 1)) or profile.get("is_active") in (None, "")
	if active:
		last_visit = as_date(profile.get("last_visit_date"))
		due = as_date(profile.get("next_visit_due"))
		if not last_visit:
			reasons.append({"key": "Visit", "label": "No visit yet"})
		elif due and due < today:
			reasons.append({"key": "Visit", "label": "Overdue visit"})
	last_order = as_date(facts.get("last_order_date"))
	if not last_order:
		reasons.append({"key": "Order", "label": "No order yet"})
	else:
		days = (today - last_order).days
		if days > no_order_days:
			reasons.append({"key": "Order", "label": f"No order in {days} days"})
	pct = facts.get("achievement_pct")
	if pct is not None and float(pct) < ACHIEVEMENT_FLOOR:
		reasons.append({"key": "Target", "label": "Target below 70%"})
	open_count = int(facts.get("open_complaints") or 0)
	if open_count == 1:
		reasons.append({"key": "Complaint", "label": "Open complaint"})
	elif open_count > 1:
		reasons.append({"key": "Complaint", "label": f"{open_count} open complaints"})
	overdue = float(facts.get("overdue_amount") or 0)
	if overdue > 0:
		reasons.append({"key": "Receivable", "label": "Overdue receivable"})
	return reasons


def clean_follow_up_filters(filters) -> dict:
	if isinstance(filters, str):
		filters = json.loads(filters or "{}")
	filters = filters or {}
	reason = clean_text(filters.get("reason")) or None
	if reason and reason not in {"Visit", "Order", "Target", "Complaint", "Receivable"}:
		raise DistributorError("Reason has to be Visit, Order, Target, Complaint, or Receivable.")
	return {
		"company": clean_text(filters.get("company")) or None,
		"account_manager": clean_text(filters.get("account_manager")) or None,
		"sales_person": clean_text(filters.get("sales_person")) or None,
		"no_order_days": clean_days(filters.get("no_order_days")),
		"include_inactive": as_flag(filters.get("include_inactive")),
		"reason": reason,
	}


def follow_up_rows(profiles, facts_by_customer, filters, viewer, today) -> dict:
	filters = clean_follow_up_filters(filters)
	today = as_date(today)
	rows = []
	for profile in profiles or []:
		if not can_see_profile(viewer, profile):
			continue
		if filters["company"] and clean_text(profile.get("company")) != filters["company"]:
			continue
		if filters["account_manager"] and clean_text(profile.get("account_manager")) != filters["account_manager"]:
			continue
		if filters["sales_person"] and clean_text(profile.get("sales_person")) != filters["sales_person"]:
			continue
		active = as_flag(profile.get("is_active", 1)) or profile.get("is_active") in (None, "")
		if not filters["include_inactive"] and not active:
			continue
		customer = clean_text(profile.get("customer"))
		facts = (facts_by_customer or {}).get(customer) or {}
		reasons = classify_distributor(profile, facts, today, filters["no_order_days"])
		if filters["reason"] and not any(reason["key"] == filters["reason"] for reason in reasons):
			continue
		if not reasons:
			continue
		last_order = as_date(facts.get("last_order_date"))
		days_since = None if not last_order else (today - last_order).days
		pct = None if facts.get("achievement_pct") is None else round(float(facts.get("achievement_pct") or 0), 2)
		due = as_date(profile.get("next_visit_due"))
		achievement_colour = "neutral" if pct is None else achievement_tone(pct)
		order_colour = billing_tone(days_since)
		visit_colour = visit_tone(due, today)
		money_colour = overdue_tone(facts.get("overdue_amount"))
		rows.append(
			{
				"distributor": customer,
				"distributor_name": clean_text(profile.get("customer_name")) or customer,
				"company": clean_text(profile.get("company")),
				"account_manager": clean_text(profile.get("account_manager")),
				"sales_person": clean_text(profile.get("sales_person")),
				"salesman": clean_text(profile.get("salesman")),
				"territory": clean_text(profile.get("territory")),
				"area": clean_text(profile.get("area")),
				"last_visit": as_date(profile.get("last_visit_date")),
				"next_visit_due": due,
				"days_since_order": days_since,
				"achievement_pct": pct,
				"achievement_tone": achievement_colour,
				"order_tone": order_colour,
				"visit_tone": visit_colour,
				"overdue_tone": money_colour,
				"row_tone": worst_tone(achievement_colour, order_colour, visit_colour, money_colour),
				"open_complaints": int(facts.get("open_complaints") or 0),
				"overdue_amount": money(facts.get("overdue_amount")),
				"reasons": " · ".join(reason["label"] for reason in reasons),
				"reason_keys": [reason["key"] for reason in reasons],
			}
		)
	rows.sort(key=lambda row: (row["distributor_name"].lower(), row["distributor"].lower()))
	return {
		"columns": follow_up_columns(),
		"rows": rows,
		"summary": follow_up_summary(rows),
		"message": "Nothing needs a follow-up." if not rows else "Distributors that need a call, an order, or a fix.",
		"no_order_days": filters["no_order_days"],
	}


def follow_up_columns() -> list:
	return [
		{"label": "Distributor", "fieldname": "distributor", "fieldtype": "Link", "options": "Customer", "width": 180},
		{"label": "Company", "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 160},
		{
			"label": "Account Manager",
			"fieldname": "account_manager",
			"fieldtype": "Link",
			"options": "User",
			"width": 160,
		},
		{
			"label": "Sales Person",
			"fieldname": "sales_person",
			"fieldtype": "Link",
			"options": "Sales Person",
			"width": 140,
		},
		{"label": "Territory", "fieldname": "territory", "fieldtype": "Link", "options": "Territory", "width": 120},
		{"label": "Last Visit", "fieldname": "last_visit", "fieldtype": "Date", "width": 110},
		{"label": "Next Visit Due", "fieldname": "next_visit_due", "fieldtype": "Date", "width": 130},
		{"label": "Days Since Order", "fieldname": "days_since_order", "fieldtype": "Int", "width": 140},
		{"label": "Achievement %", "fieldname": "achievement_pct", "fieldtype": "Percent", "width": 130},
		{"label": "Open Complaints", "fieldname": "open_complaints", "fieldtype": "Int", "width": 140},
		{"label": "Overdue Amount", "fieldname": "overdue_amount", "fieldtype": "Currency", "width": 140},
		{"label": "Reasons", "fieldname": "reasons", "fieldtype": "Data", "width": 320},
	]


def follow_up_summary(rows) -> list:
	overdue_amount = money(sum(float(row.get("overdue_amount") or 0) for row in rows or []))
	return [
		{"value": len(rows or []), "label": "Distributors", "datatype": "Int"},
		{
			"value": sum(1 for row in rows or [] if "Visit" in (row.get("reason_keys") or [])),
			"label": "Visit chase",
			"datatype": "Int",
		},
		{
			"value": sum(1 for row in rows or [] if "Complaint" in (row.get("reason_keys") or [])),
			"label": "Open complaints",
			"datatype": "Int",
		},
		{"value": overdue_amount, "label": "Overdue", "datatype": "Currency"},
	]


def workspace_shortcut(link) -> dict:
	kind = link["link_type"]
	row = {
		"label": link["label"],
		"link_to": link["link_to"],
		"type": kind,
		"icon": link["icon"],
		"color": "",
		"url": "",
		"stats_filter": "",
		"format": "",
		"doc_view": "List" if kind == "DocType" else "",
	}
	if kind == "Report":
		row["report_ref_doctype"] = link.get("report_ref_doctype") or ""
	return row


def workspace_block(link) -> dict:
	slug = link["link_to"].lower().replace(" ", "-")
	return {"id": f"mb-{slug}", "type": "shortcut", "data": {"shortcut_name": link["label"], "col": 12}}


def workspace_link(link) -> dict:
	kind = link["link_type"]
	return {
		"type": "Link",
		"label": link["label"],
		"link_type": kind,
		"link_to": link["link_to"],
		"hidden": 0,
		"is_query_report": 1 if kind == "Report" else 0,
		"link_count": 0,
		"onboard": 0,
		"dependencies": "",
	}


def merge_distributor_workspace(shortcuts, content, links) -> dict:
	"""Append distributor shortcuts once. Existing Team Files and target links stay put."""
	shortcuts = list(shortcuts or [])
	content = list(content or [])
	links = list(links or [])
	labels = {clean_text(row.get("label")) for row in shortcuts}
	block_names = set()
	for block in content:
		if isinstance(block, dict):
			block_names.add(clean_text((block.get("data") or {}).get("shortcut_name")))
	link_labels = {clean_text(row.get("label")) for row in links}
	changed = False
	for link in DISTRIBUTOR_LINKS:
		label = link["label"]
		if label not in labels:
			shortcuts.append(workspace_shortcut(link))
			labels.add(label)
			changed = True
		if label not in block_names:
			content.append(workspace_block(link))
			block_names.add(label)
			changed = True
		if label not in link_labels:
			if DISTRIBUTOR_CARD not in link_labels:
				links.append(
					{
						"type": "Card Break",
						"label": DISTRIBUTOR_CARD,
						"hidden": 0,
						"is_query_report": 0,
						"link_count": 0,
						"onboard": 0,
					}
				)
				link_labels.add(DISTRIBUTOR_CARD)
			links.append(workspace_link(link))
			link_labels.add(label)
			changed = True
	return {"shortcuts": shortcuts, "content": content, "links": links, "changed": changed}


def sidebar_item(link) -> dict:
	return {
		"added": 0,
		"child": 0,
		"collapsible": 0,
		"is_default_module": 0,
		"hidden": 0,
		"icon": link["icon"],
		"indent": 0,
		"keep_closed": 0,
		"label": link["label"],
		"link_to": link["link_to"],
		"link_type": link["link_type"],
		"open_in_new_tab": 0,
		"show_arrow": 0,
		"type": "Link",
		"url": "",
	}


def missing_sidebar_links(existing) -> list:
	have = {(link_type, link_to) for link_type, link_to in existing or []}
	return [sidebar_item(link) for link in DISTRIBUTOR_LINKS if (link["link_type"], link["link_to"]) not in have]


def clean_growth_factor(value, default=GROWTH_FACTOR_DEFAULT) -> float:
	"""Settings factor. 1.10 means the recommended target is 10% above the higher average."""
	if value is None or value == "":
		return float(default)
	try:
		number = float(value)
	except (TypeError, ValueError):
		raise DistributorError("Growth factor has to be a number.")
	if number <= 0 or number > 5:
		raise DistributorError("Growth factor has to be greater than 0 and at most 5.")
	return round(number, 4)


def mis_rag(pct) -> str:
	"""All-distributors achievement. Green from 90, amber from 60, red below. No target stays neutral.

	The single-distributor page keeps achievement_tone (100 / 70). This scale is only for the book.
	"""
	if pct is None or pct == "":
		return "neutral"
	shown = float(pct)
	if shown >= 90:
		return "green"
	if shown >= 60:
		return "amber"
	return "red"


def distributor_activity(profile_active, customer_disabled, last_invoice, today) -> dict:
	"""Active or inactive, and the rule that decided it.

	A distributor profile status wins when that field is set. Otherwise a disabled
	customer is inactive. With neither, no submitted invoice in 90 days is inactive.
	"""
	if profile_active not in (None, ""):
		active = 1 if as_flag(profile_active) else 0
		state = "active" if active else "inactive"
		return {"active": active, "rule": f"Distributor profile is {state}."}
	if customer_disabled not in (None, ""):
		if as_flag(customer_disabled):
			return {"active": 0, "rule": "Customer is disabled."}
		return {"active": 1, "rule": "Customer is not disabled."}
	last = as_date(last_invoice)
	today_day = as_date(today)
	if not last or not today_day or (today_day - last).days > INACTIVE_GAP_DAYS:
		return {"active": 0, "rule": "No submitted invoice in 90 days."}
	return {"active": 1, "rule": "A submitted invoice is within 90 days."}


def recommended_monthly_target(month_amounts, growth_factor=None, default_amount=None) -> dict:
	"""Monthly primary target from submitted invoice net totals.

	The basis is the higher of the last-three-month average and the last-six-month
	average, times the growth factor. A month with no submitted invoice counts as
	zero. Drafts never arrive here. No billing in those six months uses the default.
	"""
	factor = clean_growth_factor(growth_factor)
	fallback = money(0 if default_amount in (None, "") else default_amount)
	last6 = [money(value) for value in list(month_amounts or [])[-6:]]
	while len(last6) < 6:
		last6.insert(0, 0.0)
	last3 = last6[-3:]
	avg3 = money(sum(last3) / 3)
	avg6 = money(sum(last6) / 6)
	if not any(last6):
		return {
			"avg_3": avg3,
			"avg_6": avg6,
			"growth_factor": factor,
			"default_amount": fallback,
			"amount": fallback,
			"used_default": True,
			"basis": (
				"No submitted invoice in the last 6 months. "
				f"The recommended target is the default of {fallback:.2f}."
			),
			"months": last6,
		}
	peak = avg3 if avg3 >= avg6 else avg6
	amount = money(peak * factor)
	return {
		"avg_3": avg3,
		"avg_6": avg6,
		"growth_factor": factor,
		"default_amount": fallback,
		"amount": amount,
		"used_default": False,
		"basis": (
			f"Last 3-month average is {avg3:.2f}. Last 6-month average is {avg6:.2f}. "
			f"The higher average times growth {factor:g} is {amount:.2f}. "
			"Draft invoices are not included."
		),
		"months": last6,
	}


def plan_target_save(source, amount, recommended_amount, note=None) -> dict:
	"""Use the recommended figure, or the amount typed in. The note is optional."""
	chosen_source = clean_text(source)
	if chosen_source not in ("Manual", "Recommended"):
		raise DistributorError("Choose Use recommended or Enter manually.")
	recommended = money(recommended_amount or 0)
	if chosen_source == "Recommended":
		if recommended <= 0:
			raise DistributorError("There is no recommended target to apply.")
		target_amount = recommended
	else:
		target_amount = money(amount)
		if target_amount <= 0:
			raise DistributorError("Enter a target amount greater than zero.")
	return {
		"source": chosen_source,
		"target_amount": target_amount,
		"recommended_amount": recommended,
		"note": None if note is None else clean_text(note),
	}


def _profile_flag(profile, name):
	if isinstance(profile, dict):
		if name not in profile:
			return None
		return profile.get(name)
	return _field(profile, name)


def _mis_row(profile, facts, today, month_keys, settings) -> dict:
	customer = clean_text(_field(profile, "customer") or _field(profile, "name"))
	facts = facts or {}
	months_map = facts.get("months") or {}
	spark = [money(months_map.get(key, 0)) for key in month_keys]
	recommendation = recommended_monthly_target(
		spark,
		settings.get("growth_factor"),
		settings.get("default_amount"),
	)
	activity = distributor_activity(
		_profile_flag(profile, "is_active"),
		facts.get("disabled", None) if "disabled" in facts else None,
		facts.get("last_billing"),
		today,
	)
	primary_mtd = money(facts.get("primary_mtd"))
	raw_target = facts.get("target_amount")
	if raw_target in (None, "") or float(raw_target or 0) <= 0:
		target_amount = None
		pct = None
	else:
		target_amount = money(raw_target)
		pct = round(primary_mtd / target_amount * 100, 2) if target_amount else None
	last_billing = as_date(facts.get("last_billing"))
	days_since = None if not last_billing else (today - last_billing).days
	try:
		billing_status = clean_billing_status(facts.get("billing_status") or "Active")
	except ComplianceError:
		billing_status = "Active"
	documents = present_documents(facts.get("documents"), today)
	return {
		"distributor": customer,
		"name": clean_text(_field(profile, "customer_name")) or customer,
		"company": clean_text(_field(profile, "company")),
		"active": activity["active"],
		"status": "Active" if activity["active"] else "Inactive",
		"rule": activity["rule"],
		"primary_mtd": primary_mtd,
		"target": target_amount,
		"achievement_pct": pct,
		"rag": mis_rag(pct),
		"last_billing": last_billing,
		"days_since_billing": days_since,
		"billing_stale": days_since is None or days_since > MIS_STALE_DAYS,
		"outstanding": money(facts.get("outstanding")),
		"overdue": money(facts.get("overdue")),
		"last_visit": as_date(_field(profile, "last_visit_date")),
		"next_visit_due": as_date(_field(profile, "next_visit_due")),
		"open_quotations": money(facts.get("open_quotations")),
		"collections_mtd": money(facts.get("collections_mtd")),
		"visits_mtd": int(facts.get("visits_mtd") or 0),
		"sparkline": spark,
		"territory": clean_text(_field(profile, "territory")),
		"area": clean_text(_field(profile, "area")),
		"sales_person": clean_text(_field(profile, "sales_person")),
		"salesman": clean_text(_field(profile, "salesman")),
		"account_manager": clean_text(_field(profile, "account_manager")),
		"recommended": recommendation["amount"],
		"recommendation_basis": recommendation["basis"],
		"target_source": clean_text(facts.get("target_source")) or None,
		"target_name": clean_text(facts.get("target_name")) or None,
		"billing_status": billing_status,
		"block_reason": "" if billing_status == "Active" else clean_text(facts.get("block_reason")),
		"division": clean_text(facts.get("division")),
		"document_summary": document_summary(documents),
	}


def _matches_mis_filters(row, search, territory, account_manager, sales_person, rag, billing, division="") -> bool:
	if search:
		haystack = " ".join(
			[
				row["name"],
				row["distributor"],
				row["territory"],
				row["area"],
				row["salesman"],
				row["sales_person"],
				row["account_manager"],
			]
		).casefold()
		if search not in haystack:
			return False
	if territory and row["territory"] != territory:
		return False
	if account_manager and account_manager not in (row["account_manager"], row["salesman"]):
		return False
	if sales_person and sales_person not in (row["sales_person"], row["salesman"]):
		return False
	if rag and row["rag"] != rag:
		return False
	if billing and row.get("billing_status") != billing:
		return False
	if division and row.get("division") != division:
		return False
	return True


def build_distributor_mis(profiles, metrics, filters, today, month_starts=None, settings=None) -> dict:
	"""One row per distributor plus the book totals. Metrics are already grouped by customer."""
	today = as_date(today)
	settings = settings or {}
	filters = filters or {}
	activity = clean_text(filters.get("activity")) or "All"
	if activity not in ("All", "Active", "Inactive", "No account manager"):
		activity = "All"
	search = clean_text(filters.get("search")).casefold()
	territory = clean_text(filters.get("territory"))
	account_manager = clean_text(filters.get("account_manager"))
	sales_person = clean_text(filters.get("sales_person"))
	rag = clean_text(filters.get("rag")).casefold()
	if rag not in ("", "green", "amber", "red"):
		rag = ""
	billing = clean_text(filters.get("billing"))
	if billing not in ("", "Active", "Blocked", "Blacklisted"):
		billing = ""
	division = clean_text(filters.get("division"))
	if month_starts:
		starts = [as_date(day) for day in month_starts]
	else:
		starts = trailing_months(today, 6)
	keys = [(day.year, day.month) for day in starts if day]
	built = []
	for profile in profiles or []:
		customer = clean_text(_field(profile, "customer") or _field(profile, "name"))
		if not customer:
			continue
		built.append(_mis_row(profile, (metrics or {}).get(customer), today, keys, settings))
	matched = [
		row
		for row in built
		if _matches_mis_filters(row, search, territory, account_manager, sales_person, rag, billing, division)
	]
	active_count = sum(1 for row in matched if row["active"])
	inactive_count = len(matched) - active_count
	if activity == "Active":
		shown = [row for row in matched if row["active"]]
	elif activity == "Inactive":
		shown = [row for row in matched if not row["active"]]
	elif activity == "No account manager":
		shown = missing_account_manager(matched)
	else:
		shown = list(matched)
	shown.sort(key=lambda row: (row["name"].casefold(), row["distributor"]))
	primary_total = money(sum(row["primary_mtd"] for row in shown))
	target_total = money(sum(float(row["target"] or 0) for row in shown))
	achievement = round(primary_total / target_total * 100, 2) if target_total else None
	summary = {
		"distributors": len(shown),
		"shown": len(shown),
		"active": active_count,
		"inactive": inactive_count,
		"primary_mtd": primary_total,
		"target": target_total,
		"achievement_pct": achievement,
		"achievement_tone": mis_rag(achievement) if target_total else "neutral",
		"outstanding": money(sum(row["outstanding"] for row in shown)),
		"overdue": money(sum(row["overdue"] for row in shown)),
		"not_billed_30": sum(1 for row in shown if row["billing_stale"]),
		"customers": [row["distributor"] for row in matched],
		"active_customers": [row["distributor"] for row in matched if row["active"]],
		"inactive_customers": [row["distributor"] for row in matched if not row["active"]],
		"stale_customers": [row["distributor"] for row in shown if row["billing_stale"]],
		"visits_mtd": sum(int(row["visits_mtd"]) for row in shown),
		"open_quotations": money(sum(row["open_quotations"] for row in shown)),
		"collections_mtd": money(sum(row["collections_mtd"] for row in shown)),
	}
	return {
		"summary": summary,
		"rows": shown,
		"months": [{"label": MONTHS[day.month - 1], "year": day.year} for day in starts if day],
		"settings": {
			"growth_factor": clean_growth_factor(settings.get("growth_factor")),
			"default_amount": money(0 if settings.get("default_amount") in (None, "") else settings.get("default_amount")),
		},
	}


def complaint_tone(status) -> str:
	shown = clean_text(status)
	if shown == "Open":
		return "red"
	if shown == "In Progress":
		return "amber"
	if shown in {"Resolved", "Closed"}:
		return "green"
	return "neutral"


def clean_benefit(row) -> dict:
	"""A gift, incentive, scheme, or discount recorded against a distributor."""
	row = row or {}
	kind = clean_text(row.get("benefit_type"))
	if kind not in BENEFIT_TYPES:
		raise DistributorError("Benefit type must be Gift, Incentive, Scheme, or Discount.")
	status = clean_text(row.get("status")) or "Planned"
	if status not in BENEFIT_STATUSES:
		raise DistributorError("Benefit status must be Planned or Given.")
	value = money(row.get("value") or 0)
	if value < 0:
		raise DistributorError("Benefit value cannot be negative.")
	quantity = None
	if row.get("qty") not in (None, ""):
		quantity = qty(row.get("qty"))
		if quantity < 0:
			raise DistributorError("Benefit quantity cannot be negative.")
	return {
		"benefit_type": kind,
		"status": status,
		"value": value,
		"qty": quantity,
		"description": clean_text(row.get("description")),
		"item": clean_text(row.get("item")),
	}


def fiscal_year_start(today, fiscal_start=4) -> date:
	today = as_date(today)
	month = int(fiscal_start or 4)
	if month < 1 or month > 12:
		month = 4
	start = date(today.year, month, 1)
	if today < start:
		start = date(today.year - 1, month, 1)
	return start


def history_window(preset, today, fiscal_start=4) -> dict:
	"""The range for one distributor's history. Blank means the last 12 months."""
	today = as_date(today)
	if not today:
		raise DistributorError("Today is missing.")
	asked = clean_text(preset) or "12M"
	aliases = {
		"this month": "This month",
		"3m": "3M",
		"6m": "6M",
		"12m": "12M",
		"fy": "FY",
		"all": "All",
	}
	key = aliases.get(asked.casefold(), asked if asked in HISTORY_PRESETS else "12M")
	if key == "This month":
		start = date(today.year, today.month, 1)
	elif key == "3M":
		start = trailing_months(today, 3)[0]
	elif key == "6M":
		start = trailing_months(today, 6)[0]
	elif key == "FY":
		start = fiscal_year_start(today, fiscal_start)
	elif key == "All":
		start = None
	else:
		key = "12M"
		start = trailing_months(today, 12)[0]
	return {"preset": key, "start": start, "end": today}


def _in_history(day, window) -> bool:
	posted = as_date(day)
	if not posted or posted > window["end"]:
		return False
	if window["start"] and posted < window["start"]:
		return False
	return True


def _month_key(day):
	posted = as_date(day)
	if not posted:
		return None
	return (posted.year, posted.month)


def build_history(facts, today, preset="12M", fiscal_start=4) -> dict:
	"""Shape already-fetched rows into the history sections. The window is applied here."""
	facts = facts or {}
	window = history_window(preset, today, fiscal_start)
	months = {}
	invoices = []
	drafts = []
	credits = []
	for row in facts.get("invoices") or []:
		if not _in_history(row.get("posting_date"), window):
			continue
		raw_status = row.get("docstatus")
		status_code = 1 if raw_status is None else int(raw_status)
		if status_code == 0 or clean_text(row.get("status")) == "Draft":
			if not as_flag(row.get("is_return")):
				drafts.append(_money_doc(row))
			continue
		if status_code != 1:
			continue
		shaped = _money_doc(row)
		if as_flag(row.get("is_return")):
			credits.append(shaped)
			continue
		invoices.append(shaped)
		key = _month_key(row.get("posting_date"))
		bucket = months.setdefault(key, {"net": 0.0, "tax": 0.0, "grand": 0.0, "outstanding": 0.0, "count": 0})
		bucket["net"] += shaped["net"]
		bucket["tax"] += shaped["tax"]
		bucket["grand"] += shaped["grand"]
		bucket["outstanding"] += shaped["outstanding"]
		bucket["count"] += 1
	month_rows = []
	for key in sorted(months):
		year, month = key
		bucket = months[key]
		month_rows.append(
			{
				"label": MONTHS[month - 1],
				"year": year,
				"month": month,
				"net": money(bucket["net"]),
				"tax": money(bucket["tax"]),
				"grand": money(bucket["grand"]),
				"outstanding": money(bucket["outstanding"]),
				"count": bucket["count"],
			}
		)
	invoices.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	drafts.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	credits.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	if facts.get("month_totals"):
		month_rows = []
		for row in facts.get("month_totals") or []:
			if not row.get("year") or not row.get("month"):
				continue
			posted = date(int(row["year"]), int(row["month"]), 1)
			if not _in_history(posted, window):
				continue
			month_rows.append(
				{
					"label": MONTHS[int(row["month"]) - 1],
					"year": int(row["year"]),
					"month": int(row["month"]),
					"net": money(row.get("net") or 0),
					"tax": money(row.get("tax") or 0),
					"grand": money(row.get("grand") or 0),
					"outstanding": money(row.get("outstanding") or 0),
					"count": int(row.get("count") or 0),
				}
			)
		month_rows.sort(key=lambda row: (row["year"], row["month"]))
	billing_net = money(sum(row["net"] for row in month_rows)) if facts.get("month_totals") else money(sum(row["net"] for row in invoices))
	billing_tax = money(sum(row["tax"] for row in month_rows)) if facts.get("month_totals") else money(sum(row["tax"] for row in invoices))
	billing_grand = money(sum(row["grand"] for row in month_rows)) if facts.get("month_totals") else money(sum(row["grand"] for row in invoices))
	billing_outstanding = (
		money(sum(row["outstanding"] for row in month_rows))
		if facts.get("month_totals")
		else money(sum(row["outstanding"] for row in invoices))
	)
	complaints = []
	for row in facts.get("complaints") or []:
		if not _in_history(row.get("complaint_date") or row.get("date"), window):
			continue
		status = clean_text(row.get("status"))
		complaints.append(
			{
				"name": clean_text(row.get("name")),
				"date": as_date(row.get("complaint_date") or row.get("date")),
				"type": clean_text(row.get("complaint_type") or row.get("type")),
				"status": status,
				"tone": complaint_tone(status),
			}
		)
	complaints.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	quotes = []
	for row in facts.get("quotations") or []:
		if int(row.get("docstatus") if row.get("docstatus") is not None else 1) == 2:
			continue
		if not _in_history(row.get("transaction_date") or row.get("date"), window):
			continue
		status = clean_text(row.get("status")) or "Draft"
		quotes.append(
			{
				"name": clean_text(row.get("name")),
				"date": as_date(row.get("transaction_date") or row.get("date")),
				"status": status,
				"tone": quote_tone(status, row.get("docstatus") if row.get("docstatus") is not None else 1),
				"amount": money(row.get("amount") or 0),
			}
		)
	quotes.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	ordered = sum(1 for row in quotes if row["status"] == "Ordered")
	benefits = []
	by_type = {}
	given = 0.0
	for row in facts.get("benefits") or []:
		if not _in_history(row.get("benefit_date") or row.get("date"), window):
			continue
		try:
			cleaned = clean_benefit(row)
		except DistributorError:
			continue
		benefits.append(
			{
				"name": clean_text(row.get("name")),
				"date": as_date(row.get("benefit_date") or row.get("date")),
				**cleaned,
			}
		)
		bucket = by_type.setdefault(cleaned["benefit_type"], {"type": cleaned["benefit_type"], "count": 0, "value": 0.0})
		bucket["count"] += 1
		bucket["value"] += cleaned["value"]
		if cleaned["status"] == "Given":
			given += cleaned["value"]
	benefits.sort(key=lambda row: (row["date"] or date.min, row["name"]), reverse=True)
	primary_net = money(billing_net - sum(row["net"] for row in credits))
	items = _history_items(facts.get("item_lines") or [], window, facts.get("item_months"))
	prices = _history_prices(
		facts.get("item_lines") or [],
		facts.get("price_rows") or [],
		window,
		facts.get("rate_months"),
		facts.get("last_rates"),
	)
	return {
		"preset": window["preset"],
		"start": window["start"],
		"end": window["end"],
		"billing": {
			"months": month_rows,
			"invoices": invoices,
			"drafts": drafts,
			"net": billing_net,
			"tax": billing_tax,
			"grand": billing_grand,
			"outstanding": billing_outstanding,
		},
		"credit_notes": {
			"rows": credits,
			"count": len(credits),
			"net": money(sum(row["net"] for row in credits)),
			"grand": money(sum(row["grand"] for row in credits)),
		},
		"complaints": {
			"rows": complaints,
			"open": sum(1 for row in complaints if row["status"] in OPEN_COMPLAINTS),
		},
		"quotations": {
			"rows": quotes,
			"count": len(quotes),
			"ordered": ordered,
			"conversion": round(ordered / len(quotes) * 100, 2) if quotes else None,
		},
		"benefits": {
			"rows": benefits,
			"by_type": [by_type[name] | {"value": money(by_type[name]["value"])} for name in BENEFIT_TYPES if name in by_type],
			"given": money(given),
			"primary": primary_net,
			"roi": round(given / primary_net * 100, 2) if primary_net else None,
		},
		"most_bought": items["tops"],
		"items": {"months": items["months"], "rows": items["rows"]},
		"prices": prices,
	}


def _money_doc(row) -> dict:
	return {
		"name": clean_text(row.get("name")),
		"date": as_date(row.get("posting_date") or row.get("date")),
		"net": money(abs(float(row.get("net") or 0))),
		"tax": money(abs(float(row.get("tax") or 0))),
		"grand": money(abs(float(row.get("grand") or 0))),
		"outstanding": money(row.get("outstanding") or 0),
	}


def _history_items(lines, window, item_months=None) -> dict:
	cells = {}
	names = {}
	month_keys = []
	seen = set()
	if item_months is not None:
		lines = [
			{
				"item": row.get("item") or row.get("item_code"),
				"item_name": row.get("item_name"),
				"posting_date": date(int(row["year"]), int(row["month"]), 1),
				"qty": row.get("qty"),
				"amount": row.get("amount"),
				"is_return": 0,
			}
			for row in item_months
			if row.get("year") and row.get("month")
		]
	for row in lines:
		if as_flag(row.get("is_return")):
			continue
		if not _in_history(row.get("posting_date"), window):
			continue
		item = clean_text(row.get("item") or row.get("item_code"))
		if not item:
			continue
		names[item] = clean_text(row.get("item_name")) or names.get(item) or item
		key = _month_key(row.get("posting_date"))
		if key not in seen:
			seen.add(key)
			month_keys.append(key)
		bucket = cells.setdefault((item, key), {"qty": 0.0, "amount": 0.0})
		bucket["qty"] += float(row.get("qty") or 0)
		bucket["amount"] += float(row.get("amount") or 0)
	month_keys.sort()
	months = [{"label": MONTHS[month - 1], "year": year, "month": month} for year, month in month_keys]
	rows = []
	total_qty = 0.0
	total_amount = 0.0
	for item in names:
		qty_sum = sum(cells.get((item, key), {}).get("qty", 0) for key in month_keys)
		amount_sum = sum(cells.get((item, key), {}).get("amount", 0) for key in month_keys)
		total_qty += qty_sum
		total_amount += amount_sum
		series = [money(cells.get((item, key), {}).get("amount", 0)) for key in month_keys]
		rows.append(
			{
				"item": item,
				"item_name": names[item],
				"qty": qty(qty_sum),
				"amount": money(amount_sum),
				"cells": [
					{
						"qty": qty(cells.get((item, key), {}).get("qty", 0)),
						"amount": money(cells.get((item, key), {}).get("amount", 0)),
					}
					for key in month_keys
				],
				"spark": series,
			}
		)
	rows.sort(key=lambda row: (-row["amount"], row["item"]))

	def share(part, whole):
		return round(part / whole * 100, 2) if whole else 0.0

	by_qty = sorted(rows, key=lambda row: (-row["qty"], row["item"]))[:10]
	by_value = rows[:10]
	return {
		"months": months,
		"rows": rows,
		"tops": {
			"by_qty": [{**row, "share": share(row["qty"], total_qty)} for row in by_qty],
			"by_value": [{**row, "share": share(row["amount"], total_amount)} for row in by_value],
		},
	}


def _history_prices(lines, price_rows, window, rate_months=None, last_rates=None) -> list:
	if rate_months is not None:
		return _prices_from_months(rate_months, last_rates or [], price_rows, window)
	grouped = {}
	for row in lines:
		if as_flag(row.get("is_return")):
			continue
		if not _in_history(row.get("posting_date"), window):
			continue
		item = clean_text(row.get("item") or row.get("item_code"))
		if not item:
			continue
		rate = row.get("rate")
		if rate in (None, ""):
			continue
		bucket = grouped.setdefault(
			item,
			{"item": item, "item_name": clean_text(row.get("item_name")) or item, "rates": [], "months": {}},
		)
		if clean_text(row.get("item_name")):
			bucket["item_name"] = clean_text(row.get("item_name"))
		value = money(rate)
		posted = as_date(row.get("posting_date"))
		bucket["rates"].append((posted or date.min, clean_text(row.get("name")), value))
		key = _month_key(posted)
		if key:
			bucket["months"].setdefault(key, []).append(value)
	lists = {}
	for row in price_rows or []:
		item = clean_text(row.get("item") or row.get("item_code"))
		price_list = clean_text(row.get("price_list"))
		if not item or price_list not in COMPARE_PRICE_LISTS or row.get("rate") in (None, ""):
			continue
		lists.setdefault(item, {})[price_list] = money(row.get("rate"))
	built = []
	for item, bucket in grouped.items():
		rates = [value for _day, _name, value in bucket["rates"]]
		last = sorted(bucket["rates"], key=lambda point: (point[0], point[1]))[-1][2]
		keys = sorted(bucket["months"])
		series = []
		for year, month in keys:
			values = bucket["months"][(year, month)]
			series.append({"label": MONTHS[month - 1], "year": year, "rate": money(sum(values) / len(values))})
		distributor = lists.get(item, {}).get("Classic Distributor")
		built.append(
			{
				"item": item,
				"item_name": bucket["item_name"],
				"min": money(min(rates)),
				"max": money(max(rates)),
				"avg": money(sum(rates) / len(rates)),
				"last": last,
				"series": series,
				"lists": lists.get(item, {}),
				"below_distributor": bool(distributor is not None and last < distributor),
			}
		)
	built.sort(key=lambda row: row["item"])
	return built


def _prices_from_months(rate_months, last_rates, price_rows, window) -> list:
	grouped = {}
	for row in rate_months or []:
		if not row.get("year") or not row.get("month"):
			continue
		posted = date(int(row["year"]), int(row["month"]), 1)
		if not _in_history(posted, window):
			continue
		item = clean_text(row.get("item") or row.get("item_code"))
		if not item:
			continue
		bucket = grouped.setdefault(
			item,
			{"item_name": clean_text(row.get("item_name")) or item, "months": [], "count": 0, "weighted": 0.0},
		)
		if clean_text(row.get("item_name")):
			bucket["item_name"] = clean_text(row.get("item_name"))
		count = int(row.get("count") or 0)
		avg = float(row.get("avg") or 0)
		bucket["months"].append(
			{
				"year": int(row["year"]),
				"month": int(row["month"]),
				"min": money(row.get("min") or 0),
				"max": money(row.get("max") or 0),
				"avg": money(avg),
				"count": count,
			}
		)
		bucket["count"] += count
		bucket["weighted"] += avg * count
	last = {}
	for row in last_rates or []:
		item = clean_text(row.get("item") or row.get("item_code"))
		if item and row.get("rate") not in (None, ""):
			last[item] = money(row.get("rate"))
	lists = {}
	for row in price_rows or []:
		item = clean_text(row.get("item") or row.get("item_code"))
		price_list = clean_text(row.get("price_list"))
		if item and price_list in COMPARE_PRICE_LISTS and row.get("rate") not in (None, ""):
			lists.setdefault(item, {})[price_list] = money(row.get("rate"))
	built = []
	for item, bucket in grouped.items():
		points = sorted(bucket["months"], key=lambda point: (point["year"], point["month"]))
		series = [{"label": MONTHS[point["month"] - 1], "year": point["year"], "rate": point["avg"]} for point in points]
		minimum = min(point["min"] for point in points)
		maximum = max(point["max"] for point in points)
		average = money(bucket["weighted"] / bucket["count"]) if bucket["count"] else series[-1]["rate"]
		latest = last.get(item, series[-1]["rate"])
		distributor = lists.get(item, {}).get("Classic Distributor")
		built.append(
			{
				"item": item,
				"item_name": bucket["item_name"],
				"min": minimum,
				"max": maximum,
				"avg": average,
				"last": latest,
				"series": series,
				"lists": lists.get(item, {}),
				"below_distributor": bool(distributor is not None and latest < distributor),
			}
		)
	built.sort(key=lambda row: row["item"])
	return built
