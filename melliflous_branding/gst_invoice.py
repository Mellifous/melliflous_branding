# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""GST tax invoice context and HTML. Empty values are omitted. Nothing prints as None."""

from __future__ import annotations

import html
import json
import re

from melliflous_branding.desk_ux import inr, money

SALES_PRINT_FORMAT = "GST Tax Invoice"
PRINT_FORMATS: dict[str, str] = {
	"Sales Invoice": SALES_PRINT_FORMAT,
	"Purchase Invoice": "GST Purchase Bill",
	"Sales Order": "GST Sales Order",
	"Quotation": "GST Quotation",
	"Delivery Note": "GST Delivery Note",
}
PRINT_HTML = "{{ gst_tax_invoice(doc) }}"

_PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_EMPTY = {"none", "null", "undefined", "nan"}
_FSSAI_KEYS = (
	"fssai",
	"fssai_no",
	"fssai_license",
	"custom_fssai",
	"custom_fssai_no",
	"custom_fssai_license",
)
_UPI_KEYS = ("upi", "upi_id", "custom_upi", "custom_upi_id")

BATCH_FIELD = {
	"fieldname": "custom_batch_no",
	"label": "Batch No",
	"fieldtype": "Data",
	"in_list_view": 1,
	"in_preview": 1,
	"columns": 2,
	"reqd": 0,
	"no_copy": 0,
	"print_hide": 0,
	"description": "Type the batch code, for example SK0037. The bill still saves if this is blank.",
}


def blank(value) -> str:
	if value is None:
		return ""
	text = str(value).strip()
	if text.casefold() in _EMPTY:
		return ""
	return text


def batch_field(has_batch_link: bool) -> dict:
	"""Free-text batch on the item row. Never required."""
	spec = dict(BATCH_FIELD)
	spec["insert_after"] = "batch_no" if has_batch_link else "item_name"
	return spec


def pan_from_gstin(gstin) -> str:
	text = blank(gstin).upper().replace(" ", "")
	if len(text) < 12:
		return ""
	pan = text[2:12]
	return pan if _PAN.match(pan) else ""


def choose_pan(explicit, gstin) -> str:
	pan = blank(explicit).upper().replace(" ", "")
	if _PAN.match(pan):
		return pan
	return pan_from_gstin(gstin)


def join_unique(values) -> str:
	seen = []
	for value in values or []:
		text = blank(value)
		if text and text not in seen:
			seen.append(text)
	return ", ".join(seen)


def _batch_of(entry) -> str:
	if isinstance(entry, str):
		return entry
	if isinstance(entry, dict):
		return entry.get("batch_no")
	return getattr(entry, "batch_no", "")


def resolve_batch_no(item, bundle_entries=None) -> str:
	"""Stock batch, then the bundle rows, then a free-text custom field. Empty is allowed."""
	item = item or {}
	direct = blank(item.get("batch_no") if isinstance(item, dict) else getattr(item, "batch_no", ""))
	if direct:
		return direct
	joined = join_unique(_batch_of(entry) for entry in (bundle_entries or []))
	if joined:
		return joined
	getter = item.get if isinstance(item, dict) else lambda key, default=None: getattr(item, key, default)
	custom = blank(getter("custom_batch_no", ""))
	if custom:
		return custom
	keys = sorted(key for key in (item.keys() if isinstance(item, dict) else []) if str(key).startswith("custom_batch"))
	return join_unique(getter(key, "") for key in keys if key != "custom_batch_no")


# Leading code, then a hyphen, then the rest. The code itself cannot contain a hyphen,
# so B-2026-001 is not split into a product name.
_BATCH_LEAD = re.compile(r"^([A-Za-z0-9][A-Za-z0-9/._]*?)\s*-\s*(.+)$", re.S)


def _folded(value) -> str:
	return " ".join(blank(value).casefold().split())


def short_batch(value, item=None) -> str:
	"""Keep SK0037 from 'SK0037-Red Chilli Powder 500g Pouch'. Leave B-2026-001 whole.

	The stored batch id on live is often the same long string as the document name, and the
	item name may not match that suffix exactly. A remainder that matches the item, or that
	reads as a product name (letters and spaces, or it starts with a letter), is dropped.
	A remainder with no letters is part of the code.
	"""
	text = blank(value)
	if not text:
		return ""
	matched = _BATCH_LEAD.match(text)
	if not matched:
		return text
	code, rest = matched.group(1), matched.group(2).strip()
	if not code or not rest or not re.search(r"[A-Za-z]", rest):
		return text
	item = item or {}
	names = {_folded(item.get(key)) for key in ("item_name", "item_code", "description")}
	names.discard("")
	rest_folded = _folded(rest)
	matches_item = rest_folded in names
	looks_like_name = bool(re.search(r"[A-Za-z]", rest) and re.search(r"\s", rest))
	starts_with_letter = bool(re.match(r"[A-Za-z]", rest))
	if matches_item or looks_like_name or starts_with_letter:
		return code
	return text


