// Download and print a submitted Payment Entry, and show the party history beside the form.
frappe.ui.form.on("Payment Entry", {
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.name) {
			frm.add_custom_button(__("Download voucher (PDF)"), () => {
				if (window.melliflousDownloadVoucher) window.melliflousDownloadVoucher(frm.doc.name);
			});
			frm.add_custom_button(__("Print"), () => {
				if (window.melliflousPrintVoucher) window.melliflousPrintVoucher(frm.doc.name);
			});
		}
		const host = frm.fields_dict.party && frm.fields_dict.party.$wrapper;
		if (!host || !window.melliflousPartyHistory) return;
		let panel = host.find(".hisab-party-history").get(0);
		if (!panel) {
			panel = document.createElement("div");
			panel.className = "hisab-party-history";
			host.after(panel);
		}
		if (!panel.melliflousReloadHistory) {
			window.melliflousPartyHistory(panel, {
				party_type: frm.doc.party_type,
				party: frm.doc.party,
				company: frm.doc.company,
			});
		} else {
			panel.melliflousReloadHistory({
				party_type: frm.doc.party_type,
				party: frm.doc.party,
				company: frm.doc.company,
			});
		}
	},
	party(frm) {
		frm.trigger("refresh");
	},
});
