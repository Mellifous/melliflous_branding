frappe.pages["smart-reports"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Smart Reports"), single_column: true });
	const root = document.createElement("div");
	page.main.append(root);
	const style = document.createElement("style");
	style.textContent = ".mx-rep{display:flex;flex-direction:column;gap:12px}.mx-rep button{min-height:44px}.mx-rep table{width:100%;border-collapse:collapse}.mx-rep th,.mx-rep td{padding:8px;border-bottom:1px solid #ead9c8;font-variant-numeric:tabular-nums}.mx-rep td.num,.mx-rep th.num,.mx-rep tfoot td{text-align:right}.mx-rep tfoot td{font-weight:700}.mx-tabs{display:flex;flex-wrap:wrap;gap:8px}";
	document.head.appendChild(style);
	root.className = "mx-rep";
	const reports = [
		["ageing", __("Receivable Ageing")],
		["profit", __("Bill-wise Profit")],
		["stock", __("Stock by Godown & Expiry")],
		["staff", __("Sales by Salesperson")],
		["gst", __("CA-Ready GST Export")],
	];
	const query = new URLSearchParams(window.location.search);
	const options = frappe.route_options || {};
	frappe.route_options = null;
	const tabAlias = { stock: "stock", profit: "profit", ageing: "ageing", staff: "staff", gst: "gst", salesperson: "staff" };
	let current = tabAlias[String(options.tab || query.get("tab") || "ageing").toLowerCase()] || "ageing";
	let stockFilter = String(options.filter || query.get("filter") || "").toLowerCase();
	let period = "this_month";
	let latest = {};
	let csvRows = [];

	function company() {
		return frappe.defaults.get_user_default("company") || "";
	}
	function load(report) {
		current = report;
		const key = ["reports", company(), report, period].join(":");
		if (window.melliflousCachedPage) {
			window.melliflousCachedPage(
				key,
				"melliflous_branding.desk_ux_records.smart_report",
				{
					report: report,
					company: company(),
					division: frappe.defaults.get_user_default("division") || "",
					period: report === "staff" ? period : "this_month",
				},
				(data) => {
					latest = data || {};
					draw(latest);
				},
				60000
			);
			return;
		}
		frappe.call({
			method: "melliflous_branding.desk_ux_records.smart_report",
			args: {
				report: report,
				company: company(),
				division: frappe.defaults.get_user_default("division") || "",
				period: report === "staff" ? period : "this_month",
			},
			callback(response) {
				latest = (response && response.message) || {};
				draw(latest);
			},
		});
	}
	function draw(data) {
		root.innerHTML = "";
		const finder = document.createElement("input");
		finder.type = "search";
		finder.placeholder = __("Find a report");
		finder.setAttribute("aria-label", __("Find a report"));
		finder.style.fontSize = "16px";
		finder.style.minHeight = "44px";
		root.appendChild(finder);
		["Sales", "Purchases", "Parties", "Stock", "GST", "Money"].forEach((label) => {
			root.appendChild(document.createTextNode(""));
			const chip = document.createElement("span");
			chip.textContent = __(label);
			root.appendChild(chip);
		});
		const bar = document.createElement("div");
		bar.className = "mx-tabs";
		reports.forEach((pair) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = pair[1];
			if (pair[0] === current) button.style.fontWeight = "800";
			button.addEventListener("click", () => {
				stockFilter = "";
				load(pair[0]);
			});
			bar.appendChild(button);
		});
		if (current === "staff") {
			[["this_month", __("This Month")], ["last_month", __("Last Month")], ["7", __("7 Days")], ["30", __("30 Days")], ["all_time", __("All Time")]].forEach((pair) => {
				const button = document.createElement("button");
				button.type = "button";
				button.textContent = pair[1];
				if (period === pair[0]) button.style.fontWeight = "800";
				button.addEventListener("click", () => {
					period = pair[0];
					load("staff");
				});
				bar.appendChild(button);
			});
		}
		const csv = document.createElement("button");
		csv.type = "button";
		csv.textContent = __("CSV");
		csv.addEventListener("click", download);
		bar.appendChild(csv);
		root.appendChild(bar);
		render(data);
	}
	function render(data) {
		csvRows = [];
		if (data.report === "gst") renderGst(data.rows || {});
		else if (data.report === "ageing") renderAgeing(data.rows || []);
		else if (data.report === "profit") renderProfit(data.rows || []);
		else if (data.report === "stock") renderStock(data.rows || {});
		else if (data.report === "staff") renderStaff(data.rows || {});
		else root.appendChild(document.createElement("p")).textContent = __("Nothing to show.");
	}
	function renderAgeing(rows) {
		const header = [__("Party"), __("0-30"), __("31-60"), __("61-90"), __("90+"), __("Overdue")];
		const keys = ["party", "0_30", "31_60", "61_90", "90_plus", "overdue"];
		const numeric = ["0_30", "31_60", "61_90", "90_plus", "overdue"];
		csvRows = rows.map((row) => ({
			party: row.party,
			"0_30": row["0_30"],
			"31_60": row["31_60"],
			"61_90": row["61_90"],
			"90_plus": row["90_plus"],
			overdue: row.overdue,
		}));
		root.appendChild(grid(header, rows, keys, numeric, (row) => row.mobile && row.overdue ? whatsapp(row) : null));
	}
	function renderProfit(rows) {
		const header = [__("Invoice"), __("Party"), __("Revenue"), __("Cost"), __("Profit"), __("Margin")];
		csvRows = rows.map((row) => ({
			invoice: row.name,
			party: row.party,
			revenue: row.revenue,
			cost: row.cost_label || row.cost,
			profit: row.profit,
			margin: row.margin_label || row.margin,
		}));
		const table = document.createElement("table");
		table.appendChild(headRow(header));
		const body = document.createElement("tbody");
		rows.forEach((row) => {
			const line = document.createElement("tr");
			const invoice = cell(row.name);
			invoice.style.cursor = "pointer";
			invoice.addEventListener("click", () => {
				if (window.melliflousOpenDoc) window.melliflousOpenDoc("Sales Invoice", row.name);
				else frappe.set_route("Form", "Sales Invoice", row.name);
			});
			line.appendChild(invoice);
			line.appendChild(cell(row.party));
			line.appendChild(cell(format_currency(row.revenue || 0), true));
			line.appendChild(cell(row.cost == null || row.cost_label ? __("Cost not set") : format_currency(row.cost || 0), true));
			const profitCell = cell(row.profit == null ? "—" : format_currency(row.profit), true);
			if (row.low) profitCell.dataset.hisabTone = "out";
			else if ((row.profit || 0) > 0) profitCell.dataset.hisabTone = "paid";
			line.appendChild(profitCell);
			line.appendChild(cell(row.margin == null ? "—" : row.margin + "%", true));
			body.appendChild(line);
		});
		table.appendChild(body);
		root.appendChild(table);
	}
	function renderStock(payload) {
		const health = payload.health || {};
		root.appendChild(note(__("Stock value {0} · Low {1} · Expiring {2}", [format_currency(health.stock_value || 0), String(health.low_stock || 0), String(health.expiring || 0)])));
		let low = payload.low || [];
		let expiring = payload.expiring || [];
		if (stockFilter === "low") expiring = [];
		if (stockFilter === "expiring") low = [];
		if (stockFilter !== "expiring") {
			root.appendChild(note(__("Low stock"), "low"));
			csvRows = csvRows.concat(low.map((row) => ({ item: row.item_code, warehouse: row.warehouse, qty: row.qty, reorder: row.reorder_level })));
			root.appendChild(grid([__("Item"), __("Godown"), __("Qty"), __("Reorder")], low, ["item_code", "warehouse", "qty", "reorder_level"], ["qty", "reorder_level"]));
		}
		if (stockFilter !== "low") {
			root.appendChild(note(__("Expiring"), "expiry"));
			csvRows = csvRows.concat(expiring.map((row) => ({ batch: row.name, item: row.item, expiry: row.expiry_date, qty: row.qty })));
			root.appendChild(grid([__("Batch"), __("Item"), __("Expiry"), __("Qty")], expiring, ["name", "item", "expiry_date", "qty"], ["qty"]));
		}
	}
	function renderStaff(payload) {
		root.appendChild(note(__("Primary — submitted invoices")));
		const primary = payload.primary || [];
		csvRows = primary.map((row) => ({ side: "Primary", person: row.person, amount: row.amount, invoices: row.invoices }));
		root.appendChild(grid([__("Salesperson"), __("Amount"), __("Invoices")], primary, ["person", "amount", "invoices"], ["amount", "invoices"]));
		root.appendChild(note(__("Secondary — van sales")));
		const secondary = payload.secondary || [];
		csvRows = csvRows.concat(secondary.map((row) => ({ side: "Secondary", person: row.person, amount: row.amount })));
		root.appendChild(grid([__("Salesperson"), __("Amount")], secondary, ["person", "amount"], ["amount"]));
	}
	function renderGst(payload) {
		const summary = payload.summary || [];
		csvRows = summary.map((row) => ({ side: row.side, vouchers: row.vouchers, taxable: row.taxable, tax: row.tax, total: row.total }));
		root.appendChild(grid([__("Side"), __("Vouchers"), __("Taxable"), __("Tax"), __("Total")], summary, ["side", "vouchers", "taxable", "tax", "total"], ["vouchers", "taxable", "tax", "total"]));
		(payload.links || []).forEach((row) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = row.label;
			button.addEventListener("click", () => {
				if (window.melliflousOpenReport) window.melliflousOpenReport(row.report);
				else frappe.set_route("query-report", row.report);
			});
			root.appendChild(button);
		});
		if (!(payload.links || []).length) {
			root.appendChild(note(__("No GST report is installed on this site. The summary above is from submitted invoices.")));
		}
	}
	function grid(header, rows, keys, numeric, extra) {
		const table = document.createElement("table");
		table.appendChild(headRow(header.concat(extra ? [""] : [])));
		const body = document.createElement("tbody");
		const totals = {};
		(numeric || []).forEach((key) => { totals[key] = 0; });
		(rows || []).forEach((row) => {
			const line = document.createElement("tr");
			keys.forEach((key) => {
				const value = row[key];
				if (numeric.indexOf(key) !== -1) totals[key] += Number(value) || 0;
				const text = numeric.indexOf(key) !== -1 && key !== "vouchers" && key !== "invoices" && key !== "qty" && key !== "reorder_level" ? format_currency(value || 0) : (value == null ? "" : String(value));
				line.appendChild(cell(text, numeric.indexOf(key) !== -1));
			});
			if (extra) {
				const node = extra(row);
				const holder = document.createElement("td");
				if (node) holder.appendChild(node);
				line.appendChild(holder);
			}
			body.appendChild(line);
		});
		table.appendChild(body);
		if ((numeric || []).length) {
			const foot = document.createElement("tfoot");
			const line = document.createElement("tr");
			keys.forEach((key, index) => {
				if (index === 0) line.appendChild(cell(__("Total"), true));
				else if (numeric.indexOf(key) !== -1) {
					const moneyKey = key !== "vouchers" && key !== "invoices" && key !== "qty" && key !== "reorder_level";
					line.appendChild(cell(moneyKey ? format_currency(totals[key] || 0) : String(Math.round(totals[key] || 0)), true));
				} else line.appendChild(cell(""));
			});
			foot.appendChild(line);
			table.appendChild(foot);
		}
		return table;
	}
	function headRow(labels) {
		const head = document.createElement("thead");
		const line = document.createElement("tr");
		labels.forEach((label) => line.appendChild(cell(label, false, "th")));
		head.appendChild(line);
		return head;
	}
	function cell(text, numeric, tag) {
		const node = document.createElement(tag || "td");
		if (numeric) node.className = "num";
		node.textContent = text == null ? "" : String(text);
		return node;
	}
	function note(text, tone) {
		const node = document.createElement("p");
		node.textContent = text;
		if (tone) node.dataset.hisabTone = tone;
		return node;
	}
	function whatsapp(row) {
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = __("WhatsApp");
		button.addEventListener("click", () => {
			const digits = String(row.mobile).replace(/\D/g, "");
			const number = digits.length === 10 ? "91" + digits : digits;
			const text = "Hello " + row.party + ", overdue " + format_currency(row.overdue);
			window.open("https://wa.me/" + number + "?text=" + encodeURIComponent(text), "_blank");
		});
		return button;
	}
	function download() {
		const rows = csvRows.length ? csvRows : [];
		const header = rows[0] ? Object.keys(rows[0]) : ["report"];
		const body = rows.map((row) => header.map((key) => csv(row[key])).join(","));
		const blob = new Blob([[header.join(",")].concat(body).join("\n")], { type: "text/csv" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = current + ".csv";
		link.click();
	}
	function csv(value) {
		const text = value == null ? "" : String(value);
		if (text.indexOf(",") === -1 && text.indexOf('"') === -1 && text.indexOf("\n") === -1) return text;
		return '"' + text.replace(/"/g, '""') + '"';
	}
	load(current);
};
