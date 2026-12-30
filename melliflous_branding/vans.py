# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Van fleet rules. No Frappe import.

A cancelled or delinked ledger is not this module. Stock, cash, beats, and the
dashboard are decided from rows the caller already loaded.
"""

from __future__ import annotations

import calendar
import csv
import io
import zipfile
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

SEED_OWNER_EMAIL = "akash@skgourmetspices.com"
VAN_EDITOR_EMAIL = "priti@skgourmetspices.com"
VAN_READER_EMAIL = "sasank@skgourmetspices.com"
SK_DIVISION = "SK Gourmet Spices"
VAN_TYPES = ("Distributor Van", "Company Van")
VAN_STATUSES = ("Live", "Idle", "Pipeline")
COVERAGE = ("Dedicated", "Joint", "Substitute")
ABSENCE_REASONS = ("Holiday", "SR Absent")
ENTRY_MODES = ("Upload FieldAssist", "Enter items", "Leave blank")
LEGACY_ENTRY_MODES = ("Amount only", "Manual SKU", "FieldAssist upload")
BLANK_ENTRY_MODES = ("Leave blank", "Amount only")
FORBIDDEN_CODES = frozenset(f"V{number:02d}" for number in range(4, 10))
STARTER_VAN_CODES = frozenset({"V01", "V02", "V03", "V10", "V11", "V12", "V13"})

SEED_VANS = (
	{"code": "V01", "area": "Motihari", "daily_target": 6500},
	{"code": "V02", "area": "Ara", "daily_target": 4500},
	{"code": "V03", "area": "Lucknow", "daily_target": 0},
	{"code": "V10", "area": "Madhepura", "daily_target": 8000},
	{"code": "V11", "area": "Saharsa", "daily_target": 10000},
	{"code": "V12", "area": "Semrahi/Supaul", "daily_target": 0},
	{"code": "V13", "area": "Supaul", "daily_target": 8000},
)


class VanError(ValueError):
	"""The van report or the upload cannot be used."""


def rename_plan(old, new, merge=False) -> str:
	"""New document name for a van. Merge stays off. V04 to V09 stay forbidden.

	Frappe then rewrites every Link to this van, including Van Daily Report.
	"""
	if merge:
		raise VanError("Do not merge vans. Leave merge off and rename only.")
	code = clean(new).upper()
	if not code:
		raise VanError("Enter a new van code.")
	if code in FORBIDDEN_CODES:
		raise VanError(f"{code} must not be created.")
	return code


def clean(value) -> str:
	return " ".join(str(value or "").split())


def money(value) -> float:
	try:
		return round(float(value or 0), 2)
	except (TypeError, ValueError):
		return 0.0


def whole(value) -> int:
	try:
		return int(float(value or 0))
	except (TypeError, ValueError):
		return 0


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


def person_blob(user, email="") -> str:
	return f"{clean(user)} {clean(email)}".lower()


def van_access(user, email, roles) -> str:
	"""delete, edit, read, or none.

	Administrator and akash may delete. Van Editor may create and edit.
	Van Reader may read. A sales role still opens the page.
	"""
	blob = person_blob(user, email)
	role_names = {clean(role) for role in roles or []}
	if clean(user) == "Administrator" or SEED_OWNER_EMAIL in blob:
		return "delete"
	if "Van Manager" in role_names:
		return "delete"
	if "Distributor & Van Manager" in role_names:
		return "edit"
	if "System Manager" in role_names or "Sales Manager" in role_names or "Van Editor" in role_names:
		return "edit"
	if "Sales User" in role_names or "Van Reader" in role_names:
		return "read"
	return "none"


def may_delete(user, email, roles) -> bool:
	return van_access(user, email, roles) == "delete"


def show_owner_banner(user, roles) -> bool:
	"""The 'Set owner' prompts are for an administrator, not the 360 role."""
	if clean(user) == "Administrator":
		return True
	return "System Manager" in {clean(role) for role in roles or []}


def may_edit(user, email, roles) -> bool:
	return van_access(user, email, roles) in {"delete", "edit"}


TARGET_MANAGER_ROLES = frozenset(
	{"System Manager", "Sales Manager", "Van Manager", "Distributor & Van Manager"}
)


def can_set_van_targets(user, email, roles) -> bool:
	"""Owner and managers may set monthly van and person targets. Other roles may not."""
	if clean(user) == "Administrator" or SEED_OWNER_EMAIL in person_blob(user, email):
		return True
	return bool(TARGET_MANAGER_ROLES & {clean(role) for role in roles or []})


def _same_person(aliases, *names) -> bool:
	keys = {clean(value).casefold() for value in aliases or [] if clean(value)}
	if not keys:
		return False
	for name in names:
		if clean(name).casefold() in keys:
			return True
	return False


def report_sees_every_company(sees_all, roles) -> bool:
	"""The 360 role files any company. A sales user stays on the companies they were given."""
	from melliflous_branding.companies import has_floor_role

	return bool(sees_all) or has_floor_role(roles)


def report_action_allowed(access, ptype, company, companies, sees_all, owner="", aliases=(), people=()) -> bool:
	"""A sales user may file a van day. They may not change someone else's.

	Editors and administrators are unchanged. Create is allowed for a read-level
	sales or van role because the DocType already grants it. Write and submit
	stay limited to a report they own, worked, or supervise as the SO.
	"""
	from melliflous_branding.companies import company_allowed

	if access == "none":
		return False
	if ptype == "delete":
		return access == "delete"
	if company and not company_allowed(company, companies, sees_all):
		return False
	if access in {"edit", "delete"}:
		return True
	if ptype == "create":
		return True
	if ptype in {"write", "submit"}:
		return _same_person(aliases, owner, *(people or ()))
	return access == "read"


def sees_division(user, email, roles, division, company) -> bool:
	"""Anyone who can open vans may see the division. Company permissions do the rest."""
	return van_access(user, email, roles) != "none"


def can_open_vans_360(user, email, roles) -> bool:
	return van_access(user, email, roles) != "none"


def vans_360_boot_app() -> dict:
	return {
		"on_apps_screen": True,
		"sequence_id": 14,
		"app_name": "vans_360",
		"app_title": "Vans 360",
		"app_route": "/desk/vans-360",
		"desk_route": "",
		"app_logo_url": "/assets/melliflous_branding/images/vans_360.png",
		"dock": [],
	}


def place_vans_360_app(app_data, user, email, roles) -> list:
	"""One Vans 360 tile beside whatever is already on the apps screen."""
	kept = []
	for row in app_data or []:
		if isinstance(row, dict) and row.get("app_name") == "vans_360":
			continue
		kept.append(row)
	if can_open_vans_360(user, email, roles):
		kept.append(vans_360_boot_app())
	return kept


def van_is_hidden(van) -> bool:
	return str((van or {}).get("hidden") or "").strip() in {"1", "True", "true"}


def day_count_label(count) -> str:
	"""'1 day' or '2 days'. Zero stays '0 days'."""
	days = whole(count)
	return "1 day" if days == 1 else f"{days} days"


def report_counts_toward_sales(row) -> bool:
	"""Which daily reports count. Drafts still count until the owner decides otherwise."""
	status = (row or {}).get("docstatus")
	if status in (None, ""):
		return True
	try:
		return int(status) in (0, 1)
	except (TypeError, ValueError):
		return False


def report_person(row) -> str:
	"""The SR on this report. Blank stays Unassigned. The van's current assignee is not used."""
	return clean((row or {}).get("worked_by")) or "Unassigned"


def should_prefill_worked_by(is_new, report_date, today, worked_by) -> bool:
	"""Prefill only a new report dated today. Existing or back-dated blanks stay blank."""
	if clean(worked_by):
		return False
	if not is_new:
		return False
	day = as_date(report_date)
	today_d = as_date(today)
	return bool(day and today_d and day == today_d)


def starter_hide_plan(code, hidden, starter_retired) -> dict | None:
	"""Hide a starter van once. A later unhide is left alone."""
	wanted = clean(code).upper()
	if wanted not in STARTER_VAN_CODES:
		return None
	if str(starter_retired or "").strip() in {"1", "True", "true"}:
		return None
	return {"hidden": 1, "starter_retired": 1}


def seed_vans() -> list:
	"""The seven starter codes. They are no longer created on migrate. V04 to V09 stay forbidden."""
	rows = []
	for row in SEED_VANS:
		code = clean(row["code"]).upper()
		if code in FORBIDDEN_CODES:
			raise VanError(f"{code} must not be created.")
		rows.append(
			{
				"code": code,
				"area": clean(row["area"]),
				"van_type": "Distributor Van",
				"daily_target": money(row["daily_target"]),
				"status": "Live" if money(row["daily_target"]) else "Pipeline",
				"division": SK_DIVISION,
			}
		)
	codes = {row["code"] for row in rows}
	if codes & FORBIDDEN_CODES:
		raise VanError("V04 to V09 must not be created.")
	return rows


def report_figures(sales, cash, online, credit, discount) -> dict:
	"""Collected cash plus online. Mismatch is what is left unexplained."""
	sales_n = money(sales)
	cash_n = money(cash)
	online_n = money(online)
	credit_n = money(credit)
	discount_n = money(discount)
	return {
		"total_collected": money(cash_n + online_n),
		"mismatch": money(sales_n - discount_n - cash_n - online_n - credit_n),
	}


