frappe.ui.form.on("Franchise Day Close", {
	setup(frm) {
		frm.set_query("franchise", () => ({ filters: { custom_franchise_pos: 1, disabled: 0 } }));
	},
	get_stock(frm) {
		if (!frm.doc.franchise || !frm.doc.posting_date) {
			frappe.msgprint(__("Choose the franchise and the date first."));
			return;
		}
		frm.call("get_stock").then(() => frm.refresh());
	},
	refresh(frm) {
		if (frm.doc.docstatus !== 0) return;
		// the counted stock is short: take the shortage as sold in the rush without a bill
		frm.add_custom_button(__("Shortage = Sold without Bill"), () => {
			let n = 0;
			(frm.doc.items || []).forEach((row) => {
				const short = book(row) - flt(row.actual_qty);
				if (short > 0.0001) {
					row.missed_qty = flt(row.missed_qty) + short;
					row.difference_qty = 0;
					n++;
				}
			});
			frm.refresh_field("items");
			if (n) frm.dirty();
			frappe.show_alert(n ? __("{0} items moved to Sold without Bill. Save to see the amount.", [n])
				: __("No item is short."));
		});
	},
});

frappe.ui.form.on("Franchise Day Close Item", {
	// counted closing follows the book until someone types a count
	wastage_qty: (frm, cdt, cdn) => follow_book(frm, cdt, cdn),
	// sold without bill explains a shortage: the count stays, the difference shrinks
	missed_qty: (frm, cdt, cdn) => set_difference(frm, cdt, cdn),
	actual_qty: (frm, cdt, cdn) => set_difference(frm, cdt, cdn),
});

function set_difference(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	row.difference_qty = flt(row.actual_qty) - book(row);
	frm.refresh_field("items");
}

// what should be on the shelf: system closing - wastage - sold without bill
function book(row) {
	return flt(row.expected_qty) - flt(row.wastage_qty) - flt(row.missed_qty);
}

function follow_book(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	row.actual_qty = book(row);
	row.difference_qty = 0;
	frm.refresh_field("items");
}

frappe.ui.form.on("Franchise Day Close", {
	counted_cash: (frm) => set_cash(frm),
	cash_handed_over: (frm) => set_cash(frm),
});

function set_cash(frm) {
	frm.set_value("cash_difference", flt(frm.doc.counted_cash) - flt(frm.doc.expected_cash));
	frm.set_value("cash_in_drawer", flt(frm.doc.counted_cash) - flt(frm.doc.cash_handed_over));
}
