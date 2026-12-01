// The same check-in panel as the Attendance card. Camera starts only when Check in is tapped.
frappe.pages["check-in"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Check in"), single_column: true });
	if (window.melliflousMountAttendance) window.melliflousMountAttendance(page.main);
};
