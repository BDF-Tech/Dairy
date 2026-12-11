import frappe


def execute():
	# The report makes its own Total / Gain / Loss rows. Frappe's built-in total row added
	# FAT % values and the report's own total rows together, so it is switched off.
	# (A report's JSON can not change add_total_row on an existing site, hence a patch.)
	if frappe.db.exists("Report", "Tanker Inward Summary"):
		frappe.db.set_value("Report", "Tanker Inward Summary", "add_total_row", 0, update_modified=False)
