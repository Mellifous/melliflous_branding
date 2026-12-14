// Receive payment. One dialog for the distributor card, the van day, and the van report.
(function () {
	const API = "melliflous_branding.payment_records";

	function serverMessage(response) {
		const raw =
			response &&
			(response._server_messages || (response.responseJSON && response.responseJSON._server_messages));
		try {
			return JSON.parse(raw)
				.map((row) => {
					try {
						return JSON.parse(row).message || "";
					} catch (error) {
						return String(row || "");
					}
				})
				.filter(Boolean)
				.join(" ");
		} catch (error) {
			return __("The payment could not be saved.");
		}
	}

	function paintPreview(host, plan) {
		host.replaceChildren();
		if (!plan) return;
		const list = document.createElement("div");
		(plan.rows || []).forEach((row) => {
			if (!row.allocated) return;
			const line = document.createElement("div");
			line.style.minHeight = "44px";
			line.style.display = "flex";
			line.style.alignItems = "center";
			line.style.justifyContent = "space-between";
			line.style.gap = "12px";
			line.style.fontSize = "16px";
			line.textContent = __("{0}: {1} of {2}", [row.invoice, row.allocated, row.outstanding]);
			list.appendChild(line);
		});
		if (!list.childNodes.length) {
			const empty = document.createElement("p");
			empty.textContent = __("No open invoice. The amount stays on the payment.");
			list.appendChild(empty);
		}
		const after = document.createElement("p");
		after.style.fontWeight = "700";
		after.style.fontSize = "16px";
		after.textContent = __("Outstanding after submit: {0}", [plan.outstanding_after]);
		if (plan.unallocated) {
			after.textContent += " " + __("({0} not allocated to an invoice)", [plan.unallocated]);
		}
		host.appendChild(list);
		host.appendChild(after);
	}

	window.melliflousReceivePayment = function (seed) {
		seed = seed || {};
		if (!(frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"))) return;
		if (!frappe.ui || !frappe.ui.Dialog) return;
		const previewHost = document.createElement("div");
		let latest = null;
		const dialog = new frappe.ui.Dialog({
			title: __("Receive payment"),
			fields: [
				{
					fieldname: "company",
					fieldtype: "Link",
					options: "Company",
					label: __("Company"),
					read_only: 1,
					default: seed.company || "",
				},
				{
					fieldname: "customer",
					fieldtype: "Link",
					options: "Customer",
					label: __("Customer"),
					reqd: 1,
					default: seed.customer || "",
					onchange() {
						refresh();
					},
				},
				{
					fieldname: "amount",
					fieldtype: "Currency",
					label: __("Amount"),
					reqd: 1,
					onchange() {
						refresh();
					},
				},
				{
					fieldname: "mode",
					fieldtype: "Select",
					label: __("Mode"),
					options: "Cash\nUPI\nBank\nCheque",
					default: "Cash",
					reqd: 1,
				},
				{ fieldname: "reference_no", fieldtype: "Data", label: __("Reference no") },
				{ fieldname: "reference_date", fieldtype: "Date", label: __("Reference date"), default: seed.posting_date || frappe.datetime.get_today() },
				{
					fieldname: "posting_date",
					fieldtype: "Date",
					label: __("Posting date"),
					default: seed.posting_date || frappe.datetime.get_today(),
					reqd: 1,
					onchange() {
						refresh();
					},
				},
				{
					fieldname: "collected_by",
					fieldtype: "Link",
					options: "Sales Person",
					label: __("Collected by"),
					default: seed.sales_person || "",
				},
				{
					fieldname: "van",
					fieldtype: "Link",
					options: "Van",
					label: __("Van"),
					default: seed.van || "",
					read_only: seed.van ? 1 : 0,
				},
				{ fieldname: "preview", fieldtype: "HTML" },
			],
			primary_action_label: __("Save draft"),
			primary_action(values) {
				save(values, 0);
			},
		});
		dialog.customer_company_field = "";
		dialog.set_secondary_action_label(__("Submit"));
		dialog.set_secondary_action(() => {
			const values = dialog.get_values();
			if (!values) return;
			frappe.confirm(__("Submit this payment? This files the collection."), () => save(values, 1));
		});
		dialog.show();
		dialog.$wrapper.find(".btn, input, select").css({ minHeight: "44px", fontSize: "16px" });
		addClose(dialog);
		fillSeed(dialog, seed);
		const submit = dialog.get_secondary_btn();
		submit.css({ minHeight: "44px", fontSize: "16px" });
		submit.hide();
		const slot = dialog.fields_dict.preview.$wrapper.get(0);
		slot.appendChild(previewHost);
		const history = document.createElement("div");
		history.className = "hisab-party-history";
		slot.appendChild(history);

		frappe.call({ method: API + ".payment_form" }).then((response) => {
			const form = (response && response.message) || {};
			dialog.customer_company_field = form.customer_company_field || "";
			if (form.can_submit) submit.show();
		});

		function refresh() {
			const customer = dialog.get_value("customer");
			if (window.melliflousPartyHistory && customer) {
				const next = { party_type: "Customer", party: customer, company: seed.company || "" };
				if (history.melliflousReloadHistory) history.melliflousReloadHistory(next);
				else window.melliflousPartyHistory(history, next);
			}
			const amount = dialog.get_value("amount");
			if (!customer || !amount) {
				latest = null;
				paintPreview(previewHost, null);
				return;
			}
			frappe
				.call({
					method: API + ".payment_preview",
					args: {
						customer: customer,
						company: seed.company || "",
						amount: amount,
						posting_date: dialog.get_value("posting_date"),
					},
				})
				.then((response) => {
					latest = (response && response.message) || null;
					paintPreview(previewHost, latest);
				})
				.catch((response) => {
					latest = null;
					previewHost.textContent = serverMessage(response);
				});
		}

		function save(values, submitFlag) {
			dialog.get_primary_btn().prop("disabled", true);
			frappe
				.call({
					method: API + ".receive_payment",
					args: {
						payload: {
							customer: values.customer,
							company: values.company || (latest && latest.company) || seed.company || "",
							amount: values.amount,
							mode: values.mode,
							reference_no: values.reference_no,
							reference_date: values.reference_date,
							posting_date: values.posting_date,
							collected_by: values.collected_by,
							van: values.van || seed.van || "",
							submit: submitFlag,
							confirmed: submitFlag ? 1 : 0,
						},
					},
				})
				.then((response) => {
					const saved = (response && response.message) || {};
					if (saved.docstatus === 1 && saved.name) {
						dialog.set_primary_action(__("Download voucher (PDF)"), () => {
							if (window.melliflousDownloadVoucher) window.melliflousDownloadVoucher(saved.name);
						});
						if (dialog.set_secondary_action_label) dialog.set_secondary_action_label(__("Print"));
						dialog.set_secondary_action(() => {
							if (window.melliflousPrintVoucher) window.melliflousPrintVoucher(saved.name);
						});
						previewHost.textContent = saved.message || __("Payment saved.");
						if (typeof seed.onSaved === "function") seed.onSaved(saved);
						return;
					}
					dialog.hide();
					if (saved.name && window.melliflousDownloadPdf) {
						frappe.msgprint({
							title: __("Payment saved"),
							message: saved.message || __("Payment saved."),
							primary_action: {
								label: __("Download PDF"),
								action() {
									window.melliflousDownloadPdf("Payment Entry", saved.name);
								},
							},
						});
					} else {
						frappe.show_alert({
							message: saved.message || __("Payment saved."),
							indicator: saved.docstatus === 1 ? "green" : "blue",
						});
					}
					if (saved.submit_error) frappe.msgprint(saved.submit_error);
					if (typeof seed.onSaved === "function") seed.onSaved(saved);
					else if (saved.name) frappe.set_route("Form", "Payment Entry", saved.name);
				})
				.catch((response) => {
					dialog.get_primary_btn().prop("disabled", false);
					frappe.msgprint(serverMessage(response));
				});
		}

		if (seed.customer) refresh();
	};

	function fillSeed(dialog, seed) {
		const pairs = [
			["company", seed.company],
			["customer", seed.customer],
			["van", seed.van],
			["collected_by", seed.sales_person],
			["posting_date", seed.posting_date],
			["reference_date", seed.posting_date],
		];
		pairs.forEach((pair) => {
			if (!pair[1] || !dialog.fields_dict[pair[0]]) return;
			dialog.set_value(pair[0], pair[1]);
		});
	}

	function addClose(dialog) {
		const header = dialog.$wrapper.find(".modal-header");
		let closer = header.find(".btn-modal-close, .close");
		if (!closer.length) {
			closer = $(
				'<button type="button" class="btn btn-modal-close" aria-label="' + __("Close") + '">×</button>'
			);
			header.append(closer);
		}
		closer.attr("aria-label", __("Close"));
		closer.css({
			display: "inline-flex",
			alignItems: "center",
			justifyContent: "center",
			minWidth: "44px",
			minHeight: "44px",
			marginLeft: "auto",
			background: "transparent",
			color: "#fffaf3",
			border: "0",
			fontSize: "28px",
			lineHeight: "1",
		});
		closer.off("click.melliflousPay").on("click.melliflousPay", () => dialog.hide());
		const cancel = $('<button type="button" class="btn btn-default">' + __("Cancel") + "</button>");
		cancel.css({ minHeight: "44px", fontSize: "16px" });
		cancel.on("click", () => dialog.hide());
		dialog.get_primary_btn().before(cancel);
	}
})();
