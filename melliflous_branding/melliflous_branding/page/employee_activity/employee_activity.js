// One activity log. Names on Distributor 360 and Vans 360 open this page.
frappe.pages["employee-activity"] = frappe.pages["employee-activity"] || {};
frappe.pages["employee-activity"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Employee activity"), single_column: true });
	wrapper.classList.add("employee-activity-page");
	ensureActivityStyle();
	const asked = (frappe.route_options && frappe.route_options.person) || "";
	if (frappe.route_options) delete frappe.route_options.person;
	const state = { person: asked, kind: "month", anchor: activityToday() };
	const root = document.createElement("div");
	root.className = "emp-activity";
	page.main.append(root);
	root.innerHTML =
		'<div class="emp-toolbar">' +
		'<button type="button" class="emp-back">People</button>' +
		'<div class="emp-period" role="group">' +
		'<button type="button" data-kind="day">Day</button>' +
		'<button type="button" data-kind="week">Week</button>' +
		'<button type="button" data-kind="month" class="is-on">Month</button>' +
		"</div></div>" +
		'<div class="emp-picker">' +
		'<button type="button" class="emp-step" data-step="-1" aria-label="' + esc(__("Previous")) + '">‹</button>' +
		'<input class="emp-date" type="date" aria-label="' + esc(__("Date")) + '">' +
		'<input class="emp-month" type="month" aria-label="' + esc(__("Month")) + '" hidden>' +
		'<button type="button" class="emp-step" data-step="1" aria-label="' + esc(__("Next")) + '">›</button>' +
		"</div>" +
		'<p class="emp-label"></p>' +
		'<div class="emp-results"></div>';
	const results = root.querySelector(".emp-results");
	const dateInput = root.querySelector(".emp-date");
	const monthInput = root.querySelector(".emp-month");

	root.addEventListener("click", (event) => {
		const back = event.target.closest(".emp-back");
		if (back) {
			state.person = "";
			load();
			return;
		}
		const kind = event.target.closest("[data-kind]");
		if (kind) {
			state.kind = kind.dataset.kind;
			sync();
			load();
			return;
		}
		const step = event.target.closest("[data-step]");
		if (step) {
			state.anchor = activityShift(state.anchor, state.kind, Number(step.dataset.step));
			sync();
			load();
			return;
		}
		const person = event.target.closest("[data-person]");
		if (person) {
			state.person = person.dataset.person;
			load();
			return;
		}
		const doc = event.target.closest("[data-doc]");
		if (doc && doc.dataset.name) {
			frappe.set_route("Form", doc.dataset.doc, doc.dataset.name);
		}
	});
	dateInput.addEventListener("change", () => {
		if (!dateInput.value) return;
		state.anchor = dateInput.value;
		sync();
		load();
	});
	monthInput.addEventListener("change", () => {
		if (!monthInput.value) return;
		state.anchor = monthInput.value + "-01";
		sync();
		load();
	});

	function sync() {
		const bounds = activityBounds(state.kind, state.anchor);
		state.start = bounds.start;
		state.end = bounds.end;
		root.querySelectorAll("[data-kind]").forEach((button) => {
			button.classList.toggle("is-on", button.dataset.kind === state.kind);
		});
		dateInput.hidden = state.kind === "month";
		monthInput.hidden = state.kind !== "month";
		dateInput.value = state.anchor;
		monthInput.value = state.anchor.slice(0, 7);
		root.querySelector(".emp-label").textContent = activityLabel(state.kind, bounds.start, bounds.end);
	}

	function load() {
		sync();
		results.innerHTML = '<p class="emp-empty">' + esc(__("Loading…")) + "</p>";
		frappe.call({
			method: "melliflous_branding.activity_records.employee_activity",
			args: { person: state.person, preset: "Custom", start: state.start, end: state.end },
			callback(response) {
				drawActivity(results, (response && response.message) || {}, state.person);
			},
			error() {
				results.innerHTML = '<p class="emp-empty">' + esc(__("Could not load activity.")) + "</p>";
			},
		});
	}

	sync();
	load();
};

