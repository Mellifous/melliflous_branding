# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Bulk invoice rules. No Frappe import, so the checks can run without a site.

Rows of customer, item, and quantity become one draft Sales Invoice per
customer (and per invoice date, when a row names one). The sheet is refused
until every row is valid. Creating the drafts is a separate step, and one
failure there does not drop the rest.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from xml.etree import ElementTree

TEMPLATE_COLUMNS: tuple[str, ...] = (
	"customer",
	"item_code",
	"qty",
	"rate",
	"discount",
	"invoice_date",
)
REQUIRED_COLUMNS: tuple[str, ...] = ("customer", "item_code", "qty")
BACKGROUND_AFTER = 20
MAX_ROWS = 2000
MAX_UPLOAD_BYTES = 2_000_000
OWNER_EMAIL = "akash@skgourmetspices.com"
CENTS = Decimal("0.01")

HEADER_ALIASES = {
	"customer": "customer",
	"customer name": "customer",
	"customer_name": "customer",
	"party": "customer",
	"item": "item_code",
	"item code": "item_code",
	"item_code": "item_code",
	"sku": "item_code",
	"qty": "qty",
	"qty pcs": "qty",
	"qty (pcs)": "qty",
	"quantity": "qty",
	"quantity (pcs)": "qty",
	"pcs": "qty",
	"rate": "rate",
	"price": "rate",
	"discount": "discount",
	"discount %": "discount",
	"discount_percentage": "discount",
	"disc": "discount",
	"invoice date": "invoice_date",
	"invoice_date": "invoice_date",
	"date": "invoice_date",
	"posting date": "invoice_date",
	"posting_date": "invoice_date",
}

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_COL = re.compile(r"^[A-Z]+")


def clean(value) -> str:
	return " ".join(str(value or "").split())


def fold(value) -> str:
	return clean(value).casefold()


def money(value) -> float:
	quantized = Decimal(str(value)).quantize(CENTS, rounding=ROUND_HALF_UP)
	return float(quantized)


def sees_every_company(user, roles=None, full_name="", email="") -> bool:
	"""Administrator, System Manager, and AJ see every company and customer.

	Everyone else is limited to the Company and Customer User Permissions
	already on their user. A sales user whose name merely starts with Aj is
	not the owner.
	"""
	who = clean(user).casefold()
	if who == "administrator":
		return True
	blob = " ".join(clean(part) for part in (user, full_name, email)).casefold()
	if OWNER_EMAIL.casefold() in blob:
		return True
	if who in {"aj", "akash"} or clean(full_name).casefold() in {"aj", "akash"}:
		return True
	return any(clean(role).casefold() == "system manager" for role in roles or [])


def should_queue(invoice_count) -> bool:
	"""More than 20 invoices runs in a background job."""
	count = _whole_number(invoice_count or 0)
	if count is None:
		return False
	return count > BACKGROUND_AFTER


def progress_label(done, total) -> str:
	step = _whole_number(done or 0)
	whole = _whole_number(total or 0)
	if step is None or whole is None or whole <= 0:
		return "Waiting"
	return f"{max(0, step)} of {whole} invoices"


def short_error(exc) -> str:
	text = clean(getattr(exc, "message", None) or exc)
	if not text:
		return "Could not save this invoice."
	return text.splitlines()[0][:300]


def line_rate(rate, discount) -> float:
	"""Price-list or typed rate, after an optional percent discount."""
	amount = Decimal(str(0 if rate is None or rate == "" else rate))
	if discount not in (None, ""):
		amount = amount * (Decimal("100") - Decimal(str(discount))) / Decimal("100")
	return money(amount)


def template_csv() -> str:
	buffer = io.StringIO()
	writer = csv.writer(buffer, lineterminator="\n")
	writer.writerow(TEMPLATE_COLUMNS)
	return buffer.getvalue()


def template_xlsx() -> bytes:
	return package_xlsx(_sheet_xml([list(TEMPLATE_COLUMNS)]))


def index_customers(rows) -> dict:
	"""Folded name and customer_name pointing at the canonical customer."""
	index = {}
	for row in rows or []:
		row = row or {}
		name = clean(row.get("name"))
		if not name:
			continue
		payload = {"name": name, "company": clean(row.get("company"))}
		for label in (name, clean(row.get("customer_name"))):
			if not label:
				continue
			key = fold(label)
			index.setdefault(key, payload)
	return index


