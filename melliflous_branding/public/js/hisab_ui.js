// Shared open helpers. The launcher calls these. A failure is written to the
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

	var PAGES = {
		"command-home": true,
		"distributor-360": true,
		"vans-360": true,
		"smart-reports": true,
		"check-in": true,
		"access": true,
		launcher: true,
		"cash-bank": true,
	};

	function openDoc(doctype, name) {
		try {
			if (!window.frappe || !frappe.set_route) return;
			var kind = clean(doctype);
			var label = clean(name);
			if (PAGES[kind]) {
				if (kind === "smart-reports" && label) frappe.route_options = { tab: label };
				frappe.set_route(kind);
				return;
			}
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

	function button(label, kind) {
		var node = document.createElement("button");
		node.type = "button";
		node.className = "hisab-ui-button" + (kind === "quiet" ? " is-quiet" : "");
		node.textContent = label;
		return node;
	}

	function headerCompany() {
		try {
			var boot = window.frappe && frappe.boot && frappe.boot.melliflous_branding;
			if (boot && boot.company) return boot.company;
		} catch (error) {
			report(error);
		}
		return "";
	}

	function openPayment(direction) {
		try {
			if (!window.melliflousAllocatePayment) return;
			var side = direction === "out" ? "out" : "in";
			window.melliflousAllocatePayment({ direction: side, company: headerCompany() });
		} catch (error) {
			report(error);
		}
	}

	function newDoc(doctype, values) {
		try {
			if (!window.frappe || !frappe.new_doc) return;
			var payload = values || {};
			if (payload.melliflous_fast) {
				frappe.route_options = { melliflous_fast: 1 };
			}
			frappe.new_doc(doctype, payload);
		} catch (error) {
			report(error);
		}
	}

	try {
		var hisab = window.hisab || {};
		hisab.button = button;
		hisab.open_doc = openDoc;
		hisab.open_party = openParty;
		hisab.open_payment = openPayment;
		hisab.new_doc = newDoc;
		window.hisab = hisab;
	} catch (error) {
		report(error);
	}
})();
