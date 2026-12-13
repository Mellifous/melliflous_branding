frappe.pages["command-home"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Command Home"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-home";
	page.main.append(root);
	page.set_primary_action(__("+ Create Sales Invoice"), () => frappe.new_doc("Sales Invoice"), "add");
	const style = document.createElement("style");
	style.textContent = MX_CSS;
	document.head.appendChild(style);
	const state = { hidden: false, series: "both", data: null };
	try {
		state.hidden = sessionStorage.getItem("melliflous-hide-money") === "1";
	} catch (error) {
		state.hidden = false;
	}

	function company() {
		const boot = (frappe.boot && frappe.boot.melliflous_branding) || {};
		return frappe.defaults.get_user_default("company") || boot.company || "";
	}
	function division() {
		return frappe.defaults.get_user_default("division") || "";
	}
	function load() {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.load_command_home",
			args: { company: company(), division: division() },
			callback(response) {
				state.data = (response && response.message) || {};
				draw();
			},
		});
	}
	function money(value) {
		if (state.hidden) return "₹ ••••";
		return format_currency(value || 0);
	}
	function draw() {
		const data = state.data || {};
		const kpis = data.kpis || {};
		root.innerHTML = "";
		root.appendChild(actions());
		root.appendChild(kpisRow(kpis));
		root.appendChild(chart(data.chart || {}));
		root.appendChild(table(data.transactions || []));
	}
	function actions() {
		const row = el("div", "mx-actions");
		[
			[__("+ Payment In"), () => frappe.set_route("cash-bank")],
			[__("+ Payment Out"), () => frappe.set_route("cash-bank")],
			[__("+ Quotation"), () => frappe.new_doc("Quotation")],
			[__("Scan Bill"), () => frappe.set_route("bill-scanner")],
			[__("Parties"), () => frappe.set_route("parties-khata")],
			[__("Distributor 360"), () => frappe.set_route("distributor-360")],
			[__("Vans 360"), () => frappe.set_route("vans-360")],
			[__("Reports"), () => frappe.set_route("smart-reports")],
			[__("All apps"), () => {
				try { sessionStorage.setItem("melliflous-home", "apps"); } catch (error) {}
				frappe.set_route("");
			}],
		].forEach((pair) => {
			const button = el("button", "mx-btn", pair[0]);
			button.type = "button";
			button.addEventListener("click", pair[1]);
			row.appendChild(button);
		});
		return row;
	}
	function kpisRow(kpis) {
		const wrap = el("div", "mx-kpis");
		const eye = el("button", "mx-btn", state.hidden ? __("Show") : __("Hide"));
		eye.type = "button";
		eye.setAttribute("aria-label", __("Hide amounts"));
		eye.addEventListener("click", () => {
			state.hidden = !state.hidden;
			try { sessionStorage.setItem("melliflous-hide-money", state.hidden ? "1" : "0"); } catch (error) {}
			draw();
		});
		wrap.appendChild(card(__("To Collect"), money(kpis.to_collect), "is-in"));
		wrap.appendChild(card(__("To Pay"), money(kpis.to_pay), "is-out"));
		wrap.appendChild(card(__("Cash + Bank"), money(kpis.cash_bank), "", "cash-bank"));
		wrap.appendChild(card(__("Stock"), money(kpis.stock_value), ""));
		wrap.appendChild(card(__("Low stock"), String(kpis.low_stock || 0), ""));
		wrap.appendChild(card(__("Expiring 60 days"), String(kpis.expiring || 0), ""));
		wrap.appendChild(card(__("Van cash in hand"), money(kpis.van_cash), ""));
		wrap.appendChild(eye);
		return wrap;
	}
	function chart(payload) {
		const box = el("section", "mx-card");
		const head = el("div", "mx-row");
		head.appendChild(el("h2", "", __("7-day sales")));
		["primary", "secondary", "both"].forEach((name) => {
			const button = el("button", "mx-btn" + (state.series === name ? " is-on" : ""), __(name === "both" ? "Both" : name === "primary" ? "Primary" : "Secondary"));
			button.type = "button";
			button.addEventListener("click", () => {
				state.series = name;
				draw();
			});
			head.appendChild(button);
		});
		box.appendChild(head);
		const max = Math.max(1, ...(payload.points || []).map((point) => Math.max(point.primary || 0, point.secondary || 0)));
		(payload.points || []).forEach((point) => {
			const line = el("div", "mx-bar");
			line.appendChild(el("span", "", (point.date || "").slice(5)));
			if (state.series !== "secondary") line.appendChild(bar(point.primary, max, "is-in", money(point.primary)));
			if (state.series !== "primary") line.appendChild(bar(point.secondary, max, "is-van", money(point.secondary)));
			box.appendChild(line);
		});
		box.appendChild(el("p", "mx-note", __("Primary {0} · Secondary {1}. Secondary is van daily sales and is not added into primary.", [money(payload.primary_total), money(payload.secondary_total)])));
		return box;
	}
	function table(rows) {
		const box = el("section", "mx-card");
		box.appendChild(el("h2", "", __("Latest transactions")));
		const grid = el("table", "mx-table");
		const head = document.createElement("tr");
		[__("Date"), __("Type"), __("No"), __("Party"), __("Amount"), __("Status")].forEach((label) => head.appendChild(el("th", "", label)));
		grid.appendChild(head);
		rows.forEach((row) => {
			const line = document.createElement("tr");
			line.style.cursor = "pointer";
			line.addEventListener("click", () => frappe.set_route("Form", row.doctype, row.name));
			[row.date, row.doctype, row.name, row.party, money(row.amount), row.status].forEach((value) => line.appendChild(el("td", "", value || "")));
			grid.appendChild(line);
		});
		box.appendChild(grid);
		return box;
	}
	function card(label, value, tone, route) {
		const node = el("button", "mx-kpi " + tone, "");
		node.type = "button";
		node.appendChild(el("span", "mx-label", label));
		node.appendChild(el("strong", "", value));
		if (route) node.addEventListener("click", () => frappe.set_route(route));
		return node;
	}
	function bar(value, max, tone, title) {
		const node = el("span", "mx-fill " + tone);
		node.style.width = Math.max(4, (Number(value) / max) * 100) + "%";
		node.title = title;
		return node;
	}
	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text != null) node.textContent = text;
		return node;
	}
	load();
};

