frappe.pages["bill-scanner"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Bill Scanner"), single_column: true });
	const root = document.createElement("div");
	page.main.append(root);
	const file = document.createElement("input");
	file.type = "file";
	file.accept = "image/jpeg,image/png,image/webp,application/pdf";
	file.style.minHeight = "44px";
	const drop = document.createElement("p");
	drop.textContent = __("Drop a bill photo or PDF here. A draft is created only after you review it.");
	root.append(drop, file);
	const preview = document.createElement("div");
	root.appendChild(preview);
	file.addEventListener("change", () => {
		const chosen = file.files && file.files[0];
		if (!chosen) return;
		const reader = new FileReader();
		reader.onload = () => scan(chosen.name, reader.result);
		reader.readAsDataURL(chosen);
	});
	function scan(filename, filedata) {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.scan_bill",
			args: { filename: filename, filedata: filedata },
			callback(response) {
				show((response && response.message) || {});
			},
		});
	}
	function show(data) {
		preview.innerHTML = "";
		if (data.warning) preview.appendChild(text(data.warning));
		preview.appendChild(text((data.source || "parser") + " · " + (data.party || "") + " · " + (data.invoice_no || "") + " · " + (data.date || "")));
		const table = document.createElement("table");
		(data.items || []).forEach((row, index) => {
			const line = document.createElement("tr");
			["item", "qty", "rate", "amount"].forEach((key) => {
				const cell = document.createElement("td");
				const input = document.createElement("input");
				input.value = row[key] == null ? "" : row[key];
				input.style.minHeight = "44px";
				input.addEventListener("change", () => {
					data.items[index][key] = input.value;
				});
				cell.appendChild(input);
				line.appendChild(cell);
			});
			table.appendChild(line);
		});
		preview.appendChild(table);
		preview.appendChild(text(__("Grand total") + " " + format_currency(data.grand_total || 0)));
		[["purchase", __("Create Draft Purchase Invoice")], ["sales", __("Create Draft Sales Invoice")]].forEach((pair) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = pair[1];
			button.style.minHeight = "44px";
			button.addEventListener("click", () => create(pair[0], data));
			preview.appendChild(button);
		});
	}
	function create(side, data) {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.create_scanned_draft",
			args: { side: side, company: frappe.defaults.get_user_default("company") || "", payload: data },
			callback(response) {
				const created = (response && response.message) || {};
				if (created.name) frappe.set_route("Form", created.doctype, created.name);
			},
		});
	}
	function text(value) {
		const node = document.createElement("p");
		node.textContent = value;
		return node;
	}
};
