frappe.query_reports["Franchise Sold without Bill"] = {
	filters: [
		{ fieldname: "franchise", label: __("Franchise"), fieldtype: "Link", options: "Customer",
			get_query: () => ({ filters: { custom_franchise_pos: 1 } }) },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -29), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "per_shop", label: __("One line per shop"), fieldtype: "Check", default: 1 },
	],
};
