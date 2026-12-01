// Bulk Invoice. One draft Sales Invoice per customer. Submit is a separate step.
frappe.pages["bulk-invoice"] = frappe.pages["bulk-invoice"] || {};
frappe.pages["bulk-invoice"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Bulk Invoice"),
		single_column: true,
	});
	if (!(window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn())) {
		const note = document.createElement("p");
		note.textContent = __(
			"Bulk Invoice is hidden. Tick Show Bulk Invoice and Quick Invoice on Melliflous Settings, then refresh the desk."
		);
		(page.body || page.main || wrapper).append(note);
		return;
	}
	ensureBulkStyle();
	const root = document.createElement("div");
	root.className = "melliflous-bulk";
	(page.body || page.main || wrapper).append(root);

	const API = "melliflous_branding.bulk_invoice_records";
	const opened = Object.assign({}, (frappe.route_options) || {});
	if (frappe.route_options) {
		["company", "customer", "van", "posting_date"].forEach((key) => {
			delete frappe.route_options[key];
		});
	}
	const state = {
		company: "",
		priceList: "",
		postingDate: opened.posting_date || frappe.datetime.get_today(),
		canSubmit: false,
		canCreate: false,
		customerCompanyField: "",
		lines: [],
		poll: null,
		results: [],
	};

	function pdfButton(name) {
		const button = el("button", "bulk-link", __("Download PDF"));
		button.type = "button";
		button.addEventListener("click", () => {
			if (name && window.melliflousDownloadPdf) window.melliflousDownloadPdf("Sales Invoice", name);
		});
		return button;
	}

	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text != null) node.textContent = text;
		return node;
	}

	const note = el(
		"p",
		"bulk-note",
		__(
			"Creates draft Sales Invoices, one per customer. Rates come from the price list unless you type one. The invoice number is the next number for that company."
		)
	);
	root.appendChild(note);

	const banner = el("div", "bulk-banner");
	banner.hidden = true;
	root.appendChild(banner);

	const errors = el("ul", "bulk-errors");
	errors.hidden = true;
	root.appendChild(errors);

	const head = el("div", "bulk-head");
	root.appendChild(head);
	const companySlot = el("label", "bulk-field");
	companySlot.appendChild(el("span", "", __("Company")));
	const company = el("select");
	company.setAttribute("aria-label", __("Company"));
	companySlot.appendChild(company);
	const dateSlot = el("label", "bulk-field");
	dateSlot.appendChild(el("span", "", __("Posting date")));
	const posting = el("input");
	posting.type = "date";
	posting.value = state.postingDate;
	posting.setAttribute("aria-label", __("Posting date"));
	dateSlot.appendChild(posting);
	const priceSlot = el("label", "bulk-field");
	priceSlot.appendChild(el("span", "", __("Price list")));
	const price = el("select");
	price.setAttribute("aria-label", __("Price list"));
	priceSlot.appendChild(price);
	const vanSlot = el("label", "bulk-field");
	vanSlot.appendChild(el("span", "", __("Van")));
	const van = el("select");
	van.setAttribute("aria-label", __("Van"));
	vanSlot.appendChild(van);
	const personSlot = el("label", "bulk-field");
	personSlot.appendChild(el("span", "", __("Sales Person")));
	const person = el("select");
	person.setAttribute("aria-label", __("Sales Person"));
	personSlot.appendChild(person);
	head.append(companySlot, dateSlot, priceSlot, vanSlot, personSlot);

	const tools = el("div", "bulk-tools");
	const addRow = button(__("Add row"));
	const addCustomers = button(__("Add customers"));
	const excel = button(__("Excel template"));
	const csv = button(__("CSV template"));
	const upload = button(__("Upload Excel or CSV"));
	const file = el("input");
	file.type = "file";
	file.accept = ".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
	file.hidden = true;
	const clear = button(__("Clear"));
	tools.append(addRow, addCustomers, excel, csv, upload, file, clear);
	root.appendChild(tools);

	const summary = el("p", "bulk-summary", "");
	root.appendChild(summary);
	const lines = el("div", "bulk-lines");
	root.appendChild(lines);

	const actions = el("div", "bulk-tools");
	const create = button(__("Create drafts"), true);
	const submit = button(__("Submit selected"));
	submit.hidden = true;
	actions.append(create, submit);
	root.appendChild(actions);

	const progressWrap = el("div", "bulk-progress-wrap");
	progressWrap.hidden = true;
	const progressText = el("p", "bulk-summary", "");
	const progress = el("div", "bulk-progress");
	progress.setAttribute("role", "progressbar");
	const progressBar = el("div", "bulk-progress-bar");
	progress.appendChild(progressBar);
	progressWrap.append(progressText, progress);
	root.appendChild(progressWrap);

	const resultsHead = el("div", "bulk-results-head");
	resultsHead.hidden = true;
	const selectAll = el("input");
	selectAll.type = "checkbox";
	selectAll.setAttribute("aria-label", __("Select all drafts"));
	resultsHead.append(selectAll, el("span", "", __("Select drafts to submit")));
	root.appendChild(resultsHead);
	const results = el("div", "bulk-results");
	root.appendChild(results);

	function button(label, primary) {
		const node = el("button", primary ? "btn btn-primary" : "btn btn-default", label);
		node.type = "button";
		return node;
	}

	function showTax(warning) {
		if (!warning) return;
		banner.dataset.tax = "1";
		showBanner(warning, true);
	}

	function showBanner(message, isError) {
		banner.hidden = !message;
		banner.classList.toggle("is-error", !!isError);
		banner.textContent = message || "";
	}

	function showErrors(list) {
		errors.replaceChildren();
		const rows = list || [];
		errors.hidden = !rows.length;
		rows.forEach((row) => {
			const text = row.message || row.error || "";
			if (!text) return;
			errors.appendChild(el("li", "", text));
		});
	}

	function fillSelect(node, values, selected, blank) {
		node.replaceChildren();
		if (blank) node.appendChild(new Option(blank, ""));
		(values || []).forEach((value) => {
			const name = value && value.name ? value.name : value;
			const label = value && value.label ? value.label : name;
			const option = new Option(label, name);
			node.appendChild(option);
		});
		if (selected) node.value = selected;
	}

	function control(parent, df) {
		return frappe.ui.form.make_control({ parent: $(parent), df: df, render_input: true });
	}

	function valueOf(ctrl) {
		if (!ctrl || !ctrl.get_value) return "";
		return ctrl.get_value() || "";
	}

	function paintSummary() {
		const customers = new Set();
		state.lines.forEach((line) => {
			const customer = valueOf(line.customer);
			if (!customer) return;
			const day = line.date.value || posting.value || "";
			customers.add(customer + "|" + day);
		});
		summary.textContent = __("{0} lines · {1} invoices", [state.lines.length, customers.size]);
	}

	function addLine(seed) {
		seed = seed || {};
		const card = el("div", "bulk-card");
		const customerSlot = el("div");
		const itemSlot = el("div");
		const qtySlot = el("div");
		const rateSlot = el("div");
		const discountSlot = el("div");
		const dateSlot = el("label", "bulk-field");
		dateSlot.appendChild(el("span", "", __("Invoice date")));
		const date = el("input");
		date.type = "date";
		date.value = seed.invoice_date || "";
		date.setAttribute("aria-label", __("Invoice date"));
		dateSlot.appendChild(date);
		const quote = el("p", "bulk-quote", "");
		const rowTools = el("div", "bulk-tools");
		const copy = button(__("Copy items from last invoice"));
		const remove = button(__("Remove"));
		rowTools.append(copy, remove);
		card.append(customerSlot, itemSlot, qtySlot, rateSlot, discountSlot, dateSlot, quote, rowTools);
		lines.appendChild(card);

		const line = { card, date, quote };
		line.customer = control(customerSlot, {
			fieldtype: "Link",
			options: "Customer",
			label: __("Customer"),
			onchange() {
				paintSummary();
			},
			get_query() {
				const filters = {};
				if (state.customerCompanyField && company.value) {
					filters[state.customerCompanyField] = company.value;
				}
				return { filters: filters };
			},
		});
		line.item = control(itemSlot, {
			fieldtype: "Link",
			options: "Item",
			label: __("Item"),
			onchange() {
				refreshQuote(line);
			},
			get_query() {
				return { filters: { disabled: 0 } };
			},
		});
		line.qty = control(qtySlot, {
			fieldtype: "Float",
			label: __("Qty (pcs)"),
			default: seed.qty || 1,
		});
		line.rate = control(rateSlot, {
			fieldtype: "Currency",
			label: __("Rate"),
			description: __("Blank uses the price list"),
		});
		line.discount = control(discountSlot, {
			fieldtype: "Float",
			label: __("Discount %"),
			description: __("Optional"),
		});
		if (seed.customer) line.customer.set_value(seed.customer);
		if (seed.item_code) line.item.set_value(seed.item_code);
		line.qty.set_value(seed.qty || 1);
		if (seed.rate) line.rate.set_value(seed.rate);
		if (seed.discount) line.discount.set_value(seed.discount);
		copy.addEventListener("click", () => copyLast(line));
		remove.addEventListener("click", () => {
			card.remove();
			state.lines = state.lines.filter((entry) => entry !== line);
			if (!state.lines.length) addLine();
			paintSummary();
		});
		date.addEventListener("change", paintSummary);
		state.lines.push(line);
		paintSummary();
		return line;
	}

	function refreshQuote(line) {
		const item = valueOf(line.item);
		if (!item || !price.value) {
			line.quote.textContent = "";
			return;
		}
		frappe
			.call({
				method: API + ".line_quote",
				args: {
					item_code: item,
					price_list: price.value,
					customer: valueOf(line.customer),
					company: company.value,
					qty: valueOf(line.qty) || 1,
				},
			})
			.then((response) => {
				const quoted = (response && response.message) || {};
				if (quoted.missing) {
					line.quote.textContent = __("No price on {0}. Type a rate.", [price.value]);
					return;
				}
				line.quote.textContent = __("Price list rate {0}", [quoted.rate]);
			})
			.catch(() => {
				line.quote.textContent = "";
			});
	}

	function copyLast(line) {
		const customerName = valueOf(line.customer);
		if (!customerName) {
			showBanner(__("Choose a customer first."), true);
			return;
		}
		if (!company.value) {
			showBanner(__("Choose a company."), true);
			return;
		}
		showBanner("", false);
		frappe
			.call({
				method: API + ".last_invoice_items",
				args: { customer: customerName, company: company.value },
			})
			.then((response) => {
				const data = (response && response.message) || {};
				const items = data.items || [];
				if (!items.length) {
					showBanner(__("No earlier invoice for {0}.", [customerName]), true);
					return;
				}
				const party = data.customer || customerName;
				let first = items[0];
				let rest = items.slice(1);
				if (valueOf(line.item)) {
					first = null;
					rest = items;
				}
				if (first) {
					line.item.set_value(first.item_code);
					line.qty.set_value(first.qty || 1);
					if (first.discount) line.discount.set_value(first.discount);
				}
				rest.forEach((item) =>
					addLine({
						customer: party,
						item_code: item.item_code,
						qty: item.qty,
						discount: item.discount,
					})
				);
				showBanner(__("Copied {0} items from the last invoice.", [items.length]), false);
			})
			.catch((response) => showBanner(serverMessage(response), true));
	}

	function payloadRows() {
		return state.lines.map((line, index) => ({
			row: index + 1,
			customer: valueOf(line.customer),
			item_code: valueOf(line.item),
			qty: valueOf(line.qty),
			rate: valueOf(line.rate),
			discount: valueOf(line.discount),
			invoice_date: line.date.value || "",
		}));
	}

	function headerPayload() {
		return {
			company: company.value,
			posting_date: posting.value,
			price_list: price.value,
			van: van.value,
			sales_person: person.value,
			rows: payloadRows(),
		};
	}

	function replaceLines(rows) {
		lines.replaceChildren();
		state.lines = [];
		if (!rows || !rows.length) {
			addLine();
			return;
		}
		rows.forEach((row) =>
			addLine({
				customer: row.customer,
				item_code: row.item_code,
				qty: row.qty,
				rate: row.rate,
				discount: row.discount,
				invoice_date: row.invoice_date,
			})
		);
	}

	function applyOptions(data, keepPrice) {
		data = data || {};
		fillSelect(price, data.price_lists || [], keepPrice || data.price_list, "");
		fillSelect(van, data.vans || [], van.value, __("None"));
		fillSelect(person, data.sales_persons || [], person.value, __("None"));
		state.priceList = price.value || "";
	}

	function loadContext() {
		frappe
			.call({ method: API + ".form_context" })
			.then((response) => {
				const data = (response && response.message) || {};
				state.canSubmit = !!data.can_submit;
				state.canCreate = !!data.can_create;
				state.customerCompanyField = data.customer_company_field || "";
				const wanted = opened.company || data.company;
				fillSelect(company, data.companies || [], wanted, __("Select"));
				state.company = company.value || "";
				applyOptions(data);
				if (opened.van) van.value = opened.van;
				if (opened.customer && state.lines[0]) state.lines[0].customer.set_value(opened.customer);
				showTax(data.tax_warning);
				create.disabled = !state.canCreate;
				if (!state.canCreate) showBanner(__("You are not allowed to create a Sales Invoice."), true);
				else if (opened.company && company.value !== opened.company) {
					showBanner(__("You cannot bill for {0}.", [opened.company]), true);
				} else if (state.company && state.company !== data.company) {
					loadCompany(state.company);
				}
			})
			.catch((response) => showBanner(serverMessage(response), true));
	}

	function loadCompany(selected) {
		if (!selected) {
			applyOptions({ price_lists: [], vans: [], sales_persons: [] });
			return;
		}
		frappe
			.call({ method: API + ".company_options", args: { company: selected } })
			.then((response) => {
				const data = (response && response.message) || {};
				applyOptions(data, price.value);
				if (opened.van) van.value = opened.van;
				showTax(data.tax_warning);
			})
			.catch((response) => showBanner(serverMessage(response), true));
	}

	function stopPoll() {
		if (state.poll) {
			clearInterval(state.poll);
			state.poll = null;
		}
	}

	function watchJob(jobId) {
		stopPoll();
		let ticks = 0;
		const pull = () => {
			ticks += 1;
			if (ticks > 900) {
				stopPoll();
				showBanner(__("Still working. Open the Sales Invoice list in a minute to see the drafts."), false);
				return;
			}
			frappe
				.call({ method: API + ".job_status", args: { job_id: jobId } })
				.then((response) => {
					const data = (response && response.message) || {};
					paintProgress(data);
					if (data.action === "submit") paintSubmitted(data);
					else paintResults(data);
					if (data.status === "finished" || data.status === "missing" || data.status === "invalid") {
						stopPoll();
						create.disabled = !state.canCreate;
						finishMessage(data);
					}
				})
				.catch((response) => {
					stopPoll();
					create.disabled = !state.canCreate;
					showBanner(serverMessage(response), true);
				});
		};
		pull();
		state.poll = setInterval(pull, 2000);
	}

	function paintProgress(data) {
		const total = Number(data.total) || 0;
		const done = Number(data.done) || 0;
		progressWrap.hidden = !total && data.status !== "running" && data.status !== "queued";
		progressText.textContent = data.label || (total ? __("{0} of {1} invoices", [done, total]) : "");
		const width = total ? Math.min(100, Math.round((done / total) * 100)) : data.status === "finished" ? 100 : 0;
		progressBar.style.width = width + "%";
		progress.setAttribute("aria-valuenow", String(done));
		progress.setAttribute("aria-valuemax", String(total || 0));
		if (data.status === "queued" || data.status === "running") progressWrap.hidden = false;
	}

	function paintResults(data) {
		const created = data.created || [];
		const failed = data.failed || [];
		state.results = created;
		results.replaceChildren();
		resultsHead.hidden = !created.length || !state.canSubmit;
		selectAll.checked = false;
		created.forEach((row) => {
			const line = el("div", "bulk-result");
			if (state.canSubmit) {
				const box = el("input");
				box.type = "checkbox";
				box.value = row.name || "";
				box.setAttribute("aria-label", __("Select {0}", [row.name || ""]));
				line.appendChild(box);
			}
			const link = el("button", "bulk-link", row.name || "");
			link.type = "button";
			link.addEventListener("click", () => frappe.set_route("Form", "Sales Invoice", row.name));
			const meta = el("span", "bulk-meta", [row.customer, __("Draft")].filter(Boolean).join(" · "));
			line.append(link, meta, pdfButton(row.name));
			results.appendChild(line);
		});
		failed.forEach((row) => {
			const line = el("div", "bulk-result is-error");
			const who = row.customer || row.name || __("Invoice");
			line.appendChild(el("span", "", who + ": " + (row.error || "")));
			results.appendChild(line);
		});
		submit.hidden = !state.canSubmit || !created.length;
	}

	function finishMessage(data) {
		const created = (data.created || []).length;
		const failed = (data.failed || []).length;
		if (data.action === "submit") {
			if (failed && created) showBanner(__("{0} submitted. {1} could not be submitted.", [created, failed]), true);
			else if (failed) showBanner(__("None of these invoices could be submitted."), true);
			else showBanner(__("{0} invoices submitted.", [created]), false);
			return;
		}
		if (data.status === "invalid") {
			showErrors(data.errors);
			showBanner(__("Nothing was created. Fix the rows below."), true);
			return;
		}
		if (data.status === "missing") {
			showBanner(__("That job is no longer available."), true);
			return;
		}
		if (failed && created) {
			showBanner(__("{0} drafts saved. {1} could not be saved. The rest were still created.", [created, failed]), true);
			return;
		}
		if (failed) {
			showBanner(__("None of these invoices could be saved."), true);
			return;
		}
		showBanner(__("{0} draft invoices saved. They are not submitted.", [created]), false);
	}

	function paintSubmitted(data) {
		results.replaceChildren();
		resultsHead.hidden = true;
		submit.hidden = true;
		(data.created || []).forEach((row) => {
			const line = el("div", "bulk-result");
			const link = el("button", "bulk-link", row.name || "");
			link.type = "button";
			link.addEventListener("click", () => frappe.set_route("Form", "Sales Invoice", row.name));
			line.append(link, el("span", "bulk-meta", __("Submitted")), pdfButton(row.name));
			results.appendChild(line);
		});
		(data.failed || []).forEach((row) => {
			const line = el("div", "bulk-result is-error");
			line.appendChild(el("span", "", (row.name || __("Invoice")) + ": " + (row.error || "")));
			results.appendChild(line);
		});
	}

	function selectedNames() {
		return Array.from(results.querySelectorAll('input[type="checkbox"]:checked')).map((box) => box.value).filter(Boolean);
	}

	function serverMessage(response) {
		const raw = response && (response._server_messages || (response.responseJSON && response.responseJSON._server_messages));
		try {
			const list = JSON.parse(raw);
			return list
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
			return __("Something went wrong. Check the company, customers, and items, then try again.");
		}
	}

	function download(file) {
		const binary = atob(file.data || "");
		const bytes = new Uint8Array(binary.length);
		for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
		const blob = new Blob([bytes], { type: file.mime || "application/octet-stream" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = file.filename || "bulk-invoice-template";
		document.body.appendChild(link);
		link.click();
		link.remove();
		URL.revokeObjectURL(link.href);
	}

	function fetchTemplate(kind) {
		frappe
			.call({ method: API + ".template_file", args: { kind: kind } })
			.then((response) => download((response && response.message) || {}))
			.catch((response) => showBanner(serverMessage(response), true));
	}

	company.addEventListener("change", () => {
		state.company = company.value || "";
		loadCompany(state.company);
	});
	posting.addEventListener("change", () => {
		state.postingDate = posting.value;
		paintSummary();
	});
	price.addEventListener("change", () => state.lines.forEach(refreshQuote));
	addRow.addEventListener("click", () => addLine());
	clear.addEventListener("click", () => {
		showErrors([]);
		showBanner("", false);
		results.replaceChildren();
		resultsHead.hidden = true;
		submit.hidden = true;
		replaceLines([]);
	});
	addCustomers.addEventListener("click", () => {
		const dialog = new frappe.ui.Dialog({
			title: __("Add customers"),
			fields: [
				{
					fieldname: "customers",
					fieldtype: "MultiSelectList",
					label: __("Customers"),
					reqd: 1,
					get_data(txt) {
						const filters = {};
						if (state.customerCompanyField && company.value) {
							filters[state.customerCompanyField] = company.value;
						}
						return frappe.db.get_link_options("Customer", txt, filters);
					},
				},
				{ fieldname: "item_code", fieldtype: "Link", options: "Item", label: __("Item for each") },
				{ fieldname: "qty", fieldtype: "Float", label: __("Qty (pcs)"), default: 1 },
			],
			primary_action_label: __("Add"),
			primary_action(values) {
				const picked = values.customers || [];
				const names = Array.isArray(picked) ? picked : String(picked).split(/[,\n]/);
				names.map((name) => String(name || "").trim()).filter(Boolean).forEach((name) => {
					addLine({ customer: name, item_code: values.item_code, qty: values.qty || 1 });
				});
				dialog.hide();
				paintSummary();
			},
		});
		dialog.show();
	});
	excel.addEventListener("click", () => fetchTemplate("xlsx"));
	csv.addEventListener("click", () => fetchTemplate("csv"));
	upload.addEventListener("click", () => file.click());
	file.addEventListener("change", () => {
		const chosen = file.files && file.files[0];
		file.value = "";
		if (!chosen) return;
		const reader = new FileReader();
		reader.onload = () => {
			const encoded = String(reader.result || "").split(",").pop();
			showBanner(__("Checking the sheet…"), false);
			frappe
				.call({
					method: API + ".read_upload",
					args: {
						filename: chosen.name,
						data: encoded,
						company: company.value,
						posting_date: posting.value,
						price_list: price.value,
						van: van.value,
						sales_person: person.value,
					},
				})
				.then((response) => {
					const data = (response && response.message) || {};
					replaceLines(data.rows || []);
					showErrors(data.errors);
					if (data.errors && data.errors.length) {
						showBanner(__("Nothing was created. Fix the rows below."), true);
						return;
					}
					showBanner(__("{0} invoices ready. Create drafts when the rows look right.", [data.planned || 0]), false);
				})
				.catch((response) => showBanner(serverMessage(response), true));
		};
		reader.readAsDataURL(chosen);
	});
	create.addEventListener("click", () => {
		showErrors([]);
		showBanner("", false);
		create.disabled = true;
		frappe
			.call({ method: API + ".create_drafts", args: { payload: headerPayload() } })
			.then((response) => {
				const data = (response && response.message) || {};
				if (!data.ok) {
					showErrors(data.errors);
					showBanner(__("Nothing was created. Fix the rows below."), true);
					create.disabled = !state.canCreate;
					return;
				}
				if (data.queued && data.job_id) {
					showBanner(__("Creating {0} invoices in the background.", [data.total || ""]), false);
					paintProgress(data);
					watchJob(data.job_id);
					return;
				}
				paintProgress(data);
				paintResults(data);
				finishMessage(data);
				create.disabled = !state.canCreate;
			})
			.catch((response) => {
				create.disabled = !state.canCreate;
				showBanner(serverMessage(response), true);
			});
	});
	selectAll.addEventListener("change", () => {
		results.querySelectorAll('input[type="checkbox"]').forEach((box) => {
			box.checked = selectAll.checked;
		});
	});
	submit.addEventListener("click", () => {
		const names = selectedNames();
		if (!names.length) {
			showBanner(__("Select a draft first."), true);
			return;
		}
		frappe.confirm(
			__("Submit {0} draft invoices? This files them.", [names.length]),
			() => {
				submit.disabled = true;
				frappe
					.call({
						method: API + ".submit_selected",
						args: { names: names, confirmed: 1 },
					})
					.then((response) => {
						const data = (response && response.message) || {};
						submit.disabled = false;
						if (data.queued && data.job_id) {
							showBanner(__("Submitting {0} invoices in the background.", [names.length]), false);
							watchJob(data.job_id);
							return;
						}
						const failed = (data.failed || []).length;
						const done = (data.created || []).length;
						paintSubmitted(data);
						if (failed) showBanner(__("{0} submitted. {1} could not be submitted.", [done, failed]), true);
						else showBanner(__("{0} invoices submitted.", [done]), false);
					})
					.catch((response) => {
						submit.disabled = false;
						showBanner(serverMessage(response), true);
					});
			}
		);
	});

	addLine();
	loadContext();
};

function ensureBulkStyle() {
	if (document.getElementById("melliflous-bulk-style")) return;
	const style = document.createElement("style");
	style.id = "melliflous-bulk-style";
	style.textContent = [
		".melliflous-bulk { max-width: 920px; display: flex; flex-direction: column; gap: 12px; }",
		".melliflous-bulk * { box-sizing: border-box; }",
		".melliflous-bulk button, .melliflous-bulk select, .melliflous-bulk input, .melliflous-bulk .btn { min-height: 44px; font-size: 16px; }",
		".melliflous-bulk .frappe-control input, .melliflous-bulk .form-control { min-height: 44px; font-size: 16px; }",
		".melliflous-bulk .bulk-note, .melliflous-bulk .bulk-summary { margin: 0; font-size: 16px; }",
		".melliflous-bulk .bulk-head, .melliflous-bulk .bulk-tools, .melliflous-bulk .bulk-card { display: flex; flex-direction: column; gap: 8px; }",
		".melliflous-bulk .bulk-tools { flex-direction: row; flex-wrap: wrap; }",
		".melliflous-bulk .bulk-field { display: flex; flex-direction: column; gap: 4px; font-size: 16px; }",
		".melliflous-bulk .bulk-card { padding: 12px; border: 1px solid var(--melliflous-line, #ead9c8); border-radius: 12px; background: var(--melliflous-card, #fffaf3); }",
		".melliflous-bulk .bulk-banner, .melliflous-bulk .bulk-errors { padding: 12px; border-radius: 12px; background: #eef6f0; }",
		".melliflous-bulk .bulk-banner.is-error, .melliflous-bulk .bulk-errors, .melliflous-bulk .bulk-result.is-error { background: #fde8ec; }",
		".melliflous-bulk .bulk-errors { margin: 0; padding-left: 28px; }",
		".melliflous-bulk .bulk-progress { height: 12px; border-radius: 99px; background: #ead9c8; overflow: hidden; }",
		".melliflous-bulk .bulk-progress-bar { height: 100%; width: 0; background: #c8102e; }",
		".melliflous-bulk .bulk-result, .melliflous-bulk .bulk-results-head { display: flex; align-items: center; gap: 12px; min-height: 44px; }",
		".melliflous-bulk .bulk-link { min-height: 44px; padding: 8px 12px; border: 0; background: transparent; color: #7a0019; font-weight: 700; text-align: left; }",
		"@media (min-width: 800px) { .melliflous-bulk .bulk-head { display: grid; grid-template-columns: 1fr 1fr; } .melliflous-bulk .bulk-card { display: grid; grid-template-columns: 1.2fr 1.2fr 0.6fr 0.7fr 0.6fr; } .melliflous-bulk .bulk-card .bulk-field, .melliflous-bulk .bulk-card .bulk-quote, .melliflous-bulk .bulk-card .bulk-tools { grid-column: 1 / -1; } }",
	].join("\n");
	document.head.appendChild(style);
}
