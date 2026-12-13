frappe.query_reports["Franchise Own Item Profit"] = {
	filters: [
		{ fieldname: "franchise", label: __("Franchise"), fieldtype: "Link", options: "Customer",
			get_query: () => ({ filters: { custom_franchise_pos: 1 } }) },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -29), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.item_code && ((column.fieldname === "profit" && data.profit < 0) || (column.fieldname === "no_cost_sales" && data.no_cost_sales > 0))) {
			value = `<span style="color: var(--red-500)">${value}</span>`;
		}
		return value;
	},
};
