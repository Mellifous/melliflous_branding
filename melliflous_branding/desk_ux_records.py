# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""One call per screen. Company and division come from the desk switchers.

Documents created here are real ERPNext documents, so Distributor 360 and
Vans 360 read them on the next open. Nothing is copied into a second store.
"""

from __future__ import annotations

import base64
import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, getdate

from melliflous_branding.branding import resolve_desk_company
from melliflous_branding.company_records import refuse_company
from melliflous_branding.companies import get_permitted_companies, sees_all_companies
from melliflous_branding.desk_ux import (
	account_cards,
	allowed_company,
	amount_sql_is_usable,
	chart_day,
	bill_profit,
	cash_bank_total,
	effective_total,
	effective_total_sql,
	gst_exports,
	party_rows_sql,
	khata_timeline,
	latest_transactions,
	match_item,
	match_party,
	parse_bill_text,
	party_tone,
	receivable_ageing,
	readable_party_rows,
	reminder_message,
	report_period,
	resolve_unit_cost,
	sales_chart,
	stock_health,
	van_transfer,
	whatsapp_link,
)
from melliflous_branding.payments import MODES, money


def _readable_names(doctype, rows) -> list:
	names = [row.get("name") for row in rows or [] if row.get("name")]
	if not names:
		return []
	try:
		return frappe.get_list(doctype, filters={"name": ["in", names]}, pluck="name", limit=0) or []
	except Exception:
		return []


def _user():
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in."), frappe.PermissionError)
	return user


def _company(company) -> str:
	_user()
	saved = None
	permitted = []
	try:
		saved = frappe.defaults.get_user_default("company")
	except Exception:
		saved = None
	try:
		permitted = get_permitted_companies()
	except Exception:
		permitted = []
	requested = resolve_desk_company(company, saved, permitted)
	if not requested:
		frappe.throw(_("Pick a company."))
	view_all = False
	try:
		email = frappe.db.get_value("User", frappe.session.user, "email") or ""
		view_all = sees_all_companies(frappe.session.user, email, frappe.get_roles())
	except Exception:
		view_all = False
	if not view_all:
		refuse_company(requested)
	chosen = allowed_company(requested, get_permitted_companies(), view_all)
	if not chosen and not view_all:
		frappe.throw(_("You cannot open this company."), frappe.PermissionError)
	return chosen or requested


def _division(company, division) -> str:
	from melliflous_branding.division_records import resolve_division

	return resolve_division(company, division or frappe.defaults.get_user_default("division")) or ""


def _can(doctype, ptype="read") -> bool:
	try:
		return bool(frappe.has_permission(doctype, ptype))
	except Exception:
		return False


@frappe.whitelist()
def load_command_home(company=None, division=None, days=None, period=None) -> dict:
	company = _company(company)
	division = _division(company, division)
	today = getdate(frappe.utils.today())
	window = report_period(period or days or "7", today)
	span = window["days"] or [window["start"], window["end"]]
	return _memo(
		f"hisab:home:{getattr(getattr(frappe, 'session', None), 'user', '')}:{company}:{division}:{window['key']}",
		45,
		lambda: _command_payload(company, division, window, today, span),
	)


def _command_payload(company, division, window, today, span) -> dict:
	"""One home payload. A tile the user cannot read is marked skipped and the rest still load."""
	from melliflous_branding.desk_ux import tile_or_skip

	def tile(doctype, load):
		return tile_or_skip(doctype, _can, load)

	amount_sql = _invoice_amount_sql("Sales Invoice")
	primary = tile("Sales Invoice", lambda: _sum_by_day("Sales Invoice", "posting_date", amount_sql, company, division, window["start"], window["end"]))
	secondary = tile("Van Daily Report", lambda: _secondary_by_day(company, division, window["start"], window["end"]))
	counts = tile("Sales Invoice", lambda: _count_by_day("Sales Invoice", "posting_date", company, division, window["start"], window["end"]))
	previous = None
	if window["previous_start"] and window["previous_end"]:
		prev_primary = tile("Sales Invoice", lambda: _sum_by_day("Sales Invoice", "posting_date", amount_sql, company, division, window["previous_start"], window["previous_end"]))
		prev_secondary = tile("Van Daily Report", lambda: _secondary_by_day(company, division, window["previous_start"], window["previous_end"]))
		if not prev_primary["skipped"] and not prev_secondary["skipped"]:
			previous = round(sum(prev_primary["value"].values()) + sum(prev_secondary["value"].values()), 2)
	chart_tile = tile(
		"Sales Invoice",
		lambda: sales_chart(
			span,
			primary["value"] if not primary["skipped"] else {},
			secondary["value"] if not secondary["skipped"] else {},
			counts["value"] if not counts["skipped"] else {},
			previous,
			_month_target(company, window["start"]),
		),
	)
	chart = chart_tile["value"] if not chart_tile["skipped"] else {}
	if isinstance(chart, dict):
		chart["period"] = window["key"]
	accounts_tile = tile("Account", lambda: _account_balances(company))
	accounts = accounts_tile["value"] if not accounts_tile["skipped"] else []
	stock_tile = tile("Bin", lambda: _stock_rows(company))
	bins, low = stock_tile["value"] if not stock_tile["skipped"] else ([], [])
	expiry_tile = tile("Batch", lambda: _expiring(today))
	expiring = expiry_tile["value"] if not expiry_tile["skipped"] else []
	collect = tile("Sales Invoice", lambda: _outstanding("Sales Invoice", "customer", company, division))
	pay = tile("Purchase Invoice", lambda: _outstanding("Purchase Invoice", "supplier", company, division))
	van = _van_cash_tile(company, division)
	recent = tile("", lambda: latest_transactions(_recent(company, division)))
	health = stock_health(bins, expiring, today)
	low_health = stock_health(low, [], today)
	return {
		"company": company,
		"division": division,
		"period": window["key"],
		"tiles": {
			"to_collect": collect,
			"to_pay": pay,
			"cash_bank": accounts_tile,
			"stock": stock_tile,
			"expiring": expiry_tile,
			"secondary": secondary,
			"van_cash": van,
		},
		"kpis": {
			"to_collect": 0 if collect["skipped"] else collect["value"],
			"to_pay": 0 if pay["skipped"] else pay["value"],
			"cash_bank": cash_bank_total(accounts),
			"stock_value": health["stock_value"],
			"low_stock": low_health["low_stock"],
			"expiring": health["expiring"],
			"van_cash": 0 if van["skipped"] else van["value"]["month"],
			"van_cash_all_time": 0 if van["skipped"] else van["value"]["all_time"],
			"van_cash_holders": 0 if van["skipped"] else van["value"]["holders"],
		},
		"chart": chart,
		"transactions": [] if recent["skipped"] else recent["value"],
		"accounts": account_cards(accounts),
	}


def _van_cash_tile(company, division) -> dict:
	"""Van cash reads two doctypes. Skip the tile only when both are closed."""
	from melliflous_branding.desk_ux import skipped_tile, tile_or_skip

	report = _can("Van Daily Report")
	cash = _can("Cash Transfer")
	if not report and not cash:
		return skipped_tile("Van Daily Report")
	return tile_or_skip("Van Daily Report", lambda _doctype: True, lambda: _van_cash(company, division))


def _memo(key, ttl, build):
	"""Short cache for a heavy summary. A cache miss or a broken cache still returns fresh data."""
	store = None
	try:
		store = frappe.cache()
		hit = store.get_value(key)
		if hit is not None:
			return hit
	except Exception:
		store = None
	value = build()
	if store is not None:
		try:
			store.set_value(key, value, expires_in_sec=ttl)
		except Exception:
			pass
	return value


@frappe.whitelist()
def parties(company=None, division=None, bucket="all", search="", party_type="") -> dict:
	company = _company(company)
	division = _division(company, division)
	rows = []
	if party_type in {"", "Customer"} and _can("Customer"):
		found = _party_rows("Customer", "customer_name", "Sales Invoice", "customer", company, division)
		rows.extend(readable_party_rows(found, _readable_names("Customer", found)))
	if party_type in {"", "Supplier"} and _can("Supplier"):
		found = _party_rows("Supplier", "supplier_name", "Purchase Invoice", "supplier", company, division)
		rows.extend(readable_party_rows(found, _readable_names("Supplier", found)))
	text = " ".join(str(search or "").split()).casefold()
	if text:
		rows = [row for row in rows if text in " ".join([row["name"], row["party_name"], row["mobile"], row["group"]]).casefold()]
	if bucket == "collect":
		rows = [row for row in rows if row["balance"] > 0]
	elif bucket == "pay":
		rows = [row for row in rows if row["balance"] < 0]
	rows.sort(key=lambda row: (-abs(row["balance"]), row["party_name"].casefold()))
	collect = round(sum(row["balance"] for row in rows if row["balance"] > 0), 2)
	pay = round(sum(-row["balance"] for row in rows if row["balance"] < 0), 2)
	return {
		"company": company,
		"division": division,
		"rows": rows[:300],
		"to_collect": collect,
		"to_pay": pay,
		"net": round(collect - pay, 2),
		"count": len(rows),
	}


@frappe.whitelist()
def party_detail(party_type, party, company=None, division=None, date_from=None, date_to=None) -> dict:
	company = _company(company)
	party_type = party_type if party_type in {"Customer", "Supplier"} else ""
	if not party_type or not party or not _can(party_type):
		frappe.throw(_("Choose a party."), frappe.PermissionError)
	rows = frappe.get_list(party_type, filters={"name": party}, fields=["name", "*"], limit=1)
	if not rows:
		frappe.throw(_("That party is not available."), frappe.PermissionError)
	header = rows[0]
	entries = _khata_entries(party_type, party, company, date_from, date_to)
	timeline = khata_timeline(entries)
	balance = timeline[-1]["balance"] if timeline else 0
	overdue = [row for row in entries if row.get("overdue")]
	mobile = header.get("mobile_no") or header.get("mobile") or ""
	message = reminder_message(header.get("customer_name") or header.get("supplier_name") or party, max(balance, 0) if party_type == "Customer" else max(-balance, 0), overdue)
	return {
		"party_type": party_type,
		"party": party,
		"party_name": header.get("customer_name") or header.get("supplier_name") or party,
		"mobile": mobile,
		"group": header.get("customer_group") or header.get("supplier_group") or "",
		"balance": balance,
		"tone": party_tone(balance),
		"overdue": round(sum(money(row.get("amount")) for row in overdue), 2),
		"whatsapp": whatsapp_link(mobile, message),
		"timeline": timeline,
		"transactions": _party_docs(party_type, party, company),
		"items": _item_wise(party_type, party, company),
		"modes": list(MODES[:3]),
	}


@frappe.whitelist(methods=["POST"])
def party_payment(party_type, party, company, direction, amount, mode="Cash", posting_date=None) -> dict:
	"""You Got or You Gave. Two clicks: amount, then save. The entry is submitted when allowed."""
	company = _company(company)
	if not _can("Payment Entry", "create"):
		frappe.throw(_("You cannot create a Payment Entry."), frappe.PermissionError)
	party_type = party_type if party_type in {"Customer", "Supplier"} else ""
	direction = "got" if str(direction or "").casefold() in {"got", "you got", "receive"} else "gave"
	amount = money(amount)
	if not party_type or not party or amount <= 0:
		frappe.throw(_("Enter the party and the amount."))
	if direction == "got" and party_type == "Customer":
		from melliflous_branding.payment_records import receive_payment

		return receive_payment(
			{"customer": party, "company": company, "amount": amount, "mode": mode, "posting_date": posting_date, "submit": 1, "confirmed": 1}
		)
	if direction == "gave" and party_type == "Supplier":
		return _pay_party("Pay", "Supplier", party, company, amount, mode, posting_date)
	if direction == "got" and party_type == "Supplier":
		return _pay_party("Receive", "Supplier", party, company, amount, mode, posting_date)
	return _credit_customer(party, company, amount, mode, posting_date)


@frappe.whitelist()
def load_cashbook(company=None, division=None) -> dict:
	company = _company(company)
	division = _division(company, division)
	accounts = _account_balances(company) if _can("Account") else []
	van = _van_cash(company, division)
	return {
		"company": company,
		"division": division,
		"accounts": account_cards(accounts),
		"van_cash": van["month"],
		"van_cash_all_time": van["all_time"],
		"van_cash_holders": van["holders"],
		"rows": _cash_rows(company, division),
		"modes": list(MODES[:3]),
	}


@frappe.whitelist(methods=["POST"])
def cashbook_entry(kind, company, amount, account=None, second_account=None, party_type=None, party=None, expense_account=None, notes="", posting_date=None, division=None, van_holder=None) -> dict:
	company = _company(company)
	division = _division(company, division)
	kind = str(kind or "").casefold().replace(" ", "_")
	amount = money(amount)
	if amount <= 0:
		frappe.throw(_("Enter the amount."))
	if not _can("Payment Entry", "create") and kind != "expense":
		frappe.throw(_("You cannot create a Payment Entry."), frappe.PermissionError)
	day = posting_date or frappe.utils.today()
	created = []
	if kind == "money_in":
		created.append(_simple_payment("Receive", party_type or "Customer", party, company, amount, account, day, notes))
	elif kind == "money_out":
		created.append(_simple_payment("Pay", party_type or "Supplier", party, company, amount, account, day, notes))
	elif kind == "transfer":
		created.append(_internal_transfer(company, account, second_account, amount, day, notes))
		holder = " ".join(str(van_holder or "").split())
		if holder and frappe.db.table_exists("Cash Transfer") and _can("Cash Transfer", "create"):
			payload = van_transfer(company, division, holder, second_account or account, amount, day, notes)
			doc = frappe.get_doc(payload)
			doc.insert()
			created.append({"doctype": "Cash Transfer", "name": doc.name})
	elif kind == "expense":
		created.append(_expense(company, expense_account, account, amount, day, party_type, party, notes))
	else:
		frappe.throw(_("Choose money in, money out, a transfer, or an expense."))
	return {"created": [row for row in created if row]}


@frappe.whitelist(methods=["POST"])
def create_money_account(company=None, account_name=None, kind=None) -> dict:
	"""A Bank, Cash, or UPI ledger under the company's existing group. No patch creates accounts."""
	company = _company(company)
	if not _can("Account", "create"):
		frappe.throw(_("You cannot create an Account."), frappe.PermissionError)
	from melliflous_branding.payments import money_account_spec

	groups = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 1},
		fields=["name", "account_name"],
		limit=50,
	) if frappe.db.table_exists("Account") else []
	bank_parent = ""
	cash_parent = ""
	for row in groups:
		label = " ".join(str(row.account_name or "").split()).casefold()
		if label == "bank accounts":
			bank_parent = row.name
		if label == "cash in hand":
			cash_parent = row.name
	spec = money_account_spec(company, account_name, kind, bank_parent, cash_parent)
	if not spec["ok"]:
		frappe.throw(_(spec["error"]))
	if frappe.db.exists("Account", {"account_name": spec["account_name"], "company": company}):
		frappe.throw(_("That account already exists."))
	doc = frappe.get_doc({"doctype": "Account", **{key: spec[key] for key in ("account_name", "company", "parent_account", "account_type", "is_group", "root_type")}})
	doc.insert()
	return {"name": doc.name, "account_type": doc.account_type}