def index_items(rows) -> dict:
	"""Folded item code and item name pointing at the stock item."""
	index = {}
	for row in rows or []:
		row = row or {}
		code = clean(row.get("item_code") or row.get("name"))
		if not code:
			continue
		payload = {
			"item_code": code,
			"item_name": clean(row.get("item_name")) or code,
			"disabled": bool(row.get("disabled")),
			"rate": row.get("rate"),
			"uom": clean(row.get("uom") or row.get("stock_uom")),
			"tax_percent": row.get("tax_percent"),
			"item_tax_template": clean(row.get("item_tax_template")),
		}
		for label in (code, payload["item_name"]):
			if not label:
				continue
			index.setdefault(fold(label), payload)
	return index


def read_upload(filename, raw: bytes) -> dict:
	"""Turn an .xlsx or .csv file into raw rows. Does not create invoices."""
	name = clean(filename).casefold()
	blob = raw or b""
	if len(blob) > MAX_UPLOAD_BYTES:
		return _file_error("That file is too large. Split it and upload again.")
	if name.endswith(".csv") or name.endswith(".txt"):
		try:
			text = blob.decode("utf-8-sig")
		except UnicodeDecodeError:
			return _file_error("That CSV is not UTF-8 text.")
		return read_csv(text)
	if name.endswith(".xlsx"):
		return read_xlsx(blob)
	if name.endswith(".xls"):
		return _file_error("Save the sheet as .xlsx or .csv, then upload it again.")
	return _file_error("Upload an Excel (.xlsx) or CSV file.")


def read_csv(text) -> dict:
	sample = str(text or "").lstrip("\ufeff")
	lines = sample.splitlines()
	if not any(clean(line) for line in lines):
		return _file_error("The file is empty.")
	header = next(line for line in lines if clean(line))
	delimiter = ";" if header.count(";") > header.count(",") else ","
	table = list(csv.reader(io.StringIO(sample), delimiter=delimiter))
	return read_table(table)


def read_xlsx(blob: bytes) -> dict:
	try:
		book = zipfile.ZipFile(io.BytesIO(blob or b""))
	except zipfile.BadZipFile:
		return _file_error("That file is not an Excel workbook.")
	shared = _shared_strings(book)
	sheet_name = "xl/worksheets/sheet1.xml"
	if sheet_name not in book.namelist():
		return _file_error("The workbook has no first sheet.")
	try:
		root = ElementTree.fromstring(book.read(sheet_name))
	except ElementTree.ParseError:
		return _file_error("That Excel sheet could not be read.")
	namespace = {"m": _NS}
	grid = []
	for row in root.findall("m:sheetData/m:row", namespace):
		values = {}
		width = 0
		for cell in row.findall("m:c", namespace):
			index = _column_index(cell.attrib.get("r") or "")
			if index is None:
				index = width
			text = _cell_text(cell, namespace, shared)
			values[index] = text
			width = max(width, index + 1)
		if not values:
			grid.append([])
			continue
		grid.append([values.get(index, "") for index in range(width)])
	return read_table(grid)


def read_table(table) -> dict:
	rows_in = list(table or [])
	if not rows_in or not any(clean(cell) for cell in (rows_in[0] or [])):
		return _file_error("The file is empty.")
	mapping, missing = _map_headers(rows_in[0])
	if missing:
		return _file_error("The template needs these columns: customer, item_code, qty.")
	rows = []
	for offset, cells in enumerate(rows_in[1:], start=2):
		cells = list(cells or [])
		if not any(clean(cell) for cell in cells):
			continue
		item = {"row": offset}
		for index, key in mapping.items():
			item[key] = cells[index] if index < len(cells) else ""
		rows.append(item)
	if len(rows) > MAX_ROWS:
		return _file_error(f"This sheet has {len(rows)} rows. Upload {MAX_ROWS} or fewer.")
	return {"rows": rows, "errors": []}


def validate_batch(rows, context) -> dict:
	"""Check the header and every row. Nothing is billable while errors remain.

	`context` carries the company, date, and price list, plus the customers and
	items this user is allowed to bill. `known_customers` is the wider set that
	exists on the site, used only to tell "not on this site" from "wrong company".
	"""
	context = dict(context or {})
	context["rows_present"] = bool(rows)
	errors = _header_errors(context)
	company = clean(context.get("company"))
	default_date, date_problem = _require_date(context.get("posting_date"), "Enter a posting date.")
	if date_problem and not any(row["message"] == date_problem for row in errors):
		errors.append({"row": 0, "message": date_problem})
	clean_rows = []
	for raw in rows or []:
		raw = raw or {}
		number = _row_number(raw.get("row"))
		parsed, row_errors = _parse_row(raw, number)
		if company:
			row_errors.extend(_match_row(parsed, context))
		for message in row_errors:
			errors.append({"row": number, "message": message})
		if not row_errors and parsed.get("customer") and parsed.get("item_code"):
			clean_rows.append(parsed)
	invoices = group_invoices(clean_rows, default_date or "")
	ok = not errors and bool(invoices)
	return {
		"ok": ok,
		"errors": errors,
		"invoices": invoices if ok else [],
		"planned": len(invoices),
	}


