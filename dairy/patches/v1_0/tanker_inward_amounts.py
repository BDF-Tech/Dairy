import frappe

from dairy.milk_entry.doctype.tanker_inward.tanker_inward import recalculate_amounts


def execute():
	# The default of a new field is not stored on a Single that already exists, so it would read as 0
	settings = "Farmer Incentive Settings"
	if not frappe.db.exists("DocType", settings):
		return
	if "tanker_loss_tolerance" not in frappe.db.get_singles_dict(settings):
		frappe.db.set_single_value(settings, "tanker_loss_tolerance", 0.5)
		frappe.clear_document_cache(settings, settings)

	# Fill the new money fields (paid to farmers, expected, received, difference) on submitted Tanker Inwards
	recalculate_amounts()
