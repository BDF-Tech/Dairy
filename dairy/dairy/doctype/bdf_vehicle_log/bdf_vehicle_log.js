// Copyright (c) 2026, Qunatbit and contributors
// For license information, please see license.txt

// Supplier and Entry Date at the top are copied to every Service Items row
frappe.ui.form.on("BDF Vehicle Log", {
	supplier(frm) {
		copy_to_rows(frm, "supplier", frm.doc.supplier);
	},
	entry_date(frm) {
		copy_to_rows(frm, "date", frm.doc.entry_date);
	},
});

frappe.ui.form.on("BDF Vehicle Service", {
	service_items_add(frm, cdt, cdn) {
		if (frm.doc.supplier) frappe.model.set_value(cdt, cdn, "supplier", frm.doc.supplier);
		if (frm.doc.entry_date) frappe.model.set_value(cdt, cdn, "date", frm.doc.entry_date);
	},
});

function copy_to_rows(frm, fieldname, value) {
	(frm.doc.service_items || []).forEach((row) => {
		frappe.model.set_value(row.doctype, row.name, fieldname, value);
	});
}