@frappe.whitelist()
def scan_bill(filename=None, filedata=None) -> dict:
	_user()
	text, source = _extract_text(filename, filedata)
	parsed = parse_bill_text(text)
	parsed["source"] = source or parsed.get("source") or "parser"
	company = frappe.defaults.get_user_default("company")
	if company:
		try:
			company = _company(company)
		except Exception:
			company = ""
	parsed["party_match"] = ""
	parsed["items"] = parsed.get("items") or []
	if company and parsed.get("party"):
		parsed["party_match"] = _match_named_party(parsed["party"], company)
	if company:
		parsed["items"] = _match_lines(parsed["items"])
	return parsed


@frappe.whitelist(methods=["POST"])
def create_scanned_draft(side, company, payload=None) -> dict:
	company = _company(company)
	side = "Purchase Invoice" if str(side or "").casefold().startswith("purchase") else "Sales Invoice"
	if not _can(side, "create"):
		frappe.throw(_("You cannot create this invoice."), frappe.PermissionError)
	if isinstance(payload, str):
		payload = json.loads(payload) if payload else {}
	payload = payload or {}
	doc = frappe.new_doc(side)
	doc.company = company
	party = payload.get("party_match") or payload.get("party")
	if side == "Sales Invoice":
		doc.customer = party
	else:
		doc.supplier = party
	if payload.get("date"):
		doc.posting_date = payload.get("date")
		if doc.meta.has_field("set_posting_time"):
			doc.set_posting_time = 1
	if payload.get("invoice_no") and doc.meta.has_field("bill_no"):
		doc.bill_no = payload.get("invoice_no")
	for line in payload.get("items") or []:
		if not (line.get("item_code") or line.get("item")):
			continue
		doc.append(
			"items",
			{
				"item_code": line.get("item_code") or line.get("item"),
				"qty": line.get("qty") or 1,
				"rate": line.get("rate") or 0,
			},
		)
	doc.docstatus = 0
	doc.insert()
	if int(doc.docstatus or 0) != 0:
		frappe.throw(_("The invoice was not left as a draft."))
	return {"doctype": side, "name": doc.name, "docstatus": 0}


