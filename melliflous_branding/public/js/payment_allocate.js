// Payment against open invoices. The same dialog is Payment In, Payment Out, and Khata.
(function () {
	const OPEN = "melliflous_branding.payment_records.open_bills";
	const SAVE = "melliflous_branding.payment_records.save_allocated_payment";

	function hisabButton(label, quiet) {
		if (window.hisab && typeof hisab.button === "function") return hisab.button(label, quiet ? "quiet" : "primary");
		const node = document.createElement("button");
		node.type = "button";
		node.className = "hisab-ui-button" + (quiet ? " is-quiet" : "");
		node.textContent = label;
		return node;
	}

	function money(value) {
		const number = Math.round((Number(value) || 0) * 100) / 100;
		return number;
	}

	function autoAllocate(amount, invoices) {
		const ordered = (invoices || []).slice().sort((a, b) => String(a.date || "").localeCompare(String(b.date || "")) || String(a.name || "").localeCompare(String(b.name || "")));
		const credits = ordered.filter((row) => money(row.outstanding) < 0);
		const debits = ordered.filter((row) => money(row.outstanding) > 0);
		const chosen = {};
		credits.forEach((row) => {
			chosen[row.name] = money(row.outstanding);
		});
		let left = money(amount) - Object.keys(chosen).reduce((sum, key) => sum + chosen[key], 0);
		debits.forEach((row) => {
			const take = Math.min(Math.max(left, 0), money(row.outstanding));
			chosen[row.name] = money(take);
			left = money(left - take);
		});
		return chosen;
	}

	window.melliflousAllocatePayment = function (seed) {
		seed = seed || {};
		if (!(window.frappe && frappe.ui && frappe.ui.Dialog)) return;
		if (!(frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"))) return;
		let direction = seed.direction === "out" || seed.direction === "gave" ? "out" : "in";
		const host = document.createElement("div");
		let sheet = null;

		function bookCompany() {
			if (seed.company) return seed.company;
			const boot = window.frappe && frappe.boot && frappe.boot.melliflous_branding;
			if (boot && boot.company) return boot.company;
			if (frappe.defaults && frappe.defaults.get_user_default) return frappe.defaults.get_user_default("company") || "";
			return "";
		}
		const dialog = new frappe.ui.Dialog({
			title: direction === "out" ? __("Payment Out") : __("Payment In"),
			size: "extra-large",
			fields: [
				{
					fieldname: "party_type",
					fieldtype: "Select",
					label: __("Party type"),
					options: "Customer\nSupplier",
					default: seed.party_type || (direction === "out" ? "Supplier" : "Customer"),
					onchange() {
						window.setTimeout(loadParty, 0);
					},
				},
				{
					fieldname: "party",
					fieldtype: "Dynamic Link",
					options: "party_type",
					label: __("Party"),
					reqd: 1,
					default: seed.party || seed.customer || "",
					onchange() {
						window.setTimeout(loadParty, 0);
					},
				},
				{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), reqd: 1, default: seed.amount || "", onchange() { paint(); } },
				{ fieldname: "mode", fieldtype: "Select", label: __("Mode"), options: "Cash\nUPI\nBank", default: seed.mode || "Cash", reqd: 1 },
				{ fieldname: "account", fieldtype: "Link", options: "Account", label: __("Cash / Bank account") },
				{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference no") },
				{ fieldname: "reference_date", fieldtype: "Date", label: __("Reference date"), default: frappe.datetime.get_today() },
				{ fieldname: "sheet", fieldtype: "HTML" },
			],
			primary_action_label: __("Save"),
			primary_action(values) {
				save(values);
			},
		});
		dialog.show();
		const openedOn = (window.frappe && frappe.get_route && (frappe.get_route() || []).slice()) || [];
		const slot = dialog.fields_dict.sheet.$wrapper.get(0);
		const switcher = document.createElement("div");
		switcher.className = "hisab-ui hisab-ui-switch";
		const inButton = hisabButton(__("Payment In"), direction !== "in");
		const outButton = hisabButton(__("Payment Out"), direction !== "out");
		function paintSwitch() {
			inButton.classList.toggle("is-quiet", direction !== "in");
			outButton.classList.toggle("is-quiet", direction !== "out");
		}
		function closeBack() {
			dialog.hide();
			if (!window.frappe || !frappe.get_route || !frappe.set_route) return;
			const now = frappe.get_route() || [];
			if (openedOn.join("\u0000") === now.join("\u0000")) return;
			if (openedOn.length) frappe.set_route.apply(null, openedOn);
		}
		function setDirection(next) {
			const wanted = next === "out" ? "out" : "in";
			if (wanted === direction) return;
			direction = wanted;
			dialog.set_title(direction === "out" ? __("Payment Out") : __("Payment In"));
			paintSwitch();
			const partyType = direction === "out" ? "Supplier" : "Customer";
			if (dialog.get_value("party_type") !== partyType) {
				dialog.set_value("party", "");
				dialog.set_value("party_type", partyType);
			}
		}
		inButton.addEventListener("click", () => setDirection("in"));
		outButton.addEventListener("click", () => setDirection("out"));
		switcher.appendChild(inButton);
		switcher.appendChild(outButton);
		slot.appendChild(switcher);
		paintSwitch();
		slot.appendChild(host);
		const showHistory = window.melliflousMountPartyHistory
			? window.melliflousMountPartyHistory(dialog, () => ({
					party_type: dialog.get_value("party_type"),
					party: dialog.get_value("party"),
					company: bookCompany(),
				}))
			: function () {};
		if (dialog.get_value("party")) loadParty();

		function loadParty() {
			showHistory();
			const party = dialog.get_value("party");
			if (!party) {
				sheet = null;
				host.textContent = "";
				return;
			}
			frappe.call({
				method: OPEN,
				args: {
					party_type: dialog.get_value("party_type"),
					party: party,
					company: bookCompany(),
				},
				callback(response) {
					sheet = (response && response.message) || { invoices: [] };
					(sheet.invoices || []).forEach((row) => {
						row.allocated = 0;
						row.picked = false;
					});
					paint();
				},
			});
		}

		function paint() {
			host.replaceChildren();
			if (!sheet) return;
			const balance = document.createElement("p");
			const owed = money(sheet.balance);
			balance.textContent = __("Balance") + " " + format_currency(owed);
			balance.style.color = owed >= 0 ? "var(--hisab-receivable, #15803d)" : "var(--hisab-payable, #b91c1c)";
			balance.style.fontWeight = "700";
			host.appendChild(balance);
			if (money(sheet.advance)) {
				const advance = document.createElement("p");
				advance.textContent = __("Unallocated advance") + " " + format_currency(sheet.advance);
				host.appendChild(advance);
			}
			const tools = document.createElement("div");
			const auto = document.createElement("button");
			auto.type = "button";
			auto.textContent = __("Auto-allocate (oldest first)");
			auto.addEventListener("click", () => {
				const chosen = autoAllocate(dialog.get_value("amount"), sheet.invoices || []);
				(sheet.invoices || []).forEach((row) => {
					row.allocated = chosen[row.name] || 0;
					row.picked = !!row.allocated;
				});
				paint();
			});
			const clear = document.createElement("button");
			clear.type = "button";
			clear.textContent = __("Clear");
			clear.addEventListener("click", () => {
				(sheet.invoices || []).forEach((row) => {
					row.allocated = 0;
					row.picked = false;
				});
				paint();
			});
			tools.appendChild(auto);
			tools.appendChild(clear);
			host.appendChild(tools);
			const table = document.createElement("table");
			table.style.width = "100%";
			table.style.fontSize = "13px";
			const head = document.createElement("tr");
			[__("Pick"), __("Invoice"), __("Date"), __("Due"), __("Overdue"), __("Total"), __("Outstanding"), __("Allocate")].forEach((label) => {
				const cell = document.createElement("th");
				cell.textContent = label;
				head.appendChild(cell);
			});
			table.appendChild(head);
			(sheet.invoices || []).forEach((row) => {
				const line = document.createElement("tr");
				const pick = document.createElement("input");
				pick.type = "checkbox";
				pick.checked = !!row.picked;
				pick.addEventListener("change", () => {
					row.picked = pick.checked;
					if (!pick.checked) row.allocated = 0;
					paint();
				});
				line.appendChild(cellOf(pick));
				line.appendChild(textCell(row.name));
				line.appendChild(textCell(row.date));
				line.appendChild(textCell(row.due));
				const late = textCell(row.overdue ? String(row.overdue) : "");
				if (row.overdue > 0) late.style.color = "var(--hisab-overdue, #b91c1c)";
				line.appendChild(late);
				line.appendChild(textCell(format_currency(row.total || 0)));
				line.appendChild(textCell(format_currency(row.outstanding || 0)));
				const input = document.createElement("input");
				input.type = "number";
				input.value = row.allocated || "";
				input.style.minHeight = "44px";
				input.addEventListener("input", () => {
					row.allocated = money(input.value);
					row.picked = !!row.allocated;
				});
				line.appendChild(cellOf(input));
				table.appendChild(line);
			});
			host.appendChild(table);
			const allocated = (sheet.invoices || []).reduce((sum, row) => sum + money(row.allocated), 0);
			const paid = money(dialog.get_value("amount"));
			const note = document.createElement("p");
			note.textContent = __("Allocated {0} of {1}. Unallocated {2}.", [
				format_currency(allocated),
				format_currency(paid),
				format_currency(money(paid - allocated)),
			]);
			host.appendChild(note);
		}

		function save(values) {
			const allocations = (sheet && sheet.invoices || [])
				.filter((row) => money(row.allocated))
				.map((row) => ({ name: row.name, doctype: row.doctype, allocated: row.allocated }));
			frappe.call({
				method: SAVE,
				args: {
					payload: {
						party_type: values.party_type,
						party: values.party,
						company: bookCompany(),
						direction: direction,
						amount: values.amount,
						mode: values.mode,
						account: values.account,
						reference_no: values.reference_no,
						reference_date: values.reference_date,
						allocations: allocations,
						submit: 1,
					},
				},
				callback(response) {
					const saved = (response && response.message) || {};
					const savedLine = direction === "out" ? __("Payment Out record ho gaya") : __("Payment In record ho gaya");
					if (saved.docstatus === 1 && saved.name) {
						dialog.set_primary_action(__("Download voucher (PDF)"), () => {
							if (window.melliflousDownloadVoucher) window.melliflousDownloadVoucher(saved.name);
						});
						dialog.set_secondary_action(() => {
							if (window.melliflousPrintVoucher) window.melliflousPrintVoucher(saved.name);
						});
					}
					const footer = dialogFooter();
					if (footer && !footer.querySelector(".hisab-ui-done")) {
						const wrap = document.createElement("span");
						wrap.className = "hisab-ui hisab-ui-done";
						const done = hisabButton(__("Done"), false);
						done.addEventListener("click", closeBack);
						wrap.appendChild(done);
						footer.appendChild(wrap);
					}
					frappe.show_alert({ message: savedLine, indicator: "green" });
					if (seed.onSaved) seed.onSaved(saved);
				},
			});
		}

		function dialogFooter() {
			const wrap = dialog.$wrapper;
			const root = wrap && (wrap.get ? wrap.get(0) : wrap[0] || wrap);
			return root && root.querySelector ? root.querySelector(".modal-footer") : null;
		}

		function textCell(value) {
			const cell = document.createElement("td");
			cell.textContent = value || "";
			return cell;
		}
		function cellOf(node) {
			const cell = document.createElement("td");
			cell.appendChild(node);
			return cell;
		}
	};
})();
