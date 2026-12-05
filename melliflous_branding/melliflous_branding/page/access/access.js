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
		root.appendChild(bundleBoard(data));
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
		select.appendChild(new Option(__("No access"), ""));
		(levels || []).forEach((level) => select.appendChild(new Option(level, level)));
		select.value = person.level || "";
		const remove = document.createElement("button");
		remove.type = "button";
		remove.textContent = __("Remove");
		remove.addEventListener("click", () => row.remove());
		row.append(name, select, remove);
		return row;
	}

	function bundleBoard(data) {
		const box = document.createElement("div");
		const title = document.createElement("h2");
		title.textContent = __("People");
		box.appendChild(title);
		const note = document.createElement("p");
		note.textContent = __(
			"A bundle sets the cards, the roles this screen manages, and the companies. Owners are not listed."
		);
		box.appendChild(note);
		const people = data.people_access || [];
		if (!people.length) {
			const empty = document.createElement("p");
			empty.className = "log";
			empty.textContent = __("No other desk users.");
			box.appendChild(empty);
			return box;
		}
		const picker = document.createElement("select");
		people.forEach((person) => picker.appendChild(new Option(person.label || person.user, person.user)));
		const bundle = document.createElement("select");
		(data.bundle_choices || []).forEach((name) => bundle.appendChild(new Option(__(name), name)));
		const sales = document.createElement("select");
		["Create & Edit", "Full"].forEach((name) => sales.appendChild(new Option(__(name), name)));
		const salesLabel = document.createElement("label");
		salesLabel.appendChild(document.createTextNode(__("Distributor and van level")));
		salesLabel.appendChild(sales);
		const companies = document.createElement("div");
		const scope = document.createElement("select");
		scope.appendChild(new Option(__("All in their companies"), "All in companies"));
		scope.appendChild(new Option(__("Specific distributors"), "Specific"));
		const distributors = document.createElement("div");
		const status = document.createElement("p");
		status.className = "warn";

		function ticks(host, rows, selected, labelOf) {
			host.textContent = "";
			rows.forEach((row) => {
				const id = typeof row === "string" ? row : row.name;
				const label = document.createElement("label");
				const input = document.createElement("input");
				input.type = "checkbox";
				input.value = id;
				input.checked = (selected || []).indexOf(id) !== -1;
				label.appendChild(input);
				label.appendChild(document.createTextNode(labelOf(row)));
				host.appendChild(label);
			});
		}

		function paint() {
			const person = people.filter((row) => row.user === picker.value)[0] || people[0];
			bundle.value = person.bundle || "Field staff";
			sales.value = person.sales_level === "Full" ? "Full" : "Create & Edit";
			salesLabel.style.display = bundle.value === "Sales Manager" ? "" : "none";
			scope.value = person.scope || "All in companies";
			ticks(companies, data.companies || [], person.companies || [], (name) => name);
			ticks(
				distributors,
				data.distributors || [],
				person.distributors || [],
				(row) => (row.label || row.name) + (row.company ? " · " + row.company : "")
			);
			distributors.style.display = scope.value === "Specific" ? "" : "none";
			status.textContent = person.saved ? "" : __("Not applied yet. Save to set this bundle.");
		}

		picker.addEventListener("change", paint);
		bundle.addEventListener("change", () => {
			salesLabel.style.display = bundle.value === "Sales Manager" ? "" : "none";
		});
		scope.addEventListener("change", () => {
			distributors.style.display = scope.value === "Specific" ? "" : "none";
		});
		const save = document.createElement("button");
		save.type = "button";
		save.textContent = __("Save bundle");
		save.addEventListener("click", () => {
			const chosenCompanies = [];
			companies.querySelectorAll("input").forEach((input) => {
				if (input.checked) chosenCompanies.push(input.value);
			});
			const chosenDistributors = [];
			distributors.querySelectorAll("input").forEach((input) => {
				if (input.checked) chosenDistributors.push(input.value);
			});
			frappe.call({
				method: "melliflous_branding.bundle_records.save_access_bundle",
				args: {
					user: picker.value,
					bundle: bundle.value,
					sales_level: sales.value,
					companies: JSON.stringify(chosenCompanies),
					distributor_scope: scope.value,
					distributors: JSON.stringify(chosenDistributors),
				},
				callback() {
					frappe.show_alert({ message: __("Saved"), indicator: "green" });
					load();
				},
			});
		});
		box.append(picker, bundle, salesLabel, companies, scope, distributors, status, save);
		paint();
		return box;
	}

	load();
};