def batch_code(value, item=None, batch_meta=None) -> str:
	"""Short code from the batch id, the document name, or a free-text batch."""
	text = blank(value)
	if not text:
		return ""
	meta = (batch_meta or {}).get(text) or {}
	if isinstance(meta, dict):
		code = blank(meta.get("batch_id"))
		if code:
			text = code
	return short_batch(text, item)


def display_batch(value, item=None, batch_meta=None) -> str:
	parts = [batch_code(part, item, batch_meta) for part in blank(value).split(",")]
	return join_unique(parts)


def show_date(value) -> str:
	"""DD-MM-YYYY. ISO dates are converted. Anything else is left as written."""
	text = blank(value)
	if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
		year, month, day = text[:10].split("-")
		if len(year) == 4 and month.isdigit() and day.isdigit():
			return f"{day}-{month}-{year}"
	if len(text) >= 10 and text[2:3] == "-" and text[5:6] == "-" and text[:2].isdigit():
		return text[:10]
	return text


def format_address(address) -> list[str]:
	address = address or {}
	lines = []
	for key in ("address_line1", "address_line2", "address_line3"):
		line = blank(address.get(key))
		if line:
			lines.append(line)
	city = blank(address.get("city"))
	district = blank(address.get("district") or address.get("county") or address.get("custom_district"))
	locality = ", ".join(bit for bit in (city, district) if bit)
	if locality:
		lines.append(locality)
	state = blank(address.get("state"))
	pin = blank(address.get("pincode"))
	state_line = " ".join(bit for bit in (state, pin) if bit)
	if state_line:
		lines.append(state_line)
	country = blank(address.get("country"))
	if country and country.casefold() not in {"india", "in"}:
		lines.append(country)
	return lines


def plain_display(value) -> list[str]:
	text = blank(value)
	if not text:
		return []
	text = re.sub(r"(?i)<br\s*/?>", "\n", text)
	text = re.sub(r"(?i)</p>", "\n", text)
	text = re.sub(r"<[^>]+>", "", text)
	return [line for line in (blank(part) for part in text.splitlines()) if line]


def state_code(address, gstin, place) -> str:
	address = address or {}
	for source in (address.get("gst_state_number"), address.get("state_code")):
		text = blank(source)
		if text:
			return text[:2]
	gst = blank(gstin)
	if len(gst) >= 2 and gst[:2].isdigit():
		return gst[:2]
	supplied = blank(place)
	if len(supplied) >= 2 and supplied[:2].isdigit():
		return supplied[:2]
	return ""


def party_block(source, address=None, title="Bill To") -> dict:
	"""Party lines with blanks removed. PAN comes from GSTIN when no PAN is stored."""
	source = source or {}
	address = address or {}
	gstin = blank(
		address.get("gstin") or source.get("gstin") or source.get("billing_address_gstin") or source.get("tax_id")
	)
	lines = format_address(address) or plain_display(source.get("address_display"))
	return {
		"title": title,
		"name": blank(source.get("name") or address.get("address_title")),
		"lines": lines,
		"state": blank(address.get("state") or source.get("state")),
		"state_code": state_code(address, gstin, source.get("place_of_supply")),
		"gstin": gstin,
		"pan": choose_pan(source.get("pan") or address.get("pan"), gstin),
		"phone": blank(address.get("phone") or source.get("phone") or source.get("mobile")),
		"email": blank(address.get("email_id") or source.get("email")),
		"place_of_supply": blank(source.get("place_of_supply")),
	}


def seller_block(company, address=None, bank=None) -> dict:
	company = company or {}
	address = address or {}
	bank = bank or {}
	gstin = blank(company.get("gstin") or company.get("tax_id"))
	fssai = next((blank(company.get(key)) for key in _FSSAI_KEYS if blank(company.get(key))), "")
	upi = ""
	for key in _UPI_KEYS:
		upi = blank(bank.get(key) or company.get(key))
		if upi:
			break
	phone = blank(
		company.get("phone_no")
		or company.get("phone")
		or company.get("mobile_no")
		or address.get("phone")
		or address.get("mobile_no")
	)
	email = blank(company.get("email") or company.get("email_id") or address.get("email_id"))
	ifsc = blank(
		bank.get("ifsc")
		or bank.get("ifsc_code")
		or bank.get("custom_ifsc")
		or bank.get("custom_ifsc_code")
		or bank.get("branch_code")
	)
	branch = blank(bank.get("branch") or bank.get("bank_branch"))
	if branch == ifsc:
		branch = ""
	return {
		"name": blank(company.get("company_name") or company.get("name")),
		"logo": safe_src(company.get("company_logo")),
		"lines": format_address(address),
		"gstin": gstin,
		"pan": choose_pan(company.get("pan"), gstin),
		"fssai": fssai,
		"phone": phone,
		"email": email,
		"bank_name": blank(bank.get("bank") or bank.get("bank_name")),
		"account_name": blank(bank.get("account_name") or bank.get("account")),
		"account_no": blank(bank.get("bank_account_no") or bank.get("account_no")),
		"branch": branch,
		"ifsc": ifsc,
		"upi": upi,
	}


