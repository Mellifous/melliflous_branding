// Inline payment, Save & New, and WhatsApp on the standard Sales Invoice.
// Loaded only with this form. Below-cost, HSN, and invoice numbers stay in their own files.
// Draft bills still save the amount onto the invoice. A submitted bill with a
// balance keeps the same card editable and files a Payment Entry on Save Payment.
const INLINE_SETTLE = "melliflous_branding.inline_payment_records.settle_invoice";
const INLINE_RECORD = "melliflous_branding.inline_payment_records.record_invoice_payment";
const INLINE_RECEIPTS = "melliflous_branding.inline_payment_records.invoice_receipts";
const FAST_STYLE_ID = "melliflous-fast-bill-style";

function mountInlinePayment(frm) {
	if (!frm.fields_dict || !frm.doc || frm.doc.is_return) return;
	if (cint(frm.doc.docstatus) === 2) return;
	applyFastChrome(frm);
	const host = fieldHost(frm, "items") || fieldHost(frm, "grand_total") || (frm.layout && frm.layout.wrapper && frm.layout.wrapper.get(0));
	if (!host) return;
	let panel = host.parentElement && host.parentElement.querySelector(".melliflous-pay");
	if (!panel) {
		panel = document.createElement("section");
		panel.className = "melliflous-pay";
		panel.style.cssText = "margin:12px 0;padding:12px;border:1px solid #ead9c8;border-radius:16px;background:#fffaf3;display:grid;gap:8px;position:relative;z-index:1";
		if (host.parentElement) host.parentElement.insertBefore(panel, host.nextSibling);
		else host.appendChild(panel);
	}
	const submitted = cint(frm.doc.docstatus) === 1;
	const due = flt(frm.doc.outstanding_amount);
	if (submitted && due <= 1) {
		paintFullyPaid(panel, frm);
		mountFastButtons(frm);
		return;
	}
	const state = submitted ? { received: "", mode: "Cash", full: false, split: "", splitMode: "" } : readPay(frm);
	panel.innerHTML = "";
	panel.appendChild(payTitle(__("Amount received")));
	if (submitted) panel.appendChild(payTitle(__("Record Payment")));
	panel.appendChild(fullFormToggle());
	const row = document.createElement("div");
	row.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end";
	const amount = payInput("number", state.received, __("Amount Received"));
	const mode = paySelect(["Cash", "UPI", "Bank"], state.mode);
	const splitAmount = payInput("number", state.split, __("Split Payment"));
	const splitMode = paySelect(["", "Cash", "UPI", "Bank"], state.splitMode);
	const full = document.createElement("button");
	full.type = "button";
	full.textContent = __("Mark as Fully Paid");
	full.style.minHeight = "44px";
	full.setAttribute("aria-pressed", state.full ? "true" : "false");
	paintFull(full, state.full);
	[labeled(__("Amount Received"), amount), labeled(__("Payment Mode"), mode), labeled(__("Split Payment"), splitAmount), labeled(__("Split mode"), splitMode)].forEach((node) => {
		const control = node.querySelector("input, select");
		control.style.minHeight = "44px";
		control.disabled = false;
		row.appendChild(node);
	});
	full.disabled = false;
	row.appendChild(full);
	panel.appendChild(row);
	const balance = document.createElement("div");
	balance.style.fontVariantNumeric = "tabular-nums";
	panel.appendChild(balance);
	const hint = document.createElement("p");
	hint.style.cssText = "margin:0;color:#b45309;min-height:1.2em";
	panel.appendChild(hint);
	let save = null;
	if (submitted) {
		save = document.createElement("button");
		save.type = "button";
		save.textContent = __("Save Payment");
		save.style.cssText = "min-height:48px;border:0;border-radius:12px;background:#c8102e;color:#fff;font-weight:800;padding:8px 16px";
		panel.appendChild(save);
	}
	function dueNow() {
		if (submitted) return Math.max(0, flt(frm.doc.outstanding_amount));
		return flt(frm.doc.rounded_total) > 0 ? flt(frm.doc.rounded_total) : flt(frm.doc.grand_total);
	}
	function paint() {
		const cap = dueNow();
		const received = state.full ? cap : flt(amount.value);
		const extra = state.full ? 0 : flt(splitAmount.value);
		const asked = Math.max(0, received) + Math.max(0, extra);
		const over = asked - cap > 0.009;
		balance.textContent = __("Balance Due") + " " + format_currency(Math.max(0, cap - Math.min(cap, asked)));
		paintFull(full, state.full);
		if (save) save.disabled = over || asked <= 0;
		if (over) hint.textContent = __("That is more than the balance due.");
	}
	function remember() {
		state.received = amount.value;
		state.mode = mode.value;
		state.split = splitAmount.value;
		state.splitMode = splitMode.value;
		if (!submitted) writePay(frm, state);
		paint();
	}
	mode.addEventListener("change", remember);
	splitAmount.addEventListener("input", remember);
	splitMode.addEventListener("change", remember);
	function zeroHint() {
		const grand = dueNow();
		if (grand > 0) {
			hint.textContent = "";
			return;
		}
		hint.textContent = __("Grand Total is ₹0. Enter the items before recording a payment.");
	}
	amount.addEventListener("input", () => {
		zeroHint();
		remember();
	});
	full.addEventListener("click", () => {
		zeroHint();
		state.full = !state.full;
		paintFull(full, state.full);
		if (state.full) amount.value = dueNow();
		remember();
	});
	if (save) {
		save.addEventListener("click", () => {
			remember();
			if (save.disabled) return;
			frappe.call({
				method: INLINE_RECORD,
				args: {
					name: frm.doc.name,
					amount: state.full ? dueNow() : amount.value,
					mode: mode.value,
					fully_paid: state.full ? 1 : 0,
					split_amount: state.full ? 0 : splitAmount.value,
					split_mode: splitMode.value,
				},
				callback(response) {
					const body = (response && response.message) || {};
					const left = body.balance != null ? format_currency(body.balance) : "";
					frappe.show_alert({ message: __("Payment saved") + (left ? " · " + __("Balance Due") + " " + left : ""), indicator: "green" });
					if (frm.reload_doc) frm.reload_doc();
				},
			});
		});
	}
	paint();
	mountFastButtons(frm, () => remember());
	if (submitted && !frm._melliflous_settled) {
		frm._melliflous_settled = true;
		frappe.call({ method: INLINE_SETTLE, args: { name: frm.doc.name } });
	}
}

