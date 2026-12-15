// The desk opens on the launcher. /desk, /app, the logo, and the phone Home
// button go there in one tap. Hisaab 360 (command-home) is a card on that
// screen, not the landing. "All apps" is left alone. It does not watch keystrokes.
// "All apps" is left alone. It does not watch keystrokes.
// The path rules mirror melliflous_branding.single_home.standard_home_kind.
(function () {
	const BOTTOM = ".navbar-bottom, .bottom-nav, .mobile-nav, .nav-mobile, .mobile-menu, footer, frappe-mobile-nav, .desk-mobile-nav";

	function fold(value) {
		return String(value || "").replace(/\s+/g, " ").trim().toLowerCase();
	}

	function parts(path) {
		const clean = String(path || "").split("?")[0].split("#")[0].replace(/\/+$/, "");
		return clean.split("/").filter(Boolean);
	}

	function routeParts() {
		if (!window.frappe || !frappe.get_route) return [];
		return frappe.get_route() || [];
	}

	function onCommandHome() {
		const route = routeParts().map(fold);
		if (route[0] === "command-home") return true;
		return (window.location.pathname || "").toLowerCase().indexOf("/command-home") !== -1;
	}

	function onLauncher() {
		const route = routeParts().map(fold);
		if (route[0] === "launcher") return true;
		return (window.location.pathname || "").toLowerCase().indexOf("/launcher") !== -1;
	}

	function workspaceHome() {
		const route = routeParts().map(fold);
		if (route[0] === "form" || route[0] === "list" || route[0] === "query-report" || route[0] === "tree" || route[0] === "report") {
			return false;
		}
		const path = parts(window.location.pathname || "");
		if ((path[0] === "desk" || path[0] === "app") && path.length === 2 && path[1] === "home") return true;
		if (
			path.length === 3 &&
			(path[0] === "desk" || path[0] === "app") &&
			path[2] === "home" &&
			path[1] !== "form" &&
			path[1] !== "list" &&
			path[1] !== "query-report"
		) {
			return true;
		}
		if (!route.length) return false;
		if (route[0] === "home") return true;
		return route[0] === "workspaces" && route.indexOf("private") === -1 && route[route.length - 1] === "home";
	}

	function desktopHome() {
		const path = parts(window.location.pathname || "");
		const route = routeParts().map(fold).filter(Boolean);
		if (route.length && route[0] !== "desktop" && route[0] !== "desk") return false;
		if (route[0] === "desktop" || route[0] === "desk") return true;
		return !route.length && (path.length === 0 || (path.length === 1 && (path[0] === "desk" || path[0] === "app")));
	}

	function homeKind() {
		if (onCommandHome()) return "";
		if (workspaceHome()) return "workspace";
		if (desktopHome()) return "desktop";
		return "";
	}

	function appsChosen() {
		try {
			return window.sessionStorage && sessionStorage.getItem("melliflous-home") === "apps";
		} catch (error) {
			return false;
		}
	}

	function showCards() {
		if (!window.frappe || !frappe.set_route) return;
		try {
			if (frappe.route_flags) frappe.route_flags.replace_route = true;
		} catch (error) {}
		frappe.set_route("launcher");
	}

	const STANDARD = {
		accounting: true,
		selling: true,
		buying: true,
		stock: true,
		manufacturing: true,
		projects: true,
		quality: true,
		support: true,
		crm: true,
		assets: true,
		hr: true,
		payroll: true,
		website: true,
		tools: true,
		build: true,
		integrations: true,
		settings: true,
		users: true,
		home: true,
		"erpnext-settings": true,
		hrms: true,
		"frappe-hr": true,
		loans: true,
	};

	function deskEscape() {
		const query = new URLSearchParams(window.location.search || "");
		if (query.get("show_desk") !== "1") return false;
		const boot = window.frappe && frappe.boot && frappe.boot.melliflous_branding;
		return !!(boot && boot.desk_escape);
	}

	function hiddenWorkspace() {
		const route = routeParts().map(fold);
		if (route[0] === "form" || route[0] === "list" || route[0] === "query-report" || route[0] === "tree" || route[0] === "report" || route[0] === "print") {
			return false;
		}
		const path = parts(window.location.pathname || "").map(fold);
		const slug = route[0] === "workspaces" ? route[route.length - 1] : path.length >= 2 ? path[1] : route[0] || "";
		return !!STANDARD[(slug || "").replace(/\s+/g, "-")];
	}

	function maybeOpen() {
		// /desk, /app, and a standard workspace open the launcher.
		// Hisaab 360 (command-home) stays where it is. It is a card, not the landing.
		// ?show_desk=1 keeps the old page for a System Manager or Administrator.
		// Lists, forms, and query reports are not redirected.
		if (deskEscape()) {
			document.body.classList.add("melliflous-show-desk");
			return;
		}
		document.body.classList.remove("melliflous-show-desk");
		if (onLauncher() || onCommandHome()) return;
		if (homeKind() !== "desktop" && homeKind() !== "workspace" && !hiddenWorkspace()) return;
		if (!window.frappe || !frappe.set_route) return;
		try {
			if (frappe.route_flags) frappe.route_flags.replace_route = true;
		} catch (error) {}
		frappe.set_route("launcher");
	}

	function labelOf(node) {
		return fold(node.getAttribute("aria-label") || node.textContent || "");
	}

	function hrefPath(node) {
		const href = node.getAttribute("href") || "";
		if (!href || href.charAt(0) === "#") return "";
		try {
			return new URL(href, window.location.origin).pathname;
		} catch (error) {
			return href;
		}
	}

	function pointsAtHome(node) {
		if (!node || !node.closest) return false;
		const hit = node.closest("a, button");
		if (!hit) return false;
		if (labelOf(hit) === "all apps") return false;
		const linked = "/" + parts(hrefPath(hit)).join("/");
		if (linked === "/desk" || linked === "/app" || linked === "/desk/home" || linked === "/app/home") return true;
		if (labelOf(hit) !== "home") return false;
		return !!hit.closest(BOTTOM);
	}

	const CARDS = {
		"hisab 360": "command-home",
		"command home": "command-home",
		"parties & khata": "parties-khata",
		"parties and khata": "parties-khata",
		"distributor 360": "distributor-360",
		"vans 360": "vans-360",
		"cash & bank": "cash-bank",
		"cash and bank": "cash-bank",
		"smart reports": "smart-reports",
		"bill scanner": "bill-scanner",
		"selling": "selling",
		"buying": "buying",
		"stock": "stock",
		"accounting": "accounting",
		"accounts": "accounting",
	};

	function onClick(event) {
		if (!pointsAtHome(event.target)) return;
		event.preventDefault();
		event.stopPropagation();
		showCards();
	}

	let lastCard = 0;

	function cardTile(node) {
		// The picture is an img.app-icon inside <a class="desktop-icon">.
		// closest() stops on that image, which has no title, and the anchor's
		// target=_blank then opens a new tab. Walk up to the node that holds the title.
		let current = node && node.nodeType === 1 ? node : node && node.parentElement;
		while (current && current !== document.documentElement) {
			if (current.matches && current.matches(".desktop-icon, .app-icon, .icon-link")) {
				const title = current.querySelector(".icon-title, .app-icon-title, .desktop-icon-title, .app-title");
				if (title && CARDS[fold(title.textContent)]) return current;
			}
			current = current.parentElement;
		}
		return null;
	}

	function openCard(event) {
		const tile = cardTile(event.target);
		if (!tile) return;
		const title = tile.querySelector(".icon-title, .app-icon-title, .desktop-icon-title, .app-title");
		const route = CARDS[fold(title ? title.textContent : "")];
		if (!route) return;
		const now = Date.now();
		if (now - lastCard < 400) {
			event.preventDefault();
			return;
		}
		lastCard = now;
		event.preventDefault();
		event.stopPropagation();
		// An External link of /desk/command-home is prefixed with the site origin, and
		// Frappe sets target=_blank because that href starts with http. Drop the target
		// and route here, so the card stays on /desk/<route>.
		const anchor = tile.closest("a");
		if (anchor) {
			anchor.removeAttribute("target");
			anchor.setAttribute("href", "/desk/" + route);
		}
		if (window.frappe && frappe.set_route) frappe.set_route(route);
		else window.location.assign("/desk/" + route);
	}

	function start() {
		if (document.documentElement && !document.documentElement.dataset.melliflousHome) {
			document.documentElement.dataset.melliflousHome = "1";
			document.addEventListener("click", onClick, true);
			document.addEventListener("click", openCard, true);
			document.addEventListener("touchend", openCard, true);
		}
		if (window.frappe && frappe.router && frappe.router.on) {
			frappe.router.on("change", function () {
				window.setTimeout(maybeOpen, 40);
			});
		}
		window.setTimeout(maybeOpen, 80);
	}

	if (window.jQuery) jQuery(start);
	else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
	else start();
})();
