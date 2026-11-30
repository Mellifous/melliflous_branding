frappe.pages["team"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Team"), single_column: true });
	ensureTeamStyle();
	const root = document.createElement("div");
	root.className = "team-day";
	page.main.append(root);
	const state = { rows: [], pending: [], waiting: [], open: "" };

	root.addEventListener("click", (event) => {
		const activity = event.target.closest("[data-activity]");
		if (activity) {
			frappe.route_options = { person: activity.dataset.activity };
			frappe.set_route("employee-activity");
			return;
		}
		const person = event.target.closest("[data-employee]");
		if (person) {
			state.open = state.open === person.dataset.employee ? "" : person.dataset.employee;
			draw();
			return;
		}
		const approve = event.target.closest("[data-approve]");
		if (approve) {
			frappe.call({
				method: "melliflous_branding.team_records.approve_pin",
				args: { name: approve.dataset.approve },
				callback: () => load(),
			});
			return;
		}
		const punch = event.target.closest("[data-punch]");
		if (punch) {
			const method = punch.dataset.punch === "reject" ? "reject_checkin" : "approve_checkin";
			frappe.call({
				method: "melliflous_branding.team_records." + method,
				args: { name: punch.dataset.name },
				callback: () => load(),
			});
		}
	});

	function load() {
		frappe.call({
			method: "melliflous_branding.team_records.team_today",
			callback(response) {
				const data = (response && response.message) || {};
				state.rows = data.rows || [];
				state.pending = data.pending_pins || [];
				state.waiting = data.pending_punches || [];
				state.day = data.day || "";
				draw();
			},
		});
	}

	function draw() {
		const filed = state.rows.filter((row) => row.filed).length;
		const people = state.rows
			.map((row) => {
				const detail = state.open === row.employee ? personDetail(row) : "";
				return (
					'<article class="team-card">' +
					'<button type="button" class="team-person" data-employee="' + esc(row.employee) + '">' +
					"<strong>" + esc(row.label) + "</strong>" +
					"<span>" + esc(row.staff_kind) + "</span>" +
					'<span class="' + (row.filed ? "is-in" : "is-out") + '">' + (row.filed ? esc(__("Report in")) : esc(__("Missing"))) + "</span>" +
					"<span>" + esc(row.check_in || "—") + " – " + esc(row.check_out || "—") + "</span>" +
					"<span>" + esc(__("Tasks")) + " " + esc(String(row.open_tasks || 0)) +
					(row.overdue_tasks ? " · " + esc(__("Overdue")) + " " + esc(String(row.overdue_tasks)) : "") +
					"</span></button>" + detail + "</article>"
				);
			})
			.join("");
		const waiting = (state.waiting || [])
			.map((row) => {
				const photo = row.photo ? '<img alt="" src="' + esc(row.photo) + '">' : "";
				const map = row.latitude != null && row.longitude != null
					? '<a href="https://www.google.com/maps?q=' + encodeURIComponent(row.latitude + "," + row.longitude) + '" target="_blank" rel="noopener">' +
						esc(__("Map")) + "</a>"
					: "";
				return (
					'<li><strong>' + esc(row.employee_name || row.employee) + "</strong> " +
					esc(row.log_type || "") + " · " + esc(row.place || "") +
					"<span>" + esc(__("Distance")) + " " + esc(String(row.distance == null ? "—" : row.distance)) + " m</span>" +
					"<span>" + esc(__("Accuracy")) + " " + esc(String(row.accuracy == null ? "—" : row.accuracy)) + " m</span>" +
					photo + map +
					'<button type="button" data-punch="approve" data-name="' + esc(row.name) + '">' + esc(__("Approve")) + "</button>" +
					'<button type="button" data-punch="reject" data-name="' + esc(row.name) + '">' + esc(__("Reject")) + "</button></li>"
				);
			})
			.join("");
		const pins = state.pending
			.map(
				(pin) =>
					'<li><span>' + esc(pin.place_name) + "</span> <button type=\"button\" data-approve=\"" +
					esc(pin.name) + '">' + esc(__("Approve")) + "</button></li>"
			)
			.join("");
		root.innerHTML =
			"<p class=\"team-count\">" + esc(state.day || "") + " · " + filed + "/" + state.rows.length + " " + esc(__("reports in")) + "</p>" +
			'<div class="team-list">' + (people || "<p>" + esc(__("No active employees.")) + "</p>") + "</div>" +
			(waiting ? "<h2>" + esc(__("Weak GPS")) + "</h2><ul class=\"team-pins team-waiting\">" + waiting + "</ul>" : "") +
			(pins ? "<h2>" + esc(__("Pins waiting")) + "</h2><ul class=\"team-pins\">" + pins + "</ul>" : "");
	}

	function personDetail(row) {
		const report = row.report_name
			? '<a href="/desk/Form/' + encodeURIComponent(row.report_doctype) + "/" + encodeURIComponent(row.report_name) + '">' +
				esc(__("Open report")) + "</a>"
			: "<span>" + esc(__("No report yet")) + "</span>";
		const photo = row.photo ? '<img alt="" src="' + esc(row.photo) + '">' : "";
		const activity =
			'<button type="button" class="team-link" data-activity="' + esc(row.person) + '">' +
			esc(__("Employee activity")) + "</button>";
		return (
			'<div class="team-detail"><p>' + esc(row.place || __("No punch")) + "</p>" + photo +
			"<p>" + report + "</p><p>" + activity + "</p></div>"
		);
	}

	load();
};

function ensureTeamStyle() {
	if (document.getElementById("team-day-style")) return;
	const style = document.createElement("style");
	style.id = "team-day-style";
	style.textContent =
		".team-day{max-width:720px}.team-person,.team-pins button,.team-link{min-height:44px;font-size:16px}" +
		".team-person{display:grid;grid-template-columns:1.4fr .8fr .7fr .8fr 1fr;gap:8px;width:100%;align-items:center;text-align:left;border:0;border-bottom:1px solid #e7e5e4;background:#fff;padding:8px}" +
		".team-card .is-out{color:#b45309}.team-card .is-in{color:#15803d}.team-detail{padding:8px 8px 16px}.team-detail img{max-width:160px;border-radius:8px}" +
		".team-pins{list-style:none;padding:0}.team-pins li{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;min-height:44px}.team-waiting img{max-width:120px;border-radius:8px}";
	document.head.appendChild(style);
}

function esc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}
