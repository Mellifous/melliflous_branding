// Company Access. One grid: desk users by company. System Manager only. One Save.
frappe.pages["company-access"] = frappe.pages["company-access"] || {};
frappe.pages["company-access"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Company Access"),
		single_column: true,
	});
	wrapper.classList.add("company-access-page");
	const style = document.createElement("style");
	style.textContent = PAGE_STYLE;
	document.head.appendChild(style);
	const root = document.createElement("div");
	root.className = "company-access";
	page.main.append(root);
	root.innerHTML = '<p class="hint">' + __("Loading…") + "</p>";

	page.set_primary_action(__("Save"), () => store());

	function load() {
		frappe
			.call({ method: "melliflous_branding.company_access_records.company_access" })
			.then((response) => draw(response.message || {}))
			.catch((error) => {
				root.innerHTML = "";
				root.appendChild(note(errorText(error), true));
			});
	}

	function draw(data) {
		root.innerHTML = "";
		const intro = document.createElement("p");
		intro.className = "hint";
		intro.textContent = __(
			"Tick the companies each person may see, then Save. The first ticked company is their default. A new person starts with no company."
		);
		root.appendChild(intro);
		const missing = data.missing || [];
		if (missing.length) {
			const banner = document.createElement("p");
			banner.className = "warn";
			banner.textContent = __("These people have no company and will see nothing: {0}", [
				missing.join(", "),
			]);
			root.appendChild(banner);
		}
		root.appendChild(grid(data.companies || [], data.rows || []));
		if (!(data.rows || []).length) {
			root.appendChild(note(__("No desk users yet.")));
		}
	}

	function grid(companies, rows) {
		const wrap = document.createElement("div");
		wrap.className = "grid-wrap";
		const table = document.createElement("table");
		const head = document.createElement("tr");
		head.appendChild(cell("th", __("Person")));
		companies.forEach((company) => head.appendChild(cell("th", company)));
		head.appendChild(cell("th", __("Note")));
		const thead = document.createElement("thead");
		thead.appendChild(head);
		table.appendChild(thead);
		const body = document.createElement("tbody");
		rows.forEach((row) => body.appendChild(userRow(companies, row)));
		table.appendChild(body);
		wrap.appendChild(table);
		return wrap;
	}

	function userRow(companies, row) {
		const tr = document.createElement("tr");
		const who = document.createElement("th");
		who.textContent = row.label || row.user;
		if (row.email) {
			const email = document.createElement("div");
			email.className = "email";
			email.textContent = row.email;
			who.appendChild(email);
		}
		tr.appendChild(who);
		if (row.locked) {
			const locked = document.createElement("td");
			locked.colSpan = companies.length || 1;
			locked.className = "locked";
			locked.textContent = __("All companies");
			tr.appendChild(locked);
		} else {
			tr.setAttribute("data-user", row.user);
			companies.forEach((company) => {
				const td = document.createElement("td");
				const label = document.createElement("label");
				label.className = "tick";
				const box = document.createElement("input");
				box.type = "checkbox";
				box.value = company;
				box.checked = !!(row.ticks && row.ticks[company]);
				label.appendChild(box);
				td.appendChild(label);
				tr.appendChild(td);
			});
		}
		const noteCell = document.createElement("td");
		noteCell.className = "note";
		noteCell.textContent = row.note || (row.locked ? __("All companies") : "");
		tr.appendChild(noteCell);
		return tr;
	}

	function store() {
		const ticks = {};
		root.querySelectorAll("tr[data-user]").forEach((row) => {
			const chosen = [];
			row.querySelectorAll("input[type=checkbox]:checked").forEach((box) => chosen.push(box.value));
			ticks[row.getAttribute("data-user")] = chosen;
		});
		setSaving(true);
		root.querySelectorAll("input").forEach((node) => {
			node.disabled = true;
		});
		frappe
			.call({
				method: "melliflous_branding.company_access_records.save_company_access",
				args: { ticks: JSON.stringify(ticks) },
			})
			.then((response) => {
				setSaving(false);
				draw(response.message || {});
				frappe.show_alert({ message: __("Saved"), indicator: "green" });
			})
			.catch((error) => {
				setSaving(false);
				frappe.msgprint(errorText(error));
				load();
			});
	}

	function setSaving(busy) {
		const button = page.btn_primary;
		if (!button) return;
		if (button.prop) button.prop("disabled", busy);
		else button.disabled = busy;
	}

	function cell(tag, text) {
		const node = document.createElement(tag);
		node.textContent = text;
		return node;
	}

	function note(text, warn) {
		const node = document.createElement("p");
		node.className = warn ? "warn" : "hint";
		node.textContent = text;
		return node;
	}

	function errorText(error) {
		const data = error && (error.message || (error.responseJSON && error.responseJSON.exc_type));
		if (error && error.responseJSON && error.responseJSON._server_messages) {
			try {
				const messages = JSON.parse(error.responseJSON._server_messages);
				const first = JSON.parse(messages[0]);
				if (first.message) return first.message;
			} catch (ignored) {
				/* the raw text is enough */
			}
		}
		return data || __("Could not save.");
	}

	load();
};

const PAGE_STYLE = `
.company-access { color: #1c1917; max-width: 72rem; }
.company-access .warn {
	margin: 0 0 12px;
	padding: 12px 14px;
	border: 1px solid #e07a1f;
	border-radius: 12px;
	background: #fff4e5;
}
.company-access .hint { color: #57534e; }
.company-access .grid-wrap { overflow-x: auto; margin-top: 12px; }
.company-access table { width: 100%; border-collapse: collapse; background: #fff; }
.company-access th, .company-access td {
	padding: 8px 10px;
	border-bottom: 1px solid #e7e5e4;
	text-align: left;
	vertical-align: middle;
}
.company-access thead th { font-size: 0.9rem; }
.company-access .email { margin-top: 2px; color: #57534e; font-weight: 400; }
.company-access .locked { font-weight: 700; }
.company-access .note { color: #57534e; min-width: 14rem; }
.company-access .tick {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 44px;
	min-height: 44px;
	cursor: pointer;
}
.company-access input[type="checkbox"] { width: 22px; height: 22px; }
`;
