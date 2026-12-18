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
		"team": true,
		"access": true,
		launcher: true,
		"cash-bank": true,
	};

	function pageOpen(name) {
		try {
			var boot = window.frappe && frappe.boot;
			var pages = boot && boot.melliflous_open_pages;
			// Missing list: the boot build failed. Show the link.
			// An empty list is a real denial for someone with no page role.
			if (!Array.isArray(pages)) return true;
			return pages.indexOf(name) !== -1;
		} catch (error) {
			report(error);
			return true;
		}
	}

	function openDoc(doctype, name) {
		try {
			if (!window.frappe || !frappe.set_route) return;
			var kind = clean(doctype);
			var label = clean(name);
			if (PAGES[kind]) {
				if (kind === "distributor-360" && !pageOpen(kind)) return;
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
		hisab.page_open = pageOpen;
		window.hisab = hisab;
	} catch (error) {
		report(error);
	}

	// Desk loads distributor-360 with frappe.desk.desk_page.getpage before the
	// page script exists. Every such call stays quiet. No other page does.
	var GETPAGE = "frappe.desk.desk_page.getpage";

	function isDistributorGetpage(opts) {
		if (!opts || typeof opts !== "object") return false;
		var args = opts.args || {};
		var url = String(opts.url || "");
		var named =
			opts.method === GETPAGE ||
			args.cmd === GETPAGE ||
			/(?:^|\/)frappe\.desk\.desk_page\.getpage(?:\?|$)/.test(url);
		if (opts.method !== "frappe.desk.desk_page.getpage" && !named) return false;
		if (args.name === "distributor-360") return true;
		return /(?:^|[?&])name=distributor-360(?:&|$)/.test(url);
	}

	function silenceDistributorCall(opts) {
		if (!opts) return;
		opts.silent = true;
		if (opts._melliflous_quiet) return;
		opts._melliflous_quiet = true;
		var prior = opts.error;
		opts.error = function () {
			showRoleNote();
			if (typeof prior === "function") return prior.apply(this, arguments);
		};
	}

	function showRoleNote() {
		var host =
			document.querySelector(".layout-main-section") ||
			document.querySelector(".page-content") ||
			document.body;
		if (!host) return;
		var line = document.getElementById("melliflous-role-note");
		if (!line) {
			line = document.createElement("p");
			line.id = "melliflous-role-note";
			host.insertBefore(line, host.firstChild);
		}
		var text = "Not available for your role";
		try {
			if (typeof __ === "function") text = __("Not available for your role");
		} catch (error) {
			report(error);
		}
		line.textContent = text;
	}

	function asCall(opts) {
		if (typeof opts !== "string") return opts;
		return {
			method: opts,
			args: arguments[1],
			callback: arguments[2],
			headers: arguments[3],
		};
	}

	function watchDistributorGetpage() {
		if (!window.frappe) return;
		wrapFrappeCall();
		wrapFrappeRequest();
		// pageview.with_page is what the router calls. Wrap it before that call.
		wrapPageview();
	}

	function wrapFrappeCall() {
		if (!frappe.call || frappe.call._melliflous_getpage) return;
		var original = frappe.call;
		function wrapped(opts) {
			var call = asCall.apply(null, arguments);
			if (!isDistributorGetpage(call)) return original.apply(this, arguments);
			silenceDistributorCall(call);
			return original.call(this, call);
		}
		wrapped._melliflous_getpage = true;
		frappe.call = wrapped;
	}

	function wrapFrappeRequest() {
		if (!frappe.request || !frappe.request.call || frappe.request.call._melliflous_getpage) return;
		var original = frappe.request.call;
		function wrapped(opts) {
			if (isDistributorGetpage(opts)) silenceDistributorCall(opts);
			return original.apply(this, arguments);
		}
		wrapped._melliflous_getpage = true;
		frappe.request.call = wrapped;
	}

	function wrapPageview() {
		var view = frappe.views && frappe.views.pageview;
		if (!view || !view.with_page || view.with_page._melliflous_getpage) return;
		var original = view.with_page;
		function wrapped() {
			// Re-arm in case frappe.call was replaced after this file ran.
			wrapFrappeCall();
			wrapFrappeRequest();
			return original.apply(this, arguments);
		}
		wrapped._melliflous_getpage = true;
		view.with_page = wrapped;
	}

	function dropCachedPages() {
		try {
			var version = "20261218a";
			if (window.localStorage.getItem("melliflous-page-cache") === version) return;
			["distributor-360", "launcher", "parties-khata"].forEach(function (name) {
				window.localStorage.removeItem("_page:" + name);
			});
			window.localStorage.setItem("melliflous-page-cache", version);
		} catch (error) {
			report(error);
		}
	}

	function installGetpageWatch() {
		try {
			watchDistributorGetpage();
		} catch (error) {
			report(error);
		}
		if (window.frappe && frappe.call && frappe.call._melliflous_getpage) return;
		window.setTimeout(function () {
			try {
				watchDistributorGetpage();
			} catch (error) {
				report(error);
			}
		}, 0);
	}

	try {
		dropCachedPages();
		installGetpageWatch();
	} catch (error) {
		report(error);
	}
})();
