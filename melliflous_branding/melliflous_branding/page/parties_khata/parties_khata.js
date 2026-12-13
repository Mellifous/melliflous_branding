frappe.pages["parties-khata"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Parties & Khata"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-split";
	page.main.append(root);
	const options = frappe.route_options || {};
	frappe.route_options = null;
	const state = {
		bucket: "all",
		search: "",
		party_type: options.party_type || "",
		party: options.party || "",
		tab: "timeline",
		list: null,
		detail: null,
	};
	const style = document.createElement("style");
	style.textContent = ".mx-split{display:grid;grid-template-columns:320px 1fr;gap:12px;min-height:70vh}@media (max-width:800px){.mx-split{grid-template-columns:1fr}}.mx-pane{border:1px solid #ead9c8;border-radius:16px;background:#fffaf3;padding:8px;overflow:auto}.mx-party,.mx-btn{min-height:44px;width:100%;text-align:left;border:0;border-bottom:1px solid #ead9c8;background:transparent;padding:8px}.mx-party.is-on{background:#fff}.mx-in{color:#15803d}.mx-out{color:#b91c1c}.mx-row{display:flex;flex-wrap:wrap;gap:8px}.mx-tabs button{min-height:44px}";
	document.head.appendChild(style);
	page.set_primary_action(__("+ New Party"), () => frappe.new_doc(state.party_type === "Supplier" ? "Supplier" : "Customer"), "add");

	function company() {
		return options.company || frappe.defaults.get_user_default("company") || "";
	}
	function loadList() {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.parties",
			args: { company: company(), bucket: state.bucket, search: state.search, party_type: state.party_type },
			callback(response) {
				state.list = (response && response.message) || {};
				if (!state.party && state.list.rows && state.list.rows[0]) {
					state.party = state.list.rows[0].name;
					state.party_type = state.list.rows[0].party_type;
				}
				draw();
				if (state.party) loadDetail();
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
		[["all", __("All")], ["collect", __("To Collect")], ["pay", __("To Pay")]].forEach((pair) => {
			const button = el("button", "mx-btn", pair[1] + (state.list ? " " + format_currency(pair[0] === "collect" ? state.list.to_collect : pair[0] === "pay" ? state.list.to_pay : 0) : ""));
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
		if (data.whatsapp) actions.appendChild(action(__("WhatsApp Reminder"), () => window.open(data.whatsapp, "_blank")));
		if (data.party_type === "Customer") actions.appendChild(action(__("Distributor 360"), () => frappe.set_route("distributor-360", data.party)));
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
		else (data.timeline || []).forEach((row) => pane.appendChild(linkRow(row.date + " · " + row.label + " " + format_currency(row.amount) + " · " + format_currency(row.balance), row.doctype, row.name)));
		return pane;
	}
	function askPayment(data, direction) {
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
		button.addEventListener("click", () => doctype && name && frappe.set_route("Form", doctype, name));
		return button;
	}
	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text != null) node.textContent = text;
		return node;
	}
	loadList();
};