def _on(value) -> bool:
	return str(value).strip() in {"1", "True", "true", "Yes", "yes"}


def pick_bank(rows, default_account=None) -> dict:
	"""Default company bank, else the account named on the Company, else the first one."""
	rows = [row for row in (rows or []) if isinstance(row, dict)]
	if not rows:
		return {}
	company_rows = [row for row in rows if _on(row.get("is_company_account"))]
	pool = company_rows or rows
	for row in pool:
		if _on(row.get("is_default")):
			return row
	wanted = blank(default_account)
	if wanted:
		for row in rows:
			if blank(row.get("account")) == wanted:
				return row
	return pool[0]


def pick_address(rows) -> dict:
	"""Primary company address, else the first linked address."""
	rows = [row for row in (rows or []) if isinstance(row, dict)]
	for row in rows:
		if _on(row.get("is_primary_address")):
			return row
	return rows[0] if rows else {}


def safe_src(value) -> str:
	text = blank(value)
	if not text:
		return ""
	lower = text.casefold()
	if lower.startswith("javascript:") or lower.startswith("data:text"):
		return ""
	if lower.startswith(("data:image/", "/files/", "/private/files/", "/assets/", "https://", "http://")):
		return text
	compact = "".join(text.split())
	if len(compact) > 100 and re.fullmatch(r"[A-Za-z0-9+/=]+", compact):
		return "data:image/png;base64," + compact
	return ""


def _parse_json(value):
	if isinstance(value, str):
		text = value.strip()
		if not text:
			return None
		try:
			return json.loads(text)
		except json.JSONDecodeError:
			return None
	return value


def _pair(value, rate_fallback=0):
	"""[rate, amount], a number, or {tax_rate, tax_amount}."""
	if isinstance(value, dict):
		rate = value.get("tax_rate")
		if rate in (None, ""):
			rate = value.get("rate")
		if rate in (None, ""):
			rate = rate_fallback
		amount = value.get("tax_amount")
		if amount in (None, ""):
			amount = value.get("amount")
		return money(rate), money(amount)
	if isinstance(value, (list, tuple)):
		rate = money(value[0] if value else 0)
		amount = money(value[1] if len(value) > 1 else 0)
		return rate, amount
	if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip()):
		return money(rate_fallback), money(value)
	return 0.0, 0.0


def _item_keys(item) -> list[str]:
	item = item or {}
	keys = []
	for field in ("name", "item_code", "item_name", "idx"):
		text = blank(item.get(field))
		if text and text not in keys:
			keys.append(text)
	code = blank(item.get("item_code"))
	idx = blank(item.get("idx"))
	if code and idx:
		for key in (f"{code}-{idx}", f"{code}:{idx}"):
			if key not in keys:
				keys.append(key)
	return keys


def _tax_kind(head) -> str:
	text = blank(head).casefold()
	if "igst" in text:
		return "igst"
	if "cgst" in text:
		return "cgst"
	if "sgst" in text or "utgst" in text:
		return "sgst"
	return "other"


def _detail_rows(raw) -> list[tuple[set[str], float, float]]:
	"""Normalise item_wise_tax_detail: a dict, a JSON string, or Item Wise Tax Detail rows."""
	parsed = _parse_json(raw)
	if isinstance(parsed, dict):
		return [({blank(key).casefold()}, *_pair(value)) for key, value in parsed.items() if blank(key)]
	if isinstance(parsed, list):
		rows = []
		for entry in parsed:
			if isinstance(entry, (list, tuple)) and len(entry) >= 2:
				key = blank(entry[0])
				if key:
					rows.append(({key.casefold()}, *_pair(entry[1:])))
				continue
			if not isinstance(entry, dict):
				continue
			rate, amount = _pair(entry, entry.get("tax_rate") or entry.get("rate"))
			keys = set()
			for field in ("item_row", "item_code", "item_name", "row_id"):
				key = blank(entry.get(field))
				if key:
					keys.add(key.casefold())
			if keys:
				rows.append((keys, rate, amount))
		return rows
	return []


def _match_amount(rows, item) -> tuple[float, float]:
	wanted = {key.casefold() for key in _item_keys(item)}
	rate = amount = 0.0
	for keys, row_rate, row_amount in rows:
		if keys.isdisjoint(wanted):
			continue
		rate = row_rate or rate
		amount += row_amount
	return rate, round(amount, 2)