def owner_problem(van_type, distributor, *, is_new=False, code="") -> str:
	"""A van has one owner: a distributor, or the company. Existing rows may stay blank."""
	kind = clean(van_type)
	party = clean(distributor)
	if kind == "Company Van" and party:
		return "A company van cannot also have a distributor."
	if kind == "Company Van":
		return ""
	if kind == "Distributor Van" and party:
		return ""
	if is_new and clean(code).upper() not in {row["code"] for row in SEED_VANS}:
		return "Choose one owner: a distributor, or Company."
	return ""


def report_name(code, day, existing) -> str:
	"""One report name per van and date."""
	base = f"{clean(code).upper()}-{as_date(day).isoformat() if as_date(day) else clean(day)}"
	if whole(existing) > 0:
		raise VanError("This van already has a report on this date.")
	return base


def validate_report(row, existing_on_day, *, enforce_unique=True) -> None:
	"""Raise VanError when the daily report is not ready to save."""
	if not clean(row.get("van")):
		raise VanError("Choose a van.")
	if not as_date(row.get("date")):
		raise VanError("Choose a date.")
	worked = clean(row.get("worked")) or "Yes"
	if worked == "No" and clean(row.get("reason")) not in ABSENCE_REASONS:
		raise VanError("Choose Holiday or SR Absent when the van did not work.")
	if enforce_unique and whole(existing_on_day) >= 1:
		raise VanError("This van already has a report on this date.")
	mode = clean(row.get("entry_mode")) or "Leave blank"
	if mode not in ENTRY_MODES and mode not in LEGACY_ENTRY_MODES:
		raise VanError("Choose Upload FieldAssist, Enter items, or Leave blank.")


def stock_action(van_type, entry_mode, items, stock_updated) -> str:
	"""Item lines stay on the van day. Leave blank is finished, not pending."""
	if str(stock_updated or "").strip() in {"1", "True", "true"}:
		return "done"
	if clean(entry_mode) in BLANK_ENTRY_MODES:
		return "blank"
	return "lines"


def line_amount(qty, rate) -> float:
	return money(money(qty) * money(rate))


def material_issue_payload(company, warehouse, items, posting_date, van) -> dict:
	lines = []
	for row in items or []:
		item = clean(row.get("item"))
		qty = money(row.get("qty"))
		if not item or qty <= 0:
			continue
		lines.append(
			{
				"item_code": item,
				"qty": qty,
				"s_warehouse": clean(warehouse),
				"basic_rate": money(row.get("rate")),
				"transfer_qty": qty,
				"uom": clean(row.get("uom")),
			}
		)
	if not lines:
		raise VanError("Add an item quantity before updating stock.")
	if not clean(warehouse):
		raise VanError("Set the van warehouse before issuing stock.")
	return {
		"doctype": "Stock Entry",
		"stock_entry_type": "Material Issue",
		"purpose": "Material Issue",
		"company": clean(company),
		"posting_date": posting_date,
		"from_warehouse": clean(warehouse),
		"remarks": f"Van {clean(van)} daily sales",
		"items": lines,
	}


def transfer_payload(company, from_warehouse, to_warehouse, items, posting_date, purpose) -> dict:
	"""Depot to van, or van back to depot. purpose is Material Transfer."""
	lines = []
	for row in items or []:
		item = clean(row.get("item"))
		qty = money(row.get("qty"))
		if not item or qty <= 0:
			continue
		lines.append(
			{
				"item_code": item,
				"qty": qty,
				"s_warehouse": clean(from_warehouse),
				"t_warehouse": clean(to_warehouse),
				"basic_rate": money(row.get("rate")),
				"transfer_qty": qty,
			}
		)
	if not lines or not clean(from_warehouse) or not clean(to_warehouse):
		raise VanError("Choose both warehouses and at least one item.")
	return {
		"doctype": "Stock Entry",
		"stock_entry_type": "Material Transfer",
		"purpose": "Material Transfer",
		"company": clean(company),
		"posting_date": posting_date,
		"from_warehouse": clean(from_warehouse),
		"to_warehouse": clean(to_warehouse),
		"remarks": clean(purpose) or "Van stock transfer",
		"items": lines,
	}


def add_secondary_qty(lines, sales_by_item) -> list:
	"""Increase secondary sales and recompute closing. No general ledger."""
	from melliflous_branding.distributors import apply_statement_line

	updated = []
	seen = set()
	for row in lines or []:
		item = clean(row.get("item"))
		if not item:
			continue
		seen.add(item)
		copy = dict(row)
		copy["secondary_qty"] = money(row.get("secondary_qty")) + money((sales_by_item or {}).get(item))
		updated.append(apply_statement_line(copy, None, copy.get("primary_qty")))
	for item, qty in (sales_by_item or {}).items():
		if clean(item) in seen or money(qty) <= 0:
			continue
		updated.append(
			apply_statement_line(
				{"item": clean(item), "secondary_qty": money(qty), "opening_qty": 0, "rate": 0},
				None,
				0,
			)
		)
	return updated


def parse_fa_csv(text) -> list:
	sample = text or ""
	if sample.startswith("\ufeff"):
		sample = sample[1:]
	reader = csv.DictReader(io.StringIO(sample))
	return _fa_from_dicts(list(reader))


def parse_fa_xlsx(blob: bytes) -> list:
	"""First sheet of an xlsx workbook. The standard library reads the zip."""
	try:
		book = zipfile.ZipFile(io.BytesIO(blob))
	except zipfile.BadZipFile as exc:
		raise VanError("That file is not an Excel workbook.") from exc
	shared = []
	if "xl/sharedStrings.xml" in book.namelist():
		root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
		namespace = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
		for node in root.findall("m:si", namespace):
			shared.append("".join(part.text or "" for part in node.iter() if part.text))
	sheet_name = "xl/worksheets/sheet1.xml"
	if sheet_name not in book.namelist():
		raise VanError("The workbook has no first sheet.")
	root = ElementTree.fromstring(book.read(sheet_name))
	namespace = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
	grid = []
	for row in root.findall("m:sheetData/m:row", namespace):
		values = []
		for cell in row.findall("m:c", namespace):
			kind = cell.attrib.get("t")
			value = cell.find("m:v", namespace)
			text = "" if value is None or value.text is None else value.text
			if kind == "s" and text.isdigit():
				text = shared[int(text)] if int(text) < len(shared) else ""
			values.append(text)
		grid.append(values)
	if not grid:
		return []
	headers = [clean(cell) for cell in grid[0]]
	dicts = []
	for values in grid[1:]:
		dicts.append({headers[index]: values[index] if index < len(values) else "" for index in range(len(headers))})
	return _fa_from_dicts(dicts)


def _fa_from_dicts(rows) -> list:
	parsed = []
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		folded = {clean(key).lower(): value for key, value in row.items()}
		sku = ""
		for key in ("fa sku", "sku", "item", "product", "item name", "sku name"):
			if clean(folded.get(key)):
				sku = clean(folded.get(key))
				break
		if not sku:
			continue
		qty = 0.0
		rate = 0.0
		amount = 0.0
		for key, target in (("qty", "qty"), ("quantity", "qty"), ("rate", "rate"), ("amount", "amount"), ("value", "amount")):
			if key not in folded:
				continue
			number = money(folded.get(key))
			if target == "qty":
				qty = number
			elif target == "rate":
				rate = number
			else:
				amount = number
		if rate <= 0 and qty:
			rate = money(amount / qty) if qty else 0.0
		if amount <= 0:
			amount = line_amount(qty, rate)
		parsed.append({"fa_sku": sku, "qty": qty, "rate": rate, "amount": amount})
	return parsed


def map_fa_lines(parsed, item_map) -> dict:
	"""item_map is fa sku -> item code. Unknown SKUs are returned, not guessed."""
	known = {clean(key).lower(): clean(value) for key, value in (item_map or {}).items() if clean(key) and clean(value)}
	lines = []
	missing = []
	for row in parsed or []:
		sku = clean(row.get("fa_sku"))
		item = known.get(sku.lower())
		if not item:
			if sku and sku not in missing:
				missing.append(sku)
			continue
		qty = money(row.get("qty"))
		rate = money(row.get("rate"))
		lines.append({"fa_sku": sku, "item": item, "qty": qty, "rate": rate, "amount": line_amount(qty, rate)})
	return {"lines": lines, "missing": missing}


def period_bounds(preset, today, start=None, end=None):
	day = as_date(today) or date.today()
	name = clean(preset).lower()
	if name == "today":
		return day, day
	if name == "week":
		return day - timedelta(days=day.weekday()), day
	if name == "mtd":
		return day.replace(day=1), day
	custom_start = as_date(start) or day.replace(day=1)
	custom_end = as_date(end) or day
	if custom_end < custom_start:
		custom_end = custom_start
	return custom_start, custom_end


def _in_period(value, start, end) -> bool:
	day = as_date(value)
	return bool(day and start <= day <= end)