function mountFastButtons(frm, remember) {
	if (frm._melliflous_fast_buttons || !frm.page) return;
	frm._melliflous_fast_buttons = true;
	frm.add_custom_button(__("Save & New"), () => {
		if (remember) remember();
		frm.save("Save", () => frappe.new_doc("Sales Invoice", { company: frm.doc.company }));
	});
	frm.add_custom_button(__("Save & Submit"), () => {
		if (remember) remember();
		const total = frm.doc.rounded_total || frm.doc.grand_total || 0;
		const mode = frm.doc.custom_payment_mode || __("Credit");
		frappe.confirm(__("Save and submit? Total {0}. Mode {1}.", [format_currency(total), mode]), () => {
			frm.save("Submit");
		});
	});
	if (cint(frm.doc.docstatus) === 1) {
		frm.add_custom_button(__("Cancel or edit"), () => {
			frappe.call({
				method: "melliflous_branding.hisab_simple_records.guided_cancel",
				args: { invoice: frm.doc.name },
				callback(response) {
					const plan = (response && response.message) || {};
					frappe.msgprint(plan.message || __("Nothing to cancel."));
				},
			});
		});
	}
	frm.add_custom_button(__("WhatsApp"), () => shareInvoice(frm));
	if (frm.doc && frm.doc.customer && window.melliflousAllocatePayment) {
		frm.add_custom_button(__("Allocate to invoices"), () => {
			window.melliflousAllocatePayment({
				direction: "in",
				party_type: "Customer",
				party: frm.doc.customer,
				company: frm.doc.company,
				amount: frm.doc.outstanding_amount,
			});
		});
	}
	const wrapper = frm.page.wrapper && frm.page.wrapper.get ? frm.page.wrapper.get(0) : frm.page.wrapper;
	if (wrapper && !wrapper._melliflous_fast_keys) {
		wrapper._melliflous_fast_keys = true;
		wrapper.addEventListener("keydown", (event) => {
			const save = (event.ctrlKey || event.metaKey) && event.key === "Enter";
			const alt = event.altKey && (event.key === "s" || event.key === "S");
			if (!save && !alt) return;
			if (cint(frm.doc.docstatus) !== 0) return;
			event.preventDefault();
			if (remember) remember();
			frm.save();
		});
	}
}

