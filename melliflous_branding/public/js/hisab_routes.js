// Where a tap in Hisab 360 lands. Mirrors desk_ux.hisab_destination and hisab_report.
// Sales Invoice stays the fast billing form. Parties, payments, and the books
// that have a Hisab page do not drop into the classic list.
(function () {
	function clean(value) {
		return String(value || "").replace(/\s+/g, " ").trim();
	}

	function openDoc(doctype, name) {
		if (!window.frappe || !frappe.set_route) return;
		const kind = clean(doctype);
		const label = clean(name);
		if (kind === "Customer" || kind === "Supplier") {
			frappe.route_options = { party: label, party_type: kind };
			frappe.set_route("parties-khata");
			return;
		}
		if (kind === "Payment Entry") {
			frappe.route_options = { voucher: label };
			frappe.set_route("cash-bank");
			return;
		}
		if (kind === "Sales Invoice") {
			frappe.route_options = { melliflous_fast: 1 };
			frappe.set_route("Form", "Sales Invoice", label);
			return;
		}
		if (kind) frappe.set_route("Form", kind, label);
	}

	function openReport(report) {
		if (!window.frappe || !frappe.set_route) return;
		const text = clean(report).toLowerCase();
		if (!text) return;
		if (text.indexOf("receivable") !== -1 || text.indexOf("payable") !== -1 || text.indexOf("ageing") !== -1 || text.indexOf("aging") !== -1) {
			frappe.route_options = { tab: "ageing" };
			frappe.set_route("smart-reports");
			return;
		}
		if (text.indexOf("stock") !== -1) {
			frappe.route_options = { tab: "stock" };
			frappe.set_route("smart-reports");
			return;
		}
		if (text.indexOf("profit") !== -1) {
			frappe.route_options = { tab: "profit" };
			frappe.set_route("smart-reports");
			return;
		}
		if (text.indexOf("general ledger") !== -1 || text === "gl") {
			frappe.set_route("cash-bank");
			return;
		}
		frappe.set_route("query-report", clean(report));
	}

	window.melliflousOpenDoc = openDoc;
	window.melliflousOpenReport = openReport;
})();