def fleet_overview(vans, reports, today, start, end) -> dict:
	"""One pass over the reports already loaded for the period."""
	start_d, end_d = as_date(start), as_date(end)
	today_d = as_date(today) or end_d
	live = [row for row in vans or [] if clean(row.get("status")) == "Live"]
	from melliflous_branding.sales_sync import secondary_from_reports

	sales = secondary_from_reports(reports, start_d, end_d)["total"]
	visited = 0
	productive = 0
	mismatch_count = 0
	new_outlets = 0
	logged_today = set()
	worked_vans = set()
	worked_days = set()
	last_keyed = ""
	for row in reports or []:
		if not _in_period(row.get("date"), start_d, end_d):
			continue
		visited += whole(row.get("counters_visited"))
		productive += whole(row.get("productive_counters"))
		if money(row.get("mismatch")):
			mismatch_count += 1
		new_outlets += whole(row.get("new_outlets"))
		if clean(row.get("worked")) != "No":
			worked_day = as_date(row.get("date"))
			if worked_day:
				worked_vans.add(clean(row.get("van")))
				worked_days.add((clean(row.get("van")), worked_day.isoformat()))
				if worked_day == today_d:
					logged_today.add(clean(row.get("van")))
		keyed = clean(row.get("modified"))
		if keyed > last_keyed:
			last_keyed = keyed
	days = (end_d - start_d).days + 1 if start_d and end_d and end_d >= start_d else 0
	missed = max(len(live) * days - len(worked_days), 0)
	# A day or a week is the daily target times the days in the range.
	# A month is that same daily target across every day of the month.
	target = sum(money(row.get("daily_target")) * days for row in live)
	if today_d and start_d and today_d < start_d:
		days_left = days
	elif today_d and end_d:
		days_left = max((end_d - today_d).days, 0)
	else:
		days_left = 0
	run_rate = money((target - sales) / days_left) if days_left else None
	percent = money(sales / target * 100) if target else 0.0
	strike = money(productive / visited * 100) if visited else 0.0
	return {
		"sales": money(sales),
		"target": money(target),
		"percent": percent,
		"run_rate": run_rate,
		"days_left": days_left,
		"vans_logged_today": len(logged_today),
		"vans_worked": len(worked_vans),
		"strike": strike,
		"missed_van_days": missed,
		"mismatches": mismatch_count,
		"new_outlets": new_outlets,
		"last_keyed": last_keyed,
	}


def sr_leaderboard(reports, start, end) -> list:
	start_d, end_d = as_date(start), as_date(end)
	bucket = {}
	for row in reports or []:
		if not _in_period(row.get("date"), start_d, end_d) or clean(row.get("worked")) == "No":
			continue
		name = clean(row.get("worked_by")) or "Unassigned"
		slot = bucket.setdefault(name, {"worked_by": name, "sales": 0.0, "days": 0, "target": 0.0})
		slot["sales"] = money(slot["sales"] + money(row.get("sales")))
		slot["target"] = money(slot["target"] + money(row.get("target")))
		slot["days"] += 1
	rows = list(bucket.values())
	rows.sort(key=lambda row: (-row["sales"], row["worked_by"]))
	return rows


def apply_person_targets(leaderboard, monthly_targets, start, end) -> list:
	"""Replace a person's summed daily targets when a monthly person target exists."""
	_van_map, people = index_monthly_targets(monthly_targets, start)
	month_days = calendar_days_in_month(start)
	range_days = target_day_count(start, end)
	full_month = period_is_calendar_month(start, end)
	seen = set()
	rows = []
	for row in leaderboard or []:
		item = dict(row)
		name = clean(item.get("worked_by")) or "Unassigned"
		seen.add(name.casefold())
		stored = people.get(name.casefold())
		if stored is not None:
			daily = derived_daily_target(stored, month_days)
			item["target"] = money(stored) if full_month else monthly_target_amount(daily, range_days)
			item["target_basis"] = "monthly"
		else:
			item["target_basis"] = "daily"
		item["achievement_percent"] = achievement_percent(item.get("sales"), item.get("target"))
		rows.append(item)
	for key, amount in people.items():
		if key in seen:
			continue
		daily = derived_daily_target(amount, month_days)
		target = money(amount) if full_month else monthly_target_amount(daily, range_days)
		rows.append(
			{
				"worked_by": key,
				"sales": 0.0,
				"days": 0,
				"target": target,
				"target_basis": "monthly",
				"achievement_percent": achievement_percent(0, target),
			}
		)
	# Keep the original display name for people who already worked.
	for row in rows:
		stored_name = None
		for target_row in monthly_targets or []:
			person = clean(target_row.get("person"))
			if person and person.casefold() == clean(row.get("worked_by")).casefold():
				stored_name = person
				break
		if stored_name and clean(row.get("worked_by")).casefold() == stored_name.casefold():
			if row.get("days") == 0 and money(row.get("sales")) == 0:
				row["worked_by"] = stored_name
	rows.sort(key=lambda row: (-money(row.get("sales")), clean(row.get("worked_by"))))
	return rows


def collections_summary(reports, start, end) -> dict:
	start_d, end_d = as_date(start), as_date(end)
	cash = online = credit = discount = 0.0
	for row in reports or []:
		if not _in_period(row.get("date"), start_d, end_d):
			continue
		cash += money(row.get("cash"))
		online += money(row.get("online"))
		credit += money(row.get("credit"))
		discount += money(row.get("discount"))
	return {
		"cash": money(cash),
		"online": money(online),
		"credit": money(credit),
		"discount": money(discount),
		"total_collected": money(cash + online),
	}


_JUNK_HOLDERS = frozenset({"", "0", "n/a", "na", "none", "null", "-", ".", "nil"})


def holder_key(name) -> str:
	"""Case-insensitive key. Junk labels such as 0 and N/A are not holders."""
	text = clean(name).casefold()
	if text in _JUNK_HOLDERS:
		return ""
	return text


def holder_label(name) -> str:
	"""One display name. ALL CAPS and all lower become title case; mixed case is kept per word."""
	parts = []
	for word in clean(name).split():
		if word.isupper() or word.islower():
			parts.append(word[:1].upper() + word[1:].lower())
		else:
			parts.append(word[:1].upper() + word[1:])
	return " ".join(parts)


def cash_balances(reports, transfers) -> list:
	"""Net cash by holder. Names merge case-insensitively. Zero and junk rows stay out."""
	balances = {}
	labels = {}
	for row in reports or []:
		key = holder_key(row.get("cash_held_by"))
		if not key:
			continue
		balances[key] = money(balances.get(key, 0) + money(row.get("cash")))
		labels[key] = holder_label(row.get("cash_held_by")) or labels.get(key) or key
	for row in transfers or []:
		amount = money(row.get("amount"))
		source = holder_key(row.get("from_holder"))
		target = holder_key(row.get("to_holder")) or holder_key(row.get("to_bank"))
		if source:
			balances[source] = money(balances.get(source, 0) - amount)
			labels.setdefault(source, holder_label(row.get("from_holder")))
		if target:
			balances[target] = money(balances.get(target, 0) + amount)
			raw_target = row.get("to_holder") or row.get("to_bank")
			labels.setdefault(target, holder_label(raw_target))
	rows = [
		{"holder": labels.get(key) or key.title(), "balance": balance}
		for key, balance in balances.items()
		if balance
	]
	rows.sort(key=lambda row: row["holder"].casefold())
	return rows


def summarize_van_cash(reports, transfers, today) -> dict:
	"""One figure for Command Home, Cash & Bank, and Vans 360.

	`month` is cash in hand for the calendar month through today (the number
	Vans 360 shows). `all_time` is the same sum with no date cut. Positive
	balances only, so a holder who has been paid out does not inflate either.
	"""
	today_d = as_date(today) or date.today()
	start = today_d.replace(day=1)

	def _day(row, *fields):
		for field in fields:
			found = as_date(row.get(field))
			if found:
				return found
		return None

	month_reports = [row for row in reports or [] if (day := _day(row, "date", "posting_date")) and start <= day <= today_d]
	month_transfers = [
		row for row in transfers or [] if (day := _day(row, "posting_date", "date")) and start <= day <= today_d
	]
	month_rows = cash_balances(month_reports, month_transfers)
	all_rows = cash_balances(reports, transfers)
	return {
		"month": round(sum(money(row.get("balance")) for row in month_rows), 2),
		"all_time": round(sum(money(row.get("balance")) for row in all_rows), 2),
		"holders": len(month_rows),
		"balances": month_rows,
		"all_balances": all_rows,
	}


def beat_status(beats, reports, today) -> list:
	today_d = as_date(today) or date.today()
	last = {}
	for row in reports or []:
		beat = clean(row.get("beat"))
		day = as_date(row.get("date"))
		if not beat or not day or clean(row.get("worked")) == "No":
			continue
		if beat not in last or day > last[beat]:
			last[beat] = day
	rows = []
	for beat in beats or []:
		if str(beat.get("active") or "1").strip() in {"0", "False", "false"}:
			continue
		name = clean(beat.get("beat_name") or beat.get("name"))
		seen = last.get(name)
		every = whole(beat.get("every_n_days")) or 1
		overdue = bool(seen and (today_d - seen).days > every) or (seen is None)
		rows.append(
			{
				"beat": name,
				"van": clean(beat.get("van")),
				"planned_counters": whole(beat.get("planned_counters")),
				"last_worked": seen.isoformat() if seen else "",
				"overdue": 1 if overdue else 0,
				"beat_id": clean(beat.get("name")),
			}
		)
	return rows


