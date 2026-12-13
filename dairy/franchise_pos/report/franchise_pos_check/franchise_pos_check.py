import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, today

from dairy.franchise_pos.checks import check_shop


def execute(filters=None):
	"""Does everything in the shops' books agree? Read only (see dairy/franchise_pos/checks.py)."""
	filters = frappe._dict(filters or {})
	to_date = getdate(filters.to_date or today())
	from_date = getdate(filters.from_date or add_days(to_date, -7))
	if date_diff(to_date, from_date) > 62:
		frappe.throw(_("Choose at most 2 months."))
	# only the shops whose Day Closes / bills the reader may see
	shops = set()
	for dt in ("Franchise Day Close", "Franchise Sale"):
		if frappe.has_permission(dt, "read"):
			shops |= set(frappe.get_list(dt, filters={"franchise": filters.franchise} if filters.franchise else {},
										 pluck="franchise", distinct=True, order_by="franchise", limit_page_length=0))
	names = dict(frappe.get_all("Customer", filters={"name": ["in", list(shops)]}, fields=["name", "customer_name"], as_list=True)) if shops else {}
	rows = []
	for shop in sorted(shops):
		for r in check_shop(shop, from_date, to_date):
			r.franchise_name = names.get(shop)
			rows.append(r)
	rows.sort(key=lambda r: (r.kind != "Wrong", r.franchise, r.date))
	wrong = sum(1 for r in rows if r.kind == "Wrong")
	summary = [
		{"label": _("Shops checked"), "value": len(shops), "datatype": "Int"},
		{"label": _("Wrong"), "value": wrong, "datatype": "Int", "indicator": "Red" if wrong else "Green"},
		{"label": _("To look at"), "value": len(rows) - wrong, "datatype": "Int", "indicator": "Orange" if len(rows) > wrong else "Green"},
	]
	message = None if rows else _("Everything agrees for these days.")
	return get_columns(), rows, message, None, summary


def get_columns():
	col = lambda label, name, ft="Data", width=110, **kw: dict({"label": _(label), "fieldname": name, "fieldtype": ft, "width": width}, **kw)
	return [
		col("Kind", "kind", width=80), col("Date", "date", "Date", 100), col("Franchise", "franchise", width=90),
		col("Franchise Name", "franchise_name", width=180), col("Check", "check", width=150), col("What is wrong", "details", width=380),
		col("Should be", "expected", "Float"), col("Is", "found", "Float"), col("Difference", "difference", "Float", 100),
		col("Type", "reference_doctype", width=150), col("Document", "reference_name", "Dynamic Link", 160, options="reference_doctype"),
	]
