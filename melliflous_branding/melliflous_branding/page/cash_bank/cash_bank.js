frappe.pages["cash-bank"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Cash, Bank & Expenses"), single_column: true });
	const root = document.createElement("div");
	page.main.append(root);
	const style = document.createElement("style");
	style.textContent = ".mx-cash table{width:100%;border-collapse:collapse}.mx-cash td,.mx-cash th{padding:8px;border-bottom:1px solid #ead9c8;text-align:left;font-variant-numeric:tabular-nums}.mx-cash td.num{text-align:right}.mx-cash button{min-height:44px}.mx-cash tr{cursor:pointer}";
	document.head.appendChild(style);
	root.className = "mx-cash";
	const TITLES = {
		money_in: __("Record Money In"),
		money_out: __("Record Money Out"),
		transfer: __("Transfer Money"),
		expense: __("Record Quick Expense"),
	};
	function company() {
		return frappe.defaults.get_user_default("company") || "";
	}
	function division() {
		return frappe.defaults.get_user_default("division") || "";
	}
	function load() {
		const key = ["cash", company(), division()].join(":");
		const apply = (data) => draw(data || {});
		if (window.melliflousCachedPage) {
			window.melliflousCachedPage(key, "melliflous_branding.desk_ux_records.load_cashbook", { company: company(), division: division() }, apply, 60000, () => {
				root.innerHTML = '<div class="hisab-skel"></div>';
			});
			return;
		}
		frappe.call({
			method: "melliflous_branding.desk_ux_records.load_cashbook",
			args: { company: company(), division: division() },
			callback(response) {
				apply((response && response.message) || {});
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
		if (!(accounts.bank || []).length) {
			const hint = document.createElement("p");
			hint.textContent = __("No Bank or UPI account yet.");
			const add = document.createElement("button");
			add.type = "button";
			add.textContent = __("Add Bank / UPI account");
			add.addEventListener("click", () => addMoneyAccount());
			hint.appendChild(document.createElement("br"));
			hint.appendChild(add);
			root.appendChild(hint);
		}
		root.appendChild(line(__("This Month Van Cash") + " " + format_currency(data.van_cash || 0)));
		root.appendChild(line(__("All-Time Net Van Cash") + " " + format_currency(data.van_cash_all_time || 0)));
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
			button.addEventListener("click", () => openEntry(pair[1], data));
			actions.appendChild(button);
		});
		root.appendChild(actions);
		root.appendChild(line(__("Day book")));
		root.appendChild(transactions(data.rows || []));
		const cheques = document.createElement("p");
		cheques.textContent = __("Cheques stay out of the bank balance until they are cleared.");
		root.appendChild(cheques);
	}
	function transactions(rows) {
		const table = document.createElement("table");
		const head = document.createElement("tr");
		[__("Date"), __("Type"), __("Account"), __("Party / Note"), __("Amount"), __("Voucher")].forEach((label) => {
			const cell = document.createElement("th");
			cell.textContent = label;
			head.appendChild(cell);
		});
		table.appendChild(head);
		rows.forEach((row) => {
			const line = document.createElement("tr");
			[row.date, row.doctype || row.kind, row.account || "", row.party || row.status || "", format_currency(row.amount || 0), row.name].forEach((value, index) => {
				const cell = document.createElement("td");
				if (index === 4) cell.className = "num";
				cell.textContent = value || "";
				line.appendChild(cell);
			});
			line.addEventListener("click", () => {
				if (window.melliflousOpenDoc) window.melliflousOpenDoc(row.doctype, row.name);
				else frappe.set_route("Form", row.doctype, row.name);
			});
			table.appendChild(line);
		});
		return table;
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
		if (kind === "money_in" || kind === "money_out") {
			if (window.melliflousAllocatePayment) {
				window.melliflousAllocatePayment({
					direction: kind === "money_out" ? "out" : "in",
					company: company(),
					onSaved() {
						load();
					},
				});
				return;
			}
		}
		if (kind !== "transfer") {
			fields.push({ fieldname: "party_type", fieldtype: "Select", label: __("Party type"), options: "Customer\nSupplier", default: kind === "money_out" ? "Supplier" : "Customer" });
			fields.push({ fieldname: "party", fieldtype: "Dynamic Link", label: __("Party"), options: "party_type" });
		}
		fields.push({ fieldname: "notes", fieldtype: "Small Text", label: __("Notes") });
		const dialog = new frappe.ui.Dialog({
			title: TITLES[kind] || kind,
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
	function addMoneyAccount() {
		const dialog = new frappe.ui.Dialog({
			title: __("Add Bank / UPI account"),
			fields: [
				{ fieldname: "account_name", fieldtype: "Data", label: __("Account name"), reqd: 1 },
				{ fieldname: "kind", fieldtype: "Select", label: __("Type"), options: "Bank\nCash\nUPI", default: "Bank", reqd: 1 },
			],
			primary_action_label: __("Save"),
			primary_action(values) {
				frappe.call({
					method: "melliflous_branding.desk_ux_records.create_money_account",
					args: { company: company(), account_name: values.account_name, kind: values.kind },
					callback() {
						dialog.hide();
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
