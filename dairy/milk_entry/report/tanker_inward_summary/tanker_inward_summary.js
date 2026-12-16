// Copyright (c) 2024, BDF and contributors
// For license information, please see license.txt

frappe.query_reports["Tanker Inward Summary"] = {
	filters: [
		{ label: __("From Date"), fieldname: "from_date", fieldtype: "Date", reqd: 1, default: frappe.datetime.month_start() },
		{ label: __("To Date"), fieldname: "to_date", fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ label: __("Inward Type"), fieldname: "inward_type", fieldtype: "Select", options: "Own Collection\nBulk Inward", default: "Own Collection", reqd: 1 },
		{
			label: __("Supplier"),
			fieldname: "supplier",
			fieldtype: "Link",
			options: "Supplier",
			depends_on: "eval:doc.inward_type=='Bulk Inward'",
			get_query: () => ({ filters: { supplier_group: "Bulk Milk Purchase" } }),
		},
		{ label: __("Item"), fieldname: "item_code", fieldtype: "Link", options: "Item", depends_on: "eval:doc.inward_type=='Bulk Inward'" },
		{
			label: __("DCS / BMC"),
			fieldname: "dcs",
			fieldtype: "MultiSelectList",
			options: "Warehouse",
			depends_on: "eval:doc.inward_type!='Bulk Inward'",
			get_data: (txt) => frappe.db.get_link_options("Warehouse", txt),
		},
		{ label: __("CP Collection"), fieldname: "cp_collection", fieldtype: "Check", default: 0, depends_on: "eval:doc.inward_type!='Bulk Inward'" },
		{ label: __("Loss Above Tolerance Only"), fieldname: "loss_above_tolerance", fieldtype: "Check", default: 0, depends_on: "eval:doc.inward_type!='Bulk Inward'" },
		{ label: __("Show"), fieldname: "show", fieldtype: "Select", options: "Summary\nDetailed", default: "Summary" },
	],

	onload(report) {
		if (!frappe.model.can_write("Tanker Inward")) return;
		report.page.add_inner_button(__("Recalculate Amounts"), () => {
			const from_date = report.get_filter_value("from_date");
			const to_date = report.get_filter_value("to_date");
			if (!from_date || !to_date) {
				frappe.msgprint(__("Please set From Date and To Date."));
				return;
			}
			frappe.confirm(
				__("Work out the amounts again for all submitted Own Collection Tanker Inwards from {0} to {1}? The current Milk Rates and default rates are used. Stock is not changed.", [
					frappe.datetime.str_to_user(from_date),
					frappe.datetime.str_to_user(to_date),
				]),
				() => frappe.call({
					method: "dairy.milk_entry.doctype.tanker_inward.tanker_inward.start_recalculate_amounts",
					args: { from_date, to_date },
					freeze: true,
				}).then(() => frappe.show_alert({ message: __("Started. You will get a message when it is done."), indicator: "blue" }))
			);
		});
	},

	formatter(value, row, column, data, default_formatter) {
		if (data && data.is_total && column.fieldname === "id") {
			return `<b>${frappe.utils.escape_html(data.id)}</b>`;
		}
		value = default_formatter(value, row, column, data);
		if (!data) return value;

		const signed = /^(cp_|total_)?diff_/.test(column.fieldname);
		if (signed && flt(data[column.fieldname]) < 0) {
			value = `<span style="color: var(--red-600);">${value}</span>`;
		} else if (signed && flt(data[column.fieldname]) > 0) {
			value = `<span style="color: var(--green-600);">${value}</span>`;
		}
		if (column.fieldname === "rate_source" && ["No rate", "Not worked out"].includes(data.rate_source)) {
			value = `<span style="color: var(--red-600);">${value}</span>`;
		}
		if (column.fieldname === "loss_above_tolerance" && !data.is_total) {
			value = data.loss_above_tolerance ? `<span style="color: var(--red-600);">${__("Yes")}</span>` : "";
		}
		if (data.is_total) value = `<b>${value}</b>`;
		return value;
	},
};