def exceptions(vans, reports, start, end, today=None) -> list:
	start_d, end_d = as_date(start), as_date(end)
	today_d = as_date(today) or date.today()
	found = []
	by_van = {}
	for row in reports or []:
		if not _in_period(row.get("date"), start_d, end_d):
			continue
		by_van.setdefault(clean(row.get("van")), []).append(row)
		report_day = as_date(row.get("date"))
		if report_day and today_d and report_day > today_d:
			found.append({"van": clean(row.get("van")), "kind": "Future-dated", "date": str(row.get("date"))[:10]})
			continue
		if clean(row.get("worked")) == "No" and clean(row.get("reason")) == "SR Absent":
			found.append({"van": clean(row.get("van")), "kind": "absent", "date": str(row.get("date"))})
		if clean(row.get("worked")) != "No" and money(row.get("sales")) == 0:
			found.append({"van": clean(row.get("van")), "kind": "0%", "date": str(row.get("date"))})
		target = money(row.get("target"))
		if target and money(row.get("sales")) < target * 0.7:
			found.append({"van": clean(row.get("van")), "kind": "<70% target", "date": str(row.get("date"))})
		if money(row.get("mismatch")):
			found.append({"van": clean(row.get("van")), "kind": "mismatch", "date": str(row.get("date"))})
	for van in vans or []:
		if clean(van.get("status")) == "Idle":
			found.append({"van": clean(van.get("code") or van.get("name")), "kind": "idle", "date": ""})
	for van, rows in by_van.items():
		absent = sum(1 for row in rows if clean(row.get("worked")) == "No" and clean(row.get("reason")) == "SR Absent")
		if absent >= 3:
			found.append({"van": van, "kind": "frequent absence", "date": ""})
		visited = sum(whole(row.get("counters_visited")) for row in rows)
		productive = sum(whole(row.get("productive_counters")) for row in rows)
		if visited and productive / visited < 0.5:
			found.append({"van": van, "kind": "low strike", "date": ""})
	return found


VAN_PARTY_FIELDS = ("distributor", "customer", "stockist", "holder")
UNTAGGED_VAN = "Untagged"
NO_VAN = "No van"


def van_party_names(vans, van) -> list:
	"""Customers linked to one van: distributor, stockist, or holder, when those fields exist."""
	wanted = clean(van)
	if not wanted:
		return []
	names = []
	for row in vans or []:
		code = clean(row.get("code") or row.get("name"))
		if code != wanted and clean(row.get("name")) != wanted:
			continue
		for field in VAN_PARTY_FIELDS:
			party = clean(row.get(field))
			if party and party not in names:
				names.append(party)
	return names


def select_selling_documents(rows, van="", parties=None) -> list:
	"""Bills and orders for Vans 360.

	No van keeps every non-cancelled row. A blank custom_van stays blank so the
	page can show Untagged / No van. A van keeps that tag, or a customer linked
	to the van.
	"""
	wanted = clean(van)
	linked = {clean(name) for name in parties or [] if clean(name)}
	kept = []
	for row in rows or []:
		if whole(row.get("docstatus")) >= 2:
			continue
		tagged = clean(row.get("van") or row.get("custom_van"))
		customer = clean(row.get("customer"))
		if wanted and tagged != wanted and customer not in linked:
			continue
		kept.append(
			{
				"doctype": row.get("doctype"),
				"name": row.get("name"),
				"van": tagged,
				"customer": customer,
				"posting_date": row.get("posting_date") or row.get("date") or row.get("transaction_date"),
				"grand_total": row.get("grand_total") if row.get("grand_total") is not None else row.get("amount"),
				"status": row.get("status"),
				"docstatus": row.get("docstatus"),
			}
		)
	return kept


def selling_documents(rows) -> list:
	"""Every quotation, sales order, and invoice. Same-day rows stay separate."""
	found = []
	seen = set()
	for row in rows or []:
		doctype = clean(row.get("doctype"))
		name = clean(row.get("name"))
		if not doctype or not name or (doctype, name) in seen:
			continue
		seen.add((doctype, name))
		van = clean(row.get("van") or row.get("custom_van"))
		found.append(
			{
				"doctype": doctype,
				"name": name,
				"van": van,
				"untagged": not van,
				"van_label": van or UNTAGGED_VAN,
				"no_van": "" if van else NO_VAN,
				"customer": clean(row.get("customer")),
				"date": str(row.get("date") or row.get("posting_date") or row.get("transaction_date") or "")[:10],
				"amount": money(row.get("amount") or row.get("grand_total")),
				"status": clean(row.get("status")),
			}
		)
	found.sort(key=lambda row: (row["date"], row["name"]), reverse=True)
	return found


def reported_vs_invoiced(reports, invoices, start, end) -> list:
	"""Unbilled van-days are worked days with no submitted invoice for that van."""
	start_d, end_d = as_date(start), as_date(end)
	reported = {}
	for row in reports or []:
		if not _in_period(row.get("date"), start_d, end_d) or clean(row.get("worked")) == "No":
			continue
		key = (clean(row.get("van")), as_date(row.get("date")).isoformat())
		slot = reported.setdefault(key, {"van": key[0], "date": key[1], "reported": 0.0, "invoiced": 0.0})
		slot["reported"] = money(slot["reported"] + money(row.get("sales")))
	billed = set()
	for row in invoices or []:
		if not _in_period(row.get("posting_date"), start_d, end_d):
			continue
		if whole(row.get("docstatus")) != 1:
			continue
		key = (clean(row.get("van")), as_date(row.get("posting_date")).isoformat())
		billed.add(key)
		slot = reported.setdefault(key, {"van": key[0], "date": key[1], "reported": 0.0, "invoiced": 0.0})
		slot["invoiced"] = money(slot["invoiced"] + money(row.get("grand_total")))
		names = slot.setdefault("invoices", [])
		invoice_name = clean(row.get("name"))
		if invoice_name and invoice_name not in names:
			names.append(invoice_name)
	rows = []
	for key, slot in reported.items():
		slot["unbilled"] = 0 if key in billed else 1
		rows.append(slot)
	rows.sort(key=lambda row: (row["date"], row["van"]))
	return rows


def report_table(kind, reports, vans, beats, transfers, today) -> tuple:
	"""Columns and rows for one download. kind selects the sheet."""
	name = clean(kind).lower()
	if name in {"van summary", "summary"}:
		columns = ["Van", "Area", "Sales", "Target", "Days"]
		bucket = {}
		for row in reports or []:
			van = clean(row.get("van"))
			slot = bucket.setdefault(van, {"sales": 0.0, "target": 0.0, "days": 0})
			slot["sales"] = money(slot["sales"] + money(row.get("sales")))
			slot["target"] = money(slot["target"] + money(row.get("target")))
			slot["days"] += 1
		areas = {clean(row.get("code") or row.get("name")): clean(row.get("area")) for row in vans or []}
		data = [[van, areas.get(van, ""), slot["sales"], slot["target"], slot["days"]] for van, slot in sorted(bucket.items())]
		return columns, data
	if name in {"sr", "sr leaderboard"}:
		columns = ["Worked by", "Sales", "Target", "Days"]
		data = [[row["worked_by"], row["sales"], row["target"], row["days"]] for row in sr_leaderboard(reports, "2000-01-01", "2999-01-01")]
		return columns, data
	if name == "beat":
		columns = ["Beat", "Van", "Planned", "Last worked", "Overdue"]
		data = [
			[row["beat"], row["van"], row["planned_counters"], row["last_worked"], row["overdue"]]
			for row in beat_status(beats, reports, today)
		]
		return columns, data
	if name in {"collections", "collections/credit"}:
		columns = ["Date", "Van", "Cash", "Online", "Credit", "Discount"]
		data = [
			[row.get("date"), row.get("van"), money(row.get("cash")), money(row.get("online")), money(row.get("credit")), money(row.get("discount"))]
			for row in reports or []
		]
		return columns, data
	if name in {"cash", "cash transfers"}:
		columns = ["Date", "From", "To", "Amount", "Reference"]
		data = [
			[row.get("posting_date"), row.get("from_holder"), row.get("to_holder") or row.get("to_bank"), money(row.get("amount")), row.get("reference")]
			for row in transfers or []
		]
		return columns, data
	if name in {"new outlets", "outlets"}:
		columns = ["Date", "Van", "New outlets"]
		data = [[row.get("date"), row.get("van"), whole(row.get("new_outlets"))] for row in reports or [] if whole(row.get("new_outlets"))]
		return columns, data
	columns = ["Date", "Van", "Item", "Qty", "Rate", "Amount"]
	data = []
	for row in reports or []:
		lines = row.get("items") or []
		if not lines:
			data.append([row.get("date"), row.get("van"), "", "", "", money(row.get("sales"))])
			continue
		for line in lines:
			data.append([row.get("date"), row.get("van"), line.get("item"), money(line.get("qty")), money(line.get("rate")), money(line.get("amount"))])
	return columns, data


def rows_to_csv(columns, data) -> str:
	buffer = io.StringIO()
	writer = csv.writer(buffer)
	writer.writerow(columns)
	for row in data:
		writer.writerow(row)
	return buffer.getvalue()


def plain_row(row) -> dict:
	"""Copy a row without calling a missing method.

	Frappe's `_dict` answers any missing attribute with None, so hasattr(row, "as_dict")
	is true and row.as_dict() raises TypeError. A real Document as_dict is callable.
	"""
	if isinstance(row, dict):
		return dict(row)
	as_dict = getattr(row, "as_dict", None)
	if callable(as_dict):
		return as_dict()
	return {}