function paintFullyPaid(panel, frm) {
	panel.innerHTML = "";
	panel.appendChild(payTitle(__("Amount received")));
	const badge = document.createElement("strong");
	badge.textContent = __("Fully Paid");
	badge.style.cssText = "display:inline-flex;align-items:center;min-height:32px;padding:4px 10px;border-radius:999px;background:#dcfce7;color:#15803d";
	panel.appendChild(badge);
	panel.appendChild(fullFormToggle());
	const list = document.createElement("div");
	list.style.cssText = "display:grid;gap:4px";
	panel.appendChild(list);
	if (!window.frappe || !frappe.call) return;
	frappe.call({
		method: INLINE_RECEIPTS,
		args: { name: frm.doc.name },
		callback(response) {
			const rows = ((response && response.message) || {}).receipts || [];
			list.textContent = "";
			if (!rows.length) {
				list.textContent = __("No payment rows yet.");
				return;
			}
			rows.forEach((row) => {
				const line = document.createElement("div");
				line.textContent = [row.date, row.mode, row.name, format_currency(row.amount || 0)].filter(Boolean).join(" · ");
				list.appendChild(line);
			});
		},
	});
}

function fullFormToggle() {
	const button = document.createElement("button");
	button.type = "button";
	button.className = "melliflous-full-form-toggle";
	button.style.cssText = "justify-self:start;min-height:36px;border:0;background:transparent;color:#78716c;font-weight:700;text-decoration:underline;padding:0";
	function paint() {
		const open = document.body.classList.contains("melliflous-full-form");
		button.textContent = open ? __("Fast Billing") : __("Open classic ERPNext form");
		button.title = open ? __("Fast Billing") : __("Full form");
	}
	button.addEventListener("click", () => {
		const open = !document.body.classList.contains("melliflous-full-form");
		document.body.classList.toggle("melliflous-full-form", open);
		try {
			sessionStorage.setItem("melliflous-full-form", open ? "1" : "0");
		} catch (error) {}
		paint();
	});
	paint();
	return button;
}

function applyFastChrome(frm) {
	if (!document.getElementById(FAST_STYLE_ID)) {
		const style = document.createElement("style");
		style.id = FAST_STYLE_ID;
		style.textContent = [
			"body.melliflous-fast-bill .page-head{position:relative !important;top:auto !important;z-index:3}",
			"body.melliflous-fast-bill .form-grid,body.melliflous-fast-bill .form-grid .grid-heading-row,body.melliflous-fast-bill .form-grid .grid-row{position:relative;z-index:1}",
			"body.melliflous-fast-bill:not(.melliflous-full-form) .form-dashboard,body.melliflous-fast-bill:not(.melliflous-full-form) .form-dashboard-section,body.melliflous-fast-bill:not(.melliflous-full-form) .form-footer{display:none !important}",
			"body.melliflous-fast-bill:not(.melliflous-full-form) .form-tabs > .nav-item:not(:first-child),body.melliflous-fast-bill:not(.melliflous-full-form) .form-tab-list > .nav-item:not(:first-child){display:none !important}",
		].join("");
		document.head.appendChild(style);
	}
	document.body.classList.add("melliflous-fast-bill");
	showBatchColumn(frm);
	let open = false;
	try {
		open = sessionStorage.getItem("melliflous-full-form") === "1" && !(frappe.route_options && frappe.route_options.melliflous_fast);
	} catch (error) {
		open = false;
	}
	document.body.classList.toggle("melliflous-full-form", open);
	if (window.frappe && frappe.router && frappe.router.on && !window._melliflousFastRoute) {
		window._melliflousFastRoute = true;
		frappe.router.on("change", () => {
			const route = (frappe.get_route && frappe.get_route()) || [];
			const onInvoice = route[0] === "Form" && route[1] === "Sales Invoice";
			document.body.classList.toggle("melliflous-fast-bill", onInvoice);
			if (!onInvoice) document.body.classList.remove("melliflous-full-form");
		});
	}
}

function foldBatch(value) {
	return String(value || "")
		.replace(/\s+/g, " ")
		.trim()
		.toLowerCase();
}

