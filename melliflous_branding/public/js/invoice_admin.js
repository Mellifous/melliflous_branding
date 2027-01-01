// Rename and delete stay with Invoice Admin. e-Invoice and e-Way Bill stay manual.
// India Compliance still adds its buttons. This script only hides them for everyone else.
const GST_DELETE_WARNING =
	"Deleting a submitted or cancelled invoice can break the GST invoice series, GSTR-1, and any e-invoice or e-way bill. Continue only if GST has been handled.";

function melliflousInvoiceAdmin(frm) {
	const boot = window.frappe && frappe.boot;
	const manage = !!(boot && boot.melliflous_invoice_admin);
	const einvoice = !!(boot && boot.melliflous_can_einvoice);
	const sales = frm.doc && frm.doc.doctype === "Sales Invoice";
	if (!sales && !manage && frm.perm && frm.perm[0]) {
		frm.perm[0].delete = 0;
	}
	setTimeout(() => {
		hideInvoiceMenus(manage, sales);
		lockSubmittedBill(frm);
		if (!einvoice) hideEInvoiceButtons(frm);
		if (sales) showDeleteInvoiceButton(frm);
	}, 0);
	wrapBillCancel(frm);
	if (sales && !frm._melliflous_sales_delete_wrapped && frm.savetrash) {
		frm._melliflous_sales_delete_wrapped = true;
		frm.savetrash = () => deleteSalesInvoiceWithReason(frm);
	}
	if (!sales && manage && !frm._melliflous_invoice_wrapped) {
		frm._melliflous_invoice_wrapped = true;
		const originalTrash = frm.savetrash && frm.savetrash.bind(frm);
		const originalRename = frm.rename && frm.rename.bind(frm);
		if (originalTrash) frm.savetrash = () => confirmInvoiceDelete(frm, originalTrash);
		if (originalRename) frm.rename = () => renameInvoiceWithReason(frm, originalRename);
	}
	if (sales && manage && !frm._melliflous_rename_wrapped && frm.rename) {
		frm._melliflous_rename_wrapped = true;
		const originalRename = frm.rename.bind(frm);
		frm.rename = () => renameInvoiceWithReason(frm, originalRename);
	}
}

let deleteAllowed = null;
function loadDeleteAllowed() {
	// One call for the desk session. Form refresh used to ask again on every open.
	if (deleteAllowed) return deleteAllowed;
	deleteAllowed = frappe
		.call({ method: "melliflous_branding.invoice_admin_records.may_delete_sales_invoice" })
		.then((response) => !!(response && response.message && cint(response.message.allowed)))
		.catch(() => {
			deleteAllowed = null;
			return false;
		});
	return deleteAllowed;
}

function showDeleteInvoiceButton(frm) {
	// A saved draft or a cancelled invoice. The server, not boot, decides who sees it.
	if (!frm.doc || frm.is_new()) return;
	const status = cint(frm.doc.docstatus);
	if (status !== 0 && status !== 2) return;
	const ticket = (frm._delete_invoice_ticket || 0) + 1;
	frm._delete_invoice_ticket = ticket;
	loadDeleteAllowed().then((allowed) => {
		if (ticket !== frm._delete_invoice_ticket) return;
		if (!frm.doc || cint(frm.doc.docstatus) !== status) return;
		if (!allowed) return;
		if (frm._delete_invoice_button) return;
		const button = frm.add_custom_button(__("Delete Invoice"), () => deleteSalesInvoiceWithReason(frm));
		frm._delete_invoice_button = true;
		if (button) button.addClass("btn-danger");
	});
}

function deleteSalesInvoiceWithReason(frm) {
	const irn = ((frm.doc && frm.doc.irn) || "").trim();
	if (irn) {
		frappe.msgprint(__("This invoice has an IRN. Cancel the e-invoice before deleting it."));
		return;
	}
	if (cint(frm.doc.docstatus) === 1) {
		frappe.msgprint(__("Cancel this invoice before deleting it."));
		return;
	}
	const ask = () => askDeletionReason([frm.doc.name], () => frappe.set_route("List", "Sales Invoice"));
	if (cint(frm.doc.docstatus) === 2) {
		frappe.confirm(__(GST_DELETE_WARNING), ask);
		return;
	}
	ask();
}