@frappe.whitelist()
def smart_report(report, company=None, division=None, period=None, days=None) -> dict:
	company = _company(company)
	division = _division(company, division)
	report = str(report or "ageing").casefold()
	today = getdate(frappe.utils.today())
	window = report_period(period or days or "this_month", today)
	if report == "profit":
		rows = bill_profit(_profit_rows(company, division))
	elif report == "stock":
		bins, low = _stock_rows(company)
		rows = {"health": stock_health(bins, _expiring(today), today), "low": low[:40], "expiring": _expiring(today)[:40], "bins": bins[:40]}
	elif report == "staff":
		rows = _staff_sales(company, division, window["start"], window["end"])
		rows["period"] = window["key"]
	elif report == "gst":
		rows = {"links": gst_exports(_existing_reports()), "summary": _gst_summary(company, division, window["start"], window["end"])}
	else:
		report = "ageing"
		rows = receivable_ageing(_ageing_rows(company, division), today)
	return {"report": report, "company": company, "division": division, "period": window["key"], "rows": rows}


def _invoice_amount_sql(doctype) -> str:
	rounded = ""
	grand = "grand_total"
	if frappe.db.has_column(doctype, "rounded_total"):
		rounded = "rounded_total"
	if frappe.db.has_column(doctype, "base_grand_total"):
		grand = "base_grand_total"
	elif not frappe.db.has_column(doctype, "grand_total"):
		grand = "0"
	return effective_total_sql(rounded, grand)


def _count_by_day(doctype, date_field, company, division, start, end) -> dict:
	if not frappe.db.table_exists(doctype):
		return {}
	division_sql, params = _division_sql(doctype, division, [start, end, company])
	rows = frappe.db.sql(
		f"""
		select {date_field} as day, count(name) as total
		from `tab{doctype}`
		where docstatus = 1 and {date_field} between %s and %s and company = %s {division_sql}
		group by {date_field}
		""",
		tuple(params),
		as_dict=True,
	)
	return {str(row.day)[:10]: int(row.total or 0) for row in rows}


def _month_target(company, start) -> float:
	if not frappe.db.table_exists("Customer Primary Target"):
		return 0.0
	try:
		row = frappe.db.sql(
			"""
			select coalesce(sum(target_amount), 0)
			from `tabCustomer Primary Target`
			where company = %s and period_type = 'Monthly' and from_date = %s
			""",
			(company, str(start)[:8] + "01" if len(str(start)) >= 8 else start),
		)
	except Exception:
		return 0.0
	return money(row[0][0] if row else 0)


def _existing_reports() -> list:
	if not frappe.db.table_exists("Report"):
		return []
	try:
		return frappe.get_all("Report", pluck="name", limit=500)
	except Exception:
		return []


