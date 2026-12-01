// My Desk. One person's tasks, notes, meetings, mail, and reports.
frappe.pages["my-desk"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My Desk"), single_column: true });
	const style = document.createElement("style");
	style.textContent = [
		".my-desk{display:flex;flex-direction:column;gap:12px;max-width:720px;padding-bottom:72px;color:#1c1917}",
		".my-desk section{border:1px solid #ead9c8;border-radius:16px;padding:12px;background:#fffaf3}",
		".my-desk h2{margin:0 0 8px;font-size:18px}",
		".my-desk button,.my-desk select,.my-desk input,.my-desk textarea{min-height:44px;font-size:16px}",
		".my-desk textarea{min-height:88px;width:100%}",
		".my-desk .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
		".my-desk .chips{display:flex;gap:8px;flex-wrap:wrap}",
		".my-desk .chip{border:1px solid #d6d3d1;border-radius:999px;background:#fff;padding:8px 12px;min-height:44px}",
		".my-desk .chip.is-on{background:#1c1917;color:#fff;border-color:#1c1917}",
		".my-desk .person{display:flex;gap:12px;align-items:center}",
		".my-desk img{width:64px;height:64px;object-fit:cover;border-radius:50%}",
		".my-desk .meta{color:#57534e}",
		".my-desk .task{display:flex;justify-content:space-between;gap:8px;align-items:center;min-height:44px;border-top:1px solid #ead9c8;padding:8px 0}",
		".my-desk a{font-weight:700}",
	].join("");
	document.head.appendChild(style);
	const root = document.createElement("div");
	root.className = "my-desk";
	page.main.append(root);
	const state = { person: "", chip: "pending", data: null };

	function load() {
		frappe.call({
			method: "melliflous_branding.desk_home_records.load_desk",
			args: { person: state.person || "" },
			callback(response) {
				state.data = (response && response.message) || {};
				state.person = state.data.person || state.person;
				draw();
			},
			error() {
				root.innerHTML = "<p>" + frappe.utils.escape_html(__("Not permitted")) + "</p>";
			},
		});
	}

	function draw() {
		const data = state.data || {};
		const profile = data.profile || {};
		root.innerHTML = "";
		if (data.can_pick) root.appendChild(picker(data.people || []));
		root.appendChild(profileCard(profile));
		root.appendChild(taskCard(data));
		root.appendChild(reminderCard(data.reminders || []));
		root.appendChild(noteCard(data.note || {}));
		root.appendChild(meetingCard(data.meetings || [], data.people || []));
		root.appendChild(mailCard(data.emails || []));
		root.appendChild(reportCard(data.performance || {}));
	}

	function picker(people) {
		const section = document.createElement("section");
		const label = document.createElement("label");
		label.className = "row";
		label.appendChild(document.createTextNode(__("Person")));
		const select = document.createElement("select");
		people.forEach((person) => select.appendChild(new Option(person.label, person.user)));
		select.value = state.person || "";
		select.addEventListener("change", () => {
			state.person = select.value;
			load();
		});
		label.appendChild(select);
		section.appendChild(label);
		return section;
	}

	function profileCard(profile) {
		const section = document.createElement("section");
		section.className = "person";
		if (profile.image) {
			const img = document.createElement("img");
			img.alt = "";
			img.src = profile.image;
			section.appendChild(img);
		}
		const text = document.createElement("div");
		const title = document.createElement("h2");
		title.textContent = profile.name || __("My Desk");
		text.appendChild(title);
		const bits = [profile.designation, profile.staff_kind, profile.company, profile.work_location, profile.manager, profile.phone, profile.email, profile.attendance];
		const meta = document.createElement("p");
		meta.className = "meta";
		meta.textContent = bits.filter(Boolean).join(" · ");
		text.appendChild(meta);
		section.appendChild(text);
		return section;
	}

	function taskCard(data) {
		const section = document.createElement("section");
		const title = document.createElement("h2");
		title.textContent = __("Tasks");
		section.appendChild(title);
		const chips = document.createElement("div");
		chips.className = "chips";
		["pending", "completed", "overdue"].forEach((name) => {
			const button = document.createElement("button");
			button.type = "button";
			button.className = "chip" + (state.chip === name ? " is-on" : "");
			const label = name === "pending" ? __("Pending") : name === "completed" ? __("Completed") : __("Overdue");
			button.textContent = label;
			button.addEventListener("click", () => {
				state.chip = name;
				draw();
			});
			chips.appendChild(button);
		});
		section.appendChild(chips);
		const rows = ((data.tasks || {})[state.chip]) || [];
		if (!rows.length) section.appendChild(line(__("Nothing here.")));
		rows.forEach((task) => {
			const row = document.createElement("div");
			row.className = "task";
			const text = document.createElement("span");
			text.textContent = [task.priority || __("Medium"), plain(task.description), task.date || ""].filter(Boolean).join(" · ");
			row.appendChild(text);
			if (state.chip !== "completed") {
				const button = document.createElement("button");
				button.type = "button";
				button.textContent = __("Done");
				button.addEventListener("click", () => call("complete_task", { name: task.name, person: state.person }));
				row.appendChild(button);
			}
			section.appendChild(row);
		});
		if (data.can_assign) {
			const form = document.createElement("div");
			form.className = "row";
			const description = input(__("Task"));
			const priority = choice([__("High"), __("Medium"), __("Low")], ["High", "Medium", "Low"], "Medium");
			const due = input("", "date");
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = __("Assign");
			button.addEventListener("click", () =>
				call("assign_task", { person: state.person, description: description.value, priority: priority.value, due: due.value })
			);
			form.append(description, priority, due, button);
			section.appendChild(form);
		}
		return section;
	}

	function reminderCard(rows) {
		const section = document.createElement("section");
		section.appendChild(heading(__("Reminders")));
		if (!rows.length) section.appendChild(line(__("No reminders coming up.")));
		rows.forEach((row) => section.appendChild(line(row.date + " · " + row.text)));
		const form = document.createElement("div");
		form.className = "row";
		const text = input(__("Reminder"));
		const due = input("", "date");
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = __("Add");
		button.addEventListener("click", () => call("add_reminder", { person: state.person, description: text.value, due: due.value }));
		form.append(text, due, button);
		section.appendChild(form);
		return section;
	}

	function noteCard(note) {
		const section = document.createElement("section");
		section.appendChild(heading(__("Today's note")));
		const box = document.createElement("textarea");
		box.value = note.note || "";
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = __("Save note");
		button.addEventListener("click", () => call("save_note", { person: state.person, note: box.value, day: note.date || "" }));
		section.append(box, button);
		return section;
	}

	function meetingCard(rows, people) {
		const section = document.createElement("section");
		section.appendChild(heading(__("Meetings")));
		if (!rows.length) section.appendChild(line(__("No meetings yet.")));
		rows.forEach((row) => {
			const block = document.createElement("div");
			block.className = "task";
			const actions = (row.actions || []).map((action) => action.task).filter(Boolean).join(", ");
			block.textContent = [row.meeting_date, row.title, row.attendees, row.decisions, actions].filter(Boolean).join(" · ");
			section.appendChild(block);
		});
		const title = input(__("Meeting"));
		const day = input("", "date");
		const attendees = input(__("Attendees"));
		const decisions = input(__("Decisions"));
		const task = input(__("Action"));
		const assignee = document.createElement("select");
		assignee.appendChild(new Option(__("Assign to me"), ""));
		people.forEach((person) => assignee.appendChild(new Option(person.label, person.user)));
		const priority = choice([__("High"), __("Medium"), __("Low")], ["High", "Medium", "Low"], "Medium");
		const due = input("", "date");
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = __("Save meeting");
		button.addEventListener("click", () =>
			call("save_meeting", {
				person: state.person,
				title: title.value,
				meeting_date: day.value,
				attendees: attendees.value,
				decisions: decisions.value,
				task: task.value,
				assignee: assignee.value,
				priority: priority.value,
				due: due.value,
			})
		);
		const form = document.createElement("div");
		form.className = "row";
		form.append(title, day, attendees, decisions, task, assignee, priority, due, button);
		section.appendChild(form);
		return section;
	}

	function mailCard(rows) {
		const section = document.createElement("section");
		section.appendChild(heading(__("Emails")));
		if (!rows.length) section.appendChild(line(__("No emails yet.")));
		rows.forEach((row) => {
			const lineEl = document.createElement("div");
			lineEl.className = "task";
			const text = document.createElement("span");
			text.textContent = [row.sent_or_received, row.subject || __("Email"), row.sender].filter(Boolean).join(" · ");
			lineEl.appendChild(text);
			if (row.reference_doctype && row.reference_name) {
				const link = document.createElement("a");
				link.href = "/desk/Form/" + encodeURIComponent(row.reference_doctype) + "/" + encodeURIComponent(row.reference_name);
				link.textContent = __("Open");
				lineEl.appendChild(link);
			}
			section.appendChild(lineEl);
		});
		return section;
	}

	function reportCard(perf) {
		const section = document.createElement("section");
		section.appendChild(heading(__("My performance")));
		const mode = perf.mode === "field" ? __("Sales") : __("Work");
		section.appendChild(line(mode + " · " + __("Report streak") + " " + (perf.streak || 0)));
		section.appendChild(windowLine(__("This week"), perf.week || {}, perf.mode));
		section.appendChild(windowLine(__("This month"), perf.month || {}, perf.mode));
		(perf.reports || []).forEach((row) => {
			const link = document.createElement("a");
			link.href = "/desk/Form/" + encodeURIComponent(row.doctype || "Daily Task Report") + "/" + encodeURIComponent(row.name);
			link.textContent = (row.date || "") + " · " + (row.doctype || __("Report"));
			const wrap = document.createElement("div");
			wrap.className = "task";
			wrap.appendChild(link);
			section.appendChild(wrap);
		});
		return section;
	}

	function windowLine(label, row, mode) {
		const text = mode === "field"
			? label + ": " + __("Sales") + " " + (row.sales || 0) + " / " + __("Target") + " " + (row.target || 0) +
				" · " + __("Collections") + " " + (row.collections || 0) +
				" · " + __("Visits") + " " + (row.visits || 0) +
				" · " + __("Strike") + " " + (row.strike_rate || 0) + "%"
			: label + ": " + __("Done") + " " + (row.completed || 0) + "/" + (row.assigned || 0) +
				" · " + __("On time") + " " + (row.on_time || 0) + "%" +
				" · " + __("Attendance") + " " + (row.attendance_days || 0) +
				" · " + __("Reports") + " " + (row.reports || 0);
		return line(text);
	}

	function call(method, args) {
		frappe.call({
			method: "melliflous_branding.desk_home_records." + method,
			args: args,
			callback() {
				load();
			},
		});
	}

	function heading(text) {
		const node = document.createElement("h2");
		node.textContent = text;
		return node;
	}

	function line(text) {
		const node = document.createElement("p");
		node.className = "meta";
		node.textContent = text;
		return node;
	}

	function input(placeholder, type) {
		const node = document.createElement("input");
		node.type = type || "text";
		if (placeholder) node.placeholder = placeholder;
		return node;
	}

	function choice(labels, values, selected) {
		const node = document.createElement("select");
		values.forEach((value, index) => node.appendChild(new Option(labels[index], value)));
		node.value = selected;
		return node;
	}

	function plain(value) {
		return String(value || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
	}

	load();
};