def _empty_tax() -> dict:
	return {
		"cgst": 0.0,
		"sgst": 0.0,
		"igst": 0.0,
		"other": 0.0,
		"cgst_rate": 0.0,
		"sgst_rate": 0.0,
		"igst_rate": 0.0,
		"gst_amount": 0.0,
		"gst_rate": 0.0,
	}


def _finish_tax(parts) -> dict:
	rates = [parts["cgst_rate"], parts["sgst_rate"], parts["igst_rate"]]
	rates = [rate for rate in rates if rate]
	parts["gst_amount"] = round(parts["cgst"] + parts["sgst"] + parts["igst"] + parts["other"], 2)
	parts["gst_rate"] = round(sum(rates), 2) if rates else 0.0
	for key in ("cgst", "sgst", "igst", "other", "cgst_rate", "sgst_rate", "igst_rate"):
		parts[key] = round(parts[key], 2)
	return parts


def _tax_from_item_fields(item) -> dict | None:
	"""india_compliance writes CGST/SGST/IGST onto the item row. Use that when it is filled in."""
	pairs = (
		("cgst", ("cgst_rate", "custom_cgst_rate"), ("cgst_amount", "custom_cgst_amount")),
		("sgst", ("sgst_rate", "custom_sgst_rate"), ("sgst_amount", "custom_sgst_amount")),
		("igst", ("igst_rate", "custom_igst_rate"), ("igst_amount", "custom_igst_amount")),
	)
	parts = _empty_tax()
	found = False
	for kind, rate_keys, amount_keys in pairs:
		for key in rate_keys:
			if item.get(key) not in (None, ""):
				parts[f"{kind}_rate"] = money(item.get(key))
				found = True
				break
		for key in amount_keys:
			if item.get(key) not in (None, ""):
				parts[kind] = money(item.get(key))
				found = True
				break
	if not found:
		return None
	return _finish_tax(parts)


def line_tax(taxes, item) -> dict:
	item = item or {}
	own = _tax_from_item_fields(item)
	if own and (own["gst_amount"] or own["gst_rate"]):
		return own
	parts = _empty_tax()
	for tax in taxes or []:
		if not isinstance(tax, dict):
			continue
		kind = _tax_kind(tax.get("account_head") or tax.get("description"))
		raw = tax.get("item_wise_tax_detail")
		if raw in (None, "", [], {}):
			raw = tax.get("item_wise_tax_details")
		rate, amount = _match_amount(_detail_rows(raw), item)
		if not amount and not rate:
			continue
		if kind == "other":
			parts["other"] += amount
		else:
			parts[kind] += amount
			if rate:
				parts[f"{kind}_rate"] = rate
	return _finish_tax(parts)


def _date_text(batch_text, batch_meta, item) -> str:
	item_exp = show_date(item.get("expiry_date") or item.get("custom_expiry_date"))
	item_mfg = show_date(item.get("manufacturing_date") or item.get("custom_manufacturing_date"))
	codes = [part.strip() for part in batch_text.split(",") if part.strip()] if batch_text else []
	chunks = []
	if codes and batch_meta:
		for code in codes:
			meta = batch_meta.get(code) or {}
			label = batch_code(code, item, batch_meta)
			exp = show_date(meta.get("expiry_date")) or item_exp
			mfg = show_date(meta.get("manufacturing_date")) or item_mfg
			bits = []
			if exp:
				bits.append("Exp " + exp)
			if mfg:
				bits.append("Mfg " + mfg)
			if bits:
				chunks.append((label + ": " if len(codes) > 1 else "") + " · ".join(bits))
		if chunks:
			return "; ".join(chunks)
	bits = []
	if item_exp:
		bits.append("Exp " + item_exp)
	if item_mfg:
		bits.append("Mfg " + item_mfg)
	return " · ".join(bits)


def _mrp(item, extras) -> str:
	for key in ("mrp", "custom_mrp"):
		if blank(item.get(key)):
			return blank(item.get(key))
	found = (extras or {}).get("mrp") or {}
	return blank(found.get(item.get("item_code")))