def empty_dashboard() -> dict:
	return {
		"overview": {
			"sales": 0.0,
			"target": 0.0,
			"percent": 0.0,
			"run_rate": None,
			"days_left": 0,
			"vans_logged_today": 0,
			"strike": 0.0,
			"missed_van_days": 0,
			"mismatches": 0,
			"new_outlets": 0,
			"last_keyed": "",
		},
		"vans": [],
		"leaderboard": [],
		"collections": {"cash": 0.0, "online": 0.0, "credit": 0.0, "discount": 0.0, "total_collected": 0.0},
		"beats": [],
		"exceptions": [],
		"reported_vs_invoiced": [],
		"cash": {"balances": [], "transfers": []},
		"stock": [],
		"monthly_report": empty_monthly_sales_report(),
	}


def build_report_views(vans, reports, lines, start, end, today=None) -> dict:
	"""Van, employee, and territory totals.

	Sales are the report's own sales figure, the same number as the header and
	the leaderboard. Item lines are not required, and Sales Invoice is not read.
	A live van with no worked report still counts as a missed day.
	"""
	start_d, end_d = as_date(start), as_date(end)
	today_d = as_date(today) or date.today()
	empty = {"rows": [], "totals": _report_totals([]), "daily": {}}
	if not start_d or not end_d or end_d < start_d:
		return {"van": empty, "employee": empty, "territory": empty}
	by_van_date = {}
	for row in reports or []:
		day = as_date(row.get("date"))
		code = clean(row.get("van"))
		if not day or not code or not _in_period(day, start_d, end_d):
			continue
		by_van_date.setdefault(code, {}).setdefault(day.isoformat(), []).append(row)
	groups = {"van": {}, "employee": {}, "territory": {}}
	van_days_counted = set()
	day = start_d
	while day <= end_d:
		iso = day.isoformat()
		future = bool(today_d and day > today_d)
		for van in vans or []:
			code = clean(van.get("code") or van.get("name"))
			if not code:
				continue
			rows = [row for row in by_van_date.get(code, {}).get(iso, []) if report_counts_toward_sales(row)]
			worked = any(clean(row.get("worked")) != "No" for row in rows)
			live = clean(van.get("status")) == "Live" and not van_is_hidden(van)
			if future and not rows:
				continue
			if not rows and not (live and not worked):
				continue
			territory = clean(van.get("territory")) or "Unassigned"
			if not rows:
				daily = {
					"date": iso,
					"van": code,
					"employee": "Unassigned",
					"sales": None,
					"collections": 0.0,
					"counters": 0,
					"productive": 0,
					"worked": "No",
				}
				_add_report_day(groups["van"], code, code, daily, False)
				_add_report_day(groups["territory"], territory, territory, daily, False)
				continue
			for row in rows:
				employee = report_person(row)
				worked_row = clean(row.get("worked")) != "No"
				daily = {
					"date": iso,
					"van": code,
					"employee": employee,
					"sales": money(row.get("sales")),
					"collections": money(money(row.get("cash")) + money(row.get("online"))),
					"counters": whole(row.get("counters_visited")),
					"productive": whole(row.get("productive_counters")),
					"worked": "Yes" if worked_row else "No",
				}
				count_missed = worked_row if not future else True
				van_key = (code, iso)
				if van_key in van_days_counted:
					_add_report_sales_only(groups["van"], code, daily)
					_add_report_sales_only(groups["territory"], territory, daily)
				else:
					van_days_counted.add(van_key)
					_add_report_day(groups["van"], code, code, daily, count_missed)
					_add_report_day(groups["territory"], territory, territory, daily, count_missed)
				_add_report_day(groups["employee"], employee, employee, daily, count_missed)
		day += timedelta(days=1)
	return {name: _finish_report(bucket) for name, bucket in groups.items()}


def _add_report_sales_only(bucket, key, daily) -> None:
	slot = bucket.get(key)
	if not slot:
		return
	if daily.get("sales") is not None:
		slot["sales"] = money(slot["sales"] + daily["sales"])
		slot["has_sales"] = True
	slot["collections"] = money(slot["collections"] + daily["collections"])
	slot["counters"] += daily["counters"]
	slot["productive"] += daily["productive"]
	slot["daily"].append(daily)


def _add_report_day(bucket, key, label, daily, worked) -> None:
	slot = bucket.setdefault(
		key,
		{
			"key": key,
			"label": label,
			"sales": 0.0,
			"has_sales": False,
			"collections": 0.0,
			"days_worked": 0,
			"days_missed": 0,
			"counters": 0,
			"productive": 0,
			"daily": [],
		},
	)
	if daily.get("sales") is not None:
		slot["sales"] = money(slot["sales"] + daily["sales"])
		slot["has_sales"] = True
	slot["collections"] = money(slot["collections"] + daily["collections"])
	if worked:
		slot["days_worked"] += 1
	else:
		slot["days_missed"] += 1
	slot["counters"] += daily["counters"]
	slot["productive"] += daily["productive"]
	slot["daily"].append(daily)


def _finish_report(bucket) -> dict:
	rows = []
	for slot in bucket.values():
		rows.append(
			{
				"key": slot["key"],
				"label": slot["label"],
				"sales": money(slot["sales"]) if slot["has_sales"] else None,
				"collections": slot["collections"],
				"days_worked": slot["days_worked"],
				"days_missed": slot["days_missed"],
				"counters": slot["counters"],
				"strike": money(slot["productive"] / slot["counters"] * 100) if slot["counters"] else None,
				"daily": slot["daily"],
			}
		)
	rows.sort(key=lambda row: (-(row["sales"] or 0), row["label"]))
	return {"rows": rows, "totals": _report_totals(rows)}


def _report_totals(rows) -> dict:
	sales_seen = any(row.get("sales") is not None for row in rows or [])
	counters = sum(whole(row.get("counters")) for row in rows or [])
	productive = 0.0
	for row in rows or []:
		if row.get("strike") is not None and row.get("counters"):
			productive += float(row["strike"]) * float(row["counters"]) / 100
	return {
		"label": "Total",
		"sales": money(sum(row.get("sales") or 0 for row in rows or [])) if sales_seen else None,
		"collections": money(sum(money(row.get("collections")) for row in rows or [])),
		"days_worked": sum(whole(row.get("days_worked")) for row in rows or []),
		"days_missed": sum(whole(row.get("days_missed")) for row in rows or []),
		"counters": counters,
		"strike": money(productive / counters * 100) if counters else None,
	}


def assemble_dashboard(vans, reports, invoices, beats, transfers, today, start, end, monthly_targets=None) -> dict:
	"""Dashboard for any period, including a fleet with no daily reports yet."""
	vans = [plain_row(row) for row in vans or []]
	reports = [plain_row(row) for row in reports or []]
	invoices = [plain_row(row) for row in invoices or []]
	beats = [plain_row(row) for row in beats or []]
	transfers = [plain_row(row) for row in transfers or []]
	monthly_targets = [plain_row(row) for row in monthly_targets or []]
	payload = empty_dashboard()
	payload["overview"] = fleet_overview(vans, reports, today, start, end)
	payload["vans"] = vans
	payload["leaderboard"] = apply_person_targets(sr_leaderboard(reports, start, end), monthly_targets, start, end)
	payload["collections"] = collections_summary(reports, start, end)
	payload["beats"] = beat_status(beats, reports, today)
	payload["exceptions"] = exceptions(vans, reports, start, end, today)
	cash = summarize_van_cash(reports, transfers, today)
	payload["cash"] = {
		"balances": cash["balances"],
		"transfers": transfers[:20],
		"month": cash["month"],
		"all_time": cash["all_time"],
		"holders": cash["holders"],
	}
	payload["reported_vs_invoiced"] = reported_vs_invoiced(reports, invoices, start, end)
	try:
		payload["monthly_report"] = build_monthly_sales_report(
			vans, reports, today, start, end, monthly_targets=monthly_targets
		)
	except Exception:
		payload["monthly_report"] = empty_monthly_sales_report(today, start, end)
	return payload


STATUS_RED = "red"
STATUS_YELLOW = "yellow"
STATUS_GREEN = "green"
STATUS_NONE = "none"


def calendar_days_in_month(value) -> int:
	"""Number of calendar days in the month that contains value."""
	day = as_date(value)
	if not day:
		return 0
	return calendar.monthrange(day.year, day.month)[1]


def monthly_target_amount(daily_target, days) -> float:
	"""Daily target times the day count. Zero or missing days stay zero."""
	count = whole(days)
	if count <= 0:
		return 0.0
	return money(money(daily_target) * count)


def derived_daily_target(monthly_amount, days_in_month) -> float:
	"""Monthly amount divided by calendar days. Zero days stay zero."""
	days = whole(days_in_month)
	if days <= 0:
		return 0.0
	return money(money(monthly_amount) / days)


def month_key(value) -> str:
	day = as_date(value)
	if not day:
		return ""
	return f"{day.year:04d}-{day.month:02d}"


def month_start(value):
	day = as_date(value)
	if not day:
		return None
	return day.replace(day=1)


def previous_month_start(value):
	start = month_start(value)
	if not start:
		return None
	if start.month == 1:
		return start.replace(year=start.year - 1, month=12)
	return start.replace(month=start.month - 1)


def unique_target_key(company, month, van="", person="") -> str:
	subject = f"van:{clean(van)}" if clean(van) else f"person:{clean(person).casefold()}"
	return f"{clean(company)}|{month_key(month)}|{subject}"


