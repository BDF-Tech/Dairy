import frappe

# BDF Vehicle Log and its logic now live in this app. The site scripts that did the same work are switched
# off here: with both running, every submit would make two Purchase Invoices.
SERVER_SCRIPTS = (
	"Calculate Mileage BDF VL",
	"Calculation Fuel Amount",
	"Create PI on VL submit",
	"Remark fill",
)
CLIENT_SCRIPTS = ("Set Supplier In Child", "Vehicle Service Entry")


def execute():
	for name in SERVER_SCRIPTS:
		if frappe.db.get_value("Server Script", name, "reference_doctype") == "BDF Vehicle Log":
			frappe.db.set_value("Server Script", name, "disabled", 1)
	for name in CLIENT_SCRIPTS:
		if frappe.db.get_value("Client Script", name, "dt") == "BDF Vehicle Log":
			frappe.db.set_value("Client Script", name, "enabled", 0)
	frappe.clear_cache()