def group_invoices(rows, default_date) -> list[dict]:
	"""One invoice per customer and date. Items stay in the order they were entered."""
	order = []
	buckets = {}
	for row in rows or []:
		day = row.get("invoice_date") or default_date or ""
		customer = row.get("customer") or ""
		key = (fold(customer), day)
		if key not in buckets:
			buckets[key] = {"customer": customer, "posting_date": day, "items": []}
			order.append(key)
		buckets[key]["items"].append(
			{
				"item_code": row.get("item_code"),
				"qty": row.get("qty"),
				"rate": row.get("rate"),
				"discount": row.get("discount"),
				"uom": row.get("uom") or "",
				"tax_percent": row.get("tax_percent"),
				"item_tax_template": row.get("item_tax_template") or "",
				"row": row.get("row"),
			}
		)
	return [buckets[key] for key in order]


def run_batch(invoices, create_one, on_step=None) -> dict:
	"""Create or submit each invoice. A failure is recorded and the next one runs."""
	created = []
	failed = []
	total = len(invoices or [])
	for index, invoice in enumerate(invoices or [], start=1):
		invoice = invoice or {}
		try:
			name = create_one(invoice)
			created.append(
				{
					"name": clean(name),
					"customer": clean(invoice.get("customer")),
					"posting_date": clean(invoice.get("posting_date")),
				}
			)
		except Exception as exc:
			failed.append(
				{
					"name": clean(invoice.get("name")),
					"customer": clean(invoice.get("customer")),
					"posting_date": clean(invoice.get("posting_date")),
					"error": short_error(exc),
				}
			)
		if on_step:
			on_step(
				{
					"done": index,
					"total": total,
					"created": list(created),
					"failed": list(failed),
				}
			)
	return {"created": created, "failed": failed, "done": total, "total": total, "errors": []}


def package_xlsx(sheet_xml: str) -> bytes:
	buffer = io.BytesIO()
	with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as book:
		book.writestr("[Content_Types].xml", _CONTENT_TYPES)
		book.writestr("_rels/.rels", _RELS)
		book.writestr("xl/workbook.xml", _WORKBOOK)
		book.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
		book.writestr("xl/worksheets/sheet1.xml", sheet_xml)
	return buffer.getvalue()


def _file_error(message) -> dict:
	return {"rows": [], "errors": [{"row": 0, "message": message}]}


def _header_key(value) -> str:
	text = clean(value).casefold().replace("_", " ").replace("%", " %")
	text = " ".join(text.split())
	return HEADER_ALIASES.get(text, "")


def _map_headers(headers) -> tuple[dict, bool]:
	found = {}
	used = set()
	for index, header in enumerate(headers or []):
		key = _header_key(header)
		if not key or key in used:
			continue
		found[index] = key
		used.add(key)
	missing = any(column not in used for column in REQUIRED_COLUMNS)
	return found, missing


def _header_errors(context) -> list[dict]:
	errors = []
	company = clean(context.get("company"))
	if not company:
		errors.append({"row": 0, "message": "Choose a company."})
	elif context.get("company_found") is False:
		errors.append({"row": 0, "message": f"Company {company} is not on this site."})
	elif not context.get("unrestricted"):
		allowed = {fold(name) for name in (context.get("permitted_companies") or [])}
		if fold(company) not in allowed:
			errors.append({"row": 0, "message": f"You cannot bill for {company}."})
	if not clean(context.get("price_list")):
		errors.append({"row": 0, "message": "Choose a price list."})
	elif context.get("price_list_found") is False:
		errors.append(
			{"row": 0, "message": f"The price list {clean(context.get('price_list'))} is not on this site."}
		)
	_, date_problem = _require_date(context.get("posting_date"), "Enter a posting date.")
	if date_problem:
		errors.append({"row": 0, "message": date_problem})
	van = clean(context.get("van"))
	if van:
		if context.get("van_found") is False:
			errors.append({"row": 0, "message": f"Van {van} is not on this site."})
		else:
			van_company = clean(context.get("van_company"))
			if van_company and company and fold(van_company) != fold(company):
				errors.append({"row": 0, "message": f"Van {van} belongs to {van_company}, not {company}."})
	person = clean(context.get("sales_person"))
	if person:
		if context.get("sales_person_found") is False:
			errors.append({"row": 0, "message": f"Sales Person {person} is not on this site."})
		else:
			person_company = clean(context.get("sales_person_company"))
			if person_company and company and fold(person_company) != fold(company):
				errors.append(
					{
						"row": 0,
						"message": f"Sales Person {person} belongs to {person_company}, not {company}.",
					}
				)
	if not context.get("rows_present"):
		errors.append({"row": 0, "message": "Add at least one item."})
	return errors