function canCancelBill() {
	const boot = window.frappe && frappe.boot;
	return !!(boot && boot.melliflous_can_cancel_bill);
}

function showLockedBadge(frm) {
	if (!frm || !frm.doc || cint(frm.doc.docstatus) !== 1) return;
	if (frm.dashboard && frm.dashboard.add_comment) {
		frm.page && frm.page.set_indicator && frm.page.set_indicator(__("Locked"), "orange");
	}
	const host = (frm.page && frm.page.wrapper && frm.page.wrapper.find(".page-title").get(0)) || null;
	if (!host || host.querySelector(".melliflous-locked")) return;
	const badge = document.createElement("span");
	badge.className = "melliflous-locked indicator-pill orange";
	badge.textContent = __("Locked");
	badge.style.cssText = "margin-left:8px;display:inline-flex;align-items:center;min-height:24px;padding:2px 8px;border-radius:999px;background:#ffedd5;color:#9a3412;font-weight:700";
	host.appendChild(badge);
}

function hideBillActions(frm) {
	const submitted = frm && frm.doc && cint(frm.doc.docstatus) === 1;
	const cancelled = frm && frm.doc && cint(frm.doc.docstatus) === 2;
	const allowCancel = canCancelBill();
	document.querySelectorAll(".dropdown-menu li, .dropdown-menu .dropdown-item, .page-actions .btn, .custom-actions .btn").forEach((item) => {
		const text = (item.textContent || "").replace(/\s+/g, " ").trim();
		const hideRename = text === "Rename" && submitted;
		const hideCancel = text === "Cancel" && submitted && !allowCancel;
		const hideAmend = text === "Amend" && cancelled && !allowCancel;
		if (hideRename || hideCancel || hideAmend) {
			const node = item.closest("li") || item;
			node.remove();
		}
	});
	if (submitted && frm.page && frm.page.clear_secondary_action) {
		/* keep the page actions that are not Cancel */
	}
}

function lockSubmittedBill(frm) {
	showLockedBadge(frm);
	hideBillActions(frm);
}

function wrapBillCancel(frm) {
	if (!frm || frm._melliflous_cancel_wrapped || !frm.savecancel) return;
	frm._melliflous_cancel_wrapped = true;
	const original = frm.savecancel.bind(frm);
	frm.savecancel = () => {
		if (!frm.doc || cint(frm.doc.docstatus) !== 1) {
			original();
			return;
		}
		if (!canCancelBill()) {
			frappe.msgprint(__("Only Administrator or a person allowed to cancel bills can cancel this."));
			return;
		}
		askCancelReason(frm);
	};
}

function askCancelReason(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Cancel"),
		fields: [
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for cancellation"), reqd: 1 },
			{ fieldname: "server_error", fieldtype: "HTML" },
		],
		primary_action_label: __("Cancel bill"),
		primary_action(values) {
			const reason = ((values && values.reason) || "").replace(/\s+/g, " ").trim();
			if (!reason) {
				showDeletionError(dialog, __("Enter a reason for cancelling this bill."));
				return;
			}
			dialog.disable_primary_action();
			frappe
				.call({
					method: "melliflous_branding.bill_lock_records.cancel_bill",
					args: { doctype: frm.doc.doctype, name: frm.doc.name, reason },
				})
				.then(() => {
					dialog.hide();
					frm.reload_doc();
				})
				.catch((error) => {
					dialog.enable_primary_action();
					showDeletionError(dialog, serverErrorText(error));
				});
		},
	});
	dialog.show();
}

