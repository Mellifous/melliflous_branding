// Opens Command Home from the apps screen once. "All apps" on that page sets
// melliflous-home=apps and this file stays quiet. It does not watch keystrokes.
(function () {
	function isHome() {
		if (!window.frappe || !frappe.get_route) return false;
		const route = frappe.get_route() || [];
		const first = route[0] || "";
		return first === "" || first === "desktop" || first === "Desk";
	}

	function maybeOpen() {
		try {
			if (window.sessionStorage && sessionStorage.getItem("melliflous-home") === "apps") return;
		} catch (error) {
			return;
		}
		if (!isHome() || !window.frappe || !frappe.set_route) return;
		frappe.set_route("command-home");
	}

	function start() {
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
