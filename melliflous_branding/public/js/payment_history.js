// One party history panel for Payment In/Out, Receive payment, Payment Entry, and Distributor 360.
(function () {
	const API = "melliflous_branding.payment_history_records.party_ledger";

	function text(value) {
		return String(value || "");
	}

	function money(value) {
		const number = Number(value || 0);
		if (!number) return "";
		return number.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
	}

	function voucher(name, paymentType) {
		if (window.melliflousDownloadVoucher) window.melliflousDownloadVoucher(name, seedParty(), paymentType);
	}

	let seedParty = function () {
		return "";
	};

	function openDoc(row) {
		if (!window.frappe || !frappe.set_route || !row) return;
		frappe.set_route("Form", row.doctype, row.name);
	}

	window.melliflousPartyHistory = function (host, seed) {
		if (!host) return;
		seed = seed || {};
		seedParty = function () {
			return seed.party || "";
		};
		const state = { page: 1, date_from: "", date_to: "" };

		function paint(data) {
			host.textContent = "";
			const title = document.createElement("p");
			title.textContent = __("Balance {0}", [money(data.balance) || "0.00"]);
			host.appendChild(title);
			const filters = document.createElement("div");
			const from = document.createElement("input");
			from.type = "date";
			from.value = state.date_from;
			const to = document.createElement("input");
			to.type = "date";
			to.value = state.date_to;
			const apply = document.createElement("button");
			apply.type = "button";
			apply.textContent = __("Filter");
			apply.addEventListener("click", () => {
				state.date_from = from.value;
				state.date_to = to.value;
				state.page = 1;
				load();
			});
			filters.appendChild(from);
			filters.appendChild(to);
			filters.appendChild(apply);
			host.appendChild(filters);
			const table = document.createElement("table");
			const head = document.createElement("tr");
			[__("Date"), __("Type"), __("Document"), __("Mode"), __("Reference"), __("Debit"), __("Credit"), __("Balance"), ""].forEach((label) => {
				const cell = document.createElement("th");
				cell.textContent = label;
				head.appendChild(cell);
			});
			table.appendChild(head);
			(data.rows || []).forEach((row) => {
				const line = document.createElement("tr");
				[row.date, row.type].forEach((value) => {
					const cell = document.createElement("td");
					cell.textContent = text(value);
					line.appendChild(cell);
				});
				const doc = document.createElement("td");
				const link = document.createElement("button");
				link.type = "button";
				link.textContent = row.name || "";
				link.addEventListener("click", () => openDoc(row));
				doc.appendChild(link);
				line.appendChild(doc);
				[row.mode, row.reference_no, money(row.debit), money(row.credit), money(row.balance)].forEach((value) => {
					const cell = document.createElement("td");
					cell.textContent = text(value);
					line.appendChild(cell);
				});
				const icon = document.createElement("td");
				if (row.type === "Payment" && row.name) {
					const button = document.createElement("button");
					button.type = "button";
					button.textContent = __("Download voucher");
					button.addEventListener("click", () => voucher(row.name, row.payment_type));
					icon.appendChild(button);
				}
				line.appendChild(icon);
				table.appendChild(line);
			});
			host.appendChild(table);
			if ((data.pages || 1) > 1) {
				const pager = document.createElement("div");
				const prev = document.createElement("button");
				prev.type = "button";
				prev.textContent = __("Previous");
				prev.disabled = state.page <= 1;
				prev.addEventListener("click", () => {
					state.page -= 1;
					load();
				});
				const next = document.createElement("button");
				next.type = "button";
				next.textContent = __("Next");
				next.disabled = state.page >= data.pages;
				next.addEventListener("click", () => {
					state.page += 1;
					load();
				});
				pager.appendChild(prev);
				pager.appendChild(next);
				host.appendChild(pager);
			}
		}

		function companyNow() {
			if (seed.company) return seed.company;
			try {
				if (window.frappe && frappe.defaults && frappe.defaults.get_user_default) {
					return frappe.defaults.get_user_default("company") || "";
				}
			} catch (error) {}
			const boot = window.frappe && frappe.boot && frappe.boot.melliflous_branding;
			return (boot && boot.company) || "";
		}

		function load() {
			if (!seed.party || !window.frappe || !frappe.call) {
				host.textContent = "";
				return;
			}
			host.textContent = __("Payment and billing history");
			frappe.call({
				method: API,
				args: {
					party_type: seed.party_type || "Customer",
					party: seed.party,
					company: companyNow(),
					date_from: state.date_from,
					date_to: state.date_to,
					page: state.page,
					page_size: 20,
				},
				callback(response) {
					paint((response && response.message) || { rows: [], balance: 0, pages: 1 });
				},
				error(err) {
					host.textContent = (err && err.message) || __("Payment and billing history could not be loaded.");
				},
			});
		}

		host.melliflousReloadHistory = function (next) {
			seed = Object.assign({}, seed, next || {});
			state.page = 1;
			load();
		};
		load();
	};

	window.melliflousMountPartyHistory = function (dialog, readSeed) {
		const history = document.createElement("div");
		history.className = "hisab-party-history";
		let body = null;
		if (dialog && dialog.$wrapper && dialog.$wrapper.find) body = dialog.$wrapper.find(".modal-body").get(0);
		(body || (dialog && dialog.body) || document.body).appendChild(history);
		return function refresh() {
			const next = (readSeed && readSeed()) || {};
			if (!next.party) {
				history.textContent = "";
				return;
			}
			if (history.melliflousReloadHistory) history.melliflousReloadHistory(next);
			else window.melliflousPartyHistory(history, next);
		};
	};
})();
