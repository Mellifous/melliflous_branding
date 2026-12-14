# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""GST tax invoice context and HTML. Empty values are omitted. Nothing prints as None."""

from __future__ import annotations

import html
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


def show_date(value) -> str:
	text = blank(value)
	if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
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
	phone = blank(company.get("phone_no") or company.get("phone") or address.get("phone"))
	email = blank(company.get("email") or address.get("email_id"))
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
		"ifsc": blank(bank.get("ifsc") or bank.get("ifsc_code") or bank.get("branch_code")),
		"upi": upi,
	}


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


def _loads(value):
	if isinstance(value, dict):
		return value
	if isinstance(value, str) and value.strip().startswith("{"):
		import json

		try:
			parsed = json.loads(value)
		except json.JSONDecodeError:
			return {}
		return parsed if isinstance(parsed, dict) else {}
	return {}


def _pair(value, rate_fallback):
	if isinstance(value, (list, tuple)):
		rate = money(value[0] if value else 0)
		amount = money(value[1] if len(value) > 1 else 0)
		return rate, amount
	if isinstance(value, (int, float)):
		return money(rate_fallback), money(value)
	return 0.0, 0.0


def line_tax(taxes, item) -> dict:
	item = item or {}
	keys = [blank(item.get("name")), blank(item.get("item_code")), blank(item.get("item_name"))]
	keys = [key for key in keys if key]
	cgst = sgst = igst = other = 0.0
	rates = []
	for tax in taxes or []:
		head = blank(tax.get("account_head") or tax.get("description")).casefold()
		detail = _loads(tax.get("item_wise_tax_detail"))
		chosen = None
		for key in keys:
			if key in detail:
				chosen = detail[key]
				break
		if chosen is None:
			continue
		rate, amount = _pair(chosen, tax.get("rate"))
		if "igst" in head:
			igst += amount
		elif "cgst" in head:
			cgst += amount
		elif "sgst" in head or "utgst" in head:
			sgst += amount
		else:
			other += amount
		if rate:
			rates.append(rate)
	return {
		"cgst": round(cgst, 2),
		"sgst": round(sgst, 2),
		"igst": round(igst, 2),
		"gst_amount": round(cgst + sgst + igst + other, 2),
		"gst_rate": round(sum(rates), 2) if rates else 0.0,
	}


def _date_text(batch_text, batch_meta, item) -> str:
	item_exp = show_date(item.get("expiry_date") or item.get("custom_expiry_date"))
	item_mfg = show_date(item.get("manufacturing_date") or item.get("custom_manufacturing_date"))
	codes = [part.strip() for part in batch_text.split(",") if part.strip()] if batch_text else []
	chunks = []
	if codes and batch_meta:
		for code in codes:
			meta = batch_meta.get(code) or {}
			exp = show_date(meta.get("expiry_date")) or item_exp
			mfg = show_date(meta.get("manufacturing_date")) or item_mfg
			bits = []
			if exp:
				bits.append("Exp " + exp)
			if mfg:
				bits.append("Mfg " + mfg)
			if bits:
				chunks.append((code + ": " if len(codes) > 1 else "") + " · ".join(bits))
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
		batch = resolve_batch_no(item, bundles.get(bundle_name) if bundle_name else None)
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
				"expiry": _date_text(batch, batch_meta, item),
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
			{"hsn": key, "taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "igst": 0.0, "tax": 0.0},
		)
		row["taxable"] = round(row["taxable"] + money(line.get("taxable")), 2)
		row["cgst"] = round(row["cgst"] + money(line.get("cgst")), 2)
		row["sgst"] = round(row["sgst"] + money(line.get("sgst")), 2)
		row["igst"] = round(row["igst"] + money(line.get("igst")), 2)
		row["tax"] = round(row["tax"] + money(line.get("gst_amount")), 2)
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
		"grand_total": money(doc.get("rounded_total") or doc.get("grand_total")),
		"outstanding": doc.get("outstanding_amount"),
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


def _items(context) -> str:
	lines = context.get("lines") or []
	headers = ["S.No", "Item", "HSN/SAC", "Batch No"]
	if context.get("show_expiry"):
		headers.append("Expiry / Mfg")
	headers.extend(["Qty", "Rate"])
	if context.get("show_mrp"):
		headers.append("MRP")
	if context.get("show_discount"):
		headers.append("Discount")
	headers.extend(["Taxable", "GST", "Total"])
	head = "".join(f"<th>{html.escape(label)}</th>" for label in headers)
	body = []
	for line in lines:
		cells = [
			str(line["sno"]),
			line["item"] or "—",
			line["hsn"] or "—",
			line["batch"] or "—",
		]
		if context.get("show_expiry"):
			cells.append(line["expiry"] or "—")
		cells.extend([line["qty"] or "—", line["rate"] or "—"])
		if context.get("show_mrp"):
			cells.append(line["mrp"] or "—")
		if context.get("show_discount"):
			cells.append(inr(line["discount"]) if line["discount"] else "—")
		gst = "—"
		if line["gst_amount"] or line["gst_rate"]:
			gst = f"{_rate(line['gst_rate'])} · {inr(line['gst_amount'])}"
		cells.extend([inr(line["taxable"]), gst, inr(line["total"])])
		body.append("<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in cells) + "</tr>")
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
		cells = [row["hsn"], inr(row["taxable"])]
		if context.get("show_cgst"):
			cells.extend([inr(row["cgst"]), inr(row["sgst"])])
		if context.get("show_igst"):
			cells.append(inr(row["igst"]))
		cells.append(inr(row["tax"]))
		body.append("<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in cells) + "</tr>")
	return f'<h3>Tax summary</h3><table class="tax"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _totals(context) -> str:
	rows = []
	if context.get("round_off"):
		rows.append(("Round off", inr(context["round_off"])))
	rows.append(("Total", inr(context.get("grand_total"))))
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
.gst-invoice{font-family:Helvetica,Arial,sans-serif;color:#1c1917;font-size:12px;line-height:1.35}
.gst-invoice h1,.gst-invoice h2,.gst-invoice h3{margin:0 0 4px}
.gst-invoice h2{font-size:16px;letter-spacing:.04em;text-transform:uppercase}
.gst-invoice header{display:flex;gap:12px;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #1c1917;padding-bottom:8px}
.gst-invoice .logo{max-height:56px;max-width:120px}
.gst-invoice p{margin:0}
.gst-invoice span{color:#57534e}
.gst-invoice .meta,.gst-invoice .parties{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:8px}
.gst-invoice .meta div,.gst-invoice .party{min-width:140px;flex:1}
.gst-invoice .party{border:1px solid #e7e5e4;border-radius:8px;padding:8px}
.gst-invoice .qr{width:88px;height:88px}
.gst-invoice table{width:100%;border-collapse:collapse;margin-top:8px}
.gst-invoice th,.gst-invoice td{border:1px solid #e7e5e4;padding:4px;vertical-align:top;word-break:break-word}
.gst-invoice thead th{background:#1c1917;color:#fff;font-weight:600}
.gst-invoice .totals{width:auto;margin-left:auto;min-width:180px}
.gst-invoice .totals th{background:transparent;color:#1c1917;text-align:left}
.gst-invoice .words,.gst-invoice .terms,.gst-invoice .bank,.gst-invoice .sign{margin-top:8px}
.gst-invoice .sign{text-align:right;margin-top:28px}
@page{size:A4;margin:10mm}
@media screen and (max-width:640px){.gst-invoice{font-size:11px}.gst-invoice header,.gst-invoice .parties{display:block}}
</style>"""
