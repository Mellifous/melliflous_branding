// An empty read-only Attach Image is hidden when "hide empty read-only fields" is on.
// Keep the selfie on the first screen of a new Employee Checkin.
frappe.ui.form.on("Employee Checkin", {
	refresh(frm) {
		["custom_checkin_section", "custom_photo", "custom_employee_photo"].forEach((fieldname) => {
			if (!frm.fields_dict[fieldname]) return;
			frm.set_df_property(fieldname, "hidden", 0);
			frm.set_df_property(fieldname, "read_only", 0);
			frm.toggle_display(fieldname, true);
		});
	},
});
