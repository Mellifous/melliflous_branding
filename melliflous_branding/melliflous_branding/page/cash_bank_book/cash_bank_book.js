frappe.pages["cash-bank-book"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Cash, Bank & Expenses"), single_column: true });
	const root = document.createElement("div");
	page.main.append(root);
	function company() {
		return frappe.defaults.get_user_default("company") || "";
	}
	function division() {
		return frappe.defaults.get_user_default("division") || "";
	}
	function load() {
		frappe.call({
			method: "melliflous_branding.desk_ux_records.load_cashbook",
			args: { company: company(), division: division() },
			callback(response) {
				draw((response && response.message) || {});
			},
		});
	}
	function draw(data) {
		root.innerHTML = "";
		const accounts = data.accounts || {};
		root.appendChild(line(__("Cash in hand") + " " + format_currency(accounts.cash_total || 0)));
		(accounts.cash || []).forEach((row) => root.appendChild(line(row.account + " · " + format_currency(row.balance || 0))));
		root.appendChild(line(__("Bank / UPI") + " " + format_currency(accounts.bank_total || 0)));
		(accounts.bank || []).forEach((row) => root.appendChild(line(row.account + " · " + format_currency(row.balance || 0))));
		root.appendChild(line(__("Van cash in hand") + " " + format_currency(data.van_cash || 0)));
		const actions = document.createElement("div");
		[
			[__("Money In"), "money_in"],
			[__("Money Out"), "money_out"],
			[__("Transfer Money"), "transfer"],
			[__("Quick Expense"), "expense"],
		].forEach((pair) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = pair[0];
			button.style.minHeight = "44px";
			button.addEventListener("click", () => openEntry(pair[1], data));
			actions.appendChild(button);
		});
		root.appendChild(actions);
		(data.rows || []).forEach((row) => {
			const button = document.createElement("button");
			button.type = "button";
			button.style.minHeight = "44px";
			button.textContent = [row.date, row.doctype, row.party, format_currency(row.amount || 0), row.status].filter(Boolean).join(" · ");
			button.addEventListener("click", () => frappe.set_route("Form", row.doctype, row.name));
			root.appendChild(button);
		});
	}
	function openEntry(kind, data) {
		const accounts = []
			.concat((data.accounts && data.accounts.cash) || [])
			.concat((data.accounts && data.accounts.bank) || [])
			.map((row) => row.account);
		const fields = [
			{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1 },
			{ fieldname: "account", fieldtype: "Select", label: kind === "expense" ? __("Paid from") : __("Account"), options: accounts.join("\n") },
		];
		if (kind === "transfer") fields.push({ fieldname: "second_account", fieldtype: "Select", label: __("To account"), options: accounts.join("\n") }, { fieldname: "van_holder", fieldtype: "Data", label: __("Van cash holder") });
		if (kind === "expense") fields.push({ fieldname: "expense_account", fieldtype: "Link", label: __("Expense account"), options: "Account" });
		if (kind !== "transfer") {
			fields.push({ fieldname: "party_type", fieldtype: "Select", label: __("Party type"), options: "Customer\nSupplier", default: kind === "money_out" ? "Supplier" : "Customer" });
			fields.push({ fieldname: "party", fieldtype: "Dynamic Link", label: __("Party"), options: "party_type" });
		}
		fields.push({ fieldname: "notes", fieldtype: "Small Text", label: __("Notes") });
		const dialog = new frappe.ui.Dialog({
			title: kind,
			fields: fields,
			primary_action_label: __("Save"),
			primary_action(values) {
				dialog.hide();
				frappe.call({
					method: "melliflous_branding.desk_ux_records.cashbook_entry",
					args: Object.assign({ kind: kind, company: company(), division: division() }, values),
					callback() {
						load();
					},
				});
			},
		});
		dialog.show();
	}
	function line(text) {
		const node = document.createElement("p");
		node.textContent = text;
		node.style.fontVariantNumeric = "tabular-nums";
		return node;
	}
	load();
};