def _gst_summary(company, division, start, end) -> list:
	return [
		_gst_side("Outward supplies", "Sales Invoice", company, division, start, end),
		_gst_side("Inward supplies", "Purchase Invoice", company, division, start, end),
	]


def _gst_side(label, doctype, company, division, start, end) -> dict:
	blank = {"side": label, "vouchers": 0, "taxable": 0, "tax": 0, "total": 0}
	if not frappe.db.table_exists(doctype) or not _can(doctype):
		return blank
	amount = _invoice_amount_sql(doctype)
	net = "base_net_total" if frappe.db.has_column(doctype, "base_net_total") else ("net_total" if frappe.db.has_column(doctype, "net_total") else "0")
	tax = "total_taxes_and_charges" if frappe.db.has_column(doctype, "total_taxes_and_charges") else "0"
	division_sql, params = _division_sql(doctype, division, [start, end, company])
	row = frappe.db.sql(
		f"""
		select count(name) as vouchers, coalesce(sum({net}), 0) as taxable,
			coalesce(sum({tax}), 0) as tax, coalesce(sum({amount}), 0) as total
		from `tab{doctype}`
		where docstatus = 1 and posting_date between %s and %s and company = %s {division_sql}
		""",
		tuple(params),
	)
	found = row[0] if row else (0, 0, 0, 0)
	return {"side": label, "vouchers": int(found[0] or 0), "taxable": money(found[1]), "tax": money(found[2]), "total": money(found[3])}


def _outstanding(doctype, party_field, company, division) -> float:
	if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, "outstanding_amount"):
		return 0.0
	division_sql, params = _division_sql(doctype, division, [company])
	row = frappe.db.sql(
		f"""
		select coalesce(sum(outstanding_amount), 0)
		from `tab{doctype}`
		where docstatus = 1 and outstanding_amount > 0 and company = %s {division_sql}
		""",
		tuple(params),
	)
	return money(row[0][0] if row else 0)


def _sum_by_day(doctype, date_field, amount_field, company, division, start, end) -> dict:
	if not frappe.db.table_exists(doctype):
		return {}
	columns = set(frappe.db.get_table_columns(doctype) or [])
	if not amount_sql_is_usable(amount_field, columns):
		return {}
	division_sql, params = _division_sql(doctype, division, [start, end, company])
	returns = "and ifnull(is_return, 0) = 0" if "is_return" in columns else ""
	rows = frappe.db.sql(
		f"""
		select {date_field} as day, coalesce(sum({amount_field}), 0) as amount
		from `tab{doctype}`
		where docstatus = 1 {returns} and {date_field} between %s and %s and company = %s {division_sql}
		group by {date_field}
		""",
		tuple(params),
		as_dict=True,
	)
	found = {}
	for row in rows:
		day = chart_day(row.day)
		if not day:
			continue
		found[day] = money(found.get(day, 0) + money(row.amount))
	return found


def _secondary_by_day(company, division, start, end) -> dict:
	"""Van Daily Report sales for the same vans Vans 360 counts.

	A user who cannot read Van Daily Report gets an empty series, not an error.

	Drafts and submitted reports both count. The report's own company is not
	required: a blank company on the day was dropping sales that the van page shows.
	"""
	if not _can("Van Daily Report"):
		return {}
	if not frappe.db.table_exists("Van Daily Report") or not frappe.db.table_exists("Van"):
		return {}
	van_columns = set(frappe.db.get_table_columns("Van") or [])
	params = [start, end]
	company_sql = ""
	if company and "company" in van_columns:
		company_sql = "and v.company = %s"
		params.append(company)
	division_sql = ""
	if division and "division" in van_columns:
		division_sql = "and v.division = %s"
		params.append(division)
	code = "v.code" if "code" in van_columns else "v.name"
	try:
		rows = frappe.db.sql(
			f"""
			select r.date as day, coalesce(sum(r.sales), 0) as amount
			from `tabVan Daily Report` r
			inner join `tabVan` v on (v.name = r.van or {code} = r.van)
			where r.docstatus in (0, 1) and r.date between %s and %s {company_sql} {division_sql}
			group by r.date
			""",
			tuple(params),
			as_dict=True,
		)
	except Exception:
		return {}
	found = {}
	for row in rows:
		day = chart_day(row.day)
		if not day:
			continue
		found[day] = money(found.get(day, 0) + money(row.amount))
	return found


def _division_sql(doctype, division, params, alias="") -> tuple:
	"""Division predicate. Pass `alias` whenever the statement joins another table."""
	if division and frappe.db.has_column(doctype, "division"):
		params.append(division)
		column = f"{alias}.`division`" if alias else "`division`"
		return f"and {column} = %s", params
	return "", params


def _account_balances(company) -> list:
	if not frappe.db.table_exists("Account") or not frappe.db.table_exists("GL Entry"):
		return []
	rows = frappe.db.sql(
		"""
		select acc.name as account, acc.account_type as account_type,
			coalesce(sum(gl.debit - gl.credit), 0) as balance
		from `tabAccount` acc
		left join `tabGL Entry` gl on gl.account = acc.name and gl.is_cancelled = 0
		where acc.company = %s and acc.is_group = 0 and acc.account_type in ('Cash', 'Bank')
		group by acc.name, acc.account_type
		order by acc.account_type, acc.name
		""",
		(company,),
		as_dict=True,
	)
	return rows


def _stock_rows(company):
	if not frappe.db.table_exists("Bin") or not frappe.db.table_exists("Warehouse"):
		return [], []
	bins = frappe.db.sql(
		"""
		select coalesce(sum(b.stock_value), 0) as stock_value
		from `tabBin` b
		inner join `tabWarehouse` w on w.name = b.warehouse
		where w.company = %s
		""",
		(company,),
		as_dict=True,
	)
	low = []
	if frappe.db.table_exists("Item Reorder"):
		low = frappe.db.sql(
			"""
			select b.item_code, b.warehouse, b.actual_qty as qty, ir.warehouse_reorder_level as reorder_level, b.stock_value
			from `tabItem Reorder` ir
			inner join `tabBin` b on b.item_code = ir.parent and b.warehouse = ir.warehouse
			inner join `tabWarehouse` w on w.name = b.warehouse
			where w.company = %s and b.actual_qty < ir.warehouse_reorder_level
			limit 40
			""",
			(company,),
			as_dict=True,
		)
	return bins, low


def _expiring(today) -> list:
	if not frappe.db.table_exists("Batch") or not frappe.db.has_column("Batch", "expiry_date"):
		return []
	end = getdate(today) + timedelta(days=60)
	qty = "batch_qty" if frappe.db.has_column("Batch", "batch_qty") else "1"
	return frappe.db.sql(
		f"""
		select name, item, expiry_date, {qty} as qty
		from `tabBatch`
		where expiry_date between %s and %s and ifnull(disabled, 0) = 0
		limit 40
		""",
		(today, end),
		as_dict=True,
	)


