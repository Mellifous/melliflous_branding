// The company link follows User Permissions. This role may pick any company.
frappe.ui.form.on("Van", {
	refresh(frm) {
		const roles = frappe.user_roles || [];
		if (roles.indexOf("Distributor & Van Manager") === -1) return;
		frm.set_df_property("company", "ignore_user_permissions", 1);
	},
});
