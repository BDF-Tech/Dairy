import frappe


def execute():
	"""Franchise POS own items + discount: old rows are all BDF items, with no discount."""
	for dt in ("Franchise Sale Item", "Franchise Stock Ledger", "Franchise Day Close Item", "Franchise Reconciliation Item"):
		frappe.db.sql(f"update `tab{dt}` set item_doctype = 'Item' where ifnull(item_doctype, '') = ''")
	frappe.db.sql("update `tabFranchise Sale Item` set net_amount = amount, discount_amount = 0 where net_amount is null or net_amount = 0")
	frappe.db.sql("""update `tabFranchise Sale` set total = grand_total, discount_amount = 0
		where ifnull(total, 0) = 0""")
	frappe.db.sql("""update `tabFranchise Day Close` set bdf_sales = net_sales, own_sales = 0, discount_amount = 0
		where ifnull(bdf_sales, 0) = 0 and ifnull(net_sales, 0) != 0""")
	if not frappe.db.exists("Singles", {"doctype": "Franchise POS Settings", "field": "max_discount_percent"}):
		frappe.db.set_single_value("Franchise POS Settings", "max_discount_percent", 10)