const MX_CSS = [
	".mx-home{display:flex;flex-direction:column;gap:12px;padding-bottom:72px}",
	".mx-actions,.mx-kpis,.mx-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
	".mx-btn,.mx-kpi{min-height:44px;border:1px solid #ead9c8;border-radius:12px;background:#fff;padding:8px 12px}",
	".mx-btn.is-on{background:#1c1917;color:#fff}",
	".mx-kpi{display:flex;flex-direction:column;align-items:flex-start;min-width:9rem;font-variant-numeric:tabular-nums}",
	".mx-kpi.is-in strong{color:#15803d}.mx-kpi.is-out strong{color:#b91c1c}",
	".mx-card{border:1px solid #ead9c8;border-radius:16px;padding:12px;background:#fffaf3}",
	".mx-bar{display:flex;gap:8px;align-items:center;min-height:28px}",
	".mx-fill{display:inline-block;height:10px;border-radius:99px;background:#4f46e5}",
	".mx-fill.is-in{background:#15803d}.mx-fill.is-van{background:#0f766e}",
	".mx-table{width:100%;border-collapse:collapse}",
	".mx-table td,.mx-table th{text-align:left;padding:8px;border-bottom:1px solid #ead9c8;font-variant-numeric:tabular-nums}",
	".mx-note{color:#57534e}",
	"@media (max-width:720px){.mx-table{display:block;overflow:auto}}",
].join("");