def _parse_row(raw, number) -> tuple[dict, list[str]]:
	customer = clean(raw.get("customer"))
	item = clean(raw.get("item_code"))
	errors = []
	if not customer:
		errors.append(f"Row {number}: choose a customer.")
	if not item:
		errors.append(f"Row {number}: pick an item.")
	qty, qty_problem = _parse_qty(raw.get("qty"))
	if qty_problem:
		label = item or f"row {number}"
		if qty_problem == "bad":
			errors.append(f"Row {number}: quantity for {label} has to be a number.")
		else:
			errors.append(f"Row {number}: enter a quantity greater than zero for {label}.")
	rate, rate_problem = _parse_rate(raw.get("rate"))
	if rate_problem:
		errors.append(f"Row {number}: {rate_problem}")
	discount, discount_problem = _parse_discount(raw.get("discount"))
	if discount_problem:
		errors.append(f"Row {number}: {discount_problem}")
	invoice_date, date_problem = _parse_date(raw.get("invoice_date"))
	if date_problem:
		errors.append(f"Row {number}: {date_problem}")
	return (
		{
			"row": number,
			"customer": customer,
			"item_code": item,
			"qty": qty,
			"rate": rate,
			"discount": discount,
			"invoice_date": invoice_date,
		},
		errors,
	)


def _match_row(parsed, context) -> list[str]:
	number = parsed["row"]
	errors = []
	customer = parsed.get("customer")
	resolved = customer
	customer_ok = False
	if customer:
		problem = _customer_problem(customer, context)
		if problem:
			errors.append(f"Row {number}: {problem}")
		else:
			customer_ok = True
			allowed = (context.get("customers") or {}).get(fold(customer)) or {}
			if allowed.get("name"):
				resolved = allowed["name"]
				parsed["customer"] = resolved
	item_label = parsed.get("item_code")
	if item_label:
		problem, item = _item_problem(item_label, parsed.get("rate"), resolved, context)
		if problem:
			errors.append(f"Row {number}: {problem}")
		elif item:
			parsed["item_code"] = item["item_code"]
			parsed["uom"] = item.get("uom") or ""
			parsed["tax_percent"] = item.get("tax_percent")
			parsed["item_tax_template"] = item.get("item_tax_template") or ""
	if customer_ok:
		blocked = (context.get("blocked") or {}).get(fold(parsed.get("customer")))
		if blocked:
			errors.append(f"Row {number}: {blocked}")
	return errors


def _customer_problem(label, context) -> str | None:
	key = fold(label)
	company = clean(context.get("company"))
	allowed = (context.get("customers") or {}).get(key)
	if allowed:
		other = clean(allowed.get("company"))
		if other and company and fold(other) != fold(company):
			return f"Customer {allowed['name']} belongs to {other}, not {company}."
		return None
	known = (context.get("known_customers") or {}).get(key)
	if known:
		other = clean(known.get("company"))
		shown = known.get("name") or label
		if other and company and fold(other) != fold(company):
			return f"Customer {shown} belongs to {other}, not {company}."
		return f"You cannot bill {shown} for {company}."
	return f"Customer {label} is not on this site."


def _item_problem(label, rate_override, customer, context):
	item = (context.get("items") or {}).get(fold(label))
	price_list = clean(context.get("price_list")) or "this price list"
	if not item:
		return f"Item {label} is not on this site.", None
	if item.get("disabled"):
		return f"Item {item['item_code']} is disabled.", None
	if rate_override is None and not _positive(_listed_rate(item["item_code"], customer, context)):
		return f"Item {item['item_code']} has no price on {price_list}. Enter a rate.", None
	return None, item


def _listed_rate(item_code, customer, context):
	"""Customer price, else the general price, else the rate stored on the item."""
	prices = context.get("prices") or {}
	specific_key = (fold(item_code), fold(customer))
	specific = prices.get(specific_key)
	if _positive(specific):
		return specific
	general_key = fold(item_code)
	if general_key in prices:
		return prices.get(general_key)
	item = (context.get("items") or {}).get(general_key) or {}
	return item.get("rate")


