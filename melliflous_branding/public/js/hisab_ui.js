// Shared open helpers. No page calls these yet. A failure is written to the
// console and is not shown to the user.
// On submit, on_update and on_submit both fire, so each submit sends two
// hisab_doc_changed events. Every listener must debounce about 1 second per doctype+name.
(function () {
	function report(error) {
		try {
			console.error(error);
		} catch (ignored) {}
	}

	function clean(value) {
		return String(value || "").replace(/\s+/g, " ").trim();
	}

	function openDoc(doctype, name) {
		try {
			if (!window.frappe || !frappe.set_route) return;
			var kind = clean(doctype);
			var label = clean(name);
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
			if (kind === "Sales Invoice" || kind === "Purchase Invoice") {
				frappe.route_options = { melliflous_fast: 1 };
				frappe.set_route("Form", kind, label);
				return;
			}
			if (kind) frappe.set_route("Form", kind, label);
		} catch (error) {
			report(error);
		}
	}

	function openParty(partyType, party) {
		try {
			var kind = clean(partyType);
			if (kind !== "Customer" && kind !== "Supplier") return;
			openDoc(kind, party);
		} catch (error) {
			report(error);
		}
	}

	function newDoc(doctype, values) {
		try {
			if (!window.frappe || !frappe.new_doc) return;
			frappe.new_doc(doctype, values || {});
		} catch (error) {
			report(error);
		}
	}

	try {
		var hisab = window.hisab || {};
		hisab.open_doc = openDoc;
		hisab.open_party = openParty;
		hisab.new_doc = newDoc;
		window.hisab = hisab;
	} catch (error) {
		report(error);
	}
})();
