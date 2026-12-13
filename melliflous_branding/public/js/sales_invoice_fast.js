// Inline payment, Save & New, and WhatsApp on the standard Sales Invoice.
// Loaded only with this form. Below-cost, HSN, and invoice numbers stay in their own files.
const INLINE_SETTLE = "melliflous_branding.inline_payment_records.settle_invoice";

function mountInlinePayment(frm) {
	if (!frm.fields_dict || !frm.doc || frm.doc.is_return) return;
	const host = fieldHost(frm, "items") || fieldHost(frm, "grand_total") || (frm.layout && frm.layout.wrapper && frm.layout.wrapper.get(0));
	if (!host) return;
	let panel = host.parentElement && host.parentElement.querySelector(".melliflous-pay");
	if (!panel) {
		panel = document.createElement("section");
		panel.className = "melliflous-pay";
		panel.style.cssText = "margin:12px 0;padding:12px;border:1px solid #ead9c8;border-radius:16px;background:#fffaf3;display:grid;gap:8px";
		if (host.parentElement) host.parentElement.insertBefore(panel, host.nextSibling);
		else host.appendChild(panel);
	}
	const locked = cint(frm.doc.docstatus) !== 0;
	const state = readPay(frm);
	panel.innerHTML = "";
	panel.appendChild(payTitle(__("Amount received")));
	const row = document.createElement("div");
	row.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center";
	const amount = payInput("number", state.received, __("Amount Received"));
	const mode = paySelect(["Cash", "UPI", "Bank"], state.mode);
	const splitAmount = payInput("number", state.split, __("Split amount"));
	const splitMode = paySelect(["", "Cash", "UPI", "Bank"], state.splitMode);
	const full = document.createElement("button");
	full.type = "button";
	full.textContent = __("Mark as Fully Paid");
	full.style.minHeight = "44px";
	full.style.fontWeight = state.full ? "800" : "600";
	[amount, mode, splitAmount, splitMode, full].forEach((node) => {
		node.style.minHeight = "44px";
		node.disabled = locked;
		row.appendChild(node);
	});
	panel.appendChild(row);
	const balance = document.createElement("div");
	balance.style.fontVariantNumeric = "tabular-nums";
	panel.appendChild(balance);
	function paint() {
		const grand = flt(frm.doc.grand_total);
		const received = state.full ? grand : flt(amount.value);
		const extra = state.full ? 0 : flt(splitAmount.value);
		const got = Math.min(grand, Math.max(0, received) + Math.max(0, extra));
		balance.textContent = __("Balance Due") + " " + format_currency(Math.max(0, grand - got));
	}
	function remember() {
		state.received = amount.value;
		state.mode = mode.value;
		state.split = splitAmount.value;
		state.splitMode = splitMode.value;
		writePay(frm, state);
		paint();
	}
	amount.addEventListener("input", remember);
	mode.addEventListener("change", remember);
	splitAmount.addEventListener("input", remember);
	splitMode.addEventListener("change", remember);
	full.addEventListener("click", () => {
		state.full = !state.full;
		full.style.fontWeight = state.full ? "800" : "600";
		if (state.full) amount.value = flt(frm.doc.grand_total);
		remember();
	});
	paint();
	if (!frm._melliflous_fast_buttons && frm.page) {
		frm._melliflous_fast_buttons = true;
		frm.add_custom_button(__("Save & New"), () => {
			remember();
			frm.save("Save", () => frappe.new_doc("Sales Invoice", { company: frm.doc.company }));
		});
		frm.add_custom_button(__("WhatsApp"), () => shareInvoice(frm));
		const wrapper = frm.page.wrapper && frm.page.wrapper.get ? frm.page.wrapper.get(0) : frm.page.wrapper;
		if (wrapper && !wrapper._melliflous_fast_keys) {
			wrapper._melliflous_fast_keys = true;
			wrapper.addEventListener("keydown", (event) => {
				const save = (event.ctrlKey || event.metaKey) && event.key === "Enter";
				const alt = event.altKey && (event.key === "s" || event.key === "S");
				if (!save && !alt) return;
				event.preventDefault();
				remember();
				frm.save();
			});
		}
	}
	if (locked && !frm._melliflous_settled) {
		frm._melliflous_settled = true;
		frappe.call({ method: INLINE_SETTLE, args: { name: frm.doc.name } });
	}
}

function payTitle(text) {
	const node = document.createElement("strong");
	node.textContent = text;
	return node;
}

function payInput(type, value, label) {
	const input = document.createElement("input");
	input.type = type;
	input.value = value || "";
	input.placeholder = label;
	input.setAttribute("aria-label", label);
	input.style.minWidth = "8rem";
	return input;
}

function paySelect(options, value) {
	const select = document.createElement("select");
	options.forEach((option) => select.appendChild(new Option(option || __("Split mode"), option)));
	select.value = value || options[0] || "";
	return select;
}

function readPay(frm) {
	return {
		received: frm.doc.custom_amount_received || "",
		mode: frm.doc.custom_payment_mode || "Cash",
		full: cint(frm.doc.custom_mark_fully_paid) === 1,
		split: frm.doc.custom_split_amount || "",
		splitMode: frm.doc.custom_split_mode || "",
	};
}

function writePay(frm, state) {
	const values = {
		custom_amount_received: state.full ? flt(frm.doc.grand_total) : flt(state.received),
		custom_payment_mode: state.mode || "Cash",
		custom_mark_fully_paid: state.full ? 1 : 0,
		custom_split_amount: state.full ? 0 : flt(state.split),
		custom_split_mode: state.splitMode || "",
	};
	Object.keys(values).forEach((field) => {
		if (frm.fields_dict && frm.fields_dict[field]) frm.set_value(field, values[field]);
		else frm.doc[field] = values[field];
	});
}

function shareInvoice(frm) {
	const total = format_currency(frm.doc.grand_total || 0);
	const text = [frm.doc.customer_name || frm.doc.customer || "", frm.doc.name || "", total].filter(Boolean).join(" · ");
	const link = window.location.origin + "/app/sales-invoice/" + encodeURIComponent(frm.doc.name || "");
	const message = text + "\n" + link;
	const mobile = frm.doc.contact_mobile || frm.doc.mobile_no || "";
	const digits = String(mobile).replace(/\D/g, "");
	const number = digits.length === 10 ? "91" + digits : digits;
	if (number.length >= 11) window.open("https://wa.me/" + number + "?text=" + encodeURIComponent(message), "_blank");
	else window.open("https://wa.me/?text=" + encodeURIComponent(message), "_blank");
}

function fieldHost(frm, fieldname) {
	const field = frm.fields_dict && frm.fields_dict[fieldname];
	if (!field || !field.$wrapper) return null;
	return field.$wrapper.get ? field.$wrapper.get(0) : field.$wrapper;
}

frappe.ui.form.on("Sales Invoice", {
	refresh: mountInlinePayment,
	grand_total: mountInlinePayment,
});
