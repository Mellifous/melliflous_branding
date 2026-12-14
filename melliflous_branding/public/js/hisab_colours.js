// Colour tokens for Hisab 360 and the standard screens. Keep HISAB_TONES
// identical to TONES in desk_colours.py.
(function () {
	window.HISAB_TONES = {
  "amount": {
    "money in": "receivable",
    "money out": "payable",
    "payable": "payable",
    "receivable": "receivable",
    "to collect": "receivable",
    "to pay": "payable"
  },
  "section": {
    "accounts": "accounts",
    "customers": "customers",
    "gst": "gst",
    "gst & tax": "gst",
    "home": "home",
    "items": "items",
    "purchase": "purchase",
    "reports": "accounts",
    "sales": "sales",
    "settings": "accounts",
    "vans": "items",
    "vans & field": "items"
  },
  "status": {
    "canceled": "cancelled",
    "cancelled": "cancelled",
    "credit note issued": "return",
    "debit note issued": "return",
    "draft": "draft",
    "due": "unpaid",
    "overdue": "overdue",
    "overdue and discounted": "overdue",
    "paid": "paid",
    "partially paid": "partial",
    "partly paid": "partial",
    "partly paid and discounted": "partial",
    "return": "return",
    "return issued": "return",
    "unpaid": "unpaid",
    "unpaid and discounted": "unpaid"
  },
  "stock": {
    "expired": "out",
    "expiring": "expiry",
    "low": "low",
    "low stock": "low",
    "near expiry": "expiry",
    "near-expiry": "expiry",
    "out": "out",
    "out of stock": "out"
  }
};

	function fold(value) {
		return String(value || "")
			.replace(/\s+/g, " ")
			.trim()
			.toLowerCase();
	}

	function hisabTone(kind, value) {
		const table = (window.HISAB_TONES && window.HISAB_TONES[fold(kind)]) || {};
		const key = fold(value);
		if (!key) return "";
		return table[key] || "";
	}

	window.melliflousTone = hisabTone;

	function paintTones(root) {
		const scope = root && root.querySelectorAll ? root : document;
		scope.querySelectorAll(".indicator-pill, .es-badge, .indicator").forEach((node) => {
			const token = hisabTone("status", node.textContent);
			if (!token) return;
			node.dataset.hisabTone = token;
		});
	}

	window.melliflousPaintTones = paintTones;
})();
