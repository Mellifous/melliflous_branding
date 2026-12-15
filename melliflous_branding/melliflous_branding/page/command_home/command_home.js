frappe.pages["command-home"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Hisab 360"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-home";
	page.main.append(root);
	const style = document.createElement("style");
	style.textContent = MX_CSS;
	document.head.appendChild(style);
	const state = {
		hidden: false,
		salesHidden: false,
		series: "both",
		period: "7",
		moreOpen: false,
		data: null,
	};
	try {
		state.hidden = sessionStorage.getItem("melliflous-hide-money") === "1";
		state.salesHidden = window.localStorage.getItem("melliflous-hide-sales") === "1";
		state.moreOpen = !window.matchMedia("(max-width: 720px)").matches;
	} catch (error) {
		state.hidden = false;
		state.moreOpen = false;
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
		const key = ["home", company(), division(), state.period].join(":");
		const apply = (data) => {
			state.data = data || {};
			draw();
		};
		if (window.melliflousCachedPage) {
			window.melliflousCachedPage(
				key,
				"melliflous_branding.desk_ux_records.load_command_home",
				{ company: company(), division: division(), period: state.period, days: state.period },
				apply,
				60000,
				() => {
					if (!state.data) root.innerHTML = '<div class="hisab-skel"></div>';
				}
			);
			return;
		}
		frappe.call({
			method: "melliflous_branding.desk_ux_records.load_command_home",
			args: { company: company(), division: division(), period: state.period, days: state.period },
			callback(response) {
				apply((response && response.message) || {});
			},
		});
	}
	function money(value) {
		if (state.hidden) return "₹ ••••";
		return format_currency(value || 0);
	}
	function salesMoney(value) {
		if (state.hidden || state.salesHidden) return "₹ ••••";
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
		root.appendChild(topbar());
		root.appendChild(launchCards(kpis, data));
		root.appendChild(bigButtons());
		root.appendChild(moneyTiles(kpis, data));
		root.appendChild(stockTiles(kpis));
		root.appendChild(todayList(data.transactions || []));
		root.appendChild(vanStrip(kpis));
	}
	function canOpenCard(readDoc, createDoc, adminOnly) {
		if (adminOnly) {
			const roles = (frappe.user_roles) || [];
			return frappe.session.user === "Administrator" || roles.indexOf("System Manager") !== -1;
		}
		if (readDoc && frappe.model && frappe.model.can_read && !frappe.model.can_read(readDoc)) return false;
		if (createDoc && frappe.model && frappe.model.can_create && !frappe.model.can_create(createDoc)) return false;
		return true;
	}
	function launchCards(kpis, data) {
		const grid = el("div", "mx-launch");
		const numbers = {
			sales_today: salesMoney((data.chart || {}).primary_total),
			to_collect: money(kpis.to_collect),
			to_pay: money(kpis.to_pay),
			van_cash: money(kpis.van_cash),
			low_stock: String(kpis.low_stock || 0),
		};
		const cards = [
			["Hisaab 360", "#c8102e", "sales_today", () => {}, "", "", false],
			["Distributor 360", "#4338ca", "to_collect", () => frappe.set_route("distributor-360"), "Customer", "", false],
			["Vans 360", "#0f766e", "van_cash", () => frappe.set_route("vans-360"), "Van", "", false],
			["Payment In", "#15803d", "to_collect", () => (window.melliflousAllocatePayment ? window.melliflousAllocatePayment({ direction: "in" }) : frappe.set_route("cash-bank")), "", "Payment Entry", false],
			["Payment Out", "#c2410c", "to_pay", () => (window.melliflousAllocatePayment ? window.melliflousAllocatePayment({ direction: "out" }) : frappe.set_route("cash-bank")), "", "Payment Entry", false],
			["New Bill", "#16a34a", "sales_today", () => frappe.new_doc("Sales Invoice", { melliflous_fast: 1 }), "", "Sales Invoice", false],
			["Purchases", "#ea580c", "", () => frappe.set_route("List", "Purchase Invoice"), "Purchase Invoice", "", false],
			["Stock", "#7e22ce", "low_stock", () => { frappe.route_options = { tab: "stock" }; frappe.set_route("smart-reports"); }, "Item", "", false],
			["Reports", "#57534e", "", () => frappe.set_route("smart-reports"), "Sales Invoice", "", false],
			["Attendance", "#b45309", "", () => frappe.set_route("check-in"), "Employee Checkin", "", false],
			["ERP Access", "#334155", "", () => frappe.set_route("access"), "", "", true],
		];
		cards.filter((card) => canOpenCard(card[4], card[5], card[6])).forEach((card) => {
			const button = el("button", "mx-launch-card");
			button.type = "button";
			button.style.background = card[1];
			button.style.minHeight = "96px";
			button.appendChild(el("strong", "", __(card[0])));
			if (card[2] && numbers[card[2]] != null) button.appendChild(el("span", "", numbers[card[2]]));
			button.addEventListener("click", card[3]);
			grid.appendChild(button);
		});
		return grid;
	}
	function bigButtons() {
		const wrap = el("div", "mx-nav");
		[
			[__("New Sale"), () => frappe.new_doc("Sales Invoice", { melliflous_fast: 1 })],
			[__("Payment In"), () => window.melliflousAllocatePayment ? window.melliflousAllocatePayment({ direction: "in" }) : frappe.set_route("cash-bank")],
			[__("New Purchase"), () => frappe.new_doc("Purchase Invoice")],
			[__("Payment Out"), () => window.melliflousAllocatePayment ? window.melliflousAllocatePayment({ direction: "out" }) : frappe.set_route("cash-bank")],
			[__("Add Expense"), () => frappe.new_doc("Journal Entry", { voucher_type: "Journal Entry" })],
			[__("Add Party"), () => frappe.new_doc("Customer")],
		].forEach((pair) => {
			const button = el("button", "mx-tile", pair[0]);
			button.type = "button";
			button.style.minHeight = "44px";
			button.addEventListener("click", pair[1]);
			wrap.appendChild(button);
		});
		return wrap;
	}
	function moneyTiles(kpis, data) {
		const wrap = el("div", "mx-kpis");
		wrap.appendChild(kpi(__("To Collect"), money(kpis.to_collect), "is-in", KPI_ROUTES.to_collect));
		wrap.appendChild(kpi(__("To Pay"), money(kpis.to_pay), "is-out", KPI_ROUTES.to_pay));
		wrap.appendChild(kpi(__("Cash + Bank"), money(kpis.cash_bank), "", KPI_ROUTES.cash_bank));
		const sales = kpi(__("Sales Today"), salesMoney((data.chart || {}).primary_total), "", "/desk/smart-reports");
		sales.appendChild(el("span", "mx-sub", __("This Month") + " " + salesMoney((data.chart || {}).secondary_total)));
		if (data.updated) sales.appendChild(el("span", "mx-sub", __("updated {0}", [data.updated])));
		wrap.appendChild(sales);
		return wrap;
	}
	function stockTiles(kpis) {
		const wrap = el("div", "mx-kpis");
		wrap.appendChild(kpi(__("Low Stock"), String(kpis.low_stock || 0), "", KPI_ROUTES.low));
		wrap.appendChild(kpi(__("Expiring"), String(kpis.expiring || 0), "", KPI_ROUTES.expiring));
		return wrap;
	}
	function todayList(rows) {
		const box = el("section", "mx-list");
		box.appendChild(el("h2", "", __("Last 5 bills")));
		(rows || []).slice(0, 5).forEach((row) => {
			box.appendChild(el("p", "", [row.date, row.party || row.customer, row.name].filter(Boolean).join(" · ")));
		});
		return box;
	}
	function vanStrip(kpis) {
		const row = el("div", "mx-strip");
		row.appendChild(el("span", "", __("Distributor 360")));
		row.appendChild(el("span", "mx-dot", "·"));
		row.appendChild(el("span", "", __("Vans") + " " + __("Van Cash") + " " + money(kpis.van_cash)));
		return row;
	}
	function topbar() {
		const row = el("div", "mx-top");
		const invoice = el("button", "mx-primary", __("+ New Invoice"));
		invoice.type = "button";
		invoice.addEventListener("click", () => frappe.new_doc("Sales Invoice"));
		const eye = el("button", "mx-eye", state.hidden ? __("Show ₹") : __("Hide ₹"));
		eye.type = "button";
		eye.setAttribute("aria-label", state.hidden ? __("Show amounts") : __("Hide amounts"));
		eye.addEventListener("click", () => {
			state.hidden = !state.hidden;
			try { sessionStorage.setItem("melliflous-hide-money", state.hidden ? "1" : "0"); } catch (error) {}
			draw();
		});
		row.appendChild(invoice);
		row.appendChild(eye);
		return row;
	}
	function kpisRow(kpis) {
		const wrap = el("div", "mx-kpis");
		wrap.appendChild(kpi(__("To Collect"), money(kpis.to_collect), "is-in", KPI_ROUTES.to_collect));
		wrap.appendChild(kpi(__("To Pay"), money(kpis.to_pay), "is-out", KPI_ROUTES.to_pay));
		wrap.appendChild(kpi(__("Cash + Bank"), money(kpis.cash_bank), "", KPI_ROUTES.cash_bank));
		const van = kpi(__("Van Cash"), money(kpis.van_cash), "", KPI_ROUTES.van_cash);
		van.appendChild(el("span", "mx-sub", __("All-time net") + " " + money(kpis.van_cash_all_time)));
		wrap.appendChild(van);
		return wrap;
	}
	function strip(kpis) {
		const row = el("div", "mx-strip");
		[
			[__("Stock Value"), money(kpis.stock_value), KPI_ROUTES.stock],
			[__("Low Stock"), String(kpis.low_stock || 0), KPI_ROUTES.low],
			[__("Expiring"), String(kpis.expiring || 0), KPI_ROUTES.expiring],
		].forEach((item, index) => {
			if (index) row.appendChild(el("span", "mx-dot", "·"));
			const button = el("button", "mx-strip-btn", item[0] + " " + item[1]);
			button.type = "button";
			button.addEventListener("click", () => go(item[2]));
			row.appendChild(button);
		});
		return row;
	}
	function quickNav() {
		const wrap = el("nav", "mx-nav");
		[
			[__("Parties & Khata"), () => frappe.set_route("parties-khata")],
			[__("Distributor 360"), () => frappe.set_route("distributor-360")],
			[__("Vans 360"), () => frappe.set_route("vans-360")],
			[__("Cash & Bank"), () => frappe.set_route("cash-bank")],
			[__("Smart Reports"), () => frappe.set_route("smart-reports")],
			[__("Bill Scanner"), () => frappe.set_route("bill-scanner")],
		].forEach((pair) => {
			const button = el("button", "mx-tile", pair[0]);
			button.type = "button";
			button.addEventListener("click", pair[1]);
			wrap.appendChild(button);
		});
		return wrap;
	}
	function moreActions() {
		const box = el("section", "mx-more" + (state.moreOpen ? " is-open" : ""));
		const toggle = el("button", "mx-more-toggle", __("More actions (Selling · Purchase · Accounts)"));
		toggle.type = "button";
		toggle.setAttribute("aria-expanded", state.moreOpen ? "true" : "false");
		toggle.addEventListener("click", () => {
			state.moreOpen = !state.moreOpen;
			draw();
		});
		box.appendChild(toggle);
		const body = el("div", "mx-more-body");
		[
			[__("Selling"), [
				[__("+ Sales Invoice"), () => frappe.new_doc("Sales Invoice")],
				[__("New Quotation"), () => frappe.new_doc("Quotation")],
				[__("New Sales Order"), () => frappe.new_doc("Sales Order")],
			]],
			[__("Purchase"), [
				[__("+ Purchase Invoice"), () => frappe.new_doc("Purchase Invoice")],
				[__("New Purchase Order"), () => frappe.new_doc("Purchase Order")],
				[__("Purchase Receipt"), () => frappe.new_doc("Purchase Receipt")],
			]],
			[__("Accounts"), [
				[__("Receive Payment"), () => go(KPI_ROUTES.to_collect)],
				[__("Make Payment"), () => go(KPI_ROUTES.to_pay)],
				[__("Journal Entry"), () => frappe.new_doc("Journal Entry")],
				[__("General Ledger"), () => (window.melliflousOpenReport ? window.melliflousOpenReport("General Ledger") : frappe.set_route("cash-bank"))],
			]],
		].forEach((group) => {
			const row = el("div", "mx-actions");
			row.appendChild(el("span", "mx-group", group[0]));
			group[1].forEach((pair) => {
				const button = el("button", "mx-btn", pair[0]);
				button.type = "button";
				button.addEventListener("click", pair[1]);
				row.appendChild(button);
			});
			body.appendChild(row);
		});
		box.appendChild(body);
		return box;
	}
	function chart(payload) {
		const box = el("section", "mx-card");
		const head = el("div", "mx-row");
		head.appendChild(el("h2", "", __("Sales")));
		const periods = el("div", "mx-periods");
		[["7", __("7d")], ["30", __("30d")], ["this_month", __("This Month")], ["90", __("90d")]].forEach((pair) => {
			const button = el("button", "mx-btn" + (state.period === pair[0] ? " is-on" : ""), pair[1]);
			button.type = "button";
			button.addEventListener("click", () => {
				state.period = pair[0];
				load();
			});
			periods.appendChild(button);
		});
		head.appendChild(periods);
		const hide = el("button", "mx-btn" + (state.salesHidden ? " is-on" : ""), state.salesHidden ? __("Show Sales") : __("Hide Sales"));
		hide.type = "button";
		hide.addEventListener("click", () => {
			state.salesHidden = !state.salesHidden;
			try { window.localStorage.setItem("melliflous-hide-sales", state.salesHidden ? "1" : "0"); } catch (error) {}
			draw();
		});
		head.appendChild(hide);
		box.appendChild(head);
		const series = el("div", "mx-periods");
		["primary", "secondary", "both"].forEach((name) => {
			const button = el("button", "mx-btn" + (state.series === name ? " is-on" : ""), __(name === "both" ? "Both" : name === "primary" ? "Primary" : "Secondary"));
			button.type = "button";
			button.addEventListener("click", () => {
				state.series = name;
				draw();
			});
			series.appendChild(button);
		});
		box.appendChild(series);
		if (state.salesHidden) {
			box.appendChild(el("p", "mx-note", __("Sales figures are hidden on this panel.")));
			return box;
		}
		const figures = el("div", "mx-figures");
		const delta = payload.delta_pct;
		const badge = delta == null ? "" : (delta > 0 ? "+" : "") + delta + "% " + __("vs previous");
		[
			[__("Total Sales"), salesMoney(payload.total)],
			[__("Primary"), salesMoney(payload.primary_total)],
			[__("Secondary"), salesMoney(payload.secondary_total)],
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
			box.appendChild(el("p", "mx-note", __("{0}% of monthly target {1}", [String(payload.target_pct || 0), salesMoney(payload.target)])));
		}
		const max = Math.max(1, ...(payload.points || []).map((point) => Math.max(point.primary || 0, point.secondary || 0)));
		const bars = el("div", "mx-bars");
		(payload.points || []).forEach((point) => {
			const line = el("div", "mx-bar");
			line.appendChild(el("span", "mx-date", (point.date || "").slice(5)));
			if (state.series !== "secondary") line.appendChild(bar(point.primary, max, "is-in", salesMoney(point.primary)));
			if (state.series !== "primary") line.appendChild(bar(point.secondary, max, "is-van", salesMoney(point.secondary)));
			bars.appendChild(line);
		});
		box.appendChild(bars);
		box.appendChild(el("p", "mx-note", __("Primary {0} · Secondary {1}. Secondary is van daily sales and is not added into primary.", [salesMoney(payload.primary_total), salesMoney(payload.secondary_total)])));
		return box;
	}
	function table(rows) {
		const box = el("section", "mx-card");
		box.appendChild(el("h2", "", __("Latest transactions")));
		const list = el("div", "mx-txns");
		rows.forEach((row) => {
			const line = el("button", "mx-txn");
			line.type = "button";
			line.appendChild(el("span", "mx-date", (row.date || "").slice(5)));
			const main = el("span", "mx-txn-main", "");
			main.appendChild(el("span", "mx-txn-party", row.party || row.name || ""));
			main.appendChild(el("span", "mx-txn-meta", [row.doctype, row.name, row.status].filter(Boolean).join(" · ")));
			line.appendChild(main);
			line.appendChild(el("strong", "mx-txn-amt", money(row.amount)));
			line.addEventListener("click", () => {
				if (window.melliflousOpenDoc) window.melliflousOpenDoc(row.doctype, row.name);
				else frappe.set_route("Form", row.doctype, row.name);
			});
			list.appendChild(line);
		});
		box.appendChild(list);
		return box;
	}
	function appsLink() {
		const link = el("button", "mx-apps", __("All apps"));
		link.type = "button";
		link.addEventListener("click", () => {
			try { sessionStorage.setItem("melliflous-home", "apps"); } catch (error) {}
			frappe.set_route("");
		});
		return link;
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
	".mx-home{display:flex;flex-direction:column;gap:14px;padding:2px 2px calc(96px + env(safe-area-inset-bottom))}",
	".mx-top{display:flex;gap:8px;align-items:center}",
	".mx-primary{flex:1;min-height:48px;border:0;border-radius:14px;background:#c8102e;color:#fff;font-weight:700;font-size:16px;cursor:pointer}",
	".mx-eye{flex:0 0 auto;min-width:44px;min-height:48px;border:1px solid #ead9c8;border-radius:14px;background:#fff;padding:8px 12px;font-weight:700;cursor:pointer}",
	".mx-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}",
	".mx-nav{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}",
	".mx-kpi,.mx-tile{min-width:0;min-height:72px;border:1px solid #ead9c8;border-radius:16px;background:#fff;padding:10px 12px;cursor:pointer;text-align:left}",
	".mx-kpi{display:flex;flex-direction:column;align-items:flex-start;gap:2px;font-variant-numeric:tabular-nums}",
	".mx-tile{display:flex;align-items:center;justify-content:center;text-align:center;font-weight:600;line-height:1.2}",
	".mx-kpi strong{font-size:1.2rem;font-weight:700}",
	".mx-kpi.is-in strong{color:var(--hisab-receivable,#15803d)}.mx-kpi.is-out strong{color:var(--hisab-payable,#b91c1c)}",
	".mx-label,.mx-sub{font-size:12px;color:#78716c}",
	".mx-strip{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;padding:0 2px}",
	".mx-strip-btn{border:0;background:transparent;color:#44403c;min-height:36px;padding:0;font-size:13px;cursor:pointer}",
	".mx-dot{color:#a8a29e}",
	".mx-more-toggle{width:100%;min-height:44px;border:1px solid #ead9c8;border-radius:14px;background:#fffaf3;text-align:left;padding:8px 12px;font-weight:600;cursor:pointer}",
	".mx-more-body{display:flex;flex-direction:column;gap:8px;margin-top:8px}",
	".mx-more:not(.is-open) .mx-more-body{display:none}",
	".mx-actions,.mx-row,.mx-figures{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
	".mx-group{min-width:5.5rem;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#78716c}",
	".mx-btn{min-height:36px;border:1px solid #ead9c8;border-radius:999px;background:#fff;padding:6px 10px;cursor:pointer;flex-shrink:0}",
	".mx-btn.is-on{background:#1c1917;color:#fff}",
	".mx-periods{display:flex;flex-wrap:nowrap;gap:6px;overflow-x:auto;max-width:100%}",
	".mx-figure{display:flex;flex-direction:column;min-width:6.5rem;font-variant-numeric:tabular-nums}",
	".mx-delta{border-radius:99px;padding:4px 8px;font-size:12px;font-weight:700}",
	".mx-delta.is-in{background:#dcfce7;color:var(--hisab-receivable,#15803d)}.mx-delta.is-out{background:#fee2e2;color:var(--hisab-payable,#b91c1c)}",
	".mx-target{height:8px;background:#f5f5f4;border-radius:99px;overflow:hidden}",
	".mx-target-fill{display:block;height:100%;background:#15803d}",
	".mx-card{border:1px solid #ead9c8;border-radius:16px;padding:12px;background:#fffaf3}",
	".mx-bars{display:flex;flex-direction:column;gap:4px;max-height:240px;overflow:auto}",
	".mx-bar{display:flex;flex-wrap:nowrap;gap:8px;align-items:center;min-height:28px}",
	".mx-date{white-space:nowrap;flex-shrink:0;min-width:44px}",
	".mx-fill{display:inline-block;height:10px;border-radius:99px;background:#4f46e5;min-width:4px}",
	".mx-fill.is-in{background:var(--hisab-sales,#15803d)}.mx-fill.is-van{background:var(--hisab-items,#0f766e)}",
	".mx-txn{display:flex;align-items:center;gap:8px;width:100%;min-height:44px;border:0;border-bottom:1px solid #ead9c8;background:transparent;padding:6px 0;text-align:left;cursor:pointer}",
	".mx-txn-main{display:flex;flex-direction:column;flex:1;min-width:0}",
	".mx-txn-party{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}",
	".mx-txn-meta{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#78716c;font-size:12px}",
	".mx-txn-amt{flex-shrink:0;font-variant-numeric:tabular-nums}",
	".mx-note{color:#57534e;margin:8px 0 0}",
	".mx-apps{align-self:center;border:0;background:transparent;color:#78716c;min-height:44px;text-decoration:underline;cursor:pointer}",
	".mx-launch{display:grid;grid-template-columns:1fr;gap:12px}.mx-launch-card{min-height:96px;border:0;border-radius:18px;color:#fff;font-size:18px;font-weight:800;display:flex;flex-direction:column;align-items:flex-start;justify-content:space-between;padding:16px}",
	"@media (min-width:480px){.mx-launch{grid-template-columns:1fr 1fr}}@media (min-width:900px){.mx-launch{grid-template-columns:repeat(4,minmax(0,1fr))}}",
	"@media (max-width:720px){.mx-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.mx-nav{grid-template-columns:repeat(3,minmax(0,1fr))}.mx-tile{min-height:64px}}",
].join("");