def _van_cash(company, division) -> dict:
	from melliflous_branding.van_records import van_cash_rows
	from melliflous_branding.vans import summarize_van_cash

	empty = {"month": 0.0, "all_time": 0.0, "holders": 0, "balances": []}
	try:
		reports, transfers = van_cash_rows(company, division)
		return summarize_van_cash(reports, transfers, getdate(frappe.utils.today()))
	except Exception:
		return empty


def _recent(company, division) -> list:
	found = []
	specs = (
		("Sales Invoice", "posting_date", "customer_name", "grand_total"),
		("Purchase Invoice", "posting_date", "supplier_name", "grand_total"),
		("Payment Entry", "posting_date", "party_name", "paid_amount"),
		("Quotation", "transaction_date", "party_name", "grand_total"),
	)
	for doctype, date_field, party, amount in specs:
		if not _can(doctype) or not frappe.db.table_exists(doctype):
			continue
		filters = {"company": company, "docstatus": ["<", 2]}
		if division and frappe.db.has_column(doctype, "division"):
			filters["division"] = division
		fields = ["name", f"{date_field} as posting_date", "status", "docstatus"]
		if frappe.db.has_column(doctype, party):
			fields.append(f"{party} as party")
		if frappe.db.has_column(doctype, amount):
			fields.append(f"{amount} as amount")
		try:
			rows = frappe.get_list(doctype, filters=filters, fields=fields, order_by=f"{date_field} desc", limit=8)
		except Exception:
			continue
		for row in rows:
			found.append(
				{
					"doctype": doctype,
					"name": row.get("name"),
					"date": row.get("posting_date"),
					"party": row.get("party"),
					"amount": row.get("amount"),
					"status": row.get("status"),
					"docstatus": row.get("docstatus"),
				}
			)
	return found


def _party_rows(party_doctype, name_field, invoice, party_field, company, division) -> list:
	if not frappe.db.table_exists(party_doctype) or not frappe.db.table_exists(invoice):
		return []
	group_field = "customer_group" if party_doctype == "Customer" else "supplier_group"
	use_group = group_field if frappe.db.has_column(party_doctype, group_field) else ""
	use_division = bool(division and frappe.db.has_column(invoice, "division"))
	params = [company]
	if use_division:
		params.append(division)
	rows = frappe.db.sql(
		party_rows_sql(
			party_doctype,
			name_field,
			invoice,
			party_field,
			group_field=use_group,
			mobile=frappe.db.has_column(party_doctype, "mobile_no"),
			division=use_division,
		),
		tuple(params),
		as_dict=True,
	)
	return [
		{
			"party_type": party_doctype,
			"name": row.name,
			"party_name": row.party_name or row.name,
			"mobile": row.mobile or "",
			"group": row.party_group or "",
			"balance": money(row.balance),
			"tone": party_tone(row.balance),
		}
		for row in rows
	]


def _khata_entries(party_type, party, company, date_from, date_to) -> list:
	invoice = "Sales Invoice" if party_type == "Customer" else "Purchase Invoice"
	party_field = "customer" if party_type == "Customer" else "supplier"
	sign = 1 if party_type == "Customer" else -1
	entries = []
	if _can(invoice):
		fields = ["name", "posting_date", "grand_total", "outstanding_amount", "due_date", "status"]
		if frappe.db.has_column(invoice, "rounded_total"):
			fields.append("rounded_total")
		rows = frappe.get_list(
			invoice,
			filters={"company": company, party_field: party, "docstatus": 1},
			fields=fields,
			limit=200,
		)
		today = getdate(frappe.utils.today())
		for row in rows:
			if not _in_dates(row.posting_date, date_from, date_to):
				continue
			due = row.due_date
			overdue = money(row.outstanding_amount) > 0 and due and getdate(due) < today
			total = effective_total(row.get("rounded_total"), row.grand_total)
			entries.append(
				{
					"date": str(row.posting_date),
					"kind": invoice,
					"label": "You Gave" if sign > 0 else "You Got",
					"doctype": invoice,
					"name": row.name,
					"effect": total * sign,
					"amount": money(row.outstanding_amount),
					"total": total,
					"overdue": overdue,
				}
			)
	if _can("Payment Entry"):
		rows = frappe.get_list(
			"Payment Entry",
			filters={"company": company, "party_type": party_type, "party": party, "docstatus": 1},
			fields=["name", "posting_date", "paid_amount", "payment_type"],
			limit=200,
		)
		for row in rows:
			if not _in_dates(row.posting_date, date_from, date_to):
				continue
			received = row.payment_type == "Receive"
			effect = -money(row.paid_amount) if (party_type == "Customer" and received) or (party_type == "Supplier" and not received) else money(row.paid_amount)
			if party_type == "Supplier" and received:
				effect = money(row.paid_amount)
			if party_type == "Supplier" and not received:
				effect = money(row.paid_amount)
			if party_type == "Customer" and received:
				effect = -money(row.paid_amount)
			if party_type == "Customer" and not received:
				effect = money(row.paid_amount)
			entries.append(
				{
					"date": str(row.posting_date),
					"kind": "Payment Entry",
					"label": "You Got" if effect < 0 else "You Gave",
					"doctype": "Payment Entry",
					"name": row.name,
					"effect": effect,
				}
			)
	return entries


def _in_dates(value, start, end) -> bool:
	if not start and not end:
		return True
	day = str(value or "")[:10]
	if start and day < str(start)[:10]:
		return False
	if end and day > str(end)[:10]:
		return False
	return True


def _party_docs(party_type, party, company) -> list:
	found = []
	if party_type == "Customer":
		specs = (("Sales Invoice", "customer", "posting_date"), ("Quotation", "party_name", "transaction_date"), ("Payment Entry", "party", "posting_date"))
	else:
		specs = (("Purchase Invoice", "supplier", "posting_date"), ("Payment Entry", "party", "posting_date"))
	for doctype, field, date_field in specs:
		if not _can(doctype) or not frappe.db.has_column(doctype, field):
			continue
		filters = {field: party, "company": company, "docstatus": ["<", 2]}
		if doctype == "Quotation" and frappe.db.has_column("Quotation", "quotation_to"):
			filters["quotation_to"] = "Customer"
		if doctype == "Payment Entry":
			filters["party_type"] = party_type
		try:
			rows = frappe.get_list(doctype, filters=filters, fields=["name", f"{date_field} as date", "status", "grand_total", "paid_amount"], limit=40)
		except Exception:
			continue
		for row in rows:
			found.append({"doctype": doctype, "name": row.name, "date": str(row.date or ""), "status": row.status or "", "amount": money(row.grand_total or row.paid_amount)})
	found.sort(key=lambda row: row["date"], reverse=True)
	return found