function drawActivity(host, data, selected) {
	if (!selected) {
		const people = data.people || [];
		if (!people.length) {
			host.innerHTML = '<p class="emp-empty">' + esc(__("No employees to show.")) + "</p>";
			return;
		}
		host.innerHTML = people
			.map(
				(row) =>
					'<button type="button" class="emp-person" data-person="' +
					esc(row.person) +
					'"><strong>' +
					esc(row.label) +
					'</strong><span>' +
					esc(row.kind || "") +
					"</span></button>"
			)
			.join("");
		return;
	}
	const events = data.events || [];
	const title = '<h2 class="emp-who">' + esc(data.person || selected) + "</h2>";
	if (!events.length) {
		host.innerHTML = title + '<p class="emp-empty">' + esc(__("No activity in this period.")) + "</p>";
		return;
	}
	host.innerHTML =
		title +
		events
			.map((row) => {
				const open = row.doctype && row.name && row.doctype !== "Activity Log";
				const tag = open ? "button" : "div";
				const attrs = open ? ' type="button" data-doc="' + esc(row.doctype) + '" data-name="' + esc(row.name) + '"' : "";
				return (
					"<" + tag + ' class="emp-event"' + attrs + "><strong>" +
					esc(row.action || "") +
					"</strong><span>" +
					esc(row.title || row.name || "") +
					"</span><em>" +
					esc(String(row.when || "").replace("T", " ").slice(0, 16)) +
					"</em></" + tag + ">"
				);
			})
			.join("");
}

function activityToday() {
	const now = new Date();
	return activityISO(new Date(now.getFullYear(), now.getMonth(), now.getDate()));
}

function activityISO(day) {
	return day.getFullYear() + "-" + String(day.getMonth() + 1).padStart(2, "0") + "-" + String(day.getDate()).padStart(2, "0");
}

function activityParse(value) {
	const parts = String(value || "").slice(0, 10).split("-");
	return new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
}

function activityBounds(kind, anchor) {
	const day = activityParse(anchor);
	if (kind === "day") {
		const text = activityISO(day);
		return { start: text, end: text };
	}
	if (kind === "week") {
		const monday = new Date(day.getFullYear(), day.getMonth(), day.getDate() - ((day.getDay() + 6) % 7));
		const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);
		return { start: activityISO(monday), end: activityISO(sunday) };
	}
	const start = new Date(day.getFullYear(), day.getMonth(), 1);
	const end = new Date(day.getFullYear(), day.getMonth() + 1, 0);
	return { start: activityISO(start), end: activityISO(end) };
}

function activityShift(anchor, kind, step) {
	const day = activityParse(anchor);
	if (kind === "day") day.setDate(day.getDate() + step);
	else if (kind === "week") day.setDate(day.getDate() + step * 7);
	else day.setMonth(day.getMonth() + step);
	return activityISO(day);
}

function activityLabel(kind, start, end) {
	const short = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
	const full = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
	const from = activityParse(start);
	const to = activityParse(end);
	if (kind === "day") return from.getDate() + " " + short[from.getMonth()] + " " + from.getFullYear();
	if (kind === "month") return full[from.getMonth()] + " " + from.getFullYear();
	if (from.getMonth() === to.getMonth()) return from.getDate() + "-" + to.getDate() + " " + short[from.getMonth()] + " " + from.getFullYear();
	return from.getDate() + " " + short[from.getMonth()] + " – " + to.getDate() + " " + short[to.getMonth()] + " " + to.getFullYear();
}

function esc(value) {
	return String(value == null ? "" : value)
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;");
}

function ensureActivityStyle() {
	if (document.getElementById("employee-activity-style")) return;
	const style = document.createElement("style");
	style.id = "employee-activity-style";
	style.textContent = `
.employee-activity-page .page-head { position: relative !important; top: auto !important; height: auto !important; background: #f8f8f8 !important; }
.emp-activity { padding: 12px 12px 80px; color: #1c1917; max-width: 760px; }
.emp-toolbar, .emp-picker, .emp-period { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.emp-period { flex: 1; padding: 3px; border-radius: 999px; background: #efefef; }
.emp-back, .emp-step, .emp-date, .emp-month, .emp-person, .emp-event, .emp-period button {
	min-height: 44px; border-radius: 12px; border: 1px solid #d6d3d1; background: #fff; color: #1c1917; cursor: pointer; font-weight: 700;
}
.emp-period button { flex: 1; border: 0; background: transparent; border-radius: 999px; }
.emp-period button.is-on { background: #fff; }
.emp-step { width: 44px; font-size: 22px; }
.emp-date, .emp-month { flex: 1; font-size: 16px; padding: 0 10px; }
.emp-label { font-weight: 800; margin: 8px 0; }
.emp-person, .emp-event { display: flex; width: 100%; align-items: center; gap: 8px; text-align: left; margin-top: 8px; padding: 8px 12px; font: inherit; }
.emp-person span, .emp-event em { margin-left: auto; color: #57534e; font-style: normal; font-weight: 600; font-size: 13px; }
.emp-who { margin: 8px 0; font-size: 1.2rem; }
.emp-empty { color: #57534e; }
.emp-person:active, .emp-event:active, .emp-back:active { background: #f5f5f4; }
`;
	document.head.appendChild(style);
}
