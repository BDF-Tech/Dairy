frappe.ui.form.on("Franchise Catalog Item", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Shops using it"), () =>
			frappe.set_route("List", "Franchise Item", { catalog_item: frm.doc.name }));
	},
});