def prepare_monthly_target_row(row) -> dict:
	"""Validate one stored monthly target. Company, month, and van or person are required."""
	company = clean((row or {}).get("company"))
	month = month_start((row or {}).get("month"))
	kind = clean((row or {}).get("target_kind")) or ("Person" if clean((row or {}).get("person")) and not clean((row or {}).get("van")) else "Van")
	van = clean((row or {}).get("van"))
	person = clean((row or {}).get("person"))
	if not company:
		raise VanError("Choose a company.")
	if not month:
		raise VanError("Choose a month.")
	if kind not in {"Van", "Person"}:
		raise VanError("Choose Van or Person.")
	if kind == "Van":
		if not van:
			raise VanError("Choose a van.")
		person = ""
	else:
		if not person:
			raise VanError("Choose a person.")
		van = ""
	amount = money((row or {}).get("amount"))
	if amount < 0:
		raise VanError("A monthly target cannot be negative.")
	return {
		"company": company,
		"month": month.isoformat(),
		"target_kind": kind,
		"van": van,
		"person": person,
		"amount": amount,
		"unique_key": unique_target_key(company, month, van, person),
	}


def duplicate_target_problem(rows) -> str:
	seen = set()
	for row in rows or []:
		try:
			key = prepare_monthly_target_row(row)["unique_key"]
		except VanError as exc:
			return str(exc)
		if key in seen:
			return "A monthly target already exists for this company, month, and van or person."
		seen.add(key)
	return ""


def index_monthly_targets(rows, month) -> tuple:
	"""Van code -> amount, and person casefold -> amount, for one month."""
	wanted = month_key(month)
	vans = {}
	people = {}
	for row in rows or []:
		if wanted and month_key(row.get("month")) != wanted:
			continue
		amount = money(row.get("amount"))
		van = clean(row.get("van"))
		person = clean(row.get("person"))
		kind = clean(row.get("target_kind"))
		if van and kind != "Person":
			vans[van] = amount
		elif person:
			people[person.casefold()] = amount
	return vans, people


def index_van_targets_by_month(rows) -> dict:
	found = {}
	for row in rows or []:
		van = clean(row.get("van"))
		kind = clean(row.get("target_kind"))
		if not van or kind == "Person":
			continue
		found.setdefault(month_key(row.get("month")), {})[van] = money(row.get("amount"))
	return found


def van_has_period_activity(code, reports, start, end) -> bool:
	for row in reports or []:
		if clean(row.get("van")) != clean(code):
			continue
		if not report_counts_toward_sales(row):
			continue
		if _in_period(row.get("date"), as_date(start), as_date(end)):
			return True
	return False


def vans_for_period(vans, reports, start, end) -> list:
	"""Hidden vans stay out unless they have reports or sales in the selected period."""
	kept = []
	for van in vans or []:
		code = clean(van.get("code") or van.get("name"))
		if van_is_hidden(van) and not van_has_period_activity(code, reports, start, end):
			continue
		kept.append(van)
	return kept


def draft_report_summary(reports, start, end) -> dict:
	count = 0
	sales = 0.0
	for row in reports or []:
		if not report_counts_toward_sales(row):
			continue
		if not _in_period(row.get("date"), as_date(start), as_date(end)):
			continue
		try:
			draft = int(row.get("docstatus") or 0) == 0
		except (TypeError, ValueError):
			draft = False
		if not draft:
			continue
		count += 1
		sales = money(sales + money(row.get("sales")))
	return {"count": count, "sales": sales}


def months_spanned(start, end) -> list:
	start_d, end_d = as_date(start), as_date(end)
	if not start_d or not end_d or end_d < start_d:
		return []
	months = []
	cursor = start_d.replace(day=1)
	last = end_d.replace(day=1)
	while cursor <= last:
		months.append(cursor)
		if cursor.month == 12:
			cursor = cursor.replace(year=cursor.year + 1, month=1)
		else:
			cursor = cursor.replace(month=cursor.month + 1)
	return months


def days_of_month_in_range(month, start, end) -> int:
	month_d, start_d, end_d = as_date(month), as_date(start), as_date(end)
	if not month_d or not start_d or not end_d:
		return 0
	first = max(start_d, month_d.replace(day=1))
	last_day = calendar.monthrange(month_d.year, month_d.month)[1]
	last = min(end_d, month_d.replace(day=last_day))
	if last < first:
		return 0
	return (last - first).days + 1


def resolve_van_period_target(van, monthly_by_van, start, end, targets_by_month=None) -> dict:
	"""Use saved monthly targets only. A missing month is Not set, never daily × days."""
	code = clean((van or {}).get("code") or (van or {}).get("name"))
	months = months_spanned(start, end)
	missing = []
	total = 0.0
	any_set = False
	for month in months:
		key = month_key(month)
		stored = None
		if targets_by_month and code:
			stored = (targets_by_month.get(key) or {}).get(code)
		elif monthly_by_van and code and len(months) == 1:
			stored = monthly_by_van.get(code) if code in monthly_by_van else None
		if stored is None:
			missing.append(key)
			continue
		any_set = True
		month_days = calendar_days_in_month(month)
		in_range = days_of_month_in_range(month, start, end)
		if period_is_calendar_month(start, end):
			total = money(total + money(stored))
		else:
			total = money(total + money(stored) * in_range / month_days) if month_days else total
	if not any_set:
		return {
			"monthly_target": None,
			"daily_target": 0.0,
			"basis": "not_set",
			"stored_monthly": None,
			"missing_months": missing,
			"target_label": "Not set",
		}
	daily = derived_daily_target(total, target_day_count(start, end) or 1)
	return {
		"monthly_target": money(total),
		"daily_target": daily,
		"basis": "monthly" if not missing else "partial",
		"stored_monthly": money(total),
		"missing_months": missing,
		"target_label": "Not set" if missing else "",
	}


def copy_last_month_amounts(current_rows, previous_rows) -> list:
	"""Prefill blank current amounts from last month. Existing typed values stay."""
	previous_vans, previous_people = index_monthly_targets(previous_rows, None)
	# index_monthly_targets with month None skips the month filter because wanted is "".
	filled = []
	for row in current_rows or []:
		item = dict(row)
		if item.get("amount") not in (None, ""):
			filled.append(item)
			continue
		van = clean(item.get("van"))
		person = clean(item.get("person"))
		if van and van in previous_vans:
			item["amount"] = previous_vans[van]
			item["copied"] = 1
		elif person and person.casefold() in previous_people:
			item["amount"] = previous_people[person.casefold()]
			item["copied"] = 1
		filled.append(item)
	return filled


def target_sheet_rows(vans, people, current_targets, previous_targets=None) -> dict:
	"""Month sheet for every van, plus optional person rows."""
	current_vans, current_people = index_monthly_targets(current_targets, None)
	van_rows = []
	for van in vans or []:
		code = clean(van.get("code") or van.get("name"))
		if not code:
			continue
		amount = current_vans.get(code)
		van_rows.append(
			{
				"van": code,
				"sr_name": clean(van.get("dedicated_sr")) or "Unassigned",
				"amount": amount,
				"fallback_daily": money(van.get("daily_target")),
				"has_monthly": amount is not None,
			}
		)
	person_rows = []
	seen = set()
	for name in people or []:
		person = clean(name)
		if not person or person.casefold() in seen:
			continue
		seen.add(person.casefold())
		amount = current_people.get(person.casefold())
		person_rows.append({"person": person, "amount": amount, "has_monthly": amount is not None})
	for key, amount in current_people.items():
		if key in seen:
			continue
		person_rows.append({"person": key, "amount": amount, "has_monthly": True})
	sheet = {"vans": van_rows, "people": person_rows}
	if previous_targets is not None:
		sheet["vans"] = copy_last_month_amounts(van_rows, previous_targets)
		sheet["people"] = copy_last_month_amounts(person_rows, previous_targets)
	return sheet


def achievement_percent(sales, target):
	"""Sales as a percent of target. A zero or missing target returns None."""
	goal = money(target)
	if goal <= 0:
		return None
	return money(money(sales) / goal * 100)


def pro_rata_percent(sales, daily_target, days_worked):
	"""Sales divided by daily target times days worked. Zero days or target returns None."""
	worked = whole(days_worked)
	goal = monthly_target_amount(daily_target, worked)
	if goal <= 0:
		return None
	return money(money(sales) / goal * 100)


def status_band(percent) -> dict:
	"""Red below 70, yellow from 70 to below 85, green at 85 and above."""
	if percent is None:
		return {"key": STATUS_NONE, "label": "—", "tone": STATUS_NONE}
	value = float(percent)
	if value < 70:
		return {"key": STATUS_RED, "label": "Red (<70%)", "tone": STATUS_RED}
	if value < 85:
		return {"key": STATUS_YELLOW, "label": "Yellow (70–84.9%)", "tone": STATUS_YELLOW}
	return {"key": STATUS_GREEN, "label": "Green (≥85%)", "tone": STATUS_GREEN}


def report_as_of(today, start, end):
	"""Last day the report should count. Today if it falls in the range, else the range end."""
	start_d, end_d = as_date(start), as_date(end)
	today_d = as_date(today)
	if not start_d or not end_d:
		return today_d or end_d or start_d
	if today_d and start_d <= today_d <= end_d:
		return today_d
	if today_d and today_d < start_d:
		return start_d
	return end_d