function shortBatch(value, item) {
	const text = String(value || "").replace(/\s+/g, " ").trim();
	if (!text) return "";
	const matched = text.match(/^([A-Za-z0-9][A-Za-z0-9/._]*?)\s*-\s*(.+)$/);
	if (!matched) return text;
	const code = matched[1];
	const rest = matched[2].trim();
	if (!code || !rest || !/[A-Za-z]/.test(rest)) return text;
	const names = {};
	["item_name", "item_code", "description"].forEach((key) => {
		const folded = foldBatch(item && item[key]);
		if (folded) names[folded] = true;
	});
	const matchesItem = !!names[foldBatch(rest)];
	const looksLikeName = /[A-Za-z]/.test(rest) && /\s/.test(rest);
	const startsWithLetter = /^[A-Za-z]/.test(rest);
	if (matchesItem || looksLikeName || startsWithLetter) return code;
	return text;
}

function shortBatchList(value, item) {
	const seen = [];
	String(value || "")
		.split(",")
		.forEach((part) => {
			const code = shortBatch(part, item);
			if (code && seen.indexOf(code) === -1) seen.push(code);
		});
	return seen.join(", ");
}

function installBatchFormatter() {
	if (!window.frappe || !frappe.form) return;
	if (!frappe.form.link_formatters) frappe.form.link_formatters = {};
	if (frappe.form.link_formatters.Batch && frappe.form.link_formatters.Batch._hisabShort) return;
	function format(value, doc) {
		return shortBatchList(value, doc) || value || "";
	}
	format._hisabShort = true;
	frappe.form.link_formatters.Batch = format;
}

function paintBatchLabels(frm) {
	const grid = frm.fields_dict && frm.fields_dict.items && frm.fields_dict.items.grid;
	const jq = window.jQuery;
	if (!grid || !grid.wrapper || !jq || !grid.wrapper.find) return;
	const rows = (frm.doc && frm.doc.items) || [];
	grid.wrapper.find(".grid-row").each(function () {
		const idx = parseInt(this.getAttribute("data-idx"), 10);
		const docname = this.getAttribute("data-name");
		const doc = rows.filter((row) => row.name === docname)[0] || (idx ? rows[idx - 1] : null);
		if (!doc) return;
		["batch_no", "custom_batch_no"].forEach((fieldname) => {
			const raw = doc[fieldname];
			if (!raw) return;
			const short = shortBatchList(raw, doc);
			if (!short || short === String(raw)) return;
			jq(this)
				.find('[data-fieldname="' + fieldname + '"] .static-area, [data-fieldname="' + fieldname + '"] .link-content')
				.each(function () {
					this.title = String(raw);
					this.textContent = short;
				});
		});
	});
}

function showBatchColumn(frm) {
	const field = frm.get_field && frm.get_field("items");
	const grid = field && field.grid;
	if (!grid) return;
	installBatchFormatter();
	["batch_no", "custom_batch_no"].forEach((fieldname) => {
		const df = (grid.docfields || []).find((row) => row.fieldname === fieldname);
		if (!df) return;
		df.in_list_view = 1;
		df.reqd = 0;
		df.hidden = 0;
		df.read_only = 0;
		if (fieldname === "custom_batch_no") df.label = __("Batch No");
	});
	if (!grid._hisabShortBatch && typeof grid.refresh === "function") {
		grid._hisabShortBatch = true;
		const original = grid.refresh;
		grid.refresh = function () {
			const result = original.apply(this, arguments);
			paintBatchLabels(frm);
			return result;
		};
	}
	if (frm._hisab_batch_cols) {
		paintBatchLabels(frm);
		return;
	}
	frm._hisab_batch_cols = true;
	grid.visible_columns = null;
	if (typeof grid.refresh === "function") grid.refresh();
}

installBatchFormatter();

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

function paintFull(button, on) {
	button.style.fontWeight = on ? "800" : "600";
	button.style.background = on ? "#15803d" : "#fff";
	button.style.color = on ? "#fff" : "#1c1917";
	button.style.border = on ? "1px solid #15803d" : "1px solid #ead9c8";
	button.style.borderRadius = "12px";
	button.setAttribute("aria-pressed", on ? "true" : "false");
}

function labeled(text, control) {
	const wrap = document.createElement("label");
	wrap.style.cssText = "display:flex;flex-direction:column;gap:4px;font-size:12px;font-weight:700";
	const caption = document.createElement("span");
	caption.textContent = text;
	wrap.appendChild(caption);
	wrap.appendChild(control);
	return wrap;
}

function writePay(frm, state) {
	const grand = flt(frm.doc.rounded_total) > 0 ? flt(frm.doc.rounded_total) : flt(frm.doc.grand_total);
	const values = {
		custom_amount_received: state.full ? grand : flt(state.received),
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
