// Home company on Item and Supplier. A new record takes the user's default company.
(function () {
	function bind(doctype) {
		frappe.ui.form.on(doctype, {
			refresh(frm) {
				if (frm.is_new() && !frm.doc.custom_company) {
					const company = frappe.defaults.get_user_default("company");
					if (company) frm.set_value("custom_company", company);
				}
			},
		});
	}

	bind("Item");
	bind("Supplier");
})();
