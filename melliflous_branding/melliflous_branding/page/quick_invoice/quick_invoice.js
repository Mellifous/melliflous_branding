// Quick Invoice now opens Bulk Invoice. The old page always billed one company.
frappe.pages["quick-invoice"] = frappe.pages["quick-invoice"] || {};
frappe.pages["quick-invoice"].on_page_load = function (wrapper) {
	if (!(window.melliflousInvoicingToolsOn && window.melliflousInvoicingToolsOn())) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Quick Invoice"), single_column: true });
		const note = document.createElement("p");
		note.textContent = __(
			"Quick Invoice is hidden. Tick Show Bulk Invoice and Quick Invoice on Melliflous Settings, then refresh the desk."
		);
		(page.body || page.main || wrapper).append(note);
		return;
	}
	const asked = Object.assign({}, frappe.route_options || {});
	const boot = (frappe.boot && frappe.boot.melliflous_branding) || {};
	frappe.route_options = {
		company: asked.company || boot.company || "",
		customer: asked.customer || asked.party_name || "",
		van: asked.van || "",
	};
	frappe.set_route("bulk-invoice");
};
