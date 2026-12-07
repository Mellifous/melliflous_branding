// A saved list filter (area Motihari, type Company Van) was hiding the rest of the fleet.
frappe.listview_settings["Van"] = {
	onload(listview) {
		const roles = (frappe.user_roles || []);
		if (roles.indexOf("Distributor & Van Manager") === -1) return;
		const current = (listview.filter_area && listview.filter_area.get && listview.filter_area.get()) || [];
		const sticky = current.some((row) => row[1] === "area" && row[3] === "Motihari")
			&& current.some((row) => row[1] === "van_type" && row[3] === "Company Van");
		if (!sticky || !listview.filter_area || !listview.filter_area.clear) return;
		listview.filter_area.clear(false);
		listview.refresh();
	},
};