function hideInvoiceMenus(manage, sales) {
	// Only an item whose whole label is Rename or Delete. "Delete Invoice" and
	// "Delete with reason" stay. Sales Invoice Delete is the custom button.
	document.querySelectorAll(".dropdown-menu li, .dropdown-menu .dropdown-item").forEach((item) => {
		const text = (item.textContent || "").replace(/\s+/g, " ").trim();
		if (text === "Delete Invoice" || text === "Delete Payment" || text === "Delete with reason") return;
		const hideRename = text === "Rename" && !manage;
		const hideDelete = text === "Delete" && !sales && !manage;
		if (hideRename || hideDelete) item.remove();
	});
}

function hideEInvoiceButtons(frm) {
	["Generate e-Invoice", "Generate e-Waybill", "e-Invoice", "e-Waybill"].forEach((label) => {
		if (frm.remove_custom_button) frm.remove_custom_button(__(label));
	});
	if (frm.remove_custom_button) {
		frm.remove_custom_button(__("Generate"), "e-Invoice");
		frm.remove_custom_button(__("Generate"), "e-Waybill");
	}
	document.querySelectorAll(".custom-actions .btn, .inner-group-button .dropdown-item, .page-actions .btn").forEach((node) => {
		const text = (node.textContent || "").replace(/\s+/g, " ").trim();
		if (text === "Delete Invoice" || text === "Delete Payment" || text === "Delete with reason") return;
		if (/^Generate e-Invoice$/i.test(text) || /^Generate e-Waybill$/i.test(text) || /^Generate e-Way Bill$/i.test(text)) {
			const item = node.closest("li") || node;
			item.remove();
		}
	});
}

function confirmInvoiceDelete(frm, originalTrash) {
	const irn = (frm.doc.irn || "").trim();
	if (irn) {
		frappe.msgprint(__("This invoice has an IRN. Cancel the e-invoice before deleting it."));
		return;
	}
	if (cint(frm.doc.docstatus) === 1) {
		frappe.msgprint(__("Cancel this invoice before deleting it."));
		return;
	}
	const run = () => {
		if (frm.doc.doctype === "Sales Invoice") {
			askDeletionReason([frm.doc.name], () => frappe.set_route("List", "Sales Invoice"));
			return;
		}
		if (originalTrash) originalTrash();
	};
	if (cint(frm.doc.docstatus) === 2) {
		frappe.confirm(__(GST_DELETE_WARNING), run);
		return;
	}
	run();
}

function askDeletionReason(names, done) {
	const dialog = new frappe.ui.Dialog({
		title: __("Delete"),
		fields: [
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason for deletion"),
				reqd: 1,
			},
			{ fieldname: "server_error", fieldtype: "HTML" },
		],
		primary_action_label: __("Delete"),
		primary_action(values) {
			const reason = ((values && values.reason) || "").replace(/\s+/g, " ").trim();
			if (!reason) {
				showDeletionError(dialog, __("Enter a reason for deletion."));
				return;
			}
			dialog.disable_primary_action();
			frappe
				.call({
					method: "melliflous_branding.invoice_admin_records.delete_sales_invoices",
					args: { names, reason },
				})
				.then(() => {
					dialog.hide();
					if (done) done();
				})
				.catch((error) => {
					dialog.enable_primary_action();
					showDeletionError(dialog, serverErrorText(error));
				});
		},
	});
	dialog.show();
}

function renameInvoiceWithReason(frm, originalRename) {
	if (cint(frm.doc.docstatus) === 1) {
		frappe.msgprint(__("A submitted bill cannot be renamed."));
		return;
	}
	if (cint(frm.doc.docstatus) === 0) {
		originalRename();
		return;
	}
	const dialog = new frappe.ui.Dialog({
		title: __("Rename"),
		fields: [
			{ fieldname: "new_name", fieldtype: "Data", label: __("New invoice number"), reqd: 1, default: frm.doc.name },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
		],
		primary_action_label: __("Rename"),
		primary_action(values) {
			dialog.disable_primary_action();
			frappe
				.call({
					method: "melliflous_branding.invoice_admin_records.rename_invoice",
					args: {
						doctype: frm.doc.doctype,
						old: frm.doc.name,
						new: values.new_name,
						reason: values.reason,
					},
				})
				.then((response) => {
					dialog.hide();
					const renamed = response && response.message && response.message.name;
					if (renamed) frappe.set_route("Form", frm.doc.doctype, renamed);
				})
				.catch(() => dialog.enable_primary_action());
		},
	});
	dialog.show();
}