def _item_wise(party_type, party, company) -> list:
	invoice = "Sales Invoice" if party_type == "Customer" else "Purchase Invoice"
	child = invoice + " Item"
	party_field = "customer" if party_type == "Customer" else "supplier"
	if not frappe.db.table_exists(child):
		return []
	return frappe.db.sql(
		f"""
		select item.item_code, item.item_name, sum(item.qty) as qty, sum(item.amount) as amount
		from `tab{child}` item
		inner join `tab{invoice}` inv on inv.name = item.parent
		where inv.docstatus = 1 and inv.company = %s and inv.{party_field} = %s
		group by item.item_code, item.item_name
		order by amount desc
		limit 12
		""",
		(company, party),
		as_dict=True,
	)


def _pay_party(payment_type, party_type, party, company, amount, mode, posting_date) -> dict:
	from melliflous_branding.payment_records import _mode_names
	from melliflous_branding.payments import match_mode

	found = match_mode(mode, _mode_names())
	if not found:
		frappe.throw(_("Add a Mode of Payment named {0}.").format(mode))
	doc = frappe.new_doc("Payment Entry")
	doc.payment_type = payment_type
	doc.party_type = party_type
	doc.party = party
	doc.company = company
	doc.posting_date = posting_date or frappe.utils.today()
	doc.mode_of_payment = found
	from melliflous_branding.payment_records import _lookup_money_account, _lookup_party_account, _safe_missing_values
	from melliflous_branding.payments import apply_payment_accounts

	party_account = _lookup_party_account(party_type, party, company)
	apply_payment_accounts(doc, party_account, _lookup_money_account(company, found))
	_safe_missing_values(doc)
	apply_payment_accounts(doc, party_account, _lookup_money_account(company, found))
	doc.paid_amount = amount
	doc.received_amount = amount
	doc.insert()
	if frappe.has_permission("Payment Entry", "submit"):
		doc.submit()
	return {"doctype": "Payment Entry", "name": doc.name, "docstatus": int(doc.docstatus or 0)}


def _credit_customer(party, company, amount, mode, posting_date) -> dict:
	"""You Gave to a customer: they owe that cash. Debit the customer, credit cash or bank."""
	if not _can("Journal Entry", "create"):
		frappe.throw(_("You cannot create a Journal Entry."), frappe.PermissionError)
	account = _mode_account(company, mode)
	receivable = frappe.db.get_value("Company", company, "default_receivable_account")
	if not account or not receivable:
		frappe.throw(_("Set a cash or bank account and a receivable account for this company."))
	doc = frappe.new_doc("Journal Entry")
	doc.voucher_type = "Journal Entry"
	doc.company = company
	doc.posting_date = posting_date or frappe.utils.today()
	doc.append("accounts", {"account": receivable, "party_type": "Customer", "party": party, "debit_in_account_currency": amount})
	doc.append("accounts", {"account": account, "credit_in_account_currency": amount})
	doc.insert()
	if frappe.has_permission("Journal Entry", "submit"):
		doc.submit()
	return {"doctype": "Journal Entry", "name": doc.name, "docstatus": int(doc.docstatus or 0)}


def _mode_account(company, mode) -> str:
	account_type = "Bank" if str(mode or "").casefold() in {"upi", "bank"} else "Cash"
	return frappe.db.get_value("Account", {"company": company, "account_type": account_type, "is_group": 0}, "name") or ""


def _simple_payment(payment_type, party_type, party, company, amount, account, day, notes) -> dict:
	if not party:
		frappe.throw(_("Choose a party."))
	doc = frappe.new_doc("Payment Entry")
	doc.payment_type = payment_type
	doc.party_type = party_type if party_type in {"Customer", "Supplier"} else "Customer"
	doc.party = party
	doc.company = company
	doc.posting_date = day
	doc.paid_amount = amount
	doc.received_amount = amount
	from melliflous_branding.payment_records import _lookup_party_account, _safe_missing_values
	from melliflous_branding.payments import apply_payment_accounts

	party_account = _lookup_party_account(doc.party_type, party, company)
	apply_payment_accounts(doc, party_account, account or "")
	_safe_missing_values(doc)
	apply_payment_accounts(doc, party_account, account or "")
	if notes:
		doc.remarks = notes
	doc.paid_amount = amount
	doc.received_amount = amount
	doc.insert()
	if frappe.has_permission("Payment Entry", "submit"):
		doc.submit()
	return {"doctype": "Payment Entry", "name": doc.name, "docstatus": int(doc.docstatus or 0)}


def _internal_transfer(company, source, target, amount, day, notes) -> dict:
	if not source or not target:
		frappe.throw(_("Choose both accounts."))
	doc = frappe.new_doc("Payment Entry")
	doc.payment_type = "Internal Transfer"
	doc.company = company
	doc.posting_date = day
	doc.paid_from = source
	doc.paid_to = target
	doc.paid_amount = amount
	doc.received_amount = amount
	if notes:
		doc.remarks = notes
	doc.insert()
	if frappe.has_permission("Payment Entry", "submit"):
		doc.submit()
	return {"doctype": "Payment Entry", "name": doc.name, "docstatus": int(doc.docstatus or 0)}


def _expense(company, expense, paid_from, amount, day, party_type, party, notes) -> dict:
	if not _can("Journal Entry", "create"):
		frappe.throw(_("You cannot create a Journal Entry."), frappe.PermissionError)
	if not expense or not paid_from:
		frappe.throw(_("Choose the expense account and the account you paid from."))
	doc = frappe.new_doc("Journal Entry")
	doc.voucher_type = "Journal Entry"
	doc.company = company
	doc.posting_date = day
	doc.user_remark = notes or ""
	debit = {"account": expense, "debit_in_account_currency": amount}
	if party and party_type in {"Customer", "Supplier"}:
		debit["party_type"] = party_type
		debit["party"] = party
	doc.append("accounts", debit)
	doc.append("accounts", {"account": paid_from, "credit_in_account_currency": amount})
	doc.insert()
	if frappe.has_permission("Journal Entry", "submit"):
		doc.submit()
	return {"doctype": "Journal Entry", "name": doc.name, "docstatus": int(doc.docstatus or 0)}