def period_is_calendar_month(start, end) -> bool:
	start_d, end_d = as_date(start), as_date(end)
	if not start_d or not end_d or start_d.day != 1:
		return False
	if start_d.year != end_d.year or start_d.month != end_d.month:
		return False
	return end_d.day == calendar.monthrange(start_d.year, start_d.month)[1]


def target_day_count(start, end) -> int:
	"""Full calendar month uses every day of that month. Any other range uses its own length."""
	start_d, end_d = as_date(start), as_date(end)
	if not start_d or not end_d or end_d < start_d:
		return 0
	if period_is_calendar_month(start_d, end_d):
		return calendar_days_in_month(start_d)
	return (end_d - start_d).days + 1


def elapsed_day_count(start, as_of) -> int:
	start_d, as_of_d = as_date(start), as_date(as_of)
	if not start_d or not as_of_d or as_of_d < start_d:
		return 0
	return (as_of_d - start_d).days + 1


def empty_monthly_sales_report(today=None, start=None, end=None) -> dict:
	as_of = report_as_of(today, start, end)
	return {
		"title": "Van 360 Monthly Sales Report",
		"brand_line": "LIVE ERPNext VANS 360",
		"company": "",
		"division": "",
		"period_label": "",
		"range_kind": "month",
		"as_of": as_of.isoformat() if as_of else "",
		"start": as_date(start).isoformat() if as_date(start) else "",
		"end": as_date(end).isoformat() if as_date(end) else "",
		"calendar_days": target_day_count(start, end),
		"elapsed_days": elapsed_day_count(start, as_of),
		"van_count": 0,
		"daily_target_total": 0.0,
		"kpis": {
			"sales": 0.0,
			"collections": 0.0,
			"collection_percent": None,
			"monthly_target": 0.0,
			"achievement_percent": None,
			"pro_rata_percent": None,
			"van_days_worked": 0,
			"days_missed": 0,
			"counters": 0,
		},
		"rows": [],
		"totals": {
			"label": "TOTAL (0 VANS)",
			"sales": 0.0,
			"monthly_target": 0.0,
			"days_worked": 0,
			"achievement_percent": None,
			"status": status_band(None),
		},
		"notes": [],
		"legend": _status_legend(),
		"error": "",
	}


def _status_legend() -> list:
	return [
		{"key": STATUS_RED, "label": "Red (<70%)", "detail": "Below 70% of the period target"},
		{"key": STATUS_YELLOW, "label": "Yellow (70–84.9%)", "detail": "70% to under 85% of the period target"},
		{"key": STATUS_GREEN, "label": "Green (≥85%)", "detail": "85% and above of the period target"},
	]


def _month_name(day) -> str:
	names = (
		"January",
		"February",
		"March",
		"April",
		"May",
		"June",
		"July",
		"August",
		"September",
		"October",
		"November",
		"December",
	)
	found = as_date(day)
	if not found:
		return ""
	return f"{names[found.month - 1]} {found.year}"


def _short_date(day) -> str:
	found = as_date(day)
	if not found:
		return ""
	months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
	return f"{found.day} {months[found.month - 1]} {found.year}"


def monthly_period_label(start, end, as_of, today=None) -> str:
	"""Human label for the header. Custom ranges are named as a custom range."""
	start_d, end_d, as_of_d = as_date(start), as_date(end), as_date(as_of)
	today_d = as_date(today)
	if period_is_calendar_month(start_d, end_d):
		month = _month_name(start_d)
		if as_of_d and end_d and as_of_d < end_d:
			return f"{month} · MTD as of {_short_date(as_of_d)}"
		if today_d and as_of_d and as_of_d == today_d and end_d and today_d < end_d:
			return f"{month} · MTD as of {_short_date(as_of_d)}"
		return f"{month} · as of {_short_date(as_of_d or end_d)}"
	if start_d and end_d and start_d == end_d:
		return f"Day · {_short_date(start_d)}"
	if start_d and end_d:
		return f"Custom range {_short_date(start_d)} – {_short_date(end_d)} · as of {_short_date(as_of_d or end_d)}"
	return ""


def monthly_report_title(start, end) -> str:
	if period_is_calendar_month(start, end):
		return "Van 360 Monthly Sales Report"
	start_d, end_d = as_date(start), as_date(end)
	if start_d and end_d and start_d == end_d:
		return "Van 360 Daily Sales Report"
	return "Van 360 Sales Report"


def _people_on_van(rows) -> list:
	people = []
	seen = set()
	for row in rows or []:
		if clean(row.get("worked")) == "No":
			continue
		name = report_person(row)
		key = name.casefold()
		if key in seen:
			continue
		seen.add(key)
		people.append(name)
	return people


def _sr_role(name, dedicated, officer) -> str:
	person = clean(name).casefold()
	if dedicated and person == clean(dedicated).casefold():
		return "Dedicated SR"
	if officer and person == clean(officer).casefold():
		return "Sales Officer (SO)"
	return "Support SR"


def sr_split_for_van(van, reports) -> dict:
	"""One line per SR who worked this van. The current assignee is not used."""
	officer = clean((van or {}).get("sales_officer"))
	worked_rows = [row for row in reports or [] if clean(row.get("worked")) != "No" and report_counts_toward_sales(row)]
	people = _people_on_van(worked_rows)
	split = []
	for name in people:
		days = set()
		sales = 0.0
		collections = 0.0
		for row in worked_rows:
			if report_person(row).casefold() != name.casefold():
				continue
			day = as_date(row.get("date"))
			if day:
				days.add(day.isoformat())
			sales = money(sales + money(row.get("sales")))
			collections = money(collections + money(row.get("cash")) + money(row.get("online")))
		split.append(
			{
				"name": name,
				"role": "Sales Officer (SO)" if officer and name.casefold() == officer.casefold() else "SR",
				"days": len(days),
				"sales": sales,
				"collections": collections,
			}
		)
	split.sort(key=lambda row: (-row["sales"], -row["days"], row["name"]))
	label = ", ".join(item["name"] for item in split) if split else "Unassigned"
	return {
		"sr_name": split[0]["name"] if len(split) == 1 else ("Unassigned" if not split else label),
		"sr_label": label,
		"shared": len(split) > 1,
		"split": split,
	}


