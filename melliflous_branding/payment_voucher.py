# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Payment Receipt / Payment Voucher HTML. Same header shape as the GST invoice."""

from __future__ import annotations

import html

from melliflous_branding.desk_ux import inr

PRINT_FORMAT = "Payment Receipt"
PRINT_HTML = "{{ payment_voucher(doc) }}"

_ONES = (
	"",
	"One",
	"Two",
	"Three",
	"Four",
	"Five",
	"Six",
	"Seven",
	"Eight",
	"Nine",
	"Ten",
	"Eleven",
	"Twelve",
	"Thirteen",
	"Fourteen",
	"Fifteen",
	"Sixteen",
	"Seventeen",
	"Eighteen",
	"Nineteen",
)
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")


def _blank(value) -> str:
	text = " ".join(str(value or "").split())
	if text.casefold() in {"none", "null"}:
		return ""
	return text


def _esc(value) -> str:
	return html.escape(_blank(value), quote=True)


def _under_hundred(number) -> str:
	if number < 20:
		return _ONES[number]
	tens, ones = divmod(number, 10)
	return _TENS[tens] + (f" {_ONES[ones]}" if ones else "")


def _words(number) -> str:
	if number == 0:
		return ""
	crore, number = divmod(number, 10000000)
	lakh, number = divmod(number, 100000)
	thousand, number = divmod(number, 1000)
	hundred, rest = divmod(number, 100)
	parts = []
	if crore:
		parts.append(f"{_under_hundred(crore)} Crore")
	if lakh:
		parts.append(f"{_under_hundred(lakh)} Lakh")
	if thousand:
		parts.append(f"{_under_hundred(thousand)} Thousand")
	if hundred:
		parts.append(f"{_ONES[hundred]} Hundred")
	if rest:
		parts.append(_under_hundred(rest))
	return " ".join(parts)


def inr_words(amount) -> str:
	rupees = int(round(float(amount or 0)))
	if rupees <= 0:
		return "INR Zero only"
	return f"INR {_words(rupees)} only"


def voucher_format(payment_type) -> str:
	return "Payment Voucher" if _blank(payment_type).casefold() == "pay" else "Payment Receipt"


def voucher_filename(name, party) -> str:
	bits = [_blank(name), _blank(party)]
	bits = [bit for bit in bits if bit]
	return (" ".join(bits) or "payment") + ".pdf"


def voucher_download(name, party, payment_type, docstatus=1) -> dict | None:
	"""One-tap PDF. Drafts have no file."""
	if int(docstatus or 0) != 1 or not _blank(name):
		return None
	return {"format": voucher_format(payment_type), "filename": voucher_filename(name, party)}


def voucher_title(payment_type) -> str:
	return "Payment Voucher" if _blank(payment_type).casefold() == "pay" else "Payment Receipt"


def build_voucher_context(doc, seller=None, party=None, lines=None, balance_after=None) -> dict:
	doc = doc or {}
	amount = doc.get("paid_amount") or doc.get("received_amount") or 0
	account = doc.get("paid_to") if _blank(doc.get("payment_type")).casefold() != "pay" else doc.get("paid_from")
	return {
		"title": voucher_title(doc.get("payment_type")),
		"name": _blank(doc.get("name")),
		"date": _blank(doc.get("posting_date")),
		"mode": _blank(doc.get("mode_of_payment")),
		"reference_no": _blank(doc.get("reference_no")),
		"reference_date": _blank(doc.get("reference_date")),
		"account": _blank(account),
		"amount": amount,
		"amount_text": inr(amount),
		"words": _blank(doc.get("in_words") or doc.get("base_in_words")) or inr_words(amount),
		"narration": _blank(doc.get("remarks")),
		"balance_after": None if balance_after in (None, "") else balance_after,
		"seller": seller or {},
		"party": party or {"name": _blank(doc.get("party_name") or doc.get("party"))},
		"lines": list(lines or []),
	}


def render_voucher_html(context) -> str:
	context = context or {}
	seller = context.get("seller") or {}
	party = context.get("party") or {}
	bits = [
		"<article class='gst-invoice pay-voucher'>",
		"<header>",
	]
	if seller.get("logo"):
		bits.append(f"<img class='logo' alt='' src='{_esc(seller['logo'])}'>")
	bits.append("<div>")
	if seller.get("name"):
		bits.append(f"<h1>{_esc(seller['name'])}</h1>")
	for line in seller.get("lines") or []:
		bits.append(f"<p>{_esc(line)}</p>")
	for label, key in (("GSTIN", "gstin"), ("Phone", "phone")):
		if seller.get(key):
			bits.append(f"<p><span>{label}</span> {_esc(seller[key])}</p>")
	bits.append("</div>")
	bits.append(f"<h2>{_esc(context.get('title') or 'Payment Receipt')}</h2>")
	bits.append("</header>")
	bits.append("<section class='meta'>")
	for label, key in (
		("Voucher no", "name"),
		("Date", "date"),
		("Mode of payment", "mode"),
		("Reference no", "reference_no"),
		("Reference date", "reference_date"),
		("Bank / cash account", "account"),
	):
		if _blank(context.get(key)):
			bits.append(f"<div><span>{label}</span><strong>{_esc(context.get(key))}</strong></div>")
	bits.append("</section>")
	bits.append("<section class='party'>")
	bits.append(f"<h3>{_esc(party.get('name'))}</h3>")
	for line in party.get("lines") or []:
		bits.append(f"<p>{_esc(line)}</p>")
	for label, key in (("GSTIN", "gstin"), ("Phone", "phone")):
		if party.get(key):
			bits.append(f"<p><span>{label}</span> {_esc(party[key])}</p>")
	bits.append("</section>")
	bits.append("<table><thead><tr>")
	for label in ("Invoice no", "Invoice date", "Invoice amount", "Allocated", "Balance after"):
		bits.append(f"<th>{label}</th>")
	bits.append("</tr></thead><tbody>")
	for line in context.get("lines") or []:
		bits.append("<tr>")
		for key in ("invoice", "date", "invoice_amount", "allocated", "balance"):
			value = line.get(key)
			if key in {"invoice_amount", "allocated", "balance"} and value not in (None, ""):
				value = inr(value)
			bits.append(f"<td>{_esc(value)}</td>")
		bits.append("</tr>")
	bits.append("</tbody></table>")
	bits.append(f"<p class='amount'>Amount { _esc(context.get('amount_text')) }</p>")
	bits.append(f"<p class='words'>{_esc(context.get('words'))}</p>")
	if context.get("balance_after") not in (None, ""):
		bits.append(f"<p>Party balance after this payment {_esc(inr(context['balance_after']))}</p>")
	if context.get("narration"):
		bits.append(f"<p>Narration {_esc(context.get('narration'))}</p>")
	bits.append("<footer><span>Received by</span><span>Authorised signatory</span></footer>")
	bits.append("</article>")
	return "".join(bits)
