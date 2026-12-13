frappe.pages["smart-reports"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Smart Reports"), single_column: true });
	const root = document.createElement("div");
	page.main.append(root);
	const reports = [
		["ageing", __("Receivable Ageing")],
		["profit", __("Bill-wise Profit")],
		["stock", __("Stock by Godown & Expiry")],
		["staff", __("Sales by Salesperson")],
		["gst", __("CA-Ready GST Export")],
	];
	let current = "ageing";
	function company() {
		return frappe.defaults.get_user_default("company") || "";
	}
	function load(report) {
		current = report;
		frappe.call({
			method: "melliflous_branding.desk_ux_records.smart_report",
			args: { report: report, company: company(), division: frappe.defaults.get_user_default("division") || "" },
			callback(response) {
				draw((response && response.message) || {});
			},
		});
	}
	function draw(data) {
		root.innerHTML = "";
		const bar = document.createElement("div");
		reports.forEach((pair) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = pair[1];
			button.style.minHeight = "44px";
			button.addEventListener("click", () => load(pair[0]));
			bar.appendChild(button);
		});
		const csv = document.createElement("button");
		csv.type = "button";
		csv.textContent = __("CSV");
		csv.style.minHeight = "44px";
		csv.addEventListener("click", () => download(data));
		bar.appendChild(csv);
		root.appendChild(bar);
		render(data);
	}
	function render(data) {
		if (data.report === "gst") {
			(data.rows || []).forEach((row) => {
				const button = document.createElement("button");
				button.type = "button";
				button.style.minHeight = "44px";
				button.textContent = row.label;
				button.addEventListener("click", () => frappe.set_route("query-report", row.report));
				root.appendChild(button);
			});
			return;
		}
		if (data.report === "ageing") {
			(data.rows || []).forEach((row) => {
				const line = document.createElement("div");
				line.style.minHeight = "44px";
				line.textContent = [row.party, "0-30 " + format_currency(row["0_30"]), "31-60 " + format_currency(row["31_60"]), "61-90 " + format_currency(row["61_90"]), "90+ " + format_currency(row["90_plus"]), __("Overdue") + " " + format_currency(row.overdue)].join(" · ");
				if (row.mobile && row.overdue) {
					const button = document.createElement("button");
					button.type = "button";
					button.textContent = __("WhatsApp");
					button.style.minHeight = "44px";
					button.addEventListener("click", () => {
						const digits = String(row.mobile).replace(/\D/g, "");
						const number = digits.length === 10 ? "91" + digits : digits;
						const text = "Hello " + row.party + ", overdue " + format_currency(row.overdue);
						window.open("https://wa.me/" + number + "?text=" + encodeURIComponent(text), "_blank");
					});
					line.appendChild(button);
				}
				root.appendChild(line);
			});
			return;
		}
		root.appendChild(document.createTextNode(JSON.stringify(data.rows || [], null, 2).slice(0, 8000)));
	}
	function download(data) {
		const rows = Array.isArray(data.rows) ? data.rows : [];
		const header = rows[0] ? Object.keys(rows[0]).filter((key) => key !== "invoices") : ["report"];
		const body = rows.map((row) => header.map((key) => JSON.stringify(row[key] == null ? "" : row[key])).join(","));
		const blob = new Blob([[header.join(",")].concat(body).join("\n")], { type: "text/csv" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = current + ".csv";
		link.click();
	}
	load("ageing");
};
