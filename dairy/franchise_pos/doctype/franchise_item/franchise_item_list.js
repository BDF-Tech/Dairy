frappe.listview_settings["Franchise Item"] = {
	add_fields: ["disabled", "merged_into"],
	get_indicator(doc) {
		if (doc.merged_into) return [__("Merged"), "gray", "merged_into,is,set"];
		if (doc.disabled) return [__("Stopped"), "red", "disabled,=,1"];
		return [__("In use"), "green", "disabled,=,0"];
	},
	onload(listview) {
		// BDF staff: find look-alike items per shop and merge each group into the one to keep
		if (!frappe.model.can_create("Franchise Reconciliation")) return;
		listview.page.add_inner_button(__("Find duplicates"), () => {
			frappe.call({ method: "dairy.franchise_pos.doctype.franchise_item.franchise_item.find_similar" }).then((r) => {
				const groups = r.message || [];
				const esc = frappe.utils.escape_html;
				const d = new frappe.ui.Dialog({ title: __("Look-alike items"), size: "large", fields: [{ fieldname: "html", fieldtype: "HTML" }] });
				d.fields_dict.html.$wrapper.html(groups.length ? groups.map((g, gi) => `
					<div class="mb-4"><b>${esc(g[0].franchise_name || g[0].franchise)}</b>
					<table class="table table-sm mt-2"><thead><tr><th>${__("Keep")}</th><th>${__("Item")}</th><th>${__("Unit")}</th>
						<th class="text-right">${__("MRP")}</th><th class="text-right">${__("Stock")}</th></tr></thead><tbody>
					${g.map((x, i) => `<tr><td><input type="radio" name="keep-${gi}" value="${x.name}" ${i === 0 ? "checked" : ""}></td>
						<td><a href="/app/franchise-item/${encodeURIComponent(x.name)}">${esc(x.item_name)}</a>
						<span class="text-muted small">${x.name}</span></td><td>${esc(x.uom)}</td>
						<td class="text-right">${format_currency(x.mrp)}</td><td class="text-right">${x.balance}</td></tr>`).join("")}
					</tbody></table>
					<button class="btn btn-xs btn-primary" data-group="${gi}">${__("Merge the others into the ticked one")}</button></div>`).join("")
					: `<p class="text-muted">${__("No look-alike items found.")}</p>`);
				d.fields_dict.html.$wrapper.find("button[data-group]").on("click", async function () {
					const gi = $(this).data("group");
					const keep = d.fields_dict.html.$wrapper.find(`input[name=keep-${gi}]:checked`).val();
					for (const x of groups[gi]) {
						if (x.name === keep) continue;
						await frappe.call({ method: "dairy.franchise_pos.doctype.franchise_item.franchise_item.merge_items",
							args: { source: x.name, target: keep }, freeze: true });
					}
					frappe.show_alert({ message: __("Merged"), indicator: "green" });
					$(this).closest("div").remove();
					listview.refresh();
				});
				d.show();
			});
		});
	},
};
