// The selfie sits beside the employee name. Attach Image cannot be a list column on v16.
frappe.listview_settings["Employee Checkin"] = {
	add_fields: ["custom_photo", "employee_name"],
	formatters: {
		employee(value, df, doc) {
			const name = frappe.utils.escape_html((doc && (doc.employee_name || value)) || "");
			const photo = doc && doc.custom_photo;
			if (!photo) return name;
			const src = frappe.utils.escape_html(photo);
			return (
				'<img alt="" src="' +
				src +
				'" style="height:44px;width:44px;object-fit:cover;border-radius:8px;margin-right:8px;vertical-align:middle">' +
				name
			);
		},
	},
};
