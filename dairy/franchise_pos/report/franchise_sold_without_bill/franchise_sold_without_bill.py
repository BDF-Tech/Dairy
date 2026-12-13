import frappe
from frappe import _
from frappe.desk.reportview import build_match_conditions
from frappe.utils import add_days, flt, getdate, today

CLOSE = "Franchise Day Close"


def execute(filters=None):
	"""Stock that left the shop with no bill: what the shop itself marked at Day Close, and what was simply short.
	A shop that does this every day needs a visit."""
	filters = frappe._dict(filters or {})
	filters.to_date = getdate(filters.to_date or today())
	filters.from_date = getdate(filters.from_date or add_days(filters.to_date, -29))
	days = get_days(filters)
	if filters.per_shop:
		return shop_columns(), per_shop(days)
	return day_columns(), [d for d in days if d.missed_amount or d.short_value]


def get_days(filters):
	# the reader's own permissions (role + User Permissions on Customer) decide which franchises show
	frappe.has_permission(CLOSE, "read", throw=True)
	cond = ""
	match = build_match_conditions(CLOSE)
	if match:
		cond += f" and {match}"
	if filters.franchise:
		cond += " and franchise = %(franchise)s"
	days = frappe.db.sql(
		f"""select name, posting_date, franchise, franchise_name, net_sales, missed_amount, missed_payment_mode, missed_bill,
			cash_difference, auto_closed
		from `tab{CLOSE}` where docstatus = 1 and posting_date between %(from_date)s and %(to_date)s {cond}
		order by posting_date desc, franchise_name""", filters, as_dict=True)
	items = {}
	if days:
		for r in frappe.db.sql(
			"""select parent, item_name, missed_qty, difference_qty, mrp from `tabFranchise Day Close Item`
			where parenttype = %s and parent in %s and (missed_qty > 0 or difference_qty < 0)""",
				(CLOSE, tuple(d.name for d in days)), as_dict=True):
			items.setdefault(r.parent, []).append(r)
	for d in days:
		rows = items.get(d.name, [])
		d.missed_amount = flt(d.missed_amount) if any(flt(r.missed_qty) for r in rows) else 0
		d.short_value = flt(sum(-flt(r.difference_qty) * flt(r.mrp) for r in rows if flt(r.difference_qty) < 0), 2)
		d.percent = flt(d.missed_amount / flt(d.net_sales) * 100, 1) if flt(d.net_sales) else 0
		d.missed_items = ", ".join(f"{r.item_name} x {flt(r.missed_qty, 3):g}" for r in rows if flt(r.missed_qty))
		d.short_items = ", ".join(f"{r.item_name} x {-flt(r.difference_qty, 3):g}" for r in rows if flt(r.difference_qty) < 0)
	return days


def per_shop(days):
	out = {}
	for d in days:
		s = out.setdefault(d.franchise, frappe._dict(franchise=d.franchise, franchise_name=d.franchise_name, days=0,
													 missed_days=0, missed_amount=0, short_days=0, short_value=0, net_sales=0))
		s.days += 1
		s.missed_days += 1 if d.missed_amount else 0
		s.short_days += 1 if d.short_value else 0
		for k in ("missed_amount", "short_value", "net_sales"):
			s[k] += flt(d[k])
	for s in out.values():
		s.percent = flt(s.missed_amount / s.net_sales * 100, 1) if s.net_sales else 0
	return sorted(out.values(), key=lambda s: -(s.missed_amount + s.short_value))


def _col(label, name, ft="Data", width=120, **kw):
	return dict({"label": _(label), "fieldname": name, "fieldtype": ft, "width": width}, **kw)


def day_columns():
	return [
		_col("Date", "posting_date", "Date", 100), _col("Franchise", "franchise", width=90), _col("Franchise Name", "franchise_name", width=180),
		_col("Sold without Bill", "missed_amount", "Currency"), _col("% of Sales", "percent", "Percent", 90, disable_total=1),
		_col("Items Sold without Bill", "missed_items", width=260), _col("Paid By", "missed_payment_mode", width=80),
		_col("Bill", "missed_bill", "Link", 130, options="Franchise Sale"),
		_col("Short, Not Explained (MRP)", "short_value", "Currency", 170), _col("Short Items", "short_items", width=240),
		_col("Cash Difference", "cash_difference", "Currency"), _col("Day's Net Sales", "net_sales", "Currency"),
		_col("Day Close", "name", "Link", 140, options=CLOSE),
	]


def shop_columns():
	return [
		_col("Franchise", "franchise", width=90), _col("Franchise Name", "franchise_name", width=200),
		_col("Days Closed", "days", "Int", 100), _col("Days with Missed Bills", "missed_days", "Int", 160),
		_col("Sold without Bill", "missed_amount", "Currency", 140), _col("% of Sales", "percent", "Percent", 100, disable_total=1),
		_col("Days Short", "short_days", "Int", 100), _col("Short, Not Explained (MRP)", "short_value", "Currency", 180),
		_col("Net Sales", "net_sales", "Currency", 130),
	]
