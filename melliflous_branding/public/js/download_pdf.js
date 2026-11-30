// One visible Download PDF action. The server still checks that the user can read the document.
(function () {
	const DOCTYPES = [
		"Sales Invoice",
		"Purchase Order",
		"Sales Order",
		"Quotation",
		"Delivery Note",
		"Purchase Invoice",
		"Purchase Receipt",
		"Payment Entry",
		"Supplier Quotation",
	];

	function defaultFormat(doctype) {
		const meta = window.frappe && frappe.get_meta && frappe.get_meta(doctype);
		return (meta && meta.default_print_format) || "Standard";
	}

	function pdfUrl(doctype, names, letterhead) {
		const params = new URLSearchParams();
		params.set("doctype", doctype);
		params.set("format", defaultFormat(doctype));
		params.set("no_letterhead", "0");
		if (letterhead) params.set("letterhead", letterhead);
		const many = Array.isArray(names);
		params.set("name", many ? JSON.stringify(names) : names);
		const method = many
			? "frappe.utils.print_format.download_multi_pdf"
			: "frappe.utils.print_format.download_pdf";
		return "/api/method/" + method + "?" + params.toString();
	}

	function openPdf(url) {
		const opened = window.open(url);
		if (!opened) window.location.href = url;
	}

	function downloadOne(doctype, name, letterhead) {
		if (!doctype || !name) return;
		openPdf(pdfUrl(doctype, name, letterhead || ""));
	}

	function downloadMany(doctype, names) {
		const chosen = (names || []).filter(Boolean);
		if (!chosen.length) {
			frappe.msgprint(__("Select a document first."));
			return;
		}
		if (chosen.length === 1) {
			downloadOne(doctype, chosen[0]);
			return;
		}
		openPdf(pdfUrl(doctype, chosen));
	}

	window.melliflousDownloadPdf = downloadOne;
	window.melliflousDownloadPdfs = downloadMany;

	async function shareFile(file, summary) {
		const payload = { files: [file], title: file.name, text: summary };
		if (navigator.canShare && navigator.canShare(payload)) {
			try {
				await navigator.share(payload);
				return;
			} catch (error) {
				if (error && error.name === "AbortError") return;
			}
		}
		const link = document.createElement("a");
		link.href = URL.createObjectURL(file);
		link.download = file.name;
		link.click();
		window.open("https://wa.me/?text=" + encodeURIComponent(summary), "_blank", "noopener");
	}

	window.melliflousShareFile = shareFile;

	async function shareDocument(doctype, name, letterhead) {
		const response = await fetch(pdfUrl(doctype, name, letterhead || ""), { credentials: "same-origin" });
		if (!response.ok) {
			frappe.msgprint(__("Could not prepare the PDF."));
			return;
		}
		const blob = await response.blob();
		const file = new File([blob], name + ".pdf", { type: "application/pdf" });
		await shareFile(file, doctype + " " + name);
	}

	function addFormButton(frm) {
		if (!frm || !frm.doc || frm.is_new() || !frm.doc.name || !frm.page || !frm.page.add_button) return;
		const wrap = frm.page.wrapper;
		if (wrap && $(wrap).find(".melliflous-download-pdf").length) return;
		const button = frm.page.add_button(__("Download PDF"), () => {
			downloadOne(frm.doctype, frm.doc.name, frm.doc.letter_head);
		});
		const share = frm.page.add_button(__("Share"), () => {
			shareDocument(frm.doctype, frm.doc.name, frm.doc.letter_head);
		});
		if (button) {
			button.addClass("melliflous-download-pdf btn-primary");
			button.css({ minHeight: "44px" });
		}
		if (share) {
			share.addClass("melliflous-share-pdf");
			share.css({ minHeight: "44px" });
		}
	}

	function addListAction(listview) {
		if (!listview || listview._melliflous_pdf || !DOCTYPES.includes(listview.doctype)) return;
		if (!listview.page || !listview.page.add_actions_menu_item) return;
		listview._melliflous_pdf = true;
		listview.page.add_actions_menu_item(__("Download PDF"), () => {
			const rows = listview.get_checked_items ? listview.get_checked_items() : [];
			downloadMany(
				listview.doctype,
				rows.map((row) => row.name)
			);
		});
	}

	function install() {
		if (!window.frappe || !frappe.ui || !frappe.ui.form) return;
		DOCTYPES.forEach((doctype) => {
			frappe.ui.form.on(doctype, {
				refresh(frm) {
					addFormButton(frm);
				},
			});
		});
		const proto = frappe.views && frappe.views.ListView && frappe.views.ListView.prototype;
		if (!proto || proto._melliflous_pdf_patched) return;
		proto._melliflous_pdf_patched = true;
		const original = proto.refresh;
		proto.refresh = function () {
			const result = original.apply(this, arguments);
			try {
				addListAction(this);
			} catch (error) {
				/* the list still works without the extra action */
			}
			return result;
		};
	}

	if (window.frappe && frappe.ready) frappe.ready(install);
	else install();
})();
