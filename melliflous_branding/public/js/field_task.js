// An assignee updates progress. They do not reassign the task or change its links.
frappe.ui.form.on("Field Task", {
	refresh(frm) {
		const roles = frappe.user_roles || [];
		const user = (frappe.session && frappe.session.user) || "";
		const manager =
			user === "Administrator" ||
			roles.indexOf("System Manager") !== -1 ||
			roles.indexOf("Distributor & Van Manager") !== -1;
		if (manager) return;
		["title", "description", "assigned_to", "assigned_by", "priority", "due_date", "distributor", "van", "company"].forEach(
			(field) => frm.set_df_property(field, "read_only", 1)
		);
	},
});
