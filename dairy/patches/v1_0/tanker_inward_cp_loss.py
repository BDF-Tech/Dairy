from dairy.milk_entry.doctype.tanker_inward.tanker_inward import recalculate_amounts


def execute():
	# Fill the CP to BMC loss, and value CP inwards at the BMC's rate when the CP has none
	recalculate_amounts()
