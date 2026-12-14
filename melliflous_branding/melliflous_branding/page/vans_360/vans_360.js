// Vans 360. The numbers still come from vans_dashboard. This file only draws them.
function canReceivePayment() {
	return !!(window.frappe && frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"));
}
frappe.pages["vans-360"] = frappe.pages["vans-360"] || {};
frappe.pages["vans-360"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Vans 360"), single_column: true });
	wrapper.classList.add("vans-360-page");
	placeVanMark(wrapper);
	ensureStyle();
	const boot = (frappe.boot && frappe.boot.melliflous_branding) || {};
	const state = {
		company: boot.company || "",
		division: boot.division || "",
		kind: "month",
		anchor: todayISO(),
		view: "van",
		custom: false,
		drill: "",
		van: "",
	};
	const root = document.createElement("div");
	root.className = "vans-360";
	page.main.append(root);
	root.innerHTML =
		'<div class="vans-actions">' +
		'<button type="button" class="vans-btn vans-btn-solid" data-act="report">+ Daily Report</button>' +
		(window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn()
			? '<button type="button" class="vans-btn vans-btn-solid" data-act="invoice">New Invoice</button>'
			: "") +
		(canReceivePayment()
			? '<button type="button" class="vans-btn vans-btn-solid" data-act="receive">Receive payment</button>'
			: "") +
		'<button type="button" class="vans-btn vans-btn-solid" data-act="cash">+ Cash Transfer</button>' +
		'<button type="button" class="vans-btn" data-act="excel">Excel</button>' +
		'<button type="button" class="vans-btn" data-act="pdf">PDF</button>' +
		'<a class="vans-text-link" href="/desk/melliflous-branding/van">Van list</a>' +
		"</div>" +
		'<div class="vans-toolbar">' +
		'<button type="button" class="vans-filter-toggle" aria-expanded="false">Filters</button>' +
		'<div class="vans-period" role="group" aria-label="' + esc(__("Period")) + '">' +
		'<button type="button" data-preset="Today">Today</button>' +
		'<button type="button" data-preset="Week">This week</button>' +
		'<button type="button" data-preset="MTD" class="is-on">This month</button>' +
		'<button type="button" data-preset="Last">Last month</button>' +
		'<button type="button" data-preset="Custom">Custom</button>' +
		"</div>" +
		'<div class="vans-view" role="group" aria-label="' + esc(__("View by")) + '">' +
		'<button type="button" data-view="van" class="is-on">Van</button>' +
		'<button type="button" data-view="employee">Employee</button>' +
		'<button type="button" data-view="territory">Territory</button>' +
		"</div></div>" +
		'<div class="vans-filter-panel" hidden>' +
		'<div class="vans-company"></div><div class="vans-division"></div><div class="vans-van"></div>' +
		"</div>" +
		'<div class="vans-range">' +
		'<div class="vans-kind" role="group" aria-label="' + esc(__("Range")) + '">' +
		'<button type="button" data-kind="day">Day</button>' +
		'<button type="button" data-kind="week">Week</button>' +
		'<button type="button" data-kind="month" class="is-on">Month</button>' +
		"</div>" +
		'<div class="vans-picker">' +
		'<button type="button" class="vans-step" data-step="-1" aria-label="' + esc(__("Previous")) + '">‹</button>' +
		'<input class="vans-date" type="date" aria-label="' + esc(__("Date")) + '">' +
		'<input class="vans-month" type="month" aria-label="' + esc(__("Month")) + '" hidden>' +
		'<button type="button" class="vans-step" data-step="1" aria-label="' + esc(__("Next")) + '">›</button>' +
		"</div>" +
		'<p class="vans-range-label"></p>' +
		'<div class="vans-custom" hidden>' +
		'<input class="vans-from" type="date" aria-label="' + esc(__("From")) + '">' +
		'<input class="vans-to" type="date" aria-label="' + esc(__("To")) + '">' +
		"</div></div>" +
		'<div class="vans-results"></div>';

	const results = root.querySelector(".vans-results");
	let booting = true;
	let requestId = 0;
	const companyControl = makeLink(root.querySelector(".vans-company"), {
		fieldname: "company",
		ignore_user_permissions: 1,
		fieldtype: "Link",
		options: "Company",
		label: __("Company"),
		default: state.company,
		change: onCompany,
		onchange: onCompany,
	});
	const divisionControl = makeLink(root.querySelector(".vans-division"), {
		fieldname: "division",
		fieldtype: "Link",
		options: "Division",
		label: __("Division"),
		default: state.division,
		change: onDivision,
		onchange: onDivision,
	});

	function onCompany() {
		if (booting || !companyControl) return;
		const next = companyControl.get_value() || "";
		if (next === state.company) return;
		state.company = next;
		load();
	}

	function onDivision() {
		if (booting || !divisionControl) return;
		const next = divisionControl.get_value() || "";
		if (next === state.division) return;
		state.division = next;
		load();
	}

	const vanControl = makeLink(root.querySelector(".vans-van"), {
		fieldname: "van",
		fieldtype: "Link",
		options: "Van",
		label: __("All vans"),
		change: onVan,
		onchange: onVan,
	});

	function onVan() {
		if (booting || !vanControl) return;
		const next = vanControl.get_value() || "";
		if (next === state.van) return;
		state.van = next;
		load();
	}

	root.addEventListener("click", (event) => {
		const act = event.target.closest("[data-act]");
		if (act && root.contains(act)) {
			if (act.dataset.act === "report") frappe.new_doc("Van Daily Report");
			else if (act.dataset.act === "invoice") openVanInvoice("");
			else if (act.dataset.act === "receive") openVanPayment("");
			else if (act.dataset.act === "cash") frappe.new_doc("Cash Transfer");
			else if (act.dataset.act === "excel") download("csv");
			else if (act.dataset.act === "pdf") download("html");
			return;
		}
		const preset = event.target.closest("[data-preset]");
		if (preset && root.contains(preset)) {
			state.custom = preset.dataset.preset === "Custom";
			state.drill = "";
			if (preset.dataset.preset === "Last") {
				state.kind = "month";
				state.anchor = lastMonthAnchor();
			} else if (!state.custom) {
				state.anchor = todayISO();
				state.kind = preset.dataset.preset === "Today" ? "day" : preset.dataset.preset === "Week" ? "week" : "month";
			}
			syncPicker();
			if (!state.custom || (state.customStart && state.customEnd)) load();
			return;
		}
		const view = event.target.closest("[data-view]");
		if (view && root.contains(view)) {
			state.view = view.dataset.view;
			state.drill = "";
			if (state.data) draw(results, state.data, state);
			return;
		}
		const exported = event.target.closest("[data-export]");
		if (exported && root.contains(exported)) {
			exportReport(exported.dataset.export, state);
			return;
		}
		const reportRow = event.target.closest("[data-report-key]");
		if (reportRow && root.contains(reportRow)) {
			const key = reportRow.dataset.reportKey;
			state.drill = state.drill === key ? "" : key;
			if (state.data) draw(results, state.data, state);
			return;
		}
		const kind = event.target.closest("[data-kind]");
		if (kind && root.contains(kind)) {
			state.kind = kind.dataset.kind;
			syncPicker();
			load();
			return;
		}
		const step = event.target.closest("[data-step]");
		if (step && root.contains(step)) {
			state.anchor = shiftAnchor(state.anchor, state.kind, Number(step.dataset.step));
			syncPicker();
			load();
			return;
		}
		const receiveVan = event.target.closest("[data-receive-van]");
		if (receiveVan && root.contains(receiveVan)) {
			openVanPayment(receiveVan.dataset.receiveVan || "");
			return;
		}
		const khata = event.target.closest("[data-khata]");
		if (khata && root.contains(khata) && khata.dataset.khata) {
			frappe.route_options = { party: khata.dataset.khata, party_type: "Customer", company: state.company || "" };
			frappe.set_route("parties-khata");
			return;
		}
		const person = event.target.closest("[data-person]");
		if (person && root.contains(person) && person.dataset.person) {
			frappe.route_options = { person: person.dataset.person };
			frappe.set_route("employee-activity");
			return;
		}
		const drill = event.target.closest("[data-list], [data-doc]");
		if (drill && root.contains(drill)) {
			openDrill(drill);
			return;
		}
		const filters = event.target.closest(".vans-filter-toggle");
		if (filters && root.contains(filters)) {
			const panel = root.querySelector(".vans-filter-panel");
			const open = panel.hasAttribute("hidden");
			if (open) panel.removeAttribute("hidden");
			else panel.setAttribute("hidden", "");
			filters.setAttribute("aria-expanded", open ? "true" : "false");
			return;
		}
		const toggle = event.target.closest(".vans-section-toggle");
		if (!toggle || !results.contains(toggle)) return;
		const section = toggle.closest(".vans-section");
		const open = section.classList.toggle("is-open");
		toggle.setAttribute("aria-expanded", open ? "true" : "false");
	});

	const dateInput = root.querySelector(".vans-date");
	const monthInput = root.querySelector(".vans-month");
	dateInput.addEventListener("change", () => {
		if (!dateInput.value) return;
		state.anchor = dateInput.value;
		syncPicker();
		load();
	});
	monthInput.addEventListener("change", () => {
		if (!monthInput.value) return;
		state.anchor = monthInput.value + "-01";
		syncPicker();
		load();
	});

	function vanDay() {
		return state.kind === "day" ? state.anchor : todayISO();
	}

	function openVanInvoice(van) {
		if (!(window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn())) return;
		frappe.route_options = { company: state.company || "", van: van || "", posting_date: vanDay() };
		frappe.set_route("bulk-invoice");
	}

	function openVanPayment(van) {
		if (!window.melliflousReceivePayment) return;
		window.melliflousReceivePayment({
			company: state.company || "",
			van: van || "",
			posting_date: vanDay(),
		});
	}

	const fromInput = root.querySelector(".vans-from");
	const toInput = root.querySelector(".vans-to");
	fromInput.addEventListener("change", () => {
		state.customStart = fromInput.value;
		if (state.custom && state.customStart && state.customEnd) load();
	});
	toInput.addEventListener("change", () => {
		state.customEnd = toInput.value;
		if (state.custom && state.customStart && state.customEnd) load();
	});

	function load() {
		const id = ++requestId;
		if (state.custom && state.customStart && state.customEnd) {
			state.start = state.customStart;
			state.end = state.customEnd;
		} else {
			const bounds = boundsFor(state.kind, state.anchor);
			state.start = bounds.start;
			state.end = bounds.end;
		}
		results.innerHTML = '<p class="vans-empty">' + esc(__("Loading…")) + "</p>";
		const vanArgs = {
			company: state.company,
			division: state.division,
			preset: "Custom",
			start: state.start,
			end: state.end,
			van: state.van || "",
		};
		if (window.melliflousCachedPage) {
			window.melliflousCachedPage(
				["vans", state.company, state.division, state.start, state.end, state.van || ""].join(":"),
				"melliflous_branding.van_records.vans_dashboard",
				vanArgs,
				(data) => {
					if (id !== requestId) return;
					state.data = data || {};
					draw(results, state.data, state);
					markVanTasks(results, state);
				},
				60000
			);
			return;
		}
		frappe.call({
			method: "melliflous_branding.van_records.vans_dashboard",
			args: {
				company: state.company,
				division: state.division,
				preset: "Custom",
				start: state.start,
				end: state.end,
				van: state.van || "",
			},
			callback(response) {
				if (id !== requestId) return;
				state.data = (response && response.message) || {};
				draw(results, state.data, state);
				markVanTasks(results, state);
			},
			error() {
				if (id !== requestId) return;
				results.innerHTML = '<p class="vans-empty">' + esc(__("Could not load Vans 360.")) + "</p>";
			},
		});
	}

	function markVanTasks(host, scope) {
		if (!host || !scope || scope.view !== "van" || !window.frappe || !frappe.call) return;
		const rows = host.querySelectorAll("button.vans-report-row[data-report-key]");
		const codes = Array.from(rows).map((row) => row.dataset.reportKey).filter(Boolean);
		if (!codes.length) return;
		frappe.call({
			method: "melliflous_branding.field_task_records.open_counts",
			args: { vans: codes },
			callback(response) {
				const counts = (response && response.message && response.message.vans) || {};
				rows.forEach((row) => {
					if (row.nextElementSibling && row.nextElementSibling.classList.contains("vans-task-line")) return;
					const code = row.dataset.reportKey;
					const line = document.createElement("div");
					line.className = "vans-task-line";
					const count = document.createElement("span");
					count.textContent = (Number(counts[code] || 0)) + " open tasks";
					line.appendChild(count);
					if (frappe.model && frappe.model.can_create && frappe.model.can_create("Field Task")) {
						const add = document.createElement("button");
						add.type = "button";
						add.className = "vans-btn";
						add.textContent = "+ Task";
						add.addEventListener("click", () => openVanTask(code));
						line.appendChild(add);
					}
					row.after(line);
				});
			},
		});
	}

	function openVanTask(van) {
		if (!frappe.ui || !frappe.ui.Dialog) return;
		const dialog = new frappe.ui.Dialog({
			title: __("New Task"),
			fields: [
				{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
				{ fieldname: "assigned_to", fieldtype: "Link", options: "User", label: __("Assign to"), reqd: 1 },
				{ fieldname: "priority", fieldtype: "Select", options: "Low\nMedium\nHigh\nUrgent", default: "Medium", label: __("Priority") },
				{ fieldname: "due_date", fieldtype: "Date", label: __("Due date") },
				{ fieldname: "van", fieldtype: "Link", options: "Van", label: __("Van"), default: van, read_only: 1 },
				{ fieldname: "company", fieldtype: "Link", options: "Company", label: __("Company"), default: state.company || "" },
			],
			primary_action_label: __("Save"),
			primary_action(values) {
				frappe.call({
					method: "melliflous_branding.field_task_records.create_task",
					args: values,
					callback() {
						dialog.hide();
						load();
					},
				});
			},
		});
		dialog.show();
	}

	function download(fileFormat) {
		frappe.call({
			method: "melliflous_branding.van_records.van_report_download",
			args: {
				kind: "Detailed sales",
				company: state.company,
				division: state.division,
				preset: "Custom",
				start: state.start,
				end: state.end,
				file_format: fileFormat,
			},
			callback(response) {
				const file = (response && response.message) || {};
				if (fileFormat === "html") {
					const popup = window.open("", "_blank");
					if (popup) popup.document.write(file.body || "");
					return;
				}
				const blob = new Blob([file.body || ""], { type: "text/csv" });
				const link = document.createElement("a");
				link.href = URL.createObjectURL(blob);
				link.download = file.filename || "vans.csv";
				link.click();
			},
		});
	}

	function syncPicker() {
		const today = todayISO();
		const bounds = boundsFor(state.kind, state.anchor);
		state.start = bounds.start;
		state.end = bounds.end;
		root.querySelectorAll("[data-kind]").forEach((button) => {
			button.classList.toggle("is-on", button.dataset.kind === state.kind);
		});
		root.querySelectorAll("[data-preset]").forEach((button) => {
			const preset = button.dataset.preset;
			const on = state.custom
				? preset === "Custom"
				: preset === "Today"
					? state.kind === "day" && state.anchor === today
					: preset === "Week"
						? state.kind === "week" && bounds.start <= today && today <= bounds.end
						: preset === "Last"
							? state.kind === "month" && state.anchor.slice(0, 7) === lastMonthAnchor().slice(0, 7)
							: preset === "MTD" && state.kind === "month" && state.anchor.slice(0, 7) === today.slice(0, 7);
			button.classList.toggle("is-on", on);
		});
		root.querySelectorAll("[data-view]").forEach((button) => {
			button.classList.toggle("is-on", button.dataset.view === state.view);
		});
		const customBox = root.querySelector(".vans-custom");
		if (customBox) customBox.hidden = !state.custom;
		dateInput.hidden = state.custom || state.kind === "month";
		monthInput.hidden = state.custom || state.kind !== "month";
		dateInput.value = state.anchor;
		monthInput.value = state.anchor.slice(0, 7);
		root.querySelector(".vans-range-label").textContent = rangeLabel(state.kind, bounds.start, bounds.end);
	}

	syncPicker();
	load();
	setTimeout(() => {
		booting = false;
	}, 0);
};

function makeLink(parent, df) {
	try {
		if (!parent || !window.frappe || !frappe.ui || !frappe.ui.form || !frappe.ui.form.make_control) return null;
		return frappe.ui.form.make_control({ parent: parent, df: df, render_input: true });
	} catch (error) {
		return null;
	}
}

function ensureStyle() {
	if (document.getElementById("vans-360-style")) return;
	const style = document.createElement("style");
	style.id = "vans-360-style";
	style.textContent = VANS_CSS;
	document.head.appendChild(style);
}

function placeVanMark(wrapper) {
	const title = wrapper.querySelector(".page-title .title-text, .title-text");
	if (!title || title.querySelector(".vans-360-mark")) return;
	const mark = document.createElement("span");
	mark.className = "vans-360-mark";
	mark.setAttribute("aria-hidden", "true");
	mark.innerHTML = icon("M3 7h11v8H3V7zm11 2h4l3 3v3h-7V9zM6.5 18a1.5 1.5 0 1 0 .01-3A1.5 1.5 0 0 0 6.5 18zm10 0a1.5 1.5 0 1 0 .01-3A1.5 1.5 0 0 0 16.5 18z");
	title.prepend(mark);
}

function draw(host, data, scope) {
	const overview = data.overview || {};
	const vans = data.vans || [];
	const live = vans.filter((row) => String(row.status || "") === "Live");
	const fleet = (live.length || vans.length || 0);
	const out = Number(overview.vans_worked != null ? overview.vans_worked : overview.vans_logged_today) || 0;
	const span = scope || {};
	const percent = Number(overview.percent) || 0;
	const missed = Number(overview.missed_van_days) || 0;
	const mismatches = Number(overview.mismatches) || 0;
	const strike = Number(overview.strike) || 0;
	const outlets = Number(overview.new_outlets) || 0;
	const unset = vans.filter((row) => (row.van_type === "Company Van" ? row.distributor : !row.distributor));
	const ownerPrompt = data.show_owner_banner && unset.length
		? '<div class="vans-warn">' +
			unset
				.map(
					(row) =>
						'<button type="button" class="vans-tap vans-owner"' +
						attr("data-doc", "Van") +
						attr("data-name", row.code || row.name || "") +
						">Set owner · " +
						esc(row.code || row.name || "") +
						"</button>"
				)
				.join("") +
			"</div>"
		: "";
	const salesTone = !overview.target ? "" : percent >= 100 ? "is-good" : "is-warn";
	const cards = [
		kpi("Daily Run Rate", overview.run_rate == null ? "—" : rupee(overview.run_rate, true), "M4 16a8 8 0 0 1 16 0", "", listAttrs(span, "Van Daily Report", "date")),
		kpi("Vans Out", fleet ? out + " of " + fleet : String(out), "M3 7h11v8H3V7zm11 2h4l3 3v3h-7V9z", out && fleet && out >= fleet ? "is-good" : "", listAttrs(span, "Van Daily Report", "date") + ' data-worked-flag="1"'),
		kpi("Strike Rate", pct(strike), "M5 13l4 4 10-10", strike >= 60 ? "is-good" : strike ? "is-warn" : "", listAttrs(span, "Van Daily Report", "date")),
		kpi("Missed Van Days", String(missed), "M8 4v3M16 4v3M5 9h14v10H5zM9 13l6 4", missed > 0 ? "is-bad" : "is-good", listAttrs(span, "Van Daily Report", "date")),
		kpi("Mismatches", String(mismatches), "M12 4l8 14H4zM12 10v4M12 16h.01", mismatches > 0 ? "is-bad" : "is-good", listAttrs(span, "Van Daily Report", "date") + ' data-mismatch="1"'),
		kpi("New Outlets", String(outlets), "M12 8v8M8 12h8", outlets > 0 ? "is-good" : "", listAttrs(span, "Van Daily Report", "date") + ' data-outlets="1"'),
	].join("");
	const bar = Math.max(0, Math.min(percent, 100));
	host.innerHTML =
		ownerPrompt +
		'<button type="button" class="vans-kpi vans-kpi-wide vans-tap ' + salesTone + '"' + listAttrs(span, "Van Daily Report", "date") + ">" +
		'<span class="vans-kpi-label">' + icon("M4 16l5-5 4 4 7-8") + "<span>Sales vs Target</span></span>" +
		'<span class="vans-kpi-value">' + esc(rupee(overview.sales, true)) + "</span>" +
		'<span class="vans-kpi-note">Target ' + esc(rupee(overview.target, true)) + " · " + esc(pct(percent)) + "</span>" +
		'<span class="vans-bar" role="progressbar" aria-valuenow="' + esc(String(Math.round(percent))) + '" aria-valuemin="0" aria-valuemax="100"><span style="width:' + bar + '%"></span></span>' +
		"</button>" +
		'<div class="vans-kpis">' + cards + "</div>" +
		reportSection(data, span) +
		sectionBlock("Leaderboard", "M4 18V6M10 18V10M16 18V4M22 18H2", true, data.leaderboard, [
			{ label: "Salesperson", text: (row) => row.worked_by || "—" },
			{ label: "Sales", text: (row) => rupee(row.sales, true) },
			{ label: "Target", text: (row) => rupee(row.target, true) },
			{ label: "Days Worked", text: (row) => String(row.days ?? 0) },
		], (row) => (row.worked_by && row.worked_by !== "Unassigned" ? attr("data-person", row.worked_by) : listAttrs(span, "Van Daily Report", "date"))) +
		sectionBlock(cashHeading(data.cash || {}), "M3 10h18v8H3zM5 6h14l2 4H3z", true, null, null, cashBody(data.cash || {}, span)) +
		sectionBlock("Exceptions", "M12 9v4M12 17h.01", false, data.exceptions, [
			{ label: "Van", text: (row) => row.van || "—" },
			{ label: "Issue", text: (row) => issueLabel(row.kind) },
			{ label: "Date", text: (row) => prettyDate(row.date) },
		], (row) => listAttrs(Object.assign({}, span, row.date ? { start: String(row.date).slice(0, 10), end: String(row.date).slice(0, 10) } : {}), "Van Daily Report", "date") + attr("data-van", row.van)) +
		(span.kind === "day"
			? sectionBlock("This van day", "M3 7h11v8H3z", true, vans, [
				{ label: "Van", text: (row) => row.code || row.name || "—" },
				{ label: "Area", text: (row) => row.area || "—" },
			].concat(canReceivePayment() ? [{ label: "Collect", text: () => "Receive payment" }] : []), (row) => canReceivePayment() ? attr("data-receive-van", row.code || row.name || "") : "")
			: "") +
		sellingSection(data);
}

function sellingVan(row) {
	if (row && row.van) return esc(row.van);
	return '<span class="vans-untagged">' + esc("Untagged") + " · " + esc("No van") + "</span>";
}

function sellingSection(data) {
	const rows = (data && data.selling) || [];
	const lines = rows
		.map((row) => {
			return (
				'<div class="vans-report-row">' +
				'<button type="button" class="vans-tap"' +
				attr("data-doc", row.doctype) +
				attr("data-name", row.name) +
				' style="min-height:44px;border:0;background:transparent;font:inherit;text-align:left">' +
				esc(row.doctype) +
				" · " +
				esc(row.name) +
				"</button><span>" +
				sellingVan(row) +
				"</span><span>" +
				esc(prettyDate(row.date)) +
				"</span><span>" +
				esc(rupee(row.amount, true)) +
				"</span>" +
				(row.customer
					? '<button type="button" class="vans-tap" style="min-height:44px"' +
						attr("data-khata", row.customer) +
						">Khata</button>"
					: "<span></span>") +
				"</div>"
			);
		})
		.join("");
	return (
		'<section class="vans-report"><div class="vans-report-bar"><h2>Bills & orders</h2></div>' +
		(lines || '<p class="vans-empty">No quotations, sales orders, or invoices in this period.</p>') +
		"</section>"
	);
}

function reportSection(data, scope) {
	const view = (scope && scope.view) || "van";
	const pack = ((data && data.report) || {})[view] || { rows: [], totals: {} };
	const rows = pack.rows || [];
	const totals = pack.totals || {};
	const title = view === "employee" ? "Employee" : view === "territory" ? "Territory" : "Van";
	const body = rows
		.map((row) => reportCells(row, scope && scope.drill === row.key))
		.concat(reportCells(totals, false, true))
		.join("");
	const drill = scope && scope.drill ? drillTable(pack, scope.drill) : "";
	return (
		'<section class="vans-report">' +
		'<div class="vans-report-bar">' +
		"<h2>View by " + esc(title) + "</h2>" +
		'<button type="button" class="vans-btn" data-export="xlsx">Excel</button>' +
		'<button type="button" class="vans-btn" data-export="pdf">PDF</button>' +
		'<button type="button" class="vans-btn vans-btn-solid" data-export="share">Share</button>' +
		"</div>" +
		'<div class="vans-report-table"><div class="vans-report-row is-head"><span>' +
		esc(title) +
		"</span><span>Sales</span><span>Collections</span><span>Days worked</span><span>Days missed</span><span>Counters</span><span>Strike</span></div>" +
		body +
		"</div>" +
		drill +
		"</section>"
	);
}

function reportCells(row, open, total) {
	const sales = row.sales == null ? "—" : rupee(row.sales, true);
	const strike = row.strike == null ? "—" : pct(row.strike);
	const attrs = total ? "" : attr("data-report-key", row.key) + ' class="vans-report-row vans-tap' + (open ? " is-open" : "") + '"';
	const tag = total ? '<div class="vans-report-row is-total"' : "<button type=\"button\"" + attrs;
	const close = total ? "</div>" : "</button>";
	return (
		tag +
		"><span>" + esc(row.label || "—") + "</span><span>" + esc(sales) + "</span><span>" +
		esc(rupee(row.collections, true)) + "</span><span>" + esc(String(row.days_worked || 0)) + "</span><span>" +
		esc(String(row.days_missed || 0)) + "</span><span>" + esc(String(row.counters || 0)) + "</span><span>" +
		esc(strike) + "</span>" + close
	);
}

function drillTable(pack, key) {
	const row = (pack.rows || []).find((item) => item.key === key);
	const days = (row && row.daily) || [];
	if (!days.length) return "";
	const lines = days
		.map((day) => {
			const sales = day.sales == null ? "—" : rupee(day.sales, true);
			const strike = day.counters ? pct((day.productive / day.counters) * 100) : "—";
			return (
				'<div class="vans-report-row"><span>' + esc(prettyDate(day.date)) + "</span><span>" +
				esc(day.van) + "</span><span>" + esc(day.employee) + "</span><span>" + esc(sales) +
				"</span><span>" + esc(rupee(day.collections, true)) + "</span><span>" + esc(String(day.counters || 0)) +
				"</span><span>" + esc(strike) + "</span><span>" + esc(day.worked === "Yes" ? "Worked" : "Missed") + "</span></div>"
			);
		})
		.join("");
	return (
		'<div class="vans-report-table vans-drill"><div class="vans-report-row is-head"><span>Date</span><span>Van</span><span>Employee</span><span>Sales</span><span>Collections</span><span>Counters</span><span>Strike</span><span>Day</span></div>' +
		lines +
		"</div>"
	);
}

function exportReport(kind, state) {
	const view = state.view || "van";
	const pack = ((state.data && state.data.report) || {})[view] || { rows: [], totals: {} };
	const title = view === "employee" ? "Employee" : view === "territory" ? "Territory" : "Van";
	const header = [title, "Sales", "Collections", "Days worked", "Days missed", "Counters", "Strike"];
	const body = (pack.rows || []).concat(pack.totals || []).map((row) => [
		row.label || "",
		row.sales == null ? "" : String(row.sales),
		String(row.collections || 0),
		String(row.days_worked || 0),
		String(row.days_missed || 0),
		String(row.counters || 0),
		row.strike == null ? "" : String(row.strike),
	]);
	const summary = reportSummary(title, state, pack.totals || {});
	if (kind === "xlsx") {
		downloadBlob(new Blob(["\uFEFF" + [header].concat(body).map((row) => row.map(csvCell).join(",")).join("\n")], { type: "text/csv" }), "vans-" + view + ".csv");
		return;
	}
	const file = new File([simplePdf(summary, [header.join(" | ")].concat(body.map((row) => row.join(" | "))))], "vans-" + view + ".pdf", { type: "application/pdf" });
	if (kind === "share") {
		shareFile(file, summary);
		return;
	}
	downloadBlob(file, file.name);
}

function reportSummary(title, state, totals) {
	const sales = totals.sales == null ? "no item sales" : "Sales Rs " + totals.sales;
	return "Vans 360 " + title + "-wise, " + (state.start || "") + " to " + (state.end || "") + ". " + sales + ". Collections Rs " + (totals.collections || 0) + ".";
}

function csvCell(value) {
	const text = String(value == null ? "" : value);
	return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function downloadBlob(blob, name) {
	const link = document.createElement("a");
	link.href = URL.createObjectURL(blob);
	link.download = name;
	link.click();
}

function simplePdf(title, lines) {
	const text = [title].concat(lines).slice(0, 42).map((line) => String(line).replace(/[^\x20-\x7E]/g, " ").slice(0, 110));
	const stream = ["BT", "/F1 10 Tf", "36 560 Td", "14 TL", "(" + pdfEscape(text[0] || "") + ") Tj"]
		.concat(text.slice(1).map((line) => "T* (" + pdfEscape(line) + ") Tj"))
		.concat(["ET"])
		.join("\n");
	const objects = [
		"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj",
		"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj",
		"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj",
		"4 0 obj<< /Length " + stream.length + " >>stream\n" + stream + "\nendstream endobj",
		"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj",
	];
	let body = "%PDF-1.4\n";
	const xref = [0];
	objects.forEach((obj) => {
		xref.push(body.length);
		body += obj + "\n";
	});
	const start = body.length;
	body += "xref\n0 " + xref.length + "\n0000000000 65535 f \n";
	xref.slice(1).forEach((pos) => {
		body += String(pos).padStart(10, "0") + " 00000 n \n";
	});
	body += "trailer<< /Size " + xref.length + " /Root 1 0 R >>\nstartxref\n" + start + "\n%%EOF";
	return new Blob([body], { type: "application/pdf" });
}

function pdfEscape(value) {
	return String(value).replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
}

function shareFile(file, summary) {
	if (window.melliflousShareFile) {
		window.melliflousShareFile(file, summary);
		return;
	}
	downloadBlob(file, file.name);
	window.open("https://wa.me/?text=" + encodeURIComponent(summary), "_blank", "noopener");
}

function lastMonthAnchor() {
	const now = new Date();
	return isoDate(new Date(now.getFullYear(), now.getMonth() - 1, 1));
}

function kpi(label, value, path, tone, attrs) {
	return (
		'<button type="button" class="vans-kpi vans-tap ' + tone + '"' + (attrs || "") + '><span class="vans-kpi-label">' +
		icon(path) +
		"<span>" + esc(label) + '</span></span><span class="vans-kpi-value">' +
		esc(value) +
		"</span></button>"
	);
}

function sectionBlock(title, path, open, rows, fields, bodyOrOpen) {
	const html = typeof bodyOrOpen === "string" ? bodyOrOpen : null;
	const openAttrs = typeof bodyOrOpen === "function" ? bodyOrOpen : null;
	const list = rows || [];
	const count = html != null ? cashCount(html) : list.length;
	const body = html != null ? html : list.length ? items(list, fields, openAttrs) : emptyLine();
	return (
		'<section class="vans-section' + (open ? " is-open" : "") + '">' +
		'<button type="button" class="vans-section-toggle" aria-expanded="' + (open ? "true" : "false") + '">' +
		icon(path) +
		'<span class="vans-section-name">' + esc(title) + '</span><span class="vans-count">' + esc(String(count)) + "</span></button>" +
		'<div class="vans-section-body">' + body + "</div></section>"
	);
}

function cashHeading(cash) {
	const holders = Number(cash.holders);
	const count = Number.isFinite(holders) ? holders : (cash.balances || []).filter((row) => Number(row.balance) > 0).length;
	const month = cash.month != null ? cash.month : (cash.balances || []).reduce((sum, row) => sum + (Number(row.balance) || 0), 0);
	const allTime = cash.all_time != null ? " · All-time net " + rupee(cash.all_time, false) : "";
	return "Cash · " + count + " holders · " + rupee(month, false) + allTime;
}

function cashBody(cash, span) {
	const balances = cash.balances || [];
	const transfers = cash.transfers || [];
	if (!balances.length && !transfers.length) return emptyLine();
	return (
		"<h3>In hand</h3>" +
		(balances.length
			? items(balances, [
				{ label: "Holder", text: (row) => row.holder || "—" },
				{ label: "Cash in Hand", text: (row) => rupee(row.balance, true) },
			], () => listAttrs(span, "Cash Transfer", "posting_date"))
			: emptyLine()) +
		"<h3>Transfers</h3>" +
		(transfers.length
			? items(transfers, [
				{ label: "Date", text: (row) => prettyDate(row.posting_date) },
				{ label: "From", text: (row) => row.from_holder || "—" },
				{ label: "To", text: (row) => row.to_holder || row.to_bank || "—" },
				{ label: "Amount", text: (row) => rupee(row.amount, true) },
			], (row) => attr("data-doc", "Cash Transfer") + attr("data-name", row.name))
			: emptyLine())
	);
}

function cashCount(html) {
	return (html.match(/class="vans-item"/g) || []).length;
}

function items(rows, fields, openAttrs) {
	return rows
		.slice(0, 40)
		.map((row) => {
			const title = fields[0];
			const rest = fields
				.slice(1)
				.map((field) => "<div><dt>" + esc(field.label) + "</dt><dd>" + esc(field.text(row)) + "</dd></div>")
				.join("");
			const attrs = openAttrs ? openAttrs(row) : "";
			return '<button type="button" class="vans-item vans-tap"' + attrs + '><span class="vans-item-title">' + esc(title.text(row)) + "</span><dl>" + rest + "</dl></button>";
		})
		.join("");
}

function emptyLine() {
	return '<p class="vans-empty">' + icon("M12 8v4M12 16h.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z") + "<span>No reports yet for this period</span></p>";
}

function issueLabel(kind) {
	const names = {
		absent: "SR absent",
		"0%": "No sales",
		"<70% target": "Under 70% of target",
		mismatch: "Cash mismatch",
		"Future-dated": "Future-dated",
		idle: "Van idle",
		"frequent absence": "Often absent",
		"low strike": "Low strike rate",
	};
	return names[kind] || kind || "—";
}

function icon(path) {
	return '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' + path + '"/></svg>';
}

function rupee(value, short) {
	const number = Number(value);
	if (!Number.isFinite(number)) return "—";
	const sign = number < 0 ? "-" : "";
	const abs = Math.abs(number);
	if (short && abs >= 10000000) return sign + "₹" + trimNumber(abs / 10000000) + " Cr";
	if (short && abs >= 100000) return sign + "₹" + trimNumber(abs / 100000) + " L";
	return sign + "₹" + indianGroup(Math.round(abs));
}

function trimNumber(value) {
	return (Math.round(value * 100) / 100).toFixed(2).replace(/\.00$/, "").replace(/(\.\d)0$/, "$1");
}

function indianGroup(whole) {
	const text = String(whole);
	if (text.length <= 3) return text;
	const head = text.slice(0, -3);
	const tail = text.slice(-3);
	return head.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + tail;
}

function pct(value) {
	const number = Number(value);
	if (!Number.isFinite(number)) return "—";
	const rounded = Math.round(number * 10) / 10;
	return (rounded % 1 ? String(rounded) : String(rounded.toFixed(0))) + "%";
}

function prettyDate(value) {
	const text = String(value || "").slice(0, 10);
	const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
	if (!match) return value ? String(value) : "—";
	const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
	return String(Number(match[3])) + " " + months[Number(match[2]) - 1];
}

function todayISO() {
	const now = new Date();
	return isoDate(new Date(now.getFullYear(), now.getMonth(), now.getDate()));
}

function isoDate(day) {
	const month = String(day.getMonth() + 1).padStart(2, "0");
	const date = String(day.getDate()).padStart(2, "0");
	return day.getFullYear() + "-" + month + "-" + date;
}

function parseISO(value) {
	const parts = String(value || "").slice(0, 10).split("-");
	return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
}

function boundsFor(kind, anchor) {
	const day = parseISO(anchor);
	if (kind === "day") {
		const text = isoDate(day);
		return { start: text, end: text };
	}
	if (kind === "week") {
		const monday = new Date(day.getFullYear(), day.getMonth(), day.getDate() - ((day.getDay() + 6) % 7));
		const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);
		return { start: isoDate(monday), end: isoDate(sunday) };
	}
	const start = new Date(day.getFullYear(), day.getMonth(), 1);
	const end = new Date(day.getFullYear(), day.getMonth() + 1, 0);
	return { start: isoDate(start), end: isoDate(end) };
}

function shiftAnchor(anchor, kind, step) {
	const day = parseISO(anchor);
	if (kind === "day") day.setDate(day.getDate() + step);
	else if (kind === "week") day.setDate(day.getDate() + step * 7);
	else day.setMonth(day.getMonth() + step);
	return isoDate(day);
}

function rangeLabel(kind, start, end) {
	if (kind === "day") return prettyFull(start);
	if (kind === "month") {
		const day = parseISO(start);
		const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
		return months[day.getMonth()] + " " + day.getFullYear();
	}
	const from = parseISO(start);
	const to = parseISO(end);
	const short = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
	if (from.getMonth() === to.getMonth() && from.getFullYear() === to.getFullYear()) {
		return from.getDate() + "-" + to.getDate() + " " + short[from.getMonth()] + " " + from.getFullYear();
	}
	return prettyFull(start) + " – " + prettyFull(end);
}

function prettyFull(value) {
	const day = parseISO(value);
	const short = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
	return day.getDate() + " " + short[day.getMonth()] + " " + day.getFullYear();
}

function attr(name, value) {
	if (value == null || value === "") return "";
	return " " + name + '="' + esc(value) + '"';
}

function listAttrs(span, doctype, dateField) {
	return (
		attr("data-list", doctype) +
		attr("data-datefield", dateField) +
		attr("data-from", span && span.start) +
		attr("data-to", span && span.end) +
		attr("data-company", span && span.company) +
		attr("data-division", span && span.division)
	);
}

function openDrill(node) {
	if (!window.frappe || !frappe.set_route) return;
	const doc = node.dataset.doc;
	const name = node.dataset.name;
	if (doc && name) {
		if (window.melliflousOpenDoc) window.melliflousOpenDoc(doc, name);
		else frappe.set_route("Form", doc, name);
		return;
	}
	const list = node.dataset.list;
	if (!list) return;
	const filters = {};
	if (node.dataset.company) filters.company = node.dataset.company;
	if (node.dataset.division) filters.division = node.dataset.division;
	if (node.dataset.van) filters.van = node.dataset.van;
	if (node.dataset.customVan) filters.custom_van = node.dataset.customVan;
	if (node.dataset.worked) filters.worked_by = node.dataset.worked;
	const from = node.dataset.from;
	const to = node.dataset.to;
	const dateField = node.dataset.datefield || "date";
	if (from && to) filters[dateField] = ["Between", [from, to]];
	if (node.dataset.workedFlag) filters.worked = ["!=", "No"];
	if (node.dataset.mismatch) filters.mismatch = [">", 0];
	if (node.dataset.outlets) filters.new_outlets = [">", 0];
	frappe.route_options = filters;
	frappe.set_route("List", list);
}

function esc(value) {
	const text = String(value == null ? "" : value);
	if (typeof window !== "undefined" && window.frappe && frappe.utils && frappe.utils.escape_html) return frappe.utils.escape_html(text);
	return text.replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
}

const VANS_CSS = `
.vans-360-page .page-head {
	position: relative !important;
	top: auto !important;
	height: auto !important;
	z-index: 2;
	background: #f8f8f8 !important;
	border-bottom: 1px solid #e7e5e4;
}
.vans-360-page .page-title,
.vans-360-page .title-area,
.vans-360-page .title-text {
	display: flex;
	align-items: center;
	min-height: 0;
	overflow: visible;
}
.vans-360-mark { display: inline-flex; width: 22px; height: 22px; margin-right: 8px; color: #44403c; flex: 0 0 auto; }
.vans-360-mark svg { width: 22px; height: 22px; }
.vans-360-page .layout-main-section { margin-top: 0 !important; background: transparent; border: 0; box-shadow: none; }
.vans-360 { padding: 12px 12px 80px; color: #1c1917; max-width: 1080px; }
.vans-actions, .vans-toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.vans-actions .vans-btn { flex: 1 1 calc(50% - 8px); }
.vans-actions { margin-bottom: 12px; }
.vans-btn, .vans-filter-toggle {
	min-height: 44px;
	padding: 0 14px;
	border-radius: 12px;
	border: 1px solid #d6d3d1;
	background: #fff;
	color: #1c1917;
	font-weight: 700;
	font-size: 14px;
	cursor: pointer;
}
.vans-btn:hover, .vans-filter-toggle:hover, .vans-step:hover { border-color: #a8a29e; }
.vans-btn:active, .vans-filter-toggle:active, .vans-step:active { background: #f5f5f4; }
.vans-btn-solid { background: #1c1917; color: #fff; border-color: #1c1917; }
.vans-text-link { color: #44403c; font-size: 13px; font-weight: 600; margin-left: auto; }
.vans-toolbar { margin-bottom: 10px; }
.vans-period { display: flex; flex: 1 1 220px; padding: 3px; border-radius: 999px; background: #efefef; }
.vans-view { display: flex; flex-wrap: wrap; gap: 6px; }
.vans-period button, .vans-kind button, .vans-view button {
	flex: 1;
	min-height: 44px;
	border: 0;
	border-radius: 999px;
	background: transparent;
	color: #44403c;
	font-weight: 700;
	cursor: pointer;
}
.vans-period button.is-on, .vans-kind button.is-on, .vans-view button.is-on { background: #fff; color: #1c1917; box-shadow: 0 1px 2px rgba(28, 25, 23, 0.08); }
.vans-report { margin-top: 16px; }
.vans-report-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.vans-report-bar h2 { margin: 0 8px 0 0; font-size: 1.05rem; }
.vans-report-table { margin-top: 8px; overflow-x: auto; }
.vans-report-row { display: grid; grid-template-columns: 1.4fr repeat(6, minmax(4.5rem, 1fr)); gap: 8px; align-items: center; width: 100%; min-height: 44px; padding: 0; border: 0; border-bottom: 1px solid #e7e5e4; background: transparent; text-align: left; font: inherit; color: inherit; }
.vans-report-row.is-head, .vans-report-row.is-total { font-weight: 700; }
.vans-drill .vans-report-row { grid-template-columns: repeat(8, minmax(4.5rem, 1fr)); }
.vans-custom { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.vans-custom input { min-height: 44px; font-size: 16px; }
.vans-range { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 0 0 8px; }
.vans-kind { display: flex; flex: 1 1 220px; padding: 3px; border-radius: 999px; background: #efefef; }
.vans-picker { display: flex; flex: 1 1 220px; align-items: center; gap: 8px; }
.vans-step, .vans-date, .vans-month {
	min-height: 44px;
	border: 1px solid #d6d3d1;
	border-radius: 12px;
	background: #fff;
	color: #1c1917;
	font-size: 16px;
}
.vans-step { width: 44px; font-size: 22px; cursor: pointer; }
.vans-date, .vans-month { flex: 1; padding: 0 10px; }
.vans-range-label { flex: 1 1 100%; margin: 0; font-weight: 800; color: #1c1917; }
.vans-filter-panel { display: grid; gap: 8px; margin: 0 0 12px; }
.vans-filter-panel[hidden] { display: none !important; }
.vans-kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 10px; }
.vans-kpi, .vans-section {
	background: #fff;
	border: 1px solid #e7e5e4;
	border-radius: 16px;
	box-shadow: 0 1px 2px rgba(28, 25, 23, 0.05), 0 8px 20px rgba(28, 25, 23, 0.04);
}
.vans-warn { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.vans-owner { min-height: 44px; padding: 0 14px; border: 0; border-radius: 999px; background: #fff4e5; color: #9a3412; font: inherit; font-weight: 700; cursor: pointer; }
.vans-kpi { display: flex; flex-direction: column; align-items: stretch; width: 100%; min-height: 44px; padding: 12px; min-width: 0; text-align: left; font: inherit; color: inherit; cursor: pointer; }
.vans-kpi:hover, .vans-item:hover { border-color: #a8a29e; }
.vans-kpi:active, .vans-item:active { background: #f5f5f4; }
.vans-kpi-wide { margin-top: 4px; }
.vans-kpi-label, .vans-section-toggle { display: flex; align-items: center; gap: 6px; color: #44403c; font-size: 12px; font-weight: 700; }
.vans-kpi-label svg, .vans-section-toggle svg { flex: 0 0 auto; }
.vans-kpi-value { margin-top: 8px; font-size: 1.35rem; font-weight: 800; line-height: 1.15; letter-spacing: -0.02em; color: #1c1917; overflow-wrap: anywhere; }
.vans-kpi-note { margin: 6px 0 8px; color: #57534e; font-size: 13px; }
.vans-bar { height: 8px; border-radius: 999px; background: #e7e5e4; overflow: hidden; }
.vans-bar span { display: block; height: 100%; background: #44403c; }
.vans-kpi.is-good { border-top: 3px solid #15803d; }
.vans-kpi.is-good .vans-bar span { background: #15803d; }
.vans-kpi.is-warn { border-top: 3px solid #b45309; }
.vans-kpi.is-warn .vans-bar span { background: #b45309; }
.vans-kpi.is-bad { border-top: 3px solid #b91c1c; }
.vans-kpi.is-bad .vans-bar span { background: #b91c1c; }
.vans-section { margin-top: 10px; overflow: hidden; }
.vans-section-toggle {
	width: 100%;
	min-height: 48px;
	padding: 10px 12px;
	border: 0;
	background: transparent;
	text-align: left;
	font-size: 15px;
	color: #1c1917;
	cursor: pointer;
}
.vans-section-name { flex: 1; text-align: left; }
.vans-count { flex: 0 0 auto; min-width: 1.5rem; padding: 2px 8px; border-radius: 999px; background: #efefef; color: #44403c; font-size: 12px; text-align: center; }
.vans-section-body { display: none; padding: 0 12px 12px; }
.vans-section.is-open .vans-section-body { display: block; }
.vans-section h3 { margin: 8px 0; font-size: 13px; color: #57534e; }
.vans-item { display: block; width: 100%; min-height: 44px; padding: 10px 0; border: 0; border-top: 1px solid #e7e5e4; border-radius: 0; background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.vans-item-title { font-weight: 800; margin-bottom: 6px; }
.vans-item dl { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 12px; margin: 0; }
.vans-item dt { font-size: 11px; color: #57534e; font-weight: 600; }
.vans-item dd { margin: 0; font-weight: 700; color: #1c1917; overflow-wrap: anywhere; }
.vans-untagged { color: #78716c; }
.vans-empty { display: flex; align-items: center; gap: 8px; margin: 8px 0; color: #57534e; font-size: 14px; }
.vans-empty svg { flex: 0 0 auto; }
@media (min-width: 800px) {
	.vans-kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
	.vans-actions .vans-btn { flex: 0 1 auto; }
	.vans-360 { padding-left: 16px; padding-right: 16px; }
}
[data-theme="dark"] .vans-360 { color: #f5f5f4; }
[data-theme="dark"] .vans-kpi,
[data-theme="dark"] .vans-section,
[data-theme="dark"] .vans-btn,
[data-theme="dark"] .vans-filter-toggle { background: #292524; border-color: #44403c; color: #f5f5f4; }
[data-theme="dark"] .vans-btn-solid { background: #f5f5f4; color: #1c1917; }
[data-theme="dark"] .vans-kpi-value,
[data-theme="dark"] .vans-item dd,
[data-theme="dark"] .vans-section-toggle { color: #f5f5f4; }
[data-theme="dark"] .vans-360-page .page-head { background: #1c1917 !important; border-bottom-color: #44403c; }
`;
