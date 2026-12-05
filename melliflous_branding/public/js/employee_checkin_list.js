// The check-in selfie sits in the list so it can be compared with the employee photo.
frappe.listview_settings["Employee Checkin"] = {
	add_fields: ["custom_photo"],
	formatters: {
		custom_photo(value) {
			if (!value) return "";
			const src = frappe.utils.escape_html(value);
			return '<img alt="" src="' + src + '" style="height:44px;width:44px;object-fit:cover;border-radius:8px">';
		},
	},
};