def build_lines(doc, bundles=None, item_extras=None) -> list[dict]:
	bundles = bundles or {}
	extras = item_extras or {}
	batch_meta = extras.get("batches") or {}
	taxes = doc.get("taxes") or []
	lines = []
	for index, item in enumerate(doc.get("items") or [], start=1):
		item = item if isinstance(item, dict) else {}
		bundle_name = blank(item.get("serial_and_batch_bundle"))
		raw_batch = resolve_batch_no(item, bundles.get(bundle_name) if bundle_name else None)
		batch = display_batch(raw_batch, item, batch_meta)
		tax = line_tax(taxes, item)
		taxable = item.get("net_amount")
		if taxable in (None, ""):
			taxable = item.get("taxable_value")
		if taxable in (None, ""):
			taxable = item.get("amount")
		discount = money(item.get("discount_amount"))
		if not discount and money(item.get("discount_percentage")):
			discount = money(item.get("price_list_rate")) * money(item.get("qty")) * money(item.get("discount_percentage")) / 100
			discount = round(discount, 2)
		lines.append(
			{
				"sno": index,
				"item": blank(item.get("item_name") or item.get("item_code") or item.get("description")),
				"hsn": blank(item.get("gst_hsn_code") or item.get("hsn_code")),
				"batch": batch,
				"expiry": _date_text(raw_batch, batch_meta, item),
				"qty": _qty(item.get("qty"), item.get("uom") or item.get("stock_uom")),
				"rate": inr(item.get("rate")),
				"mrp": _mrp(item, extras),
				"discount": discount,
				"taxable": money(taxable),
				"gst_rate": tax["gst_rate"],
				"gst_amount": tax["gst_amount"],
				"cgst": tax["cgst"],
				"sgst": tax["sgst"],
				"igst": tax["igst"],
				"cgst_rate": tax["cgst_rate"],
				"sgst_rate": tax["sgst_rate"],
				"igst_rate": tax["igst_rate"],
				"total": round(money(taxable) + tax["gst_amount"], 2),
			}
		)
	return lines


def _qty(qty, uom) -> str:
	number = money(qty)
	text = f"{number:.2f}".rstrip("0").rstrip(".")
	unit = blank(uom)
	return (text + " " + unit).strip()


def hsn_summary(lines) -> list[dict]:
	grouped: dict[str, dict] = {}
	for line in lines or []:
		key = line.get("hsn") or "—"
		row = grouped.setdefault(
			key,
			{
				"hsn": key,
				"taxable": 0.0,
				"cgst": 0.0,
				"sgst": 0.0,
				"igst": 0.0,
				"tax": 0.0,
				"cgst_rate": 0.0,
				"sgst_rate": 0.0,
				"igst_rate": 0.0,
			},
		)
		row["taxable"] = round(row["taxable"] + money(line.get("taxable")), 2)
		row["cgst"] = round(row["cgst"] + money(line.get("cgst")), 2)
		row["sgst"] = round(row["sgst"] + money(line.get("sgst")), 2)
		row["igst"] = round(row["igst"] + money(line.get("igst")), 2)
		row["tax"] = round(row["tax"] + money(line.get("gst_amount")), 2)
		for kind in ("cgst_rate", "sgst_rate", "igst_rate"):
			if money(line.get(kind)):
				row[kind] = money(line.get(kind))
	return list(grouped.values())


def document_title(doc) -> str:
	kind = blank(doc.get("doctype"))
	returned = str(doc.get("is_return") or "").strip() in {"1", "True", "true"}
	if kind == "Sales Invoice" and returned:
		return "Credit Note"
	if kind == "Purchase Invoice" and returned:
		return "Debit Note"
	return {
		"Sales Invoice": "Tax Invoice",
		"Purchase Invoice": "Purchase Bill",
		"Sales Order": "Sales Order",
		"Quotation": "Quotation",
		"Delivery Note": "Delivery Note",
	}.get(kind, "Tax Invoice")


def _first(doc, keys) -> str:
	for key in keys:
		text = blank(doc.get(key))
		if text:
			return text
	return ""


def _party_source(doc) -> dict:
	kind = blank(doc.get("doctype"))
	buying = kind in {"Purchase Invoice", "Purchase Order", "Purchase Receipt"}
	if buying:
		return {
			"name": blank(doc.get("supplier_name") or doc.get("supplier")),
			"gstin": _first(doc, ("supplier_gstin", "gstin", "billing_address_gstin")),
			"pan": _first(doc, ("pan", "supplier_pan", "custom_pan")),
			"phone": _first(doc, ("contact_mobile", "mobile_no")),
			"email": _first(doc, ("contact_email", "email_id")),
			"place_of_supply": blank(doc.get("place_of_supply")),
			"address_display": doc.get("address_display"),
		}
	return {
		"name": blank(doc.get("customer_name") or doc.get("party_name") or doc.get("customer")),
		"gstin": _first(doc, ("billing_address_gstin", "gstin")),
		"pan": _first(doc, ("pan", "custom_pan")),
		"phone": _first(doc, ("contact_mobile", "mobile_no")),
		"email": _first(doc, ("contact_email", "email_id")),
		"place_of_supply": blank(doc.get("place_of_supply")),
		"address_display": doc.get("address_display"),
	}


def _lookup(address_for, name):
	if not blank(name):
		return {}
	if isinstance(address_for, dict):
		return address_for.get(name) or {}
	if callable(address_for):
		return address_for(name) or {}
	return {}


