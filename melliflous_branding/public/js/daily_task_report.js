frappe.ui.form.on("Daily Task Report", {
	refresh(frm) {
		if (frm.is_new() && !frm.doc.employee) {
			frappe.call({
				method: "melliflous_branding.team_records.my_employee",
				callback(response) {
					const row = (response && response.message) || {};
					if (row.employee) frm.set_value("employee", row.employee);
					if (row.staff_kind) frm.set_value("staff_kind", row.staff_kind);
					frm.set_df_property("employee", "read_only", !row.sees_team);
					frm.set_df_property("staff_kind", "read_only", !row.sees_team);
					if (row.staff_kind === "Van") {
						frappe.msgprint(__("Van staff file a Van Daily Report."));
					}
				},
			});
		}
		fillStrike(frm);
	},
	counters_visited: fillStrike,
	productive_counters: fillStrike,
	employee(frm) {
		if (!frm.doc.employee) return;
		frappe.db.get_value("Employee", frm.doc.employee, "custom_staff_kind", (row) => {
			if (row && row.custom_staff_kind) frm.set_value("staff_kind", row.custom_staff_kind);
		});
	},
});

function fillStrike(frm) {
	const visited = frm.doc.counters_visited || 0;
	const rate = visited ? ((frm.doc.productive_counters || 0) / visited) * 100 : 0;
	if (frm.doc.strike_rate !== rate) frm.set_value("strike_rate", rate);
}
