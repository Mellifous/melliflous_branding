// Persistent Hisab 360 sidebar. The apps landing at /desk stays a card grid.
// Standard lists, forms, and reports keep this sidebar and a way back.
(function () {
	const HISAB = {
		"command-home": true,
		"parties-khata": true,
		"cash-bank": true,
		"smart-reports": true,
		"bill-scanner": true,
		"distributor-360": true,
		"vans-360": true,
	};

	function fold(value) {
		return String(value || "")
			.replace(/\s+/g, " ")
			.trim()
			.toLowerCase();
	}

	function routeNow() {
		if (!window.frappe || !frappe.get_route) return [];
		return frappe.get_route() || [];
	}

	function shellKind(route) {
		const parts = (route || []).map(fold).filter(Boolean);
		if (!parts.length) return "";
		if (parts[0] === "desktop" || parts[0] === "desk" || parts[0] === "workspaces" || parts[0] === "app") return "";
		if (HISAB[parts[0]]) return "hisab";
		if (parts[0] === "list" || parts[0] === "form" || parts[0] === "query-report" || parts[0] === "tree" || parts[0] === "report") {
			return "standard";
		}
		return "";
	}

	function allowed(link) {
		if (!link || !link.read) return true;
		try {
			if (window.frappe && frappe.model && frappe.model.can_read) return !!frappe.model.can_read(link.read);
		} catch (error) {
			return true;
		}
		return true;
	}

	function active(link, route) {
		const current = (route || []).map(fold).filter(Boolean);
		const target = ((link && link.route) || []).map(fold).filter(Boolean);
		if (link.kind === "page") return current[0] && target[0] && current[0] === target[0];
		if (link.kind === "new") {
			return current[0] === "form" && current[1] === fold(link.doctype) && current[2] === "new";
		}
		if (link.kind === "list") {
			if (link.filters) return false;
			return current[0] === "list" && current[1] === fold(link.doctype || target[1]);
		}
		if (link.kind === "report") return current[0] === "query-report" && current[1] === fold(link.report || target[1]);
		if (link.kind === "tree") return current[0] === "tree" && current[1] === fold(target[1]);
		if (link.kind === "form") return target.length && target.join("/") === current.slice(0, target.length).join("/");
		return target.join("/") === current.join("/");
	}

	let navCache = null;
	let hintsCache = null;

	function ensureNav(done) {
		if (navCache) {
			done(navCache);
			return;
		}
		if (!window.frappe || !frappe.call) {
			done({ sections: [], create: [] });
			return;
		}
		frappe.call({
			method: "melliflous_branding.hisab_shell_records.sidebar",
			callback(response) {
				navCache = (response && response.message) || { sections: [], create: [] };
				done(navCache);
			},
			error() {
				navCache = {
					sections: [{ label: "Home", tone: "home", links: [{ label: "Home", route: ["command-home"], kind: "page" }] }],
					create: [],
				};
				done(navCache);
			},
		});
	}

	function openLink(link) {
		if (!window.frappe || !frappe.set_route) return;
		closeDrawer();
		const options = Object.assign({}, link.filters || {}, link.options || {});
		if (Object.keys(options).length) frappe.route_options = options;
		if (link.kind === "new" && frappe.new_doc) {
			frappe.new_doc(link.doctype, link.values || {});
			return;
		}
		frappe.set_route.apply(null, link.route || []);
	}

	function goHome() {
		if (!window.frappe || !frappe.set_route) return;
		closeDrawer();
		frappe.set_route("command-home");
	}

	function searchDesk(query) {
		const text = String(query || "").trim();
		const host = document.querySelector(".hisab-results");
		if (!text || !host) {
			if (host) host.textContent = "";
			return;
		}
		const utils = window.frappe && frappe.search && frappe.search.utils;
		if (utils && typeof utils.get_nav_results === "function") {
			try {
				const pending = utils.get_nav_results(text);
				if (pending && typeof pending.then === "function") {
					pending.then((rows) => paintResults(host, rows)).catch(() => focusAwesome(text));
					return;
				}
			} catch (error) {
				focusAwesome(text);
				return;
			}
		}
		focusAwesome(text);
	}

	function focusAwesome(text) {
		const box = document.querySelector("#navbar-search");
		if (!box) return;
		box.focus();
		box.value = text;
		box.dispatchEvent(new Event("input", { bubbles: true }));
	}

	function paintResults(host, rows) {
		host.textContent = "";
		(rows || []).slice(0, 8).forEach((row) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = row.label || row.value || "";
			button.addEventListener("click", () => {
				if (row.route && window.frappe && frappe.set_route) frappe.set_route.apply(null, row.route);
				host.textContent = "";
				closeDrawer();
			});
			host.appendChild(button);
		});
	}

	function closeDrawer() {
		document.body.classList.remove("hisab-drawer-open");
	}

	function collapsed() {
		try {
			return localStorage.getItem("hisab-side-collapsed") === "1";
		} catch (error) {
			return false;
		}
	}

	function mount(nav, route) {
		let side = document.getElementById("hisab-sidebar");
		if (!side) {
			side = document.createElement("aside");
			side.id = "hisab-sidebar";
			side.setAttribute("aria-label", "Hisab 360");
			document.body.appendChild(side);
		}
		let burger = document.querySelector(".hisab-burger");
		if (!burger) {
			burger = document.createElement("button");
			burger.type = "button";
			burger.className = "hisab-burger";
			burger.setAttribute("aria-label", "Menu");
			burger.textContent = "☰";
			burger.addEventListener("click", () => document.body.classList.toggle("hisab-drawer-open"));
			document.body.appendChild(burger);
		}
		let backdrop = document.querySelector(".hisab-backdrop");
		if (!backdrop) {
			backdrop = document.createElement("div");
			backdrop.className = "hisab-backdrop";
			backdrop.addEventListener("click", closeDrawer);
			document.body.appendChild(backdrop);
		}
		side.textContent = "";
		const tools = document.createElement("div");
		tools.className = "hisab-side-tools";
		const collapse = document.createElement("button");
		collapse.type = "button";
		collapse.className = "hisab-collapse";
		collapse.textContent = "☰";
		collapse.setAttribute("aria-label", "Collapse sidebar");
		collapse.addEventListener("click", () => {
			const next = !document.body.classList.contains("hisab-side-collapsed");
			document.body.classList.toggle("hisab-side-collapsed", next);
			try {
				localStorage.setItem("hisab-side-collapsed", next ? "1" : "0");
			} catch (error) {}
		});
		const newer = document.createElement("button");
		newer.type = "button";
		newer.className = "hisab-new";
		newer.textContent = "+ New";
		const menu = document.createElement("div");
		menu.className = "hisab-create";
		(nav.create || []).filter(allowed).forEach((link) => {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = link.label;
			button.addEventListener("click", () => openLink(link));
			menu.appendChild(button);
		});
		newer.addEventListener("click", () => menu.classList.toggle("is-open"));
		tools.appendChild(collapse);
		tools.appendChild(newer);
		side.appendChild(tools);
		side.appendChild(menu);
		const search = document.createElement("input");
		search.className = "hisab-search";
		search.type = "search";
		search.placeholder = "Party, item, or invoice";
		search.setAttribute("aria-label", "Search");
		const results = document.createElement("div");
		results.className = "hisab-results";
		let timer = 0;
		search.addEventListener("input", () => {
			window.clearTimeout(timer);
			timer = window.setTimeout(() => searchDesk(search.value), 180);
		});
		side.appendChild(search);
		side.appendChild(results);
		const navEl = document.createElement("div");
		navEl.className = "hisab-nav";
		(nav.sections || []).forEach((section) => {
			const links = (section.links || []).filter(allowed);
			if (!links.length) return;
			const block = document.createElement("section");
			block.className = "hisab-section";
			block.dataset.hisabSection = section.tone || "";
			const label = document.createElement("span");
			label.className = "hisab-nav-label";
			label.textContent = section.label;
			block.appendChild(label);
			links.forEach((link) => {
				const button = document.createElement("button");
				button.type = "button";
				button.textContent = link.label;
				if (active(link, route)) button.classList.add("is-active");
				button.addEventListener("click", () => openLink(link));
				block.appendChild(button);
			});
			navEl.appendChild(block);
		});
		side.appendChild(navEl);
		document.body.classList.toggle("hisab-side-collapsed", collapsed() && window.matchMedia("(min-width: 900px)").matches);
	}

	function mountBack(kind) {
		document.querySelectorAll(".hisab-backbar").forEach((node) => node.remove());
		if (kind !== "standard") return;
		const host = document.querySelector(".page-head") || document.querySelector(".layout-main-section") || document.querySelector("#body");
		if (!host) return;
		const bar = document.createElement("div");
		bar.className = "hisab-backbar";
		const button = document.createElement("button");
		button.type = "button";
		button.textContent = "← Back to Hisab 360";
		button.addEventListener("click", goHome);
		bar.appendChild(button);
		host.prepend(bar);
	}

	function applyHints(frm) {
		if (!frm || !frm.doctype) return;
		const rows = (hintsCache && hintsCache[frm.doctype]) || [];
		rows.forEach((row) => {
			const field = frm.get_field && frm.get_field(row.fieldname);
			if (!field || !field.df) return;
			field.df.description = row.description;
		});
	}

	function loadHints() {
		if (hintsCache || !window.frappe || !frappe.call) return;
		frappe.call({
			method: "melliflous_branding.hisab_shell_records.form_hints",
			callback(response) {
				hintsCache = (response && response.message) || {};
			},
		});
	}

	function measureDock() {
		let width = 0;
		const nodes = document.querySelectorAll("aside, nav, div, header");
		for (let index = 0; index < nodes.length; index++) {
			const node = nodes[index];
			if (node.id === "hisab-sidebar" || (node.closest && node.closest("#hisab-sidebar"))) continue;
			const rect = node.getBoundingClientRect();
			if (rect.left > 4 || rect.width < 32 || rect.width > 80 || rect.height < 240) continue;
			const style = window.getComputedStyle(node);
			if (style.position !== "fixed" && style.position !== "sticky") continue;
			if (style.display === "none" || style.visibility === "hidden") continue;
			width = Math.max(width, Math.round(rect.width));
		}
		return width;
	}

	function applyDock() {
		const mobile = window.matchMedia("(max-width: 899px)").matches;
		const width = mobile ? 0 : measureDock() || 40;
		document.documentElement.style.setProperty("--dock-width", width + "px");
	}

	function refreshShell() {
		const route = routeNow();
		const kind = shellKind(route);
		applyDock();
		document.body.classList.toggle("hisab-shell", !!kind);
		document.body.classList.toggle("hisab-shell-standard", kind === "standard");
		document.body.classList.toggle("hisab-shell-hisab", kind === "hisab");
		if (!kind) {
			closeDrawer();
			const body = document.getElementById("body");
			if (body) body.style.marginLeft = "";
			document.querySelectorAll(".hisab-backbar").forEach((node) => node.remove());
			return;
		}
		ensureNav((nav) => {
			mount(nav, routeNow());
			mountBack(shellKind(routeNow()));
			window.setTimeout(() => mountBack(shellKind(routeNow())), 250);
		});
		loadHints();
		if (window.melliflousPaintTones) window.melliflousPaintTones(document);
	}

	function hookLists() {
		const proto = window.frappe && frappe.views && frappe.views.ListView && frappe.views.ListView.prototype;
		if (!proto || proto._hisabTone || !proto.refresh) return;
		proto._hisabTone = true;
		const original = proto.refresh;
		proto.refresh = function () {
			const result = original.apply(this, arguments);
			window.setTimeout(() => {
				if (window.melliflousPaintTones) window.melliflousPaintTones(document);
			}, 40);
			return result;
		};
	}

	function hookForms() {
		if (!window.frappe || !frappe.ui || !frappe.ui.form || !frappe.ui.form.on) return;
		["Sales Invoice", "Purchase Invoice", "Payment Entry", "Customer", "Supplier", "Item", "Journal Entry"].forEach((doctype) => {
			frappe.ui.form.on(doctype, {
				refresh(frm) {
					applyHints(frm);
					if (doctype === "Sales Invoice") showBatch(frm);
				},
			});
		});
	}

	function showBatch(frm) {
		const field = frm.get_field && frm.get_field("items");
		const grid = field && field.grid;
		if (!grid) return;
		["batch_no", "custom_batch_no"].forEach((fieldname) => {
			const df = (grid.docfields || []).find((row) => row.fieldname === fieldname);
			if (!df) return;
			df.in_list_view = 1;
			df.reqd = 0;
			df.hidden = 0;
			if (fieldname === "custom_batch_no") df.label = "Batch No";
		});
	}

	function boot() {
		refreshShell();
		hookLists();
		hookForms();
		if (window.frappe && frappe.router && frappe.router.on && !window._hisabShellRoute) {
			window._hisabShellRoute = true;
			frappe.router.on("change", () => window.setTimeout(refreshShell, 40));
		}
		if (!window._hisabDockResize) {
			window._hisabDockResize = true;
			window.addEventListener("resize", applyDock);
		}
	}

	if (window.frappe && frappe.ready) frappe.ready(boot);
	else boot();

	window.hisabShellKind = shellKind;
})();