function showDeletionError(dialog, text) {
	const message = (text || "").replace(/\s+/g, " ").trim();
	if (dialog && dialog.fields_dict && dialog.fields_dict.server_error) {
		const safe = frappe.utils.escape_html(message);
		dialog.fields_dict.server_error.$wrapper.html(safe ? `<div class="text-danger">${safe}</div>` : "");
	}
	if (message) {
		frappe.hide_msgprint && frappe.msg_dialog && frappe.msg_dialog.hide();
		frappe.msgprint({ title: __("Could not delete"), message: message, indicator: "red" });
	}
}

function serverErrorText(error) {
	const response = (error && (error.responseJSON || error)) || {};
	let raw = response._server_messages || response.exc || response.message || "";
	if (Array.isArray(raw)) raw = raw.map((row) => (typeof row === "string" ? row : JSON.stringify(row))).join("\n");
	if (typeof raw !== "string") raw = String(raw || "");
	let text = raw;
	try {
		const parsed = JSON.parse(raw);
		if (Array.isArray(parsed)) {
			text = parsed
				.map((row) => {
					if (typeof row !== "string") return String(row || "");
					try {
						const item = JSON.parse(row);
						return (item && item.message) || row;
					} catch (parseError) {
						return row;
					}
				})
				.join("\n");
		}
	} catch (parseError) {
		text = raw;
	}
	const holder = document.createElement("div");
	holder.innerHTML = text;
	return (holder.textContent || "").replace(/\s+/g, " ").trim() || __("Could not delete this document.");
}

function melliflousPaymentDelete(frm) {
	setTimeout(() => lockSubmittedBill(frm), 0);
	wrapBillCancel(frm);
	if (!frm.doc || frm.is_new() || cint(frm.doc.docstatus) !== 2) return;
	const ticket = (frm._delete_payment_ticket || 0) + 1;
	frm._delete_payment_ticket = ticket;
	loadDeleteAllowed().then((allowed) => {
		if (ticket !== frm._delete_payment_ticket) return;
		if (!frm.doc || cint(frm.doc.docstatus) !== 2) return;
		if (!allowed) return;
		if (frm._delete_payment_button) return;
		const button = frm.add_custom_button(__("Delete Payment"), () => {
			askPaymentDeletionReason(frm.doc.name, () => frappe.set_route("List", "Payment Entry"));
		});
		frm._delete_payment_button = true;
		if (button) button.addClass("btn-danger");
	});
}

function askPaymentDeletionReason(name, done) {
	const dialog = new frappe.ui.Dialog({
		title: __("Delete Payment"),
		fields: [
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason for deletion"),
				reqd: 1,
			},
			{ fieldname: "server_error", fieldtype: "HTML" },
		],
		primary_action_label: __("Delete"),
		primary_action(values) {
			const reason = ((values && values.reason) || "").replace(/\s+/g, " ").trim();
			if (!reason) {
				showDeletionError(dialog, __("Enter a reason for deletion."));
				return;
			}
			dialog.disable_primary_action();
			frappe
				.call({
					method: "melliflous_branding.invoice_admin_records.delete_payment_entries",
					args: { names: [name], reason },
				})
				.then(() => {
					dialog.hide();
					if (done) done();
				})
				.catch((error) => {
					dialog.enable_primary_action();
					showDeletionError(dialog, serverErrorText(error));
				});
		},
	});
	dialog.show();
}

frappe.ui.form.on("Sales Invoice", { refresh: melliflousInvoiceAdmin });
frappe.ui.form.on("Purchase Invoice", { refresh: melliflousInvoiceAdmin });
frappe.ui.form.on("Payment Entry", { refresh: melliflousPaymentDelete });
