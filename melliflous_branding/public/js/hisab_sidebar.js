// Persistent Hisab 360 sidebar. The apps landing at /desk stays a card grid.
// Standard lists, forms, and reports keep this sidebar and a way back.
(function () {
	const HISAB = {
		"command-home": true,
		launcher: true,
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

	const NAV_TTL = 5 * 60 * 1000;

	function navStoreKey() {
		const user = (window.frappe && frappe.session && frappe.session.user) || "user";
		return "hisab-nav-cache:" + user;
	}

	function readNavStore() {
		try {
			const parsed = JSON.parse(sessionStorage.getItem(navStoreKey()) || "null");
			if (parsed && Date.now() - parsed.at < NAV_TTL) return parsed.nav;
		} catch (error) {}
		return null;
	}

	function writeNavStore(nav) {
		try {
			sessionStorage.setItem(navStoreKey(), JSON.stringify({ at: Date.now(), nav: nav }));
		} catch (error) {}
	}

	function ensureNav(done) {
		if (navCache) {
			done(navCache);
			return;
		}
		const stored = readNavStore();
		if (stored) {
			navCache = stored;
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
				writeNavStore(navCache);
				done(navCache);
			},
			error() {
				navCache = {
					sections: [{ label: "Home", tone: "home", links: [{ label: "Home", route: ["launcher"], kind: "page" }] }],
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
		if (link.kind === "new" && link.doctype === "Payment Entry" && window.melliflousAllocatePayment) {
			const values = link.values || {};
			window.melliflousAllocatePayment({
				direction: values.payment_type === "Pay" ? "out" : "in",
				party_type: values.party_type,
			});
			return;
		}
		if (link.kind === "new" && frappe.new_doc) {
			frappe.new_doc(link.doctype, link.values || {});
			return;
		}
		frappe.set_route.apply(null, link.route || []);
	}

	function goHome() {
		if (!window.frappe || !frappe.set_route) return;
		closeDrawer();
		frappe.set_route("launcher");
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
			timer = window.setTimeout(() => {
				applyMenuFilter(search.value);
				searchDesk(search.value);
			}, 180);
		});
		side.appendChild(search);
		side.appendChild(results);
		const navEl = document.createElement("div");
		navEl.className = "hisab-nav";
		const saved = readOpens();
		(nav.sections || []).forEach((section) => {
			const links = (section.links || []).filter(allowed);
			if (!links.length) return;
			const block = document.createElement("section");
			const isHome = section.label === "Home";
			block.className = "hisab-section" + (isHome ? " is-home" : "");
			block.dataset.hisabSection = section.tone || "";
			block.dataset.label = section.label || "";
			block.dataset.home = isHome ? "1" : "0";
			if (!isHome) {
				const header = document.createElement("button");
				header.type = "button";
				header.className = "hisab-acc";
				header.setAttribute("aria-expanded", "false");
				const mark = document.createElement("span");
				mark.className = "hisab-acc-mark";
				mark.setAttribute("aria-hidden", "true");
				const title = document.createElement("span");
				title.className = "hisab-nav-label";
				title.textContent = section.label;
				const chev = document.createElement("span");
				chev.className = "hisab-acc-chev";
				chev.textContent = "▸";
				header.appendChild(mark);
				header.appendChild(title);
				header.appendChild(chev);
				const body = document.createElement("div");
				body.className = "hisab-acc-body";
				body.id = "hisab-acc-" + fold(section.label).replace(/[^a-z0-9]+/g, "-");
				header.setAttribute("aria-controls", body.id);
				const inner = document.createElement("div");
				links.forEach((link) => inner.appendChild(linkButton(link, route)));
				body.appendChild(inner);
				header.addEventListener("click", (event) => {
					event.preventDefault();
					const next = !block.classList.contains("is-open");
					setOpen(block, next);
					rememberOpen(section.label, next);
				});
				block.appendChild(header);
				block.appendChild(body);
				const current = links.some((link) => active(link, route));
				setOpen(block, current || saved[section.label] === 1);
				if (current) rememberOpen(section.label, true);
			} else {
				links.forEach((link) => block.appendChild(linkButton(link, route)));
			}
			navEl.appendChild(block);
		});
		side.appendChild(navEl);
		const boot = window.frappe && frappe.boot && frappe.boot.melliflous_branding;
		if (boot && boot.desk_escape) {
			const hatch = document.createElement("button");
			hatch.type = "button";
			hatch.className = "hisab-link";
			hatch.textContent = "Old desk";
			hatch.addEventListener("click", () => {
				const slug = window.prompt("Workspace slug, for example accounting");
				if (!slug) return;
				window.location.assign("/desk/" + String(slug).trim().toLowerCase().replace(/\s+/g, "-") + "?show_desk=1");
			});
			side.appendChild(hatch);
		}
		side.dataset.ready = "1";
		document.body.classList.toggle("hisab-side-collapsed", collapsed() && window.matchMedia("(min-width: 900px)").matches);
	}

	function linkButton(link, route) {
		const button = document.createElement("button");
		button.type = "button";
		button.className = "hisab-link";
		button.textContent = link.label;
		if (active(link, route)) button.classList.add("is-active");
		button.addEventListener("click", () => openLink(link));
		return button;
	}

	function setOpen(block, open) {
		block.classList.toggle("is-open", !!open);
		const header = block.querySelector(".hisab-acc");
		const chev = block.querySelector(".hisab-acc-chev");
		if (header) header.setAttribute("aria-expanded", open ? "true" : "false");
		if (chev) chev.textContent = open ? "▾" : "▸";
	}

	function openKey() {
		const user = (window.frappe && frappe.session && frappe.session.user) || "user";
		return "hisab-side-open:" + user;
	}

	function readOpens() {
		try {
			return JSON.parse(localStorage.getItem(openKey()) || "{}");
		} catch (error) {
			return {};
		}
	}

	function rememberOpen(label, open) {
		const all = readOpens();
		all[label] = open ? 1 : 0;
		try {
			localStorage.setItem(openKey(), JSON.stringify(all));
		} catch (error) {}
	}

	function applyMenuFilter(query) {
		const needle = fold(query);
		document.querySelectorAll("#hisab-sidebar .hisab-section").forEach((block) => {
			let shown = 0;
			block.querySelectorAll(".hisab-link").forEach((button) => {
				const hit = !needle || fold(button.textContent).indexOf(needle) !== -1 || fold(block.dataset.label).indexOf(needle) !== -1;
				button.hidden = !hit;
				if (hit) shown += 1;
			});
			block.hidden = shown === 0;
			if (needle && shown && block.dataset.home !== "1") setOpen(block, true);
			if (!needle && block.dataset.home !== "1") {
				const saved = readOpens();
				const current = !!block.querySelector(".hisab-link.is-active");
				setOpen(block, current || saved[block.dataset.label] === 1);
			}
		});
	}

	function updateActive(route) {
		document.querySelectorAll("#hisab-sidebar .hisab-link").forEach((button) => button.classList.remove("is-active"));
		document.querySelectorAll("#hisab-sidebar .hisab-section").forEach((block) => {
			let current = false;
			block.querySelectorAll(".hisab-link").forEach((button) => {
				const label = fold(button.textContent);
				const match = (window._hisabNavLinks || []).some((link) => fold(link.label) === label && active(link, route));
				if (match) {
					button.classList.add("is-active");
					current = true;
				}
			});
			if (current && block.dataset.home !== "1") {
				setOpen(block, true);
				rememberOpen(block.dataset.label, true);
			}
		});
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

	function loadHints(done) {
		if (hintsCache) {
			if (done) done();
			return;
		}
		try {
			const stored = sessionStorage.getItem("hisab-form-hints");
			if (stored) {
				hintsCache = JSON.parse(stored);
				if (done) done();
				return;
			}
		} catch (error) {}
		if (!window.frappe || !frappe.call) return;
		frappe.call({
			method: "melliflous_branding.hisab_shell_records.form_hints",
			callback(response) {
				hintsCache = (response && response.message) || {};
				try {
					sessionStorage.setItem("hisab-form-hints", JSON.stringify(hintsCache));
				} catch (error) {}
				if (done) done();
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

	let measuredDock = 0;
	function applyDock() {
		const mobile = window.matchMedia("(max-width: 899px)").matches;
		if (mobile) {
			document.documentElement.style.setProperty("--dock-width", "0px");
			return;
		}
		if (!measuredDock) measuredDock = measureDock() || 40;
		document.documentElement.style.setProperty("--dock-width", measuredDock + "px");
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
		const side = document.getElementById("hisab-sidebar");
		if (side && side.dataset.ready === "1") {
			updateActive(routeNow());
			mountBack(kind);
			window.setTimeout(() => mountBack(shellKind(routeNow())), 250);
			return;
		}
		ensureNav((nav) => {
			window._hisabNavLinks = [];
			(nav.sections || []).forEach((section) => {
				(section.links || []).forEach((link) => window._hisabNavLinks.push(link));
			});
			mount(nav, routeNow());
			mountBack(shellKind(routeNow()));
			window.setTimeout(() => mountBack(shellKind(routeNow())), 250);
		});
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
					loadHints(() => applyHints(frm));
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
			window.addEventListener("resize", () => {
				measuredDock = 0;
				applyDock();
			});
		}
	}

	if (window.frappe && frappe.ready) frappe.ready(boot);
	else boot();

	window.hisabShellKind = shellKind;

	window.melliflousCachedPage = function (key, method, args, onData, ttl, onEmpty) {
		const storageKey = "hisab-page:" + key;
		let cached = null;
		try {
			cached = JSON.parse(sessionStorage.getItem(storageKey) || "null");
		} catch (error) {
			cached = null;
		}
		const fresh = cached && Date.now() - cached.at < (ttl || 60000);
		if (cached && cached.data) onData(cached.data);
		else if (onEmpty) onEmpty();
		if (fresh || !window.frappe || !frappe.call) return;
		frappe.call({
			method: method,
			args: args,
			callback(response) {
				const data = (response && response.message) || {};
				try {
					sessionStorage.setItem(storageKey, JSON.stringify({ at: Date.now(), data: data }));
				} catch (error) {}
				onData(data);
			},
		});
	};
})();