def build_print_context(
	doc,
	address_for=None,
	company=None,
	company_address=None,
	bank=None,
	bundles=None,
	item_extras=None,
	previous_balance=None,
) -> dict:
	doc = doc or {}
	bill_name = _first(doc, ("customer_address", "supplier_address"))
	ship_name = blank(doc.get("shipping_address_name"))
	bill = party_block(_party_source(doc), _lookup(address_for, bill_name), "Bill To")
	ship = None
	if ship_name and ship_name != bill_name:
		ship_source = {
			"name": "",
			"place_of_supply": doc.get("place_of_supply"),
			"address_display": doc.get("shipping_address"),
		}
		ship = party_block(ship_source, _lookup(address_for, ship_name), "Ship To")
		if not ship["name"]:
			ship["name"] = bill["name"]
		if not any((ship["lines"], ship["gstin"], ship["phone"], ship["email"])):
			ship = None
	lines = build_lines(doc, bundles, item_extras)
	balance = None if previous_balance in (None, "") else money(previous_balance)
	grand = money(doc.get("rounded_total") or doc.get("grand_total"))
	outstanding = doc.get("outstanding_amount")
	received = None if outstanding in (None, "") else round(grand - money(outstanding), 2)
	return {
		"title": document_title(doc),
		"name": blank(doc.get("name")),
		"date": show_date(_first(doc, ("posting_date", "transaction_date"))),
		"due_date": show_date(doc.get("due_date")),
		"po": _first(doc, ("po_no", "po_date")),
		"vehicle": _first(doc, ("vehicle_no", "custom_vehicle_no")),
		"eway": _first(doc, ("ewaybill", "e_waybill", "eway_bill_no")),
		"irn": _first(doc, ("irn", "einvoice_irn")),
		"qr": safe_src(_first(doc, ("signed_qr_code", "irn_qr_code", "qrcode_image", "custom_qr_code"))),
		"place_of_supply": blank(doc.get("place_of_supply")),
		"in_words": blank(doc.get("in_words") or doc.get("base_in_words")),
		"round_off": money(doc.get("rounding_adjustment")),
		"grand_total": grand,
		"taxable": round(sum(money(line.get("taxable")) for line in lines), 2),
		"cgst": round(sum(money(line.get("cgst")) for line in lines), 2),
		"sgst": round(sum(money(line.get("sgst")) for line in lines), 2),
		"igst": round(sum(money(line.get("igst")) for line in lines), 2),
		"outstanding": None if outstanding in (None, "") else money(outstanding),
		"received": received,
		"previous_balance": balance,
		"terms": blank(re.sub(r"<[^>]+>", " ", str(doc.get("terms") or ""))),
		"bill": bill,
		"ship": ship,
		"seller": seller_block(company, company_address, bank),
		"lines": lines,
		"hsn": hsn_summary(lines),
		"show_expiry": any(line["expiry"] for line in lines),
		"show_mrp": any(line["mrp"] for line in lines),
		"show_discount": any(line["discount"] for line in lines),
		"show_cgst": any(line["cgst"] or line["sgst"] for line in lines),
		"show_igst": any(line["igst"] for line in lines),
	}


def render_invoice_html(context) -> str:
	context = context or {}
	parts = [_STYLE, '<article class="gst-invoice">', _header(context), _meta(context)]
	parts.append('<div class="parties">')
	parts.append(_party_html(context.get("bill") or {}))
	if context.get("ship"):
		parts.append(_party_html(context["ship"]))
	parts.append("</div>")
	parts.append(_items(context))
	parts.append(_summary(context))
	parts.append(_totals(context))
	parts.append(_notes(context))
	parts.append("</article>")
	return "".join(parts)


def _esc(value) -> str:
	return html.escape(blank(value), quote=True)


def _header(context) -> str:
	seller = context.get("seller") or {}
	bits = ["<header>"]
	if seller.get("logo"):
		bits.append(f'<img class="logo" alt="" src="{_esc(seller["logo"])}">')
	bits.append("<div>")
	if seller.get("name"):
		bits.append(f"<h1>{_esc(seller['name'])}</h1>")
	for line in seller.get("lines") or []:
		bits.append(f"<p>{_esc(line)}</p>")
	for label, key in (
		("GSTIN", "gstin"),
		("PAN", "pan"),
		("FSSAI", "fssai"),
		("Phone", "phone"),
		("Email", "email"),
	):
		if seller.get(key):
			bits.append(f"<p><span>{label}</span> {_esc(seller[key])}</p>")
	bits.append("</div>")
	bits.append(f"<h2>{_esc(context.get('title') or 'Tax Invoice')}</h2>")
	bits.append("</header>")
	return "".join(bits)


