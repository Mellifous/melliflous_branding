frappe.pages["parties-khata"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Parties & Khata"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-split";
	page.main.append(root);
	const options = frappe.route_options || {};
	frappe.route_options = null;
	const query = new URLSearchParams(window.location.search);
	const asked = String(options.tab || query.get("tab") || "").toLowerCase();
	const state = {
		bucket: asked === "collect" || asked === "pay" ? asked : "all",
		search: "",
		party_type: options.party_type || "",
		party: options.party || "",
		tab: "timeline",
		list: null,
		detail: null,
	};
	const style = document.createElement("style");
	style.textContent = ".mx-split{display:grid;grid-template-columns:320px 1fr;gap:12px;min-height:70vh}@media (max-width:800px){.mx-split{grid-template-columns:1fr}}.mx-pane{border:1px solid #ead9c8;border-radius:16px;background:#fffaf3;padding:8px;overflow:auto}.mx-party,.mx-btn{min-height:44px;width:100%;text-align:left;border:0;border-bottom:1px solid #ead9c8;background:transparent;padding:8px}.mx-party.is-on{background:#fff}.mx-in{color:var(--hisab-receivable,#15803d)}.mx-out{color:var(--hisab-payable,#b91c1c)}.mx-row{display:flex;flex-wrap:wrap;gap:8px}.mx-tabs button,.mx-row button{min-height:44px}.mx-khata{width:100%;border-collapse:collapse}.mx-khata th,.mx-khata td{padding:8px;border-bottom:1px solid #ead9c8;font-variant-numeric:tabular-nums;text-align:left}.mx-khata td.num,.mx-khata th.num{text-align:right}.mx-khata tr{cursor:pointer}";
	document.head.appendChild(style);
	page.set_primary_action(__("+ New Party"), () => frappe.new_doc(state.party_type === "Supplier" ? "Supplier" : "Customer"), "add");

	function distributorPageOpen() {
		if (!window.hisab || typeof hisab.page_open !== "function") return true;
		return hisab.page_open("distributor-360");
	}
	function company() {
		return options.company || frappe.defaults.get_user_default("company") || "";
	}
	function loadList() {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.parties",
			args: { company: company(), bucket: state.bucket, search: state.search, party_type: state.party_type },
			callback(response) {
				state.list = (response && response.message) || {};
				const rows = (state.list && state.list.rows) || [];
				if (state.party && !rows.some((item) => item.name === state.party)) state.party = "";
				draw();
			},
		});
	}
	function loadDetail() {
		const row = ((state.list && state.list.rows) || []).find((item) => item.name === state.party) || {};
		frappe.call({
			method: "melliflous_branding.desk_ux_records.party_detail",
			args: { party_type: row.party_type || state.party_type || "Customer", party: state.party, company: company() },
			callback(response) {
				state.detail = (response && response.message) || {};
				draw();
			},
		});
	}
	function draw() {
		root.innerHTML = "";
		root.appendChild(listPane());
		root.appendChild(detailPane());
	}
	function listPane() {
		const pane = el("div", "mx-pane");
		const filters = el("div", "mx-row");
		const list = state.list || {};
		const net = list.net != null ? list.net : (Number(list.to_collect) || 0) - (Number(list.to_pay) || 0);
		const pills = [
			["all", __("All") + (state.list ? " " + (list.count || (list.rows || []).length || 0) + " · " + format_currency(net) : "")],
			["collect", __("To Collect") + (state.list ? " " + format_currency(list.to_collect || 0) : "")],
			["pay", __("To Pay") + (state.list ? " " + format_currency(list.to_pay || 0) : "")],
		];
		pills.forEach((pair) => {
			const button = el("button", "mx-btn", pair[1]);
			button.type = "button";
			button.addEventListener("click", () => {
				state.bucket = pair[0];
				loadList();
			});
			filters.appendChild(button);
		});
		const search = document.createElement("input");
		search.placeholder = __("Search party");
		search.value = state.search;
		search.style.minHeight = "44px";
		search.addEventListener("input", () => {
			state.search = search.value;
			window.clearTimeout(search._timer);
			search._timer = window.setTimeout(loadList, 200);
		});
		pane.appendChild(filters);
		pane.appendChild(search);
		((state.list && state.list.rows) || []).forEach((row) => {
			const button = el("button", "mx-party" + (row.name === state.party ? " is-on" : ""), "");
			button.type = "button";
			button.appendChild(el("strong", "", row.party_name || row.name));
			button.appendChild(el("div", "", [row.group, row.mobile].filter(Boolean).join(" · ")));
			button.appendChild(el("div", row.tone === "collect" ? "mx-in" : row.tone === "pay" ? "mx-out" : "", format_currency(row.balance || 0)));
			button.addEventListener("click", () => {
				state.party = row.name;
				state.party_type = row.party_type;
				loadDetail();
			});
			pane.appendChild(button);
		});
		return pane;
	}
	function detailPane() {
		const pane = el("div", "mx-pane");
		const data = state.detail;
		if (!data || !data.party) {
			pane.appendChild(el("p", "", __("Select a party.")));
			return pane;
		}
		pane.appendChild(el("h2", "", data.party_name || data.party));
		pane.appendChild(el("p", data.tone === "collect" ? "mx-in" : "mx-out", [data.mobile, format_currency(data.balance || 0), __("Overdue") + " " + format_currency(data.overdue || 0)].filter(Boolean).join(" · ")));
		const actions = el("div", "mx-row");
		actions.appendChild(action(__("You Got ₹"), () => askPayment(data, "got")));
		actions.appendChild(action(__("You Gave ₹"), () => askPayment(data, "gave")));
		actions.appendChild(action(__("Create Invoice"), () => frappe.new_doc(data.party_type === "Supplier" ? "Purchase Invoice" : "Sales Invoice", data.party_type === "Supplier" ? { supplier: data.party } : { customer: data.party })));
		actions.appendChild(action(__("Print / PDF Statement"), () => printStatement(data)));
		actions.appendChild(action(__("CSV"), () => downloadCsv(data)));
		if (data.whatsapp) actions.appendChild(action(__("WhatsApp Reminder"), () => window.open(data.whatsapp, "_blank")));
		if (data.party_type === "Customer" && distributorPageOpen()) actions.appendChild(action(__("Distributor 360"), () => frappe.set_route("distributor-360", data.party)));
		pane.appendChild(actions);
		const tabs = el("div", "mx-tabs mx-row");
		[["timeline", __("Khata Timeline")], ["transactions", __("Transactions")], ["items", __("Item-Wise Report")], ["profile", __("Profile")]].forEach((pair) => {
			const button = el("button", "", pair[1]);
			button.type = "button";
			button.addEventListener("click", () => {
				state.tab = pair[0];
				draw();
			});
			tabs.appendChild(button);
		});
		pane.appendChild(tabs);
		if (state.tab === "transactions") (data.transactions || []).forEach((row) => pane.appendChild(linkRow(row.date + " · " + row.doctype + " · " + row.name, row.doctype, row.name)));
		else if (state.tab === "items") (data.items || []).forEach((row) => pane.appendChild(el("div", "mx-party", (row.item_name || row.item_code) + " · " + row.qty + " · " + format_currency(row.amount || 0))));
		else if (state.tab === "profile") pane.appendChild(el("p", "", [data.party_type, data.group, data.mobile].filter(Boolean).join(" · ")));
		else pane.appendChild(khataTable(data.timeline || []));
		return pane;
	}
	function khataTable(rows) {
		const table = document.createElement("table");
		table.className = "mx-khata";
		const head = document.createElement("tr");
		[__("Date"), __("Voucher"), __("Type"), __("You Gave (₹)"), __("You Got (₹)"), __("Balance (₹)")].forEach((label, index) => {
			const cell = document.createElement("th");
			if (index > 2) cell.className = "num";
			cell.textContent = label;
			head.appendChild(cell);
		});
		table.appendChild(head);
		rows.forEach((row) => {
			const line = document.createElement("tr");
			const gave = Number(row.effect) > 0 ? format_currency(row.amount || row.effect) : "";
			const got = Number(row.effect) < 0 ? format_currency(row.amount || Math.abs(row.effect)) : "";
			[row.date, row.name, row.label, gave, got, format_currency(row.balance || 0)].forEach((value, index) => {
				const cell = document.createElement("td");
				if (index > 2) cell.className = "num";
				cell.textContent = value || "";
				line.appendChild(cell);
			});
			line.addEventListener("click", () => {
				if (!row.doctype || !row.name) return;
				if (window.melliflousOpenDoc) window.melliflousOpenDoc(row.doctype, row.name);
				else frappe.set_route("Form", row.doctype, row.name);
			});
			table.appendChild(line);
		});
		return table;
	}
	function printStatement(data) {
		const rows = data.timeline || [];
		const opening = rows.length ? format_currency((Number(rows[0].balance) || 0) - (Number(rows[0].effect) || 0)) : format_currency(0);
		const closing = format_currency(data.balance || 0);
		const body = rows.map((row) => {
			const gave = Number(row.effect) > 0 ? format_currency(row.amount || row.effect) : "";
			const got = Number(row.effect) < 0 ? format_currency(row.amount || Math.abs(row.effect)) : "";
			return "<tr><td>" + esc(row.date) + "</td><td>" + esc(row.name) + "</td><td>" + esc(row.label) + "</td><td>" + esc(gave) + "</td><td>" + esc(got) + "</td><td>" + esc(format_currency(row.balance || 0)) + "</td></tr>";
		}).join("");
		const html = "<!DOCTYPE html><html><head><title>" + esc(data.party_name || data.party) + "</title><style>body{font-family:sans-serif}table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #ddd;padding:6px;text-align:left}td:nth-child(n+4),th:nth-child(n+4){text-align:right}</style></head><body><h1>" + esc(data.party_name || data.party) + "</h1><p>" + esc([data.party_type, data.mobile].filter(Boolean).join(" · ")) + "</p><p>" + esc(__("Opening")) + " " + esc(opening) + " · " + esc(__("Closing")) + " " + esc(closing) + "</p><table><thead><tr><th>Date</th><th>Voucher</th><th>Type</th><th>You Gave (₹)</th><th>You Got (₹)</th><th>Balance (₹)</th></tr></thead><tbody>" + body + "</tbody></table><script>window.print()<\/script></body></html>";
		const win = window.open("", "_blank");
		if (!win) return;
		win.document.write(html);
		win.document.close();
	}
	function downloadCsv(data) {
		const header = ["Date", "Voucher", "Type", "You Gave", "You Got", "Balance"];
		const lines = (data.timeline || []).map((row) => {
			const gave = Number(row.effect) > 0 ? row.amount || row.effect : "";
			const got = Number(row.effect) < 0 ? row.amount || Math.abs(row.effect) : "";
			return [row.date, row.name, row.label, gave, got, row.balance].map(csv).join(",");
		});
		const blob = new Blob([[header.join(",")].concat(lines).join("\n")], { type: "text/csv" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = (data.party || "khata") + ".csv";
		link.click();
	}
	function askPayment(data, direction) {
		if (window.melliflousAllocatePayment) {
			window.melliflousAllocatePayment({
				direction: direction === "gave" ? "out" : "in",
				party_type: data.party_type,
				party: data.party,
				company: company(),
				onSaved() {
					loadList();
				},
			});
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: direction === "got" ? __("You Got ₹") : __("You Gave ₹"),
			fields: [
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1 },
				{ fieldname: "mode", fieldtype: "Select", label: __("Mode"), options: (data.modes || ["Cash", "UPI", "Bank"]).join("\n"), default: "Cash" },
			],
			primary_action_label: __("Save"),
			primary_action(values) {
				dialog.hide();
				frappe.call({
					method: "melliflous_branding.desk_ux_records.party_payment",
					args: { party_type: data.party_type, party: data.party, company: company(), direction: direction, amount: values.amount, mode: values.mode },
					callback() {
						loadList();
					},
				});
			},
		});
		dialog.show();
	}
	function action(label, onClick) {
		const button = el("button", "mx-btn", label);
		button.type = "button";
		button.addEventListener("click", onClick);
		return button;
	}
	function linkRow(text, doctype, name) {
		const button = el("button", "mx-party", text);
		button.type = "button";
		button.addEventListener("click", () => {
			if (!doctype || !name) return;
			if (window.melliflousOpenDoc) window.melliflousOpenDoc(doctype, name);
			else frappe.set_route("Form", doctype, name);
		});
		return button;
	}
	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text != null) node.textContent = text;
		return node;
	}
	function esc(value) {
		return String(value == null ? "" : value).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
	}
	function csv(value) {
		const text = value == null ? "" : String(value);
		if (text.indexOf(",") === -1 && text.indexOf('"') === -1) return text;
		return '"' + text.replace(/"/g, '""') + '"';
	}
	loadList();
};
