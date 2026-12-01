// One screen for the home cards. Owners only. Everyone else sees Not permitted.
frappe.pages["access"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Access"), single_column: true });
	const style = document.createElement("style");
	style.textContent = [
		".card-access{display:flex;flex-direction:column;gap:12px;max-width:760px;padding-bottom:48px}",
		".card-access section{border:1px solid #ead9c8;border-radius:16px;padding:12px;background:#fffaf3}",
		".card-access h2{margin:0 0 8px;font-size:18px}",
		".card-access label{display:flex;align-items:center;gap:8px;min-height:44px;font-size:16px}",
		".card-access select,.card-access button{min-height:44px;font-size:16px}",
		".card-access .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
		".card-access .log{color:#57534e;font-size:14px}",
		".card-access .warn{color:#b45309;font-weight:700}",
	].join("");
	document.head.appendChild(style);
	const root = document.createElement("div");
	root.className = "card-access";
	page.main.append(root);
	root.textContent = __("Loading…");

	function load() {
		frappe.call({
			method: "melliflous_branding.card_access_records.access_board",
			callback(response) {
				draw(response.message || {});
			},
			error(response) {
				root.innerHTML = "";
				const note = document.createElement("p");
				note.className = "warn";
				note.textContent = __("Not permitted");
				root.appendChild(note);
			},
		});
	}

	function draw(data) {
		root.innerHTML = "";
		const intro = document.createElement("p");
		intro.textContent = __("Choose who can open each home card. Owners always can.");
		root.appendChild(intro);
		(data.cards || []).forEach((card) => root.appendChild(cardSection(card, data.users || [], data.levels || [])));
		const logTitle = document.createElement("h2");
		logTitle.textContent = __("Changes");
		root.appendChild(logTitle);
		const logs = data.logs || [];
		if (!logs.length) {
			const empty = document.createElement("p");
			empty.className = "log";
			empty.textContent = __("No changes yet.");
			root.appendChild(empty);
			return;
		}
		logs.forEach((row) => {
			const line = document.createElement("p");
			line.className = "log";
			line.textContent = (row.happened || "") + " · " + (row.actor || "") + " · " + (row.detail || "");
			root.appendChild(line);
		});
	}

	function cardSection(card, users, levels) {
		const section = document.createElement("section");
		const title = document.createElement("h2");
		title.textContent = card.label;
		section.appendChild(title);
		section.appendChild(tierRow(__("Owner"), "Full", true).row);
		const manager = tierRow(__("Manager"), card.manager || "", false, levels);
		const employee = tierRow(__("Employee"), card.employee || "", false, levels);
		section.appendChild(manager.row);
		section.appendChild(employee.row);
		const people = document.createElement("div");
		(card.people || []).forEach((person) => people.appendChild(personRow(person, levels, people)));
		section.appendChild(people);
		const add = document.createElement("div");
		add.className = "row";
		const picker = document.createElement("select");
		picker.appendChild(new Option(__("Add a person"), ""));
		users.forEach((user) => picker.appendChild(new Option(user.label, user.user)));
		const level = document.createElement("select");
		levels.forEach((name) => level.appendChild(new Option(name, name)));
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = __("Add");
		button.addEventListener("click", () => {
			if (!picker.value) return;
			people.appendChild(personRow({ user: picker.value, level: level.value }, levels, people));
			picker.value = "";
		});
		add.append(picker, level, button);
		section.appendChild(add);
		const save = document.createElement("button");
		save.type = "button";
		save.textContent = __("Save");
		save.addEventListener("click", () => {
			const grants = [];
			people.querySelectorAll("[data-user]").forEach((row) => {
				grants.push({ user: row.dataset.user, level: row.querySelector("select").value });
			});
			frappe.call({
				method: "melliflous_branding.card_access_records.save_card_access",
				args: {
					card: card.key,
					manager_level: manager.select.value,
					employee_level: employee.select.value,
					people: JSON.stringify(grants),
				},
				callback() {
					frappe.show_alert({ message: __("Saved"), indicator: "green" });
					load();
				},
			});
		});
		section.appendChild(save);
		return section;
	}

	function tierRow(label, value, locked, levels) {
		const row = document.createElement("label");
		row.appendChild(document.createTextNode(label));
		const select = document.createElement("select");
		if (locked) {
			select.appendChild(new Option(__("Full"), "Full"));
			select.disabled = true;
		} else {
			select.appendChild(new Option(__("No access"), ""));
			(levels || []).forEach((name) => select.appendChild(new Option(name, name)));
			select.value = value || "";
		}
		row.appendChild(select);
		return { row, select };
	}

	function personRow(person, levels, host) {
		const row = document.createElement("div");
		row.className = "row";
		row.dataset.user = person.user;
		const name = document.createElement("span");
		name.textContent = person.user;
		const select = document.createElement("select");
		(levels || []).forEach((level) => select.appendChild(new Option(level, level)));
		select.value = person.level || "View";
		const remove = document.createElement("button");
		remove.type = "button";
		remove.textContent = __("Remove");
		remove.addEventListener("click", () => row.remove());
		row.append(name, select, remove);
		return row;
	}

	load();
};