def _positive(value) -> bool:
	if value is None or value == "":
		return False
	try:
		return Decimal(str(value)) > 0
	except Exception:
		return False


def _parse_qty(value):
	if value is None or clean(value) == "":
		return None, "missing"
	try:
		qty = Decimal(str(value).strip().replace(",", ""))
	except Exception:
		return None, "bad"
	if qty <= 0:
		return None, "zero"
	return float(qty), None


def _parse_rate(value):
	if value is None or clean(value) == "":
		return None, None
	try:
		rate = Decimal(str(value).strip().replace(",", "").replace("₹", ""))
	except Exception:
		return None, "Rate has to be a number."
	if rate < 0:
		return None, "Rate cannot be negative."
	if rate == 0:
		return None, "Rate cannot be zero. Leave it blank to use the price list."
	return float(rate), None


def _parse_discount(value):
	if value is None or clean(value) == "":
		return None, None
	text = clean(value).replace("%", "").replace(",", "")
	try:
		number = Decimal(text)
	except Exception:
		return None, "Discount has to be a number."
	if number < 0 or number > 100:
		return None, "Discount has to be between 0 and 100."
	return float(number), None


def _require_date(value, blank_message):
	if value is None or clean(value) == "":
		return None, blank_message
	parsed, problem = _parse_date(value)
	if problem:
		return None, problem.replace("Invoice date", "Posting date")
	return parsed, None


def _parse_date(value):
	if value is None or clean(value) == "":
		return None, None
	if isinstance(value, datetime):
		return value.date().isoformat(), None
	if isinstance(value, date):
		return value.isoformat(), None
	text = clean(value)
	for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y/%m/%d"):
		try:
			return datetime.strptime(text, fmt).date().isoformat(), None
		except ValueError:
			continue
	try:
		serial = float(text)
	except ValueError:
		return None, f"Invoice date {text} is not a date. Use YYYY-MM-DD."
	if serial < 20000 or serial > 80000:
		return None, f"Invoice date {text} is not a date. Use YYYY-MM-DD."
	day = date(1899, 12, 30) + timedelta(days=int(serial))
	return day.isoformat(), None


def _row_number(value) -> int:
	number = _whole_number(value)
	if number is None or number <= 0:
		return 0
	return number


def _whole_number(value):
	try:
		return int(value)
	except TypeError:
		return None
	except ValueError:
		return None


def _column_index(ref) -> int | None:
	match = _COL.match(str(ref or "").upper())
	letters = match.group(0) if match else ""
	if not letters:
		return None
	index = 0
	for character in letters:
		index = index * 26 + (ord(character) - 64)
	return index - 1


def _shared_strings(book) -> list[str]:
	if "xl/sharedStrings.xml" not in book.namelist():
		return []
	try:
		root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
	except ElementTree.ParseError:
		return []
	namespace = {"m": _NS}
	shared = []
	for node in root.findall("m:si", namespace):
		shared.append(
			"".join(part.text or "" for part in node.iter() if part.tag.endswith("}t") or part.tag == "t")
		)
	return shared


def _cell_text(cell, namespace, shared) -> str:
	kind = cell.attrib.get("t")
	if kind == "inlineStr":
		return "".join(part.text or "" for part in cell.iter() if part.tag.endswith("}t") or part.tag == "t")
	value = cell.find("m:v", namespace)
	text = "" if value is None or value.text is None else value.text
	if kind == "s" and str(text).isdigit():
		index = int(text)
		return shared[index] if index < len(shared) else ""
	return text


def _sheet_xml(table) -> str:
	rows = []
	for row_index, cells in enumerate(table, start=1):
		bits = []
		for column, value in enumerate(cells):
			ref = f"{_column_name(column)}{row_index}"
			bits.append(f'<c r="{ref}" t="inlineStr"><is><t>{_xml(value)}</t></is></c>')
		rows.append(f'<row r="{row_index}">{"".join(bits)}</row>')
	body = "".join(rows)
	return (
		'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
		f'<worksheet xmlns="{_NS}"><sheetData>{body}</sheetData></worksheet>'
	)


def _column_name(index) -> str:
	name = ""
	number = index + 1
	while number:
		number, remainder = divmod(number - 1, 26)
		name = chr(65 + remainder) + name
	return name


def _xml(value) -> str:
	return str(value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>
"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""

_WORKBOOK = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Bulk Invoice" sheetId="1" r:id="rId1"/></sheets>
</workbook>
"""

_WORKBOOK_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>
"""