def build_monthly_sales_report(vans, reports, today, start, end, company="", division="", monthly_targets=None) -> dict:
	"""Monthly (or custom-range) sales report from vans and daily reports already loaded."""
	start_d, end_d = as_date(start), as_date(end)
	as_of = report_as_of(today, start_d, end_d)
	payload = empty_monthly_sales_report(today, start_d, end_d)
	payload["company"] = clean(company)
	payload["division"] = clean(division)
	payload["title"] = monthly_report_title(start_d, end_d)
	payload["period_label"] = monthly_period_label(start_d, end_d, as_of, today)
	payload["range_kind"] = (
		"month" if period_is_calendar_month(start_d, end_d) else "day" if start_d and end_d and start_d == end_d else "custom"
	)
	brand = clean(division) or clean(company) or "Vans 360"
	payload["brand_line"] = f"{brand.upper()} · LIVE ERPNext VANS 360"
	if not start_d or not end_d or not as_of:
		return payload
	count_until = as_of if as_of <= end_d else end_d
	target_days = target_day_count(start_d, end_d)
	elapsed = elapsed_day_count(start_d, count_until)
	payload["calendar_days"] = target_days
	payload["elapsed_days"] = elapsed
	by_van = {}
	for row in reports or []:
		day = as_date(row.get("date"))
		code = clean(row.get("van"))
		if not day or not code or day < start_d or day > count_until:
			continue
		by_van.setdefault(code, []).append(row)
	rows = []
	daily_target_total = 0.0
	pro_rata_target = 0.0
	monthly_by_van, _people = index_monthly_targets(monthly_targets, start_d)
	targets_by_month = index_van_targets_by_month(monthly_targets)
	visible = vans_for_period(vans, reports, start_d, count_until)
	for van in visible:
		code = clean(van.get("code") or van.get("name"))
		if not code:
			continue
		van_reports = [row for row in by_van.get(code, []) if report_counts_toward_sales(row)]
		sales = money(sum(money(row.get("sales")) for row in van_reports))
		collections = money(sum(money(row.get("cash")) + money(row.get("online")) for row in van_reports))
		worked_dates = {
			as_date(row.get("date")).isoformat()
			for row in van_reports
			if clean(row.get("worked")) != "No" and as_date(row.get("date"))
		}
		days_worked = len(worked_dates)
		live = clean(van.get("status")) == "Live" and not van_is_hidden(van)
		days_missed = max(elapsed - days_worked, 0) if live else 0
		counters = sum(whole(row.get("counters_visited")) for row in van_reports)
		productive = sum(whole(row.get("productive_counters")) for row in van_reports)
		resolved = resolve_van_period_target(van, monthly_by_van, start_d, end_d, targets_by_month)
		daily = resolved["daily_target"]
		month_target = resolved["monthly_target"]
		if month_target is not None and resolved["basis"] == "monthly":
			daily_target_total = money(daily_target_total + daily)
			pro_rata_target = money(pro_rata_target + monthly_target_amount(daily, days_worked))
		percent = achievement_percent(sales, month_target) if month_target is not None and resolved["basis"] == "monthly" else None
		pro_rata = pro_rata_percent(sales, daily, days_worked) if resolved["basis"] == "monthly" else None
		sr = sr_split_for_van(van, van_reports)
		daily_rows = []
		seen_days = set()
		for row in sorted(van_reports, key=lambda item: str(item.get("date") or "")):
			day = as_date(row.get("date"))
			if not day:
				continue
			iso = day.isoformat()
			day_rows = [item for item in van_reports if as_date(item.get("date")) == day]
			for item in day_rows:
				daily_rows.append(
					{
						"date": iso,
						"van": code,
						"employee": report_person(item),
						"sales": money(item.get("sales")),
						"collections": money(money(item.get("cash")) + money(item.get("online"))),
						"counters": whole(item.get("counters_visited")),
						"worked": "Yes" if clean(item.get("worked")) != "No" else "No",
						"report": clean(item.get("name")),
					}
				)
			if iso in seen_days:
				continue
			seen_days.add(iso)
		rows.append(
			{
				"key": code,
				"van": code,
				"area": clean(van.get("area")),
				"sr_name": sr["sr_name"],
				"sr_label": sr["sr_label"],
				"shared": sr["shared"],
				"split": sr["split"],
				"sales": sales,
				"collections": collections,
				"daily_target": daily,
				"monthly_target": month_target,
				"target_label": "Not set" if month_target is None or resolved["basis"] != "monthly" else "",
				"target_basis": resolved["basis"],
				"missing_months": resolved.get("missing_months") or [],
				"hidden": 1 if van_is_hidden(van) else 0,
				"days_worked": days_worked,
				"days_missed": days_missed,
				"counters": counters,
				"strike": money(productive / counters * 100) if counters else None,
				"achievement_percent": percent,
				"pro_rata_percent": pro_rata,
				"status": status_band(percent),
				"daily": daily_rows,
			}
		)
	rows.sort(key=lambda row: (-row["sales"], row["van"]))
	sales_total = money(sum(row["sales"] for row in rows))
	collections_total = money(sum(row["collections"] for row in rows))
	targeted = [row for row in rows if row.get("target_basis") == "monthly" and row.get("monthly_target") is not None]
	unset = [row for row in rows if row.get("target_basis") != "monthly"]
	target_total = money(sum(row["monthly_target"] or 0 for row in targeted))
	targeted_sales = money(sum(row["sales"] for row in targeted))
	worked_total = sum(row["days_worked"] for row in rows)
	missed_total = sum(row["days_missed"] for row in rows)
	counters_total = sum(row["counters"] for row in rows)
	achievement = achievement_percent(targeted_sales, target_total) if targeted else None
	fleet_pro_rata = achievement_percent(targeted_sales, pro_rata_target) if targeted else None
	collection_percent = achievement_percent(collections_total, sales_total)
	payload["van_count"] = len(rows)
	payload["daily_target_total"] = daily_target_total
	payload["kpis"] = {
		"sales": sales_total,
		"collections": collections_total,
		"collection_percent": collection_percent,
		"monthly_target": target_total if targeted else None,
		"target_label": "Not set" if not targeted else "",
		"vans_without_target": len(unset),
		"achievement_percent": achievement,
		"pro_rata_percent": fleet_pro_rata,
		"van_days_worked": worked_total,
		"days_missed": missed_total,
		"counters": counters_total,
	}
	payload["rows"] = rows
	payload["totals"] = {
		"label": f"TOTAL ({len(rows)} VAN{'S' if len(rows) != 1 else ''})",
		"sales": sales_total,
		"monthly_target": target_total if targeted else None,
		"target_label": "Not set" if not targeted else "",
		"days_worked": worked_total,
		"collections": collections_total,
		"achievement_percent": achievement,
		"status": status_band(achievement),
	}
	drafts = draft_report_summary(reports, start_d, count_until)
	payload["drafts"] = drafts
	payload["notes"] = monthly_report_notes(payload)
	if drafts["count"]:
		payload["notes"].append(
			f"{drafts['count']} draft report{'s' if drafts['count'] != 1 else ''} included, sales {_plain_money(drafts['sales'])}."
		)
	return payload


def monthly_report_notes(report) -> list:
	"""Short notes generated from the live figures. No stored commentary."""
	notes = []
	days = whole((report or {}).get("calendar_days"))
	kind = clean((report or {}).get("range_kind")) or "month"
	monthly_used = [clean(row.get("van")) for row in (report or {}).get("rows") or [] if row.get("target_basis") == "monthly"]
	unset_used = [clean(row.get("van")) for row in (report or {}).get("rows") or [] if row.get("target_basis") != "monthly"]
	if monthly_used:
		notes.append(
			"Saved monthly targets are used for "
			+ ", ".join(monthly_used[:4])
			+ ("…" if len(monthly_used) > 4 else "")
			+ ". Achievement uses only vans with a target. Pro-rata = monthly ÷ days in month × days worked."
		)
	if unset_used:
		notes.append(
			f"{len(unset_used)} van{'s' if len(unset_used) != 1 else ''} have no target set"
			+ (f" ({', '.join(unset_used[:4])})" if unset_used else "")
			+ ". Their sales stay in total sales and stay out of the achievement percentage."
		)
	missing = []
	for row in (report or {}).get("rows") or []:
		for month in row.get("missing_months") or []:
			if month not in missing:
				missing.append(month)
	if missing and kind != "month":
		notes.append("No target is set for " + ", ".join(missing) + " in this range.")
	pro_bits = []
	for row in (report or {}).get("rows") or []:
		pro = row.get("pro_rata_percent")
		if pro is None:
			continue
		band = status_band(pro)
		pro_bits.append((pro, f"{row.get('van')} is at {_plain_percent(pro)} ({band['label'].split()[0]})"))
	pro_bits.sort(key=lambda item: -item[0])
	fleet_pro = ((report or {}).get("kpis") or {}).get("pro_rata_percent")
	if pro_bits:
		shown = "; ".join(text for _pro, text in pro_bits[:2])
		fleet = f" Fleet pro-rata is {_plain_percent(fleet_pro)}." if fleet_pro is not None else ""
		notes.append(f"Pro-rata on days worked: {shown}.{fleet}")
	elif fleet_pro is None:
		notes.append("Pro-rata is blank when a van has no daily target or no days worked.")
	for row in (report or {}).get("rows") or []:
		if whole(row.get("days_worked")) == 0:
			notes.append(f"{row.get('van')} has 0 working days in this period.")
	return notes[:8]


def _plain_money(value) -> str:
	number = money(value)
	sign = "-" if number < 0 else ""
	whole_n = int(round(abs(number)))
	text = str(whole_n)
	if len(text) > 3:
		head, tail = text[:-3], text[-3:]
		groups = []
		while len(head) > 2:
			groups.append(head[-2:])
			head = head[:-2]
		if head:
			groups.append(head)
		text = ",".join(reversed(groups)) + "," + tail
	return f"{sign}₹{text}"


def _plain_percent(value) -> str:
	if value is None:
		return "—"
	rounded = money(value)
	if rounded == int(rounded):
		return f"{int(rounded)}%"
	return f"{rounded:.1f}%"


def monthly_report_export(report) -> tuple:
	"""Columns and rows for the monthly report Excel and PDF."""
	columns = ["Van", "SR", "Days", "Sales", "Collections", "Target", "% of Target", "Status"]
	data = []
	for row in (report or {}).get("rows") or []:
		target = "Not set" if row.get("monthly_target") is None or row.get("target_basis") != "monthly" else row.get("monthly_target")
		percent = "" if row.get("achievement_percent") is None else row.get("achievement_percent")
		status = (row.get("status") or {}).get("label") or ""
		lines = row.get("split") or [{"name": "Unassigned", "days": row.get("days_worked") or 0, "sales": row.get("sales") or 0, "collections": row.get("collections") or 0}]
		for index, line in enumerate(lines):
			data.append(
				[
					row.get("van") if index == 0 else "",
					line.get("name"),
					line.get("days"),
					line.get("sales"),
					line.get("collections"),
					target if index == 0 else "",
					percent if index == 0 else "",
					status if index == 0 else "",
				]
			)
		data.append([row.get("van"), "Van total", row.get("days_worked"), row.get("sales"), row.get("collections"), target, percent, status])
	totals = (report or {}).get("totals") or {}
	target = "Not set" if totals.get("monthly_target") is None else totals.get("monthly_target")
	percent = "" if totals.get("achievement_percent") is None else totals.get("achievement_percent")
	data.append(
		[
			"TOTAL",
			"",
			totals.get("days_worked"),
			totals.get("sales"),
			totals.get("collections") if totals.get("collections") is not None else "",
			target,
			percent,
			(totals.get("status") or {}).get("label") or "",
		]
	)
	return columns, data


def rows_to_html(title, columns, data) -> str:
	head = "".join(f"<th>{clean(column)}</th>" for column in columns)
	body = []
	for row in data:
		cells = "".join(f"<td>{clean(cell)}</td>" for cell in row)
		body.append(f"<tr>{cells}</tr>")
	return (
		f"<!DOCTYPE html><html><head><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
		f"<title>{clean(title)}</title>"
		"<style>html,body{margin:0;}body{padding:12px;box-sizing:border-box;}"
		".export-wrap{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;}"
		"table{border-collapse:collapse;width:100%;}"
		"th,td{border:1px solid #ddd;padding:6px 8px;text-align:left;}"
		"@media (max-width:799px){table{font-size:11px;}th,td{padding:3px 4px;}}</style>"
		f"</head><body><h1>{clean(title)}</h1><div class=\"export-wrap\">"
		f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
		"<p>Print this page to save a PDF.</p></body></html>"
	)
