// Copyright (c) 2023, Dexciss Technology Pvt Ltd and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Member Milk Ledger"] = {
	"filters": [
		{
			"fieldname":"company",
			"label": __("Company"),
			"fieldtype": "Link",
			"options": "Company",
			"reqd": 1,
			"default": frappe.defaults.get_user_default("Company")
		},
		{
			"fieldname":"from_date",
			"label": __("From Date"),
			"fieldtype": "Date",
			"reqd": 1,
			"default": frappe.datetime.add_months(frappe.datetime.get_today(), -1),
		},
		{
			"fieldname":"to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			"reqd": 1,
			"default": frappe.datetime.get_today(),
		},
		{
			"fieldname":"group_by",
			"label": __("Group By"),
			"fieldtype": "Select",
			"options": ["","DCS","Member","Shift","Date","Status"]
		},
		{
			"fieldname":"member",
			"label": __("Member"),
			"fieldtype": "Link",
			// "reqd": 1,
			"options":"Supplier",
			// "depends_on": "eval: doc.group_by == 'Member'",
		},
		{
			"fieldname":"dcs",
			"label": __("DCS"),
			"fieldtype": "Link",
			// "reqd": 1,
			"options":"Warehouse",
			// "depends_on": "eval: doc.group_by == 'DCS'",
		},
		{
			"fieldname":"shift",
			"label": __("Shift"),
			"fieldtype": "Select",
			// "reqd": 1,
			// "default": frappe.datetime.get_today(),
			"options":["","Morning","Evening"],
			// "depends_on": "eval: doc.group_by == 'Shift'",
		},
		{
			// Blank shows both
			"fieldname":"status",
			"label": __("Milk Entry Status"),
			"fieldtype": "Select",
			"options":["","Draft","Submitted"],
		},
		

	],

	onload(report) {
		frappe.require("/assets/dairy/js/milk_excel_match.js", () => dairy.milk_excel_match.add_button(report));
	},

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		// Not in a submitted Farmer Billing yet (or no meaning in a total): nothing to compare
		if (
			["billing_rate", "rate_difference", "amount_difference"].includes(column.fieldname) &&
			(data[column.fieldname] === undefined || data[column.fieldname] === null)
		) {
			return "";
		}
		if (["rate_difference", "amount_difference"].includes(column.fieldname) && data[column.fieldname]) {
			const colour = data[column.fieldname] > 0 ? "red" : "green";
			value = `<span style="color: var(--${colour}-600);">${value}</span>`;
		}
		if (data.is_total) {
			// Columns that have no meaning in a total stay empty
			return value ? `<b>${value}</b>` : value;
		}
		if (
			(column.fieldname === "status" && !data.parent) ||
			(column.fieldname === "entry_status" && data.docstatus === 0)
		) {
			value = `<span style="color: var(--orange-600);">${value}</span>`;
		}
		return value;
	},
};
