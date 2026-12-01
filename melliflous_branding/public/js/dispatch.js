// Dispatch from a submitted Sales Order or Sales Invoice. The delivery note stays a draft.
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		melliflousDispatchButton(frm);
	},
});

frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		melliflousDispatchButton(frm);
	},
});

function melliflousDispatchButton(frm) {
	if (!frm.doc || frm.is_new() || cint(frm.doc.docstatus) !== 1) return;
	const access = window.frappe && frappe.boot && frappe.boot.melliflous_access;
	const level = access && access.cards && access.cards.distributor;
	if (level && level !== "Create & Edit" && level !== "Full") return;
	if (frm._melliflous_dispatch) return;
	frm._melliflous_dispatch = true;
	frm.add_custom_button(__("Dispatch"), () => openDispatchDialog(frm), __("Create"));
}

function openDispatchDialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Dispatch"),
		fields: [
			{ fieldname: "dispatch_date", fieldtype: "Date", label: __("Dispatch Date"), default: frappe.datetime.get_today() },
			{ fieldname: "dispatch_time", fieldtype: "Time", label: __("Dispatch Time") },
			{ fieldname: "vehicle_no", fieldtype: "Data", label: __("Vehicle No") },
			{ fieldname: "transporter", fieldtype: "Data", label: __("Transporter") },
			{ fieldname: "driver_name", fieldtype: "Data", label: __("Driver Name") },
			{ fieldname: "driver_phone", fieldtype: "Data", label: __("Driver Phone") },
			{ fieldname: "lr_no", fieldtype: "Data", label: __("LR No") },
			{ fieldname: "eway_bill_no", fieldtype: "Data", label: __("e-Way Bill No") },
			{ fieldname: "no_of_boxes", fieldtype: "Int", label: __("No. of Boxes") },
			{ fieldname: "weight", fieldtype: "Float", label: __("Weight (kg)") },
			{ fieldname: "dispatch_remarks", fieldtype: "Small Text", label: __("Remarks") },
		],
		primary_action_label: __("Create draft"),
		primary_action(values) {
			dialog.hide();
			frappe.call({
				method: "melliflous_branding.pipeline_records.make_dispatch_note",
				args: {
					source_doctype: frm.doc.doctype,
					source_name: frm.doc.name,
					details: JSON.stringify(values || {}),
				},
				callback(response) {
					const created = (response && response.message) || {};
					if (created.name) {
						frappe.show_alert({ message: __("Draft delivery note {0}", [created.name]), indicator: "green" });
						frappe.set_route("Form", "Delivery Note", created.name);
					}
				},
			});
		},
	});
	dialog.show();
}
