frappe.pages["team"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Attendance"), single_column: true });
	wrapper.classList.add("team-page");
	ensureTeamStyle();
	const root = document.createElement("div");
	root.className = "team-day";
	page.main.append(root);
	const mine = document.createElement("div");
	const board = document.createElement("div");
	root.append(mine, board);
	if (window.melliflousMountAttendance) window.melliflousMountAttendance(mine);
	const state = { rows: [], pending: [], waiting: [], open: "", company: "" };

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
			const args = { name: punch.dataset.name };
			if (punch.dataset.punch === "reject") {
				const reason = window.prompt(__("Why are you rejecting this?"));
				if (!reason) return;
				args.reason = reason;
			}
			const method = punch.dataset.punch === "reject" ? "reject_checkin" : "approve_checkin";
			frappe.call({
				method: "melliflous_branding.team_records." + method,
				args: args,
				callback: () => load(),
			});
			return;
		}
		if (event.target.closest("[data-mark]")) {
			const employee = board.querySelector(".mark-employee");
			const day = board.querySelector(".mark-day");
			const kind = board.querySelector(".mark-type");
			const note = board.querySelector(".mark-note");
			frappe.call({
				method: "melliflous_branding.team_records.mark_attendance",
				args: {
					employee: employee ? employee.value : "",
					day: day ? day.value : "",
					log_type: kind ? kind.value : "IN",
					note: note ? note.value : "",
				},
				callback() {
					if (note) note.value = "";
					load();
				},
			});
		}
	});

	root.addEventListener("change", (event) => {
		if (!event.target.classList.contains("team-company")) return;
		state.company = event.target.value || "";
		load();
	});

	function load() {
		frappe.call({
			method: "melliflous_branding.team_records.team_today",
			args: { company: state.company || "" },
			callback(response) {
				const data = (response && response.message) || {};
				state.rows = data.rows || [];
				state.pending = data.pending_pins || [];
				state.waiting = data.pending_punches || [];
				state.day = data.day || "";
				state.companies = data.companies || [];
				state.counts = data.counts || {};
				state.empty = data.empty_reason || "";
				state.can_mark = !!data.can_mark;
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
					'<span class="team-name">' + esc(row.label) + "</span>" +
					'<span class="team-meta">' + esc(row.staff_kind) + "</span>" +
					'<span class="team-flag ' + (row.filed ? "is-in" : "is-out") + '">' + (row.filed ? esc(__("Report in")) : esc(__("Missing"))) + "</span>" +
					'<span class="team-meta">' + esc(row.check_in || "—") + " – " + esc(row.check_out || "—") + "</span>" +
					'<span class="team-meta">' + esc(__("Tasks")) + " " + esc(String(row.open_tasks || 0)) +
					(row.overdue_tasks ? " · " + esc(__("Overdue")) + " " + esc(String(row.overdue_tasks)) : "") +
					"</span>" +
					(row.needs_photo ? '<span class="team-warn">' + esc(__("Upload employee photo")) + "</span>" : "") +
					"</button>" + detail + "</article>"
				);
			})
			.join("");
		const waiting = (state.waiting || [])
			.map((row) => {
				const live = row.photo ? '<img alt="' + esc(__("Live photo")) + '" src="' + esc(row.photo) + '">' : "";
				const reference = row.reference_photo
					? '<img alt="' + esc(__("Employee photo")) + '" src="' + esc(row.reference_photo) + '">'
					: '<span class="team-warn">' + esc(__("Upload employee photo")) + "</span>";
				const map = row.latitude != null && row.longitude != null
					? '<a href="https://www.google.com/maps?q=' + encodeURIComponent(row.latitude + "," + row.longitude) + '" target="_blank" rel="noopener">' +
						esc(__("Map")) + "</a>"
					: "";
				const score = row.face_match_score == null ? "" : " · " + esc(String(row.face_match_score));
				return (
					'<li><strong>' + esc(row.employee_name || row.employee) + "</strong> " +
					esc(row.log_type || "") + " · " + esc(row.place || "") +
					"<span>" + esc(row.hold_reason || __("Waiting for approval")) + "</span>" +
					"<span>" + esc(row.face_match_status || "") + score + "</span>" +
					"<span>" + esc(__("Distance")) + " " + esc(String(row.distance == null ? "—" : row.distance)) + " m</span>" +
					"<span>" + esc(__("Accuracy")) + " " + esc(String(row.accuracy == null ? "—" : row.accuracy)) + " m</span>" +
					'<span class="team-pair">' + live + reference + "</span>" + map +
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
		const options = ['<option value="">' + esc(__("All companies")) + "</option>"]
			.concat((state.companies || []).map((name) => '<option value="' + esc(name) + '">' + esc(name) + "</option>"))
			.join("");
		const counts = Object.keys(state.counts || {})
			.map((name) => esc(name) + " " + esc(String(state.counts[name])))
			.join(", ");
		const empty = state.empty || __("No active employees.");
		const markPeople = (state.rows || [])
			.map((row) => '<option value="' + esc(row.employee) + '">' + esc(row.label) + "</option>")
			.join("");
		const manual = state.can_mark
			? "<h2>" + esc(__("Mark attendance")) + "</h2>" +
				'<div class="team-mark">' +
				'<select class="mark-employee">' + markPeople + "</select>" +
				'<input class="mark-day" type="date" value="' + esc(state.day || "") + '">' +
				'<select class="mark-type"><option value="IN">' + esc(__("Check in")) + '</option><option value="OUT">' + esc(__("Check out")) + "</option></select>" +
				'<input class="mark-note" placeholder="' + esc(__("Why you are marking this")) + '">' +
				'<button type="button" data-mark="1">' + esc(__("Mark attendance")) + "</button></div>"
			: "";
		board.innerHTML =
			'<label class="team-filter">' + esc(__("Company")) +
			' <select class="team-company">' + options + "</select></label>" +
			"<p class=\"team-count\">" + esc(state.day || "") + " · " + filed + "/" + state.rows.length + " " + esc(__("reports in")) + "</p>" +
			(counts ? "<p class=\"team-counts\">" + esc(__("Active")) + ": " + counts + "</p>" : "") +
			'<div class="team-list">' + (people || "<p class=\"team-empty\">" + esc(empty) + "</p>") + "</div>" +
			(waiting ? "<h2>" + esc(__("Waiting for approval")) + "</h2><ul class=\"team-pins team-waiting\">" + waiting + "</ul>" : "") +
			manual +
			(pins ? "<h2>" + esc(__("Pins waiting")) + "</h2><ul class=\"team-pins\">" + pins + "</ul>" : "");
		const companyPick = board.querySelector(".team-company");
		if (companyPick) companyPick.value = state.company || "";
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
	style.textContent = `
.team-page .page-head { position: relative !important; top: auto !important; height: auto !important; background: #f8f8f8 !important; border-bottom: 1px solid #e7e5e4; }
.team-page .layout-main-section { margin-top: 0 !important; background: transparent; border: 0; box-shadow: none; }
.team-day { padding: 12px 12px 80px; color: #1c1917; max-width: 760px; }
.team-count { font-weight: 800; margin: 8px 0; }
.team-filter, .team-counts, .team-empty { color: #57534e; }
.team-company, .team-mark select, .team-mark input, .team-mark button { min-height: 44px; font-size: 16px; }
.team-mark { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.team-person, .team-pins button, .team-link {
	min-height: 44px; border-radius: 12px; border: 1px solid #d6d3d1; background: #fff; color: #1c1917;
	font-weight: 700; font-size: 16px; cursor: pointer;
}
.team-person { display: flex; flex-wrap: wrap; width: 100%; align-items: center; gap: 8px; text-align: left; margin-top: 8px; padding: 8px 12px; font: inherit; }
.team-name { font-weight: 800; }
.team-meta { color: #57534e; font-weight: 600; font-size: 13px; }
.team-flag { margin-left: auto; }
.team-flag.is-out { color: #b45309; }
.team-flag.is-in { color: #15803d; }
.team-detail { padding: 8px 12px 16px; }
.team-detail img, .team-waiting img { width: 96px; height: 96px; object-fit: cover; border-radius: 8px; }
.team-pair { display: flex; gap: 8px; align-items: center; }
.team-warn { color: #b45309; font-weight: 700; }
.team-pins { list-style: none; padding: 0; margin: 0; }
.team-pins li { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 44px; margin-top: 8px; }
.team-person:active, .team-pins button:active, .team-link:active { background: #f5f5f4; }
`;
	document.head.appendChild(style);
}

function esc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}
