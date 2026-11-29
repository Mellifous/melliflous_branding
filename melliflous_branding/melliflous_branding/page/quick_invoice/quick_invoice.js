// Quick Invoice now opens Bulk Invoice. The old page always billed one company.
frappe.pages["quick-invoice"] = frappe.pages["quick-invoice"] || {};
frappe.pages["quick-invoice"].on_page_load = function () {
	const asked = Object.assign({}, frappe.route_options || {});
	const boot = (frappe.boot && frappe.boot.melliflous_branding) || {};
	frappe.route_options = {
		company: asked.company || boot.company || "",
		customer: asked.customer || asked.party_name || "",
		van: asked.van || "",
	};
	frappe.set_route("bulk-invoice");
};
