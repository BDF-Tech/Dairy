// "Match with Excel" button: compares Prompt's Milk Purchase Register Excel with Milk Entry.
// Used by Member Milk Ledger and BMC Wise Milk Collection.
frappe.provide("dairy.milk_excel_match");

Object.assign(dairy.milk_excel_match, {
	MAX_ROWS: 500,
	COLOURS: {
		Same: "green",
		"Only Rounding": "blue",
		Different: "red",
		"Only in Excel": "orange",
		"Only in ERP": "orange",
	},

	add_button(report) {
		report.page.add_inner_button(__("Match with Excel"), () => this.upload());
	},

	upload() {
		new frappe.ui.FileUploader({
			dialog_title: __("Upload Milk Purchase Register Excel"),
			as_dataurl: true, // only read, not saved as a File
			allow_multiple: false,
			restrictions: { allowed_file_types: [".xlsx"] },
			on_success: (file) => {
				frappe.call({
					method: "dairy.milk_entry.milk_excel_match.match_excel",
					args: { dataurl: file.dataurl },
					freeze: true,
					freeze_message: __("Matching with ERP..."),
					callback: (r) => r.message && this.show(r.message),
				});
			},
		});
	},

	show(data) {
		const to_check = data.rows.filter((r) => !["Same", "Only Rounding"].includes(r.result)).length;
		const dialog = new frappe.ui.Dialog({
			title: to_check
				? __("{0} of {1} entries do not match", [to_check, data.rows.length])
				: __("All {0} entries match", [data.rows.length]),
			size: "extra-large",
			fields: [
				{ fieldtype: "HTML", fieldname: "summary" },
				{
					fieldtype: "Select",
					fieldname: "show",
					label: __("Show"),
					options: [
						{ value: "check", label: __("Needs checking") },
						{ value: "minor", label: __("All differences, even rounding") },
						{ value: "all", label: __("All entries") },
					],
					default: to_check ? "check" : "minor",
					onchange: () => this.render_rows(dialog, data),
				},
				{ fieldtype: "HTML", fieldname: "rows" },
			],
			primary_action_label: __("Download"),
			primary_action: () => this.download(data),
		});
		dialog.fields_dict.summary.$wrapper.html(this.get_summary(data));
		dialog.show();
		this.render_rows(dialog, data);
	},

	get_summary({ summary, totals }) {
		const pills = Object.entries(summary)
			.map(([k, n]) => `<span class="indicator-pill ${this.COLOURS[k]} mr-2 mb-2">${__(k)}: ${n}</span>`)
			.join("");
		const labels = {
			entries: __("Entries"),
			kg: __("KG"),
			litre: __("Litre"),
			fat: __("FAT %"),
			snf: __("SNF %"),
			amount: __("Amount"),
		};
		const line = (title, get) =>
			`<tr><td>${title}</td>${Object.keys(labels)
				.map((k) => `<td class="text-right">${format_number(get(k), null, k === "entries" ? 0 : 2)}</td>`)
				.join("")}</tr>`;
		return `<div>${pills}</div>
			<div class="table-responsive"><table class="table table-bordered table-sm">
				<thead><tr><th>${__("Total")}</th>${Object.values(labels)
					.map((l) => `<th class="text-right">${l}</th>`)
					.join("")}</tr></thead>
				<tbody>
					${line(__("Excel"), (k) => totals.excel[k])}
					${line(__("ERP"), (k) => totals.erp[k])}
					${line(__("Difference"), (k) => totals.erp[k] - totals.excel[k])}
				</tbody>
			</table></div>`;
	},

	render_rows(dialog, data) {
		const show = dialog.get_value("show") || "check";
		const rows = data.rows.filter(
			(r) => show === "all" || (r.result !== "Same" && (show === "minor" || r.result !== "Only Rounding"))
		);
		const $wrapper = dialog.fields_dict.rows.$wrapper;
		if (!rows.length) {
			$wrapper.html(`<p class="text-muted">${__("Nothing to show here.")}</p>`);
			return;
		}

		const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
		// Excel value, ERP value below it, and the difference if there is one
		const cell = (r, name) => {
			const value = (v) => (v === null ? "-" : format_number(v, null, 2));
			const diff = r[`diff_${name}`];
			const diff_html = diff
				? `<div class="${r.result === "Different" ? "text-danger" : "text-muted"}">${
						diff > 0 ? "+" : ""
				  }${format_number(diff, null, 3)}</div>`
				: "";
			return `<td class="text-right">${value(r[`excel_${name}`])}<br>${value(r[`erp_${name}`])}${diff_html}</td>`;
		};
		const names = ["kg", "litre", "fat", "snf", "rate", "amount"];
		const body = rows
			.slice(0, this.MAX_ROWS)
			.map(
				(r) => `<tr>
					<td><span class="indicator-pill ${this.COLOURS[r.result]}">${__(r.result)}</span>
						<div class="small">${esc(r.remark)}</div></td>
					<td>${esc(r.code)} ${esc(r.member_name)}<div class="small text-muted">${esc(r.dcs)}</div></td>
					<td>${frappe.datetime.str_to_user(r.date)}<br>${__(r.shift)}</td>
					<td>${
						r.milk_entry
							? `<a href="/app/milk-entry/${encodeURIComponent(r.milk_entry)}" target="_blank">${esc(
									r.milk_entry
							  )}</a><br>${__(r.status)}`
							: "-"
					}</td>
					<td class="text-muted">${__("Excel")}<br>${__("ERP")}</td>
					${names.map((n) => cell(r, n)).join("")}
				</tr>`
			)
			.join("");
		const more =
			rows.length > this.MAX_ROWS
				? `<p class="text-muted">${__("Showing the first {0} of {1}. Download to see all.", [
						this.MAX_ROWS,
						rows.length,
				  ])}</p>`
				: "";
		$wrapper.html(`${more}<div class="table-responsive" style="max-height: 50vh;">
			<table class="table table-bordered table-sm">
				<thead><tr>
					<th>${__("Result")}</th><th>${__("Farmer")}</th><th>${__("Date")}</th>
					<th>${__("Milk Entry")}</th><th></th>
					${["KG", "Litre", "FAT %", "SNF %", "Rate", "Amount"]
						.map((l) => `<th class="text-right">${__(l)}</th>`)
						.join("")}
				</tr></thead>
				<tbody>${body}</tbody>
			</table></div>`);
	},

	download({ rows }) {
		const names = ["kg", "litre", "fat", "snf", "rate", "amount"];
		const fields = ["result", "remark", "date", "shift", "dcs", "code", "member_name", "milk_entry", "status"];
		names.forEach((n) => fields.push(`excel_${n}`, `erp_${n}`, `diff_${n}`));
		// A text that starts like a formula would run when the CSV is opened in Excel
		const safe = (v) => (typeof v === "string" && /^[=+\-@]/.test(v) ? `'${v}` : v ?? "");
		frappe.tools.downloadify(
			[fields.map((f) => frappe.unscrub(f)), ...rows.map((r) => fields.map((f) => safe(r[f])))],
			null,
			__("Milk Excel Match")
		);
	},
});
