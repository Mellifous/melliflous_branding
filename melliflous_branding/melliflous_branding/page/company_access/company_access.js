// Company Access. One grid: desk users by company. AJ only.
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
		const missing = data.missing || [];
		if (missing.length) {
			const banner = document.createElement("p");
			banner.className = "warn";
			banner.textContent = __("These people have no company and will see nothing: {0}", [
				missing.join(", "),
			]);
			root.appendChild(banner);
		}
		(data.rows || []).forEach((row) => root.appendChild(userCard(data.companies || [], row)));
		if (!(data.rows || []).length) {
			root.appendChild(note(__("No desk users yet.")));
		}
	}

	function userCard(companies, row) {
		const card = document.createElement("section");
		card.className = "user";
		const title = document.createElement("h2");
		title.textContent = row.label || row.user;
		card.appendChild(title);
		if (row.email) card.appendChild(line(row.email, "email"));
		if (row.locked) {
			card.appendChild(line(__("All companies"), "locked"));
			return card;
		}
		const ticks = document.createElement("div");
		ticks.className = "ticks";
		companies.forEach((company) => {
			const label = document.createElement("label");
			label.className = "tick";
			const box = document.createElement("input");
			box.type = "checkbox";
			box.checked = !!(row.ticks && row.ticks[company]);
			box.addEventListener("change", () =>
				save("set_company_access", { user: row.user, company: company, allow: box.checked ? 1 : 0 })
			);
			label.appendChild(box);
			label.appendChild(document.createTextNode(company));
			ticks.appendChild(label);
		});
		card.appendChild(ticks);
		const picker = document.createElement("label");
		picker.className = "default";
		picker.appendChild(document.createTextNode(__("Default company")));
		const select = document.createElement("select");
		select.appendChild(new Option(__("No default"), ""));
		companies.forEach((company) => {
			if (row.ticks && row.ticks[company]) select.appendChild(new Option(company, company));
		});
		select.value = row.default || "";
		select.addEventListener("change", () =>
			save("set_company_default", { user: row.user, company: select.value })
		);
		picker.appendChild(select);
		card.appendChild(picker);
		const edit = document.createElement("label");
		edit.className = "tick";
		const editor = document.createElement("input");
		editor.type = "checkbox";
		editor.checked = !!row.edit_distributors;
		editor.addEventListener("change", () =>
			save("set_distributor_editor", { user: row.user, allow: editor.checked ? 1 : 0 })
		);
		edit.appendChild(editor);
		edit.appendChild(document.createTextNode(__("Edit distributors")));
		card.appendChild(edit);
		return card;
	}

	function save(method, args) {
		root.querySelectorAll("input, select").forEach((node) => {
			node.disabled = true;
		});
		frappe
			.call({ method: "melliflous_branding.company_access_records." + method, args: args })
			.then((response) => draw(response.message || {}))
			.catch((error) => {
				frappe.msgprint(errorText(error));
				load();
			});
	}

	function line(text, kind) {
		const node = document.createElement("p");
		node.className = kind;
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
.company-access { color: #1c1917; max-width: 52rem; }
.company-access .warn {
	margin: 0 0 12px;
	padding: 12px 14px;
	border: 1px solid #e07a1f;
	border-radius: 12px;
	background: #fff4e5;
}
.company-access .hint { color: #57534e; }
.company-access .user {
	margin-top: 12px;
	padding: 14px;
	border: 1px solid #e7e5e4;
	border-radius: 14px;
	background: #fff;
}
.company-access h2 { margin: 0; font-size: 1.05rem; }
.company-access .email { margin: 2px 0 8px; color: #57534e; }
.company-access .locked { font-weight: 700; }
.company-access .ticks { display: flex; flex-wrap: wrap; gap: 8px; }
.company-access .tick, .company-access .default {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 44px;
	margin: 8px 8px 0 0;
	padding: 0 12px;
	border-radius: 10px;
	background: #f8f8f8;
	cursor: pointer;
}
.company-access .default { display: flex; width: 100%; }
.company-access select {
	flex: 1;
	min-height: 44px;
	font-size: 16px;
	background: transparent;
	border: 0;
}
.company-access input[type="checkbox"] { width: 22px; height: 22px; }
`;
