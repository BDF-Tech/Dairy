import frappe
from frappe import _
from frappe.desk.reportview import build_match_conditions
from frappe.utils import add_days, flt, getdate, today

SALE = "Franchise Sale"


def execute(filters=None):
	"""What the shop earned on its own items: sales after discount - what it paid. Sales of items whose purchase
	rate was never entered are shown apart and left out of the profit."""
	filters = frappe._dict(filters or {})
	filters.to_date = getdate(filters.to_date or today())
	filters.from_date = getdate(filters.from_date or add_days(filters.to_date, -29))
	frappe.has_permission(SALE, "read", throw=True)
	cond = ""
	match = build_match_conditions(SALE)
	if match:
		cond += f" and {match}"
	if filters.franchise:
		cond += f" and `tab{SALE}`.franchise = %(franchise)s"
	sign = f"if(`tab{SALE}`.is_return, -1, 1)"
	net = "ifnull(i.net_amount, i.amount)"
	rows = frappe.db.sql(
		f"""select `tab{SALE}`.franchise, max(`tab{SALE}`.franchise_name) franchise_name, i.item_code, max(i.item_name) item_name, max(i.uom) uom,
			sum({sign} * i.qty) qty, sum({sign} * {net}) sales,
			sum(if(i.cost_rate > 0, {sign} * {net}, 0)) known_sales,
			sum({sign} * i.qty * ifnull(i.cost_rate, 0)) cost
		from `tabFranchise Sale Item` i join `tab{SALE}` on `tab{SALE}`.name = i.parent
		where i.parenttype = '{SALE}' and `tab{SALE}`.docstatus = 1 and i.item_doctype = 'Franchise Item'
			and `tab{SALE}`.posting_date between %(from_date)s and %(to_date)s {cond}
		group by `tab{SALE}`.franchise, i.item_code""", filters, as_dict=True)
	for r in rows:
		r.profit = flt(flt(r.known_sales) - flt(r.cost), 2)
		r.margin = flt(r.profit / r.known_sales * 100, 1) if flt(r.known_sales) else 0
		r.no_cost_sales = flt(flt(r.sales) - flt(r.known_sales), 2)
	rows.sort(key=lambda r: (r.franchise_name or "", -r.profit))
	return get_columns(), rows


def get_columns():
	col = lambda label, name, ft="Data", width=120, **kw: dict({"label": _(label), "fieldname": name, "fieldtype": ft, "width": width}, **kw)
	return [
		col("Franchise", "franchise", width=90), col("Franchise Name", "franchise_name", width=180),
		col("Item", "item_code", "Link", 110, options="Franchise Item"), col("Item Name", "item_name", width=200),
		col("Qty Sold", "qty", "Float", 90), col("Unit", "uom", width=70), col("Sales", "sales", "Currency"),
		col("Cost", "cost", "Currency"), col("Profit", "profit", "Currency"), col("Profit %", "margin", "Percent", 90, disable_total=1),
		col("Sales with No Cost Entered", "no_cost_sales", "Currency", 190),
	]