def _meta(context) -> str:
	rows = [
		("Invoice No", context.get("name")),
		("Date", context.get("date")),
		("Due date", context.get("due_date")),
		("PO / Order", context.get("po")),
		("Vehicle", context.get("vehicle")),
		("e-Way Bill", context.get("eway")),
		("Place of supply", context.get("place_of_supply")),
		("IRN", context.get("irn")),
	]
	cells = [f"<div><span>{_esc(label)}</span><strong>{_esc(value)}</strong></div>" for label, value in rows if blank(value)]
	qr = ""
	if context.get("qr"):
		qr = f'<img class="qr" alt="QR" src="{_esc(context["qr"])}">'
	if not cells and not qr:
		return ""
	return f'<section class="meta">{"".join(cells)}{qr}</section>'


def _party_html(block) -> str:
	block = block or {}
	bits = [f'<section class="party"><h3>{_esc(block.get("title") or "Bill To")}</h3>']
	if block.get("name"):
		bits.append(f"<strong>{_esc(block['name'])}</strong>")
	for line in block.get("lines") or []:
		bits.append(f"<p>{_esc(line)}</p>")
	state = blank(block.get("state"))
	code = blank(block.get("state_code"))
	if state or code:
		state_text = state
		if code:
			state_text = f"{state} ({code})".strip()
		bits.append(f"<p><span>State</span> {_esc(state_text)}</p>")
	for label, key in (("GSTIN", "gstin"), ("PAN", "pan"), ("Phone", "phone"), ("Email", "email"), ("Place of supply", "place_of_supply")):
		if block.get(key):
			bits.append(f"<p><span>{label}</span> {_esc(block[key])}</p>")
	bits.append("</section>")
	return "".join(bits)


def _td(text, kind="") -> str:
	cls = f' class="{kind}"' if kind else ""
	return f"<td{cls}>{_esc(text)}</td>"


def _th(text, kind="") -> str:
	cls = f' class="{kind}"' if kind else ""
	return f"<th{cls}>{html.escape(text)}</th>"


def _gst_text(line) -> str:
	parts = []
	for label, rate_key, amount_key in (
		("CGST", "cgst_rate", "cgst"),
		("SGST", "sgst_rate", "sgst"),
		("IGST", "igst_rate", "igst"),
	):
		if line.get(amount_key) or line.get(rate_key):
			parts.append(f"{label} {_rate(line.get(rate_key))} {inr(line.get(amount_key))}")
	if parts:
		return " · ".join(parts)
	if line.get("gst_amount") or line.get("gst_rate"):
		return f"{_rate(line.get('gst_rate'))} {inr(line.get('gst_amount'))}"
	return "—"


def _tax_cell(rate, amount) -> str:
	if not amount and not rate:
		return inr(0)
	if rate:
		return f"{_rate(rate)} {inr(amount)}"
	return inr(amount)


def _items(context) -> str:
	lines = context.get("lines") or []
	headers = [("S.No", "num"), ("Item", "item"), ("HSN", ""), ("Batch", "batch")]
	if context.get("show_expiry"):
		headers.append(("Exp / Mfg", "batch"))
	headers.extend([("Qty", "num"), ("Rate", "num")])
	if context.get("show_mrp"):
		headers.append(("MRP", "num"))
	if context.get("show_discount"):
		headers.append(("Disc", "num"))
	headers.extend([("Taxable", "num"), ("GST", "gst"), ("Total", "num")])
	head = "".join(_th(label, kind) for label, kind in headers)
	body = []
	for line in lines:
		cells = [
			_td(str(line["sno"]), "num"),
			_td(line["item"] or "—", "item"),
			_td(line["hsn"] or "—"),
			_td(line["batch"] or "—", "batch"),
		]
		if context.get("show_expiry"):
			cells.append(_td(line["expiry"] or "—", "batch"))
		cells.extend([_td(line["qty"] or "—", "num"), _td(line["rate"] or "—", "num")])
		if context.get("show_mrp"):
			cells.append(_td(line["mrp"] or "—", "num"))
		if context.get("show_discount"):
			cells.append(_td(inr(line["discount"]) if line["discount"] else "—", "num"))
		cells.extend([_td(inr(line["taxable"]), "num"), _td(_gst_text(line), "gst"), _td(inr(line["total"]), "num")])
		body.append("<tr>" + "".join(cells) + "</tr>")
	if not body:
		body.append(f'<tr><td colspan="{len(headers)}">No items</td></tr>')
	return f'<table class="items"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _rate(value) -> str:
	number = money(value)
	text = f"{number:.2f}".rstrip("0").rstrip(".")
	return text + "%"


