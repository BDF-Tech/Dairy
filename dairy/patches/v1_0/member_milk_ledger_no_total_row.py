import frappe


def execute():
	# - The report makes its own total. Frappe's built-in total row also added up the subtotals, FAT % and rates.
	# - It was a Prepared Report as it was slow. It is fast now, and would otherwise keep showing old saved results.
	# (A report's JSON can not change these on an existing site, hence a patch.)
	if frappe.db.exists("Report", "Member Milk Ledger"):
		frappe.db.set_value(
			"Report", "Member Milk Ledger", {"add_total_row": 0, "prepared_report": 0}, update_modified=False
		)
