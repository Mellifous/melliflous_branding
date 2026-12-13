frappe.pages["command-home"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Command Home"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-home";
	page.main.append(root);
	const style = document.createElement("style");
	style.textContent = MX_CSS;
	document.head.appendChild(style);
	const state = { hidden: false, salesHidden: false, series: "both", period: "7", data: null };
	try {
		state.hidden = sessionStorage.getItem("melliflous-hide-money") === "1";
		state.salesHidden = window.localStorage.getItem("melliflous-hide-sales") === "1";
	} catch (error) {
		state.hidden = false;
	}
	const KPI_ROUTES = {
		to_collect: "/desk/parties-khata?tab=collect",
		to_pay: "/desk/parties-khata?tab=pay",
		cash_bank: "/desk/cash-bank",
		van_cash: "/desk/cash-bank",
		stock: "/desk/smart-reports?tab=stock",
		low: "/desk/smart-reports?tab=stock&filter=low",
		expiring: "/desk/smart-reports?tab=stock&filter=expiring",
	};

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
			args: { company: company(), division: division(), period: state.period, days: state.period },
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
	function go(path) {
		const route = String(path || "");
		const tab = (route.split("tab=")[1] || "").split("&")[0];
		const filter = (route.split("filter=")[1] || "").split("&")[0];
		if (route.indexOf("parties-khata") !== -1) {
			frappe.route_options = tab ? { tab: tab } : null;
			frappe.set_route("parties-khata");
			return;
		}
		if (route.indexOf("smart-reports") !== -1) {
			frappe.route_options = { tab: "stock", filter: filter || "" };
			frappe.set_route("smart-reports");
			return;
		}
		if (route.indexOf("cash-bank") !== -1) {
			frappe.set_route("cash-bank");
		}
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
		const wrap = el("div", "mx-groups");
		const groups = [
			[__("Selling"), [
				[__("+ Sales Invoice"), () => frappe.new_doc("Sales Invoice")],
				[__("New Quotation"), () => frappe.new_doc("Quotation")],
				[__("New Sales Order"), () => frappe.new_doc("Sales Order")],
				[__("Distributor 360"), () => frappe.set_route("distributor-360")],
				[__("Vans 360"), () => frappe.set_route("vans-360")],
			]],
			[__("Purchase"), [
				[__("+ Purchase Invoice"), () => frappe.new_doc("Purchase Invoice")],
				[__("New Purchase Order"), () => frappe.new_doc("Purchase Order")],
				[__("Purchase Receipt"), () => frappe.new_doc("Purchase Receipt")],
				[__("AI Bill Scanner"), () => frappe.set_route("bill-scanner")],
			]],
			[__("Accounts"), [
				[__("Parties & Khata"), () => frappe.set_route("parties-khata")],
				[__("Cash & Bank"), () => frappe.set_route("cash-bank")],
				[__("Smart Reports"), () => frappe.set_route("smart-reports")],
				[__("Receive Payment"), () => go(KPI_ROUTES.to_collect)],
				[__("Make Payment"), () => go(KPI_ROUTES.to_pay)],
			]],
		];
		groups.forEach((group) => {
			const row = el("div", "mx-actions");
			row.appendChild(el("span", "mx-group", group[0]));
			group[1].forEach((pair) => {
				const button = el("button", "mx-btn", pair[0]);
				button.type = "button";
				button.addEventListener("click", pair[1]);
				row.appendChild(button);
			});
			wrap.appendChild(row);
		});
		return wrap;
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
		wrap.appendChild(kpi(__("To Collect"), money(kpis.to_collect), "is-in", KPI_ROUTES.to_collect));
		wrap.appendChild(kpi(__("To Pay"), money(kpis.to_pay), "is-out", KPI_ROUTES.to_pay));
		wrap.appendChild(kpi(__("Cash + Bank"), money(kpis.cash_bank), "", KPI_ROUTES.cash_bank));
		wrap.appendChild(kpi(__("Stock Value"), money(kpis.stock_value), "", KPI_ROUTES.stock));
		wrap.appendChild(kpi(__("Low Stock"), String(kpis.low_stock || 0), "", KPI_ROUTES.low));
		wrap.appendChild(kpi(__("Expiring in 60d"), String(kpis.expiring || 0), "", KPI_ROUTES.expiring));
		const van = kpi(__("Van Cash"), money(kpis.van_cash), "", KPI_ROUTES.van_cash);
		van.appendChild(el("span", "mx-sub", __("This month") + " · " + __("All-time net") + " " + money(kpis.van_cash_all_time)));
		wrap.appendChild(van);
		wrap.appendChild(eye);
		return wrap;
	}
	function chart(payload) {
		const box = el("section", "mx-card");
		const head = el("div", "mx-row");
		head.appendChild(el("h2", "", __("Sales")));
		[["7", __("7 Days")], ["30", __("30 Days")], ["this_month", __("This Month")], ["90", __("90 Days")]].forEach((pair) => {
			const button = el("button", "mx-btn" + (state.period === pair[0] ? " is-on" : ""), pair[1]);
			button.type = "button";
			button.addEventListener("click", () => {
				state.period = pair[0];
				load();
			});
			head.appendChild(button);
		});
		["primary", "secondary", "both"].forEach((name) => {
			const button = el("button", "mx-btn" + (state.series === name ? " is-on" : ""), __(name === "both" ? "Both" : name === "primary" ? "Primary" : "Secondary"));
			button.type = "button";
			button.addEventListener("click", () => {
				state.series = name;
				draw();
			});
			head.appendChild(button);
		});
		const hide = el("button", "mx-btn" + (state.salesHidden ? " is-on" : ""), state.salesHidden ? __("Show Sales") : __("Hide Sales"));
		hide.type = "button";
		hide.addEventListener("click", () => {
			state.salesHidden = !state.salesHidden;
			try { window.localStorage.setItem("melliflous-hide-sales", state.salesHidden ? "1" : "0"); } catch (error) {}
			draw();
		});
		head.appendChild(hide);
		box.appendChild(head);
		if (state.salesHidden) {
			box.appendChild(el("p", "mx-note", __("Sales figures are hidden on this panel.")));
			return box;
		}
		const figures = el("div", "mx-figures");
		const delta = payload.delta_pct;
		const badge = delta == null ? "" : (delta > 0 ? "+" : "") + delta + "% " + __("vs previous");
		[
			[__("Total Sales"), money(payload.total)],
			[__("Primary"), money(payload.primary_total)],
			[__("Secondary"), money(payload.secondary_total)],
			[__("Invoice Count"), String(payload.invoice_count || 0)],
		].forEach((pair) => {
			const cell = el("div", "mx-figure");
			cell.appendChild(el("span", "mx-label", pair[0]));
			cell.appendChild(el("strong", "", pair[1]));
			figures.appendChild(cell);
		});
		if (badge) figures.appendChild(el("span", "mx-delta" + ((delta || 0) < 0 ? " is-out" : " is-in"), badge));
		box.appendChild(figures);
		if (payload.target) {
			const pct = Math.max(0, Math.min(100, Number(payload.target_pct) || 0));
			const track = el("div", "mx-target");
			const fill = el("span", "mx-target-fill");
			fill.style.width = pct + "%";
			track.appendChild(fill);
			box.appendChild(track);
			box.appendChild(el("p", "mx-note", __("{0}% of monthly target {1}", [String(payload.target_pct || 0), money(payload.target)])));
		}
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
	function kpi(label, value, tone, route) {
		const node = el("button", "mx-kpi " + tone, "");
		node.type = "button";
		node.appendChild(el("span", "mx-label", label));
		node.appendChild(el("strong", "", value));
		if (route) node.addEventListener("click", () => go(route));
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
	".mx-groups{display:flex;flex-direction:column;gap:8px}",
	".mx-actions,.mx-kpis,.mx-row,.mx-figures{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
	".mx-group{min-width:5.5rem;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#78716c}",
	".mx-btn,.mx-kpi{min-height:44px;border:1px solid #ead9c8;border-radius:12px;background:#fff;padding:8px 12px;cursor:pointer}",
	".mx-btn.is-on{background:#1c1917;color:#fff}",
	".mx-kpi{display:flex;flex-direction:column;align-items:flex-start;min-width:9rem;font-variant-numeric:tabular-nums}",
	".mx-kpi.is-in strong{color:#15803d}.mx-kpi.is-out strong{color:#b91c1c}",
	".mx-sub{font-size:12px;color:#78716c}",
	".mx-figure{display:flex;flex-direction:column;min-width:7rem;font-variant-numeric:tabular-nums}",
	".mx-delta{border-radius:99px;padding:4px 8px;font-size:12px;font-weight:700}",
	".mx-delta.is-in{background:#dcfce7;color:#15803d}.mx-delta.is-out{background:#fee2e2;color:#b91c1c}",
	".mx-target{height:8px;background:#f5f5f4;border-radius:99px;overflow:hidden}",
	".mx-target-fill{display:block;height:100%;background:#15803d}",
	".mx-card{border:1px solid #ead9c8;border-radius:16px;padding:12px;background:#fffaf3}",
	".mx-bar{display:flex;gap:8px;align-items:center;min-height:28px}",
	".mx-fill{display:inline-block;height:10px;border-radius:99px;background:#4f46e5}",
	".mx-fill.is-in{background:#15803d}.mx-fill.is-van{background:#0f766e}",
	".mx-table{width:100%;border-collapse:collapse}",
	".mx-table td,.mx-table th{text-align:left;padding:8px;border-bottom:1px solid #ead9c8;font-variant-numeric:tabular-nums}",
	".mx-table td.num,.mx-table th.num{text-align:right}",
	".mx-note{color:#57534e}",
	"@media (max-width:720px){.mx-table{display:block;overflow:auto}}",
].join("");