def _summary(context) -> str:
	rows = context.get("hsn") or []
	if not rows or not any(row["tax"] or row["taxable"] for row in rows):
		return ""
	headers = ["HSN/SAC", "Taxable"]
	if context.get("show_cgst"):
		headers.extend(["CGST", "SGST"])
	if context.get("show_igst"):
		headers.append("IGST")
	headers.append("Tax")
	head = "".join(f"<th>{html.escape(label)}</th>" for label in headers)
	body = []
	for row in rows:
		cells = [_td(row["hsn"]), _td(inr(row["taxable"]), "num")]
		if context.get("show_cgst"):
			cells.append(_td(_tax_cell(row.get("cgst_rate"), row["cgst"]), "num"))
			cells.append(_td(_tax_cell(row.get("sgst_rate"), row["sgst"]), "num"))
		if context.get("show_igst"):
			cells.append(_td(_tax_cell(row.get("igst_rate"), row["igst"]), "num"))
		cells.append(_td(inr(row["tax"]), "num"))
		body.append("<tr>" + "".join(cells) + "</tr>")
	return f'<h3>Tax summary</h3><table class="tax"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _totals(context) -> str:
	rows = []
	if context.get("taxable"):
		rows.append(("Taxable", inr(context["taxable"])))
	for label, key in (("CGST", "cgst"), ("SGST", "sgst"), ("IGST", "igst")):
		if context.get(key):
			rows.append((label, inr(context[key])))
	if context.get("round_off"):
		rows.append(("Round off", inr(context["round_off"])))
	rows.append(("Total", inr(context.get("grand_total"))))
	if context.get("received") is not None:
		rows.append(("Received", inr(context["received"])))
	outstanding = context.get("outstanding")
	if outstanding not in (None, "") and blank(context.get("title")) in {"Tax Invoice", "Credit Note", "Purchase Bill", "Debit Note"}:
		rows.append(("Balance due", inr(outstanding)))
	if context.get("previous_balance"):
		rows.append(("Previous balance", inr(context["previous_balance"])))
	body = "".join(f"<tr><th>{_esc(label)}</th><td>{_esc(value)}</td></tr>" for label, value in rows)
	words = ""
	if context.get("in_words"):
		words = f'<p class="words">{_esc(context["in_words"])}</p>'
	return f'<table class="totals">{body}</table>{words}'


def _notes(context) -> str:
	seller = context.get("seller") or {}
	bank_bits = []
	for label, key in (
		("Bank", "bank_name"),
		("Account name", "account_name"),
		("Account no", "account_no"),
		("Branch", "branch"),
		("IFSC", "ifsc"),
		("UPI", "upi"),
	):
		if seller.get(key):
			bank_bits.append(f"<p><span>{label}</span> {_esc(seller[key])}</p>")
	bank = f'<section class="bank"><h3>Bank</h3>{"".join(bank_bits)}</section>' if bank_bits else ""
	terms = f'<section class="terms"><h3>Terms</h3><p>{_esc(context.get("terms"))}</p></section>' if context.get("terms") else ""
	sign = '<section class="sign"><p>Authorised Signatory</p></section>'
	return bank + terms + sign


_STYLE = """<style>
.gst-invoice{font-family:Helvetica,Arial,sans-serif;color:#1c1917;font-size:11px;line-height:1.25}
.gst-invoice h1{font-size:16px;margin:0 0 2px}
.gst-invoice h2{font-size:14px;margin:0;letter-spacing:.04em;text-transform:uppercase}
.gst-invoice h3{font-size:12px;margin:8px 0 2px}
.gst-invoice header{display:flex;gap:8px;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #1c1917;padding-bottom:6px}
.gst-invoice .logo{max-height:48px;max-width:96px}
.gst-invoice p{margin:0}
.gst-invoice span{color:#57534e}
.gst-invoice .meta,.gst-invoice .parties{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:6px}
.gst-invoice .meta div,.gst-invoice .party{min-width:120px;flex:1}
.gst-invoice .party{border:1px solid #e7e5e4;border-radius:6px;padding:6px}
.gst-invoice .qr{width:72px;height:72px}
.gst-invoice table{width:100%;border-collapse:collapse;margin-top:6px;font-size:9px}
.gst-invoice th,.gst-invoice td{border:1px solid #e7e5e4;padding:2px 3px;vertical-align:top}
.gst-invoice td.item{width:22%}
.gst-invoice td.batch,.gst-invoice th.batch{width:11%;font-size:8px}
.gst-invoice td.gst,.gst-invoice th.gst{width:18%}
.gst-invoice td.num,.gst-invoice th.num,.gst-invoice .totals td{white-space:nowrap;text-align:right}
.gst-invoice thead th{background:#1c1917;color:#fff;font-weight:600}
.gst-invoice .totals{width:auto;margin-left:auto;min-width:180px}
.gst-invoice .totals th{background:transparent;color:#1c1917;text-align:left;white-space:nowrap}
.gst-invoice .words,.gst-invoice .terms,.gst-invoice .bank,.gst-invoice .sign{margin-top:6px}
.gst-invoice .sign{text-align:right;margin-top:16px}
@page{size:A4;margin:8mm}
@media screen and (max-width:640px){.gst-invoice{font-size:11px}.gst-invoice header,.gst-invoice .parties{display:block}}
</style>"""
