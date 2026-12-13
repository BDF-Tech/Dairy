frappe.ui.form.on("Franchise Item", {
	setup(frm) {
		frm.set_query("franchise", () => ({ filters: { custom_franchise_pos: 1, disabled: 0 } }));
	},
	refresh(frm) {
		// BDF staff: put this item in the common list, so every shop uses one name for it
		if (!frm.is_new() && !frm.doc.catalog_item && !frm.doc.merged_into && frappe.model.can_create("Franchise Catalog Item")) {
			frm.add_custom_button(__("Add to Common Item List"), () =>
				frappe.call({ method: "dairy.franchise_pos.doctype.franchise_item.franchise_item.add_to_catalog",
					args: { item: frm.doc.name }, freeze: true })
					.then((r) => {
						frappe.show_alert({ message: __("In the list as {0}. {1} shop items linked.",
							[r.message.catalog_item, r.message.linked.length]), indicator: "green" });
						frm.reload_doc();
					}), __("Actions"));
		}
		// merging is for BDF staff (same people as Franchise Reconciliation)
		if (frm.is_new() || frm.doc.merged_into || !frappe.model.can_create("Franchise Reconciliation")) return;
		// look-alike items of the same shop: offer to merge them into this one
		frappe.call({ method: "dairy.franchise_pos.doctype.franchise_item.franchise_item.find_similar",
			args: { franchise: frm.doc.franchise }, error: () => {} })
			.then((r) => {
				const group = (r.message || []).find((g) => g.some((x) => x.name === frm.doc.name));
				if (!group) return;
				const others = group.filter((x) => x.name !== frm.doc.name);
				frm.dashboard.set_headline_alert(__("Looks like the same item: {0}", [
					others.map((x) => `${frappe.utils.escape_html(x.item_name)} (${x.name}, ${x.balance} ${x.uom})`).join(", ")]), "orange");
				frm.add_custom_button(__("Merge others into this item"), () => merge_dialog(frm, others));
			});
		frm.add_custom_button(__("Merge into another item"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Merge {0} into…", [frm.doc.item_name]),
				fields: [{ fieldname: "target", fieldtype: "Link", options: "Franchise Item", label: __("Item to keep"), reqd: 1,
					get_query: () => ({ filters: { franchise: frm.doc.franchise, disabled: 0, name: ["!=", frm.doc.name] } }) },
				{ fieldtype: "HTML", options: `<p class="text-muted small">${__("This item's stock moves to the item to keep, and this item is stopped. Old bills stay as they are.")}</p>` }],
				primary_action_label: __("Merge"),
				primary_action: ({ target }) => {
					d.hide();
					do_merge(frm.doc.name, target).then(() => frappe.set_route("Form", "Franchise Item", target));
				},
			});
			d.show();
		}, __("Actions"));
	},
});

function merge_dialog(frm, others) {
	frappe.confirm(__("Merge {0} into {1}? Their stock moves here and they are stopped. Old bills stay as they are.", [
		others.map((x) => frappe.utils.escape_html(x.item_name)).join(", "), frappe.utils.escape_html(frm.doc.item_name)]),
		async () => {
			for (const x of others) await do_merge(x.name, frm.doc.name);
			frm.reload_doc();
		});
}

function do_merge(source, target) {
	return frappe.call({ method: "dairy.franchise_pos.doctype.franchise_item.franchise_item.merge_items",
		args: { source, target }, freeze: true, freeze_message: __("Merging…") })
		.then((r) => frappe.show_alert({ message: __("Merged: {0} moved", [r.message.moved_qty]), indicator: "green" }));
}