def _money_rows(company, division) -> list:
	"""Payment Entries, journal lines on cash or bank, and POS or paid-at-billing invoices."""
	from melliflous_branding.payments import keep_cash_movement

	found = []
	if _can("Payment Entry") and frappe.db.table_exists("Payment Entry"):
		filters = {"company": company, "docstatus": 1}
		if division and frappe.db.has_column("Payment Entry", "division"):
			filters["division"] = division
		try:
			for row in frappe.get_list(
				"Payment Entry",
				filters=filters,
				fields=["name", "posting_date", "party", "paid_amount", "status"],
				order_by="posting_date desc",
				limit=20,
			):
				found.append(
					{
						"doctype": "Payment Entry",
						"name": row.name,
						"date": row.posting_date,
						"party": row.party,
						"amount": row.paid_amount,
						"status": row.status,
					}
				)
		except Exception:
			pass
	if _can("Journal Entry") and frappe.db.table_exists("Journal Entry") and frappe.db.table_exists("Account"):
		try:
			rows = frappe.db.sql(
				"""
				select je.name as name, je.posting_date as posting_date, je.user_remark as party,
					sum(jea.debit) as amount
				from `tabJournal Entry` je
				inner join `tabJournal Entry Account` jea on jea.parent = je.name
				inner join `tabAccount` acc on acc.name = jea.account
				where je.company = %s and je.docstatus = 1 and acc.account_type in ('Cash', 'Bank')
				group by je.name, je.posting_date, je.user_remark
				order by je.posting_date desc
				limit 20
				""",
				(company,),
				as_dict=True,
			)
		except Exception:
			rows = []
		for row in rows:
			found.append(
				{
					"doctype": "Journal Entry",
					"name": row.name,
					"date": row.posting_date,
					"party": row.party,
					"amount": row.amount,
					"status": "",
				}
			)
	if _can("Sales Invoice") and frappe.db.table_exists("Sales Invoice"):
		columns = set(frappe.db.get_table_columns("Sales Invoice") or [])
		if "is_pos" in columns or "is_paid" in columns:
			filters = {"company": company, "docstatus": 1}
			ors = []
			if "is_pos" in columns:
				ors.append(["is_pos", "=", 1])
			if "is_paid" in columns:
				ors.append(["is_paid", "=", 1])
			try:
				rows = frappe.get_list(
					"Sales Invoice",
					filters=filters,
					or_filters=ors,
					fields=["name", "posting_date", "customer_name", "grand_total", "is_pos", "is_paid"],
					order_by="posting_date desc",
					limit=20,
				)
			except Exception:
				rows = []
			for row in rows:
				item = {
					"doctype": "Sales Invoice",
					"name": row.name,
					"date": row.posting_date,
					"party": row.get("customer_name"),
					"amount": row.grand_total,
					"is_pos": row.get("is_pos"),
					"is_paid": row.get("is_paid"),
				}
				if keep_cash_movement(item):
					found.append(item)
	return [row for row in found if keep_cash_movement(row)]


def _cash_rows(company, division) -> list:
	rows = _money_rows(company, division)
	if frappe.db.table_exists("Cash Transfer") and _can("Cash Transfer"):
		filters = {"company": company}
		if division and frappe.db.has_column("Cash Transfer", "division"):
			filters["division"] = division
		try:
			transfers = frappe.get_list(
				"Cash Transfer",
				filters=filters,
				fields=["name", "posting_date", "from_holder", "to_bank", "amount"],
				limit=20,
			)
		except Exception:
			transfers = []
		for row in transfers:
			rows.append(
				{
					"doctype": "Cash Transfer",
					"name": row.name,
					"date": row.posting_date,
					"party": row.from_holder or row.to_bank,
					"amount": row.amount,
					"status": "Van deposit",
				}
			)
	return latest_transactions(rows, 30)


def _extract_text(filename, filedata) -> tuple:
	raw = _decode(filedata)
	name = str(filename or "").casefold()
	if name.endswith(".pdf") and raw:
		text = _pdf_text(raw)
		if text:
			return text, "pdf"
	if raw and not name.endswith(".pdf"):
		vision = _vision_text(raw)
		if vision:
			return vision, "vision"
	if isinstance(filedata, str) and not filedata.startswith("data:"):
		return filedata, "text"
	return "", "parser"


def _decode(filedata) -> bytes:
	if not filedata:
		return b""
	text = str(filedata)
	if "," in text and text.startswith("data:"):
		text = text.split(",", 1)[1]
	try:
		return base64.b64decode(text)
	except Exception:
		return b""


def _pdf_text(raw) -> str:
	try:
		import io

		from pypdf import PdfReader

		reader = PdfReader(io.BytesIO(raw))
		return "\n".join((page.extract_text() or "") for page in reader.pages)
	except Exception:
		pass
	try:
		import io

		import pdfplumber

		with pdfplumber.open(io.BytesIO(raw)) as pdf:
			return "\n".join((page.extract_text() or "") for page in pdf.pages)
	except Exception:
		return ""


def _vision_text(raw) -> str:
	url = ""
	key = ""
	try:
		url = frappe.conf.get("melliflous_bill_vision_url") or ""
		key = frappe.conf.get("melliflous_bill_vision_key") or ""
	except Exception:
		return ""
	if not url or not key:
		return ""
	try:
		response = frappe.integrations.utils.make_post_request(
			url,
			data={"image": base64.b64encode(raw).decode()},
			headers={"Authorization": f"Bearer {key}"},
		)
	except Exception:
		return ""
	if isinstance(response, dict):
		return str(response.get("text") or "")
	return ""


def _match_named_party(name, company) -> str:
	parties = []
	for doctype, field in (("Customer", "customer_name"), ("Supplier", "supplier_name")):
		if not _can(doctype):
			continue
		try:
			parties.extend(frappe.get_list(doctype, fields=["name", f"{field} as party_name"], limit=50, filters={"name": ["like", f"%{name}%"]}))
		except Exception:
			continue
	return match_party(name, parties)


def _match_lines(lines) -> list:
	if not _can("Item"):
		return lines
	try:
		items = frappe.get_list("Item", fields=["item_code", "item_name", "gst_hsn_code"], limit=300)
	except Exception:
		return lines
	matched = []
	for line in lines or []:
		row = dict(line)
		row["item_code"] = match_item(line, items)
		matched.append(row)
	return matched


def _ageing_rows(company, division) -> list:
	if not _can("Sales Invoice"):
		return []
	division_sql, params = _division_sql("Sales Invoice", division, [company])
	return frappe.db.sql(
		f"""
		select customer as party, name, due_date as due, outstanding_amount as outstanding, '' as mobile
		from `tabSales Invoice`
		where docstatus = 1 and outstanding_amount > 0 and company = %s {division_sql}
		limit 500
		""",
		tuple(params),
		as_dict=True,
	)


