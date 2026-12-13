// One home screen. /desk, /app, /desk/home, /app/home, and the mobile Home
// button open Command Home. "All apps" on that page sets melliflous-home=apps
// and this file leaves the apps screen alone. It does not watch keystrokes.
// The path rules mirror melliflous_branding.single_home.standard_home_kind.
(function () {
	const BOTTOM = ".navbar-bottom, .bottom-nav, .mobile-nav, .nav-mobile, .mobile-menu, footer";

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

	function openCommandHome() {
		if (!window.frappe || !frappe.set_route || onCommandHome()) return;
		try {
			if (frappe.route_flags) frappe.route_flags.replace_route = true;
		} catch (error) {}
		frappe.set_route("command-home");
	}

	function maybeOpen() {
		const kind = homeKind();
		if (!kind) return;
		if (kind === "desktop" && appsChosen()) return;
		openCommandHome();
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

	function onClick(event) {
		if (!pointsAtHome(event.target)) return;
		event.preventDefault();
		event.stopPropagation();
		openCommandHome();
	}

	function start() {
		if (document.documentElement && !document.documentElement.dataset.melliflousHome) {
			document.documentElement.dataset.melliflousHome = "1";
			document.addEventListener("click", onClick, true);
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
