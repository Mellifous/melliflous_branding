frappe.pages["launcher"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Home"), single_column: true });
	const root = document.createElement("div");
	root.className = "mx-launch";
	page.main.append(root);
	const style = document.createElement("style");
	style.textContent = [
		".mx-launch{display:grid;grid-template-columns:1fr 1fr;gap:12px}",
		".mx-launch-card{min-height:96px;min-width:0;border:1px solid var(--hisab-line);border-radius:18px;background:var(--hisab-card);color:var(--hisab-ink);font-size:16px;font-weight:800;text-align:left;padding:16px;box-shadow:inset 4px 0 0 var(--tone)}",
	].join("");
	document.head.appendChild(style);

	const cards = [
		{ key: "hisaab", label: __("Hisaab 360"), tone: "var(--hisab-ink)", run: () => window.hisab.open_doc("command-home") },
		{ key: "distributor", label: __("Distributor 360"), tone: "var(--hisab-customers)", run: () => window.hisab.open_doc("distributor-360") },
		{ key: "vans", label: __("Vans 360"), tone: "var(--hisab-items)", run: () => window.hisab.open_doc("vans-360") },
		{ key: "payment", label: __("Payments"), tone: "var(--hisab-accounts)", needsCreate: true, run: () => window.hisab.open_payment("in") },
		{ key: "sell", label: __("Sell"), tone: "var(--hisab-sales)", run: () => window.hisab.new_doc("Sales Invoice", { melliflous_fast: 1 }) },
		{ key: "purchases", label: __("Purchases"), tone: "var(--hisab-purchase)", run: () => window.hisab.new_doc("Purchase Invoice", { melliflous_fast: 1 }) },
		{ key: "stock", label: __("Stock"), tone: "var(--hisab-items)", run: () => window.hisab.open_doc("smart-reports", "stock") },
		{ key: "reports", label: __("Reports"), tone: "var(--hisab-draft)", run: () => window.hisab.open_doc("smart-reports") },
		{ key: "attendance", label: __("Attendance"), tone: "var(--hisab-gst)", run: () => window.hisab.open_doc("check-in") },
		{ key: "team", label: __("Team"), tone: "var(--hisab-gst)", team: true, run: () => window.hisab.open_doc("team") },
		{ key: "access", label: __("ERP Access"), tone: "var(--hisab-cancelled)", owner: true, run: () => window.hisab.open_doc("access") },
	];

	function distributorPageOpen() {
		if (!window.hisab || typeof hisab.page_open !== "function") return true;
		return hisab.page_open("distributor-360");
	}

	function allowed(card) {
		const access = (frappe.boot && frappe.boot.melliflous_access) || {};
		if (!access.cards) return card.key === "attendance";
		if (card.owner) return !!access.owner;
		if (card.team) return !!access.team;
		if (!access.cards[card.key]) return false;
		if (card.key === "distributor" && !distributorPageOpen()) return false;
		if (!card.needsCreate) return true;
		try {
			return !!(frappe.model && frappe.model.can_create && frappe.model.can_create("Payment Entry"));
		} catch (error) {
			return false;
		}
	}

	cards.filter(allowed).forEach((card) => {
		const button = document.createElement("button");
		button.type = "button";
		button.className = "mx-launch-card";
		button.style.setProperty("--tone", card.tone);
		button.textContent = card.label;
		button.addEventListener("click", card.run);
		root.appendChild(button);
	});
};
