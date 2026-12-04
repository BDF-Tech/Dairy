frappe.ui.form.on("Franchise Reconciliation", {
	setup(frm) {
		frm.set_query("franchise", () => ({ filters: { custom_franchise_pos: 1, disabled: 0 } }));
		frm.set_query("item_code", "items", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return row.item_doctype === "Franchise Item"
				? { filters: { franchise: doc.franchise, disabled: 0 } }
				: { filters: { is_stock_item: 1, disabled: 0 } };
		});
	},
	get_stock(frm) {
		if (!frm.doc.franchise || !frm.doc.posting_date) {
			frappe.msgprint(__("Choose the franchise and the count date first."));
			return;
		}
		frm.call("get_stock").then(() => frm.refresh());
	},
	counted_cash: (frm) => set_cash(frm),
	include_cash: (frm) => set_cash(frm),
});

frappe.ui.form.on("Franchise Reconciliation Item", {
	counted_qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		row.difference_qty = flt(row.counted_qty) - flt(row.system_qty);
		row.difference_value = flt(row.difference_qty) * flt(row.mrp);
		frm.refresh_field("items");
	},
});

function set_cash(frm) {
	frm.set_value("cash_difference", frm.doc.include_cash ? flt(frm.doc.counted_cash) - flt(frm.doc.system_cash) : 0);
}
