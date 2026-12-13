"""Franchise POS data check: does everything in the shop's book agree? Read only, it never changes anything.

Two kinds of finding:
	Wrong = two figures that must be the same are not (needs BDF's IT team)
	Look  = the figures are right but a person should look (cash short, nobody counted, delivery waiting)

Run by the report "Franchise POS Check" for any days, and every night for yesterday (see nightly)."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, today

from dairy.franchise_pos.stock import (
	LEDGER,
	RECEIPT,
	day_figures,
	day_sales,
	get_rate_balances,
	get_settings,
	opening_cash,
	pending_close_date,
)

SALE = "Franchise Sale"
CLOSE = "Franchise Day Close"
WRONG, LOOK = "Wrong", "Look"


def check_shop(franchise, from_date, to_date):
	"""Every problem of one shop in the days asked for: [{date, kind, check, details, expected, found, doctype, name}]."""
	out = []

	def add(date, kind, check, details, expected=None, found=None, doctype=None, name=None):
		out.append(frappe._dict(
			date=getdate(date), franchise=franchise, kind=kind, check=check, details=details, expected=expected,
			found=found, difference=flt(flt(found) - flt(expected), 3) if expected is not None else None,
			reference_doctype=doctype, reference_name=name))

	args = {"f": franchise, "a": getdate(from_date), "b": getdate(to_date)}
	_check_bills(args, add)
	_check_ledger(args, add)
	for d in frappe.get_all(CLOSE, filters={"franchise": franchise, "docstatus": 1,
											"posting_date": ["between", [args["a"], args["b"]]]},
							order_by="posting_date", pluck="name"):
		_check_close(frappe.get_doc(CLOSE, d), add)
	_check_open_work(franchise, args, add)
	out.sort(key=lambda r: (r.kind != WRONG, r.date, r.check))
	return out


def _check_bills(args, add):
	# 1. bill total = its lines - discount
	for name, date, total, lines in frappe.db.sql(
		f"""select s.name, s.posting_date, s.grand_total, sum(i.amount - ifnull(i.discount_amount, 0))
		from `tab{SALE}` s left join `tabFranchise Sale Item` i on i.parent = s.name and i.parenttype = '{SALE}'
		where s.franchise = %(f)s and s.docstatus = 1 and s.posting_date between %(a)s and %(b)s
		group by s.name, s.posting_date, s.grand_total having abs(s.grand_total - ifnull(sum(i.amount - ifnull(i.discount_amount, 0)), 0)) > 0.05""",
			args):
		add(date, WRONG, _("Bill total"), _("The bill total is not the sum of its lines"), flt(lines, 2), flt(total, 2), SALE, name)

	# 2. every bill line moved the same quantity of stock
	for name, date, code, sold, moved in frappe.db.sql(
		f"""select b.name, b.posting_date, b.item_code, b.qty, ifnull(l.qty, 0) from (
				select s.name, s.posting_date, i.item_code, sum(if(s.is_return, i.qty, -i.qty)) qty
				from `tab{SALE}` s join `tabFranchise Sale Item` i on i.parent = s.name and i.parenttype = '{SALE}'
				where s.franchise = %(f)s and s.docstatus = 1 and s.posting_date between %(a)s and %(b)s
				group by s.name, s.posting_date, i.item_code) b
			left join (select voucher_no, item_code, sum(qty) qty from `tab{LEDGER}`
				where franchise = %(f)s and voucher_type = '{SALE}' group by voucher_no, item_code) l
			on l.voucher_no = b.name and l.item_code = b.item_code
			where abs(b.qty - ifnull(l.qty, 0)) > 0.001""", args):
		add(date, WRONG, _("Bill and stock"), _("{0}: stock did not move as billed").format(code), flt(sold, 3), flt(moved, 3), SALE, name)

	# 3. a bill made offline: the total printed for the buyer = the total saved here
	for name, date, printed, total in frappe.db.sql(
		f"""select name, posting_date, offline_total, grand_total from `tab{SALE}`
		where franchise = %(f)s and docstatus = 1 and offline_bill = 1 and posting_date between %(a)s and %(b)s
			and abs(ifnull(offline_total, 0) - grand_total) > 0.05""", args):
		add(date, LOOK, _("Offline bill"), _("The price changed before the bill reached the ERP"), flt(printed, 2), flt(total, 2), SALE, name)


def _check_ledger(args, add):
	# 4. stock moved by a bill that is cancelled or gone
	for name, date, qty in frappe.db.sql(
		f"""select l.voucher_no, max(l.posting_date), sum(l.qty) from `tab{LEDGER}` l
		left join `tab{SALE}` s on s.name = l.voucher_no
		where l.franchise = %(f)s and l.voucher_type = '{SALE}' and l.posting_date between %(a)s and %(b)s
			and (s.name is null or s.docstatus != 1)
		group by l.voucher_no, l.item_code having abs(sum(l.qty)) > 0.001""", args):
		# the cancelled bill's reversal may sit on a later day: ask again over all days
		left = frappe.db.sql(f"select sum(qty) from `tab{LEDGER}` where voucher_type = %s and voucher_no = %s", (SALE, name))[0][0]
		if abs(flt(left)) > 0.001:
			add(date, WRONG, _("Cancelled bill"), _("Its stock was not put back"), 0, flt(left, 3), SALE, name)


def _check_close(doc, add):
	date = doc.posting_date
	base = {"doctype": CLOSE, "name": doc.name}

	# 5. the day's sales on the Day Close = the bills of that day
	sales = day_sales(doc.franchise, date)
	for field, label in (("net_sales", _("net sales")), ("cash_sales", _("cash sales")), ("upi_sales", _("UPI sales"))):
		if abs(flt(sales.get(field)) - flt(doc.get(field))) > 0.05:
			add(date, WRONG, _("Day's sales"), _("Day Close {0} is not the total of the bills").format(label),
				flt(sales.get(field), 2), flt(doc.get(field), 2), **base)

	# 6. the Day Close's own sums, and 7. its stock figures worked out again from the stock book
	saved = {}
	for d in doc.items:
		closing = flt(flt(d.opening_qty) + flt(d.received_qty) - flt(d.sold_qty) - flt(d.returned_qty), 3)
		diff = flt(flt(d.actual_qty) - (flt(d.expected_qty) - flt(d.wastage_qty) - flt(d.missed_qty)), 3)
		if abs(closing - flt(d.expected_qty)) > 0.002 or abs(diff - flt(d.difference_qty)) > 0.002:
			add(date, WRONG, _("Day Close sums"), _("{0}: opening + received - sold does not give the closing").format(d.item_name),
				closing, flt(d.expected_qty, 3), **base)
		s = saved.setdefault(d.item_code, frappe._dict(name=d.item_name, opening_qty=0, received_qty=0, sold_qty=0, returned_qty=0))
		for k in ("opening_qty", "received_qty", "returned_qty"):
			s[k] += flt(d.get(k))
		s.sold_qty += flt(d.sold_qty) + flt(d.missed_qty)  # its bill was made after the count
	now = {}
	for r in day_figures(doc.franchise, date):
		n = now.setdefault(r.item_code, frappe._dict(name=r.item_name, opening_qty=0, received_qty=0, sold_qty=0, returned_qty=0))
		for k in ("opening_qty", "received_qty", "sold_qty", "returned_qty"):
			n[k] += flt(r[k])
	zero = frappe._dict(opening_qty=0, received_qty=0, sold_qty=0, returned_qty=0)
	labels = {"opening_qty": _("opening stock"), "received_qty": _("received"), "sold_qty": _("sold"), "returned_qty": _("sent back")}
	for code in set(saved) | set(now):
		s, n = saved.get(code) or zero, now.get(code) or zero
		for k, label in labels.items():
			if abs(flt(s[k]) - flt(n[k])) > 0.002:
				add(date, WRONG, _("Stock changed later"), _("{0}: {1} on the Day Close is not what the stock book says now").format(
					s.name or n.name or code, label), flt(n[k], 3), flt(s[k], 3), **base)

	# 8. cash: opening from yesterday's drawer, expected, and what is left
	opening = opening_cash(doc.franchise, date, exclude=doc.name)
	if abs(flt(opening) - flt(doc.opening_cash)) > 0.05:
		add(date, WRONG, _("Opening cash"), _("Not the cash left the day before"), flt(opening, 2), flt(doc.opening_cash, 2), **base)
	expected = flt(flt(doc.opening_cash) + flt(doc.cash_sales), 2)
	if abs(expected - flt(doc.expected_cash)) > 0.05:
		add(date, WRONG, _("Expected cash"), _("Opening cash + cash sales"), expected, flt(doc.expected_cash, 2), **base)

	# 9. sold without bill = its bill
	if any(flt(d.missed_qty) for d in doc.items):
		bill = doc.missed_bill and frappe.db.get_value(SALE, doc.missed_bill, ["docstatus", "grand_total"], as_dict=True)
		if not bill or bill.docstatus != 1:
			add(date, WRONG, _("Sold without bill"), _("Its bill is missing or cancelled"), flt(doc.missed_amount, 2), 0, **base)
		elif abs(flt(bill.grand_total) - flt(doc.missed_amount)) > 0.05:
			add(date, WRONG, _("Sold without bill"), _("The bill is not the same amount"), flt(doc.missed_amount, 2),
				flt(bill.grand_total, 2), **base)

	# 10. figures a person should look at
	if doc.auto_closed:
		add(date, LOOK, _("Not counted"), _("The system closed this day: nobody counted the stock or cash"), **base)
	if abs(flt(doc.cash_difference)) >= 1:
		add(date, LOOK, _("Cash difference"), doc.cash_remarks or _("No reason written"), flt(doc.expected_cash, 2),
			flt(doc.counted_cash, 2), **base)
	short = [d for d in doc.items if flt(d.difference_qty) < -0.001]
	if short:
		value = flt(sum(-flt(d.difference_qty) * flt(d.mrp) for d in short), 2)
		names = ", ".join(f"{d.item_name} {flt(d.difference_qty, 3)}" for d in short[:3]) + (" ..." if len(short) > 3 else "")
		add(date, LOOK, _("Stock short"), _("{0} items, worth {1} at MRP: {2}").format(len(short), value, names), **base)


def _check_open_work(franchise, args, add):
	# 11. stock below zero
	for code, rates in get_rate_balances(franchise).items():
		for mrp, qty in rates.items():
			if qty < -0.001:
				add(today(), WRONG, _("Stock below zero"), _("{0} at MRP {1}").format(code, mrp), 0, qty)
	# 12. a day not closed, or a BDF delivery not confirmed
	pending = pending_close_date(franchise)
	if pending and pending < getdate(add_days(today(), -1)):
		add(pending, LOOK, _("Day not closed"), _("Billing is locked until this day is closed"))
	for r in frappe.get_all(RECEIPT, filters={"franchise": franchise, "docstatus": 0,
											  "invoice_date": ["<", today()]}, fields=["name", "invoice_date", "sales_invoice"]):
		add(r.invoice_date, LOOK, _("Delivery waiting"), _("BDF invoice {0} is not confirmed by the shop").format(r.sales_invoice),
			doctype=RECEIPT, name=r.name)


def nightly():
	"""SYSTEM ACTION (scheduler, daily): checks yesterday for every POS shop, and tells the users of the role set in
	Franchise POS Settings when something is wrong. A notification in the ERP only, no email."""
	role = get_settings().get("check_alert_role")
	if not role:
		return
	day = add_days(today(), -1)
	wrong = look = 0
	shops = set()
	for franchise in frappe.get_all("Customer", filters={"custom_franchise_pos": 1, "disabled": 0}, pluck="name"):
		try:
			found = check_shop(franchise, day, day)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Franchise POS check failed: {franchise}")
			continue
		wrong += sum(1 for r in found if r.kind == WRONG)
		look += sum(1 for r in found if r.kind == LOOK)
		if found:
			shops.add(franchise)
	if not shops:
		return
	subject = _("Franchise POS check: {0} wrong, {1} to look at, in {2} shops").format(wrong, look, len(shops))
	users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	for user in frappe.get_all("User", filters={"name": ["in", users], "enabled": 1}, pluck="name"):
		frappe.get_doc({"doctype": "Notification Log", "for_user": user, "type": "Alert", "subject": subject,
						"email_content": _("Open the report Franchise POS Check for the details."),
						"document_type": "Report", "document_name": "Franchise POS Check"}).insert(ignore_permissions=True)