def _profit_rows(company, division) -> list:
	if not _can("Sales Invoice"):
		return []
	division_sql, params = _division_sql("Sales Invoice", division, [company])
	amount = _invoice_amount_sql("Sales Invoice")
	invoices = frappe.db.sql(
		f"""
		select name, customer_name as party, {amount} as revenue
		from `tabSales Invoice`
		where docstatus = 1 and company = %s {division_sql}
		order by posting_date desc
		limit 80
		""",
		tuple(params),
		as_dict=True,
	)
	names = [row.name for row in invoices]
	lines = _invoice_item_costs(names)
	found = []
	for row in invoices:
		cost = 0.0
		covered = True
		item_lines = lines.get(row.name) or []
		if not item_lines:
			covered = False
		for line in item_lines:
			unit = resolve_unit_cost(
				line.get("incoming_rate"),
				line.get("bin_rate"),
				line.get("valuation_rate"),
				line.get("last_purchase_rate"),
				line.get("price_list_rate"),
			)
			if unit <= 0:
				covered = False
			cost += unit * money(line.get("qty") or 0)
		found.append(
			{
				"name": row.name,
				"party": row.party,
				"revenue": money(row.revenue),
				"cost": round(cost, 2),
				"cost_set": covered and cost > 0,
			}
		)
	return found


def _invoice_item_costs(names) -> dict:
	grouped = {name: [] for name in names or []}
	if not names or not frappe.db.table_exists("Sales Invoice Item"):
		return grouped
	incoming = "item.incoming_rate" if frappe.db.has_column("Sales Invoice Item", "incoming_rate") else "0"
	rows = frappe.db.sql(
		f"""
		select item.parent as parent, item.item_code as item_code, item.qty as qty, {incoming} as incoming_rate
		from `tabSales Invoice Item` item
		where item.parent in %s
		""",
		(tuple(names),),
		as_dict=True,
	)
	codes = sorted({row.item_code for row in rows if row.item_code})
	valuation = {}
	last_purchase = {}
	if codes and frappe.db.table_exists("Item"):
		item_fields = ["name"]
		if frappe.db.has_column("Item", "valuation_rate"):
			item_fields.append("valuation_rate")
		if frappe.db.has_column("Item", "last_purchase_rate"):
			item_fields.append("last_purchase_rate")
		for item in frappe.get_all("Item", filters={"name": ["in", codes]}, fields=item_fields, limit=len(codes)):
			valuation[item.name] = item.get("valuation_rate")
			last_purchase[item.name] = item.get("last_purchase_rate")
	bins = {}
	if codes and frappe.db.table_exists("Bin") and frappe.db.has_column("Bin", "valuation_rate"):
		for bin_row in frappe.db.sql(
			"""
			select item_code, max(valuation_rate) as valuation_rate
			from `tabBin`
			where item_code in %s and valuation_rate > 0
			group by item_code
			""",
			(tuple(codes),),
			as_dict=True,
		):
			bins[bin_row.item_code] = bin_row.valuation_rate
	prices = _buying_prices(codes)
	for row in rows:
		grouped.setdefault(row.parent, []).append(
			{
				"qty": row.qty,
				"incoming_rate": row.incoming_rate,
				"bin_rate": bins.get(row.item_code),
				"valuation_rate": valuation.get(row.item_code),
				"last_purchase_rate": last_purchase.get(row.item_code),
				"price_list_rate": prices.get(row.item_code),
			}
		)
	return grouped


def _buying_prices(codes) -> dict:
	if not codes or not frappe.db.table_exists("Item Price"):
		return {}
	buying = ""
	if frappe.db.table_exists("Price List") and frappe.db.has_column("Price List", "buying"):
		buying = "and pl.buying = 1"
	rate = "ip.price_list_rate" if frappe.db.has_column("Item Price", "price_list_rate") else "0"
	try:
		rows = frappe.db.sql(
			f"""
			select ip.item_code as item_code, max({rate}) as rate
			from `tabItem Price` ip
			left join `tabPrice List` pl on pl.name = ip.price_list
			where ip.item_code in %s {buying}
			group by ip.item_code
			""",
			(tuple(codes),),
			as_dict=True,
		)
	except Exception:
		return {}
	return {row.item_code: row.rate for row in rows}


def _staff_sales(company, division, start=None, end=None) -> dict:
	"""Primary from the sales team, else the customer's salesman, else the invoice owner. Secondary is van sales."""
	primary = []
	if _can("Sales Invoice") and frappe.db.table_exists("Sales Invoice"):
		amount = _invoice_amount_sql("Sales Invoice")
		person = "si.owner"
		joins = ""
		if frappe.db.table_exists("Sales Team"):
			joins += " left join `tabSales Team` st on st.parent = si.name and st.parenttype = 'Sales Invoice'"
			person = "coalesce(nullif(st.sales_person, ''), si.owner)"
		salesman = ""
		if frappe.db.table_exists("Customer"):
			for column in ("sales_person", "account_manager"):
				if frappe.db.has_column("Customer", column):
					salesman = column
					break
		if salesman:
			joins += " left join `tabCustomer` cust on cust.name = si.customer"
			if "st.sales_person" in person:
				person = f"coalesce(nullif(st.sales_person, ''), nullif(cust.`{salesman}`, ''), si.owner)"
			else:
				person = f"coalesce(nullif(cust.`{salesman}`, ''), si.owner)"
		params = [company]
		window = ""
		if start and end:
			window = "and si.posting_date between %s and %s"
			params.extend([start, end])
		returns = "and ifnull(si.is_return, 0) = 0" if frappe.db.has_column("Sales Invoice", "is_return") else ""
		division_sql, params = _division_sql("Sales Invoice", division, params, alias="si")
		primary = frappe.db.sql(
			f"""
			select coalesce(nullif({person}, ''), 'Unassigned') as person,
				coalesce(sum({amount}), 0) as amount, count(distinct si.name) as invoices
			from `tabSales Invoice` si
			{joins}
			where si.docstatus = 1 {returns} and si.company = %s {window} {division_sql}
			group by person
			order by amount desc
			""",
			tuple(params),
			as_dict=True,
		)
	secondary = _secondary_by_person(company, division, start, end)
	return {"primary": primary, "secondary": secondary}


def _secondary_by_person(company, division, start=None, end=None) -> list:
	"""Same van days as the Command Home chart, grouped by who worked the van."""
	if not frappe.db.table_exists("Van Daily Report") or not frappe.db.table_exists("Van"):
		return []
	van_columns = set(frappe.db.get_table_columns("Van") or [])
	params = []
	window = ""
	if start and end:
		window = "and r.date between %s and %s"
		params.extend([start, end])
	company_sql = ""
	if company and "company" in van_columns:
		company_sql = "and v.company = %s"
		params.append(company)
	division_sql = ""
	if division and "division" in van_columns:
		division_sql = "and v.division = %s"
		params.append(division)
	code = "v.code" if "code" in van_columns else "v.name"
	rows = frappe.db.sql(
		f"""
		select coalesce(nullif(r.worked_by, ''), 'Unassigned') as person, coalesce(sum(r.sales), 0) as amount
		from `tabVan Daily Report` r
		inner join `tabVan` v on (v.name = r.van or {code} = r.van)
		where r.docstatus in (0, 1) {window} {company_sql} {division_sql}
		group by person
		order by amount desc
		""",
		tuple(params),
		as_dict=True,
	)
	return rows
