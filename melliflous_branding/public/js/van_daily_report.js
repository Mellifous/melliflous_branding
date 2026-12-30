// Receive payment from the van day. The van and the date are already on the report.
frappe.ui.form.on("Van Daily Report", {
	onload(frm) {
		frm.set_query("van", () => ({ filters: { hidden: 0 } }));
	},
	refresh(frm) {
		frm.set_query("van", () => ({ filters: { hidden: 0 } }));
		if (!frm.doc || frm.is_new()) return;
		if (!(frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"))) return;
		if (frm.custom_buttons && frm.custom_buttons[__("Receive payment")]) return;
		const button = frm.add_custom_button(__("Receive payment"), () => {
			if (!window.melliflousReceivePayment) return;
			window.melliflousReceivePayment({
				company: frm.doc.company,
				van: frm.doc.van,
				customer: frm.doc.customer || frm.doc.distributor || "",
				posting_date: frm.doc.date,
				sales_person: frm.doc.worked_by,
			});
		});
		button.css({ minHeight: "44px", fontSize: "16px" });
	},
});
