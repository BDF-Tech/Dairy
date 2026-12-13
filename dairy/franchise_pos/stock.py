"""Franchise POS: the franchise's own stock book.

Nothing here touches BDF's Stock Ledger or accounts. A franchise's stock is just the sum of the
rows in `Franchise Stock Ledger`:

	+ Received from Supplier (Franchise Item Receipt: the franchise's own items, e.g. bread, from its own supplier)
	+ Received from BDF   (Franchise Stock Receipt: the franchise confirms the BDF delivery, short/damaged left out;
	                       or the BDF Sales Invoice itself when "Franchise must confirm delivery" is off)
	- Returned to BDF     (BDF credit note / return invoice)
	- Sale                (Franchise Sale = the bill the franchise gives its buyer)
	+ Sale Return         (Franchise Sale return)
	- Wastage             (Franchise Day Close)
	+/- Stock Adjustment  (Franchise Day Close: counted stock vs book stock)
	+/- Opening Stock / Stock Reconciliation (Franchise Reconciliation: a recount; part of that day's opening)

Stock by rate: every row carries the MRP the stock moved at, so one item at two MRPs (old packs at Rs. 25, new
packs at Rs. 27) is kept apart. Bills and Day Close work per (item, MRP). A row with no MRP (booked before stock was
kept by rate) counts at the item's MRP of the day.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, now, nowtime, today

LEDGER = "Franchise Stock Ledger"
SETTINGS = "Franchise POS Settings"
RECEIPT = "Franchise Stock Receipt"
RECON = "Franchise Reconciliation"
RECOUNT_TYPES = ("Opening Stock", "Stock Reconciliation")
RECEIVED_TYPES = ("Received from BDF", "Received from Supplier")
# The franchise's own items (bought from its own supplier) live in "Franchise Item", BDF items in "Item".
# Every POS row keeps the code in item_code (a Dynamic Link) and the doctype in item_doctype.
OWN_ITEM = "Franchise Item"


def is_pos_franchise(customer):
	"""Franchise POS is switched on per customer (Customer > Franchise POS tick)."""
	return bool(customer and frappe.get_cached_value("Customer", customer, "custom_franchise_pos"))


def need_pos_franchise(customer):
	if not is_pos_franchise(customer):
		frappe.throw(_("Franchise POS is not switched on for customer {0}.").format(frappe.bold(customer or "")))


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def own_codes(codes):
	"""The codes in `codes` that are the franchise's own items."""
	codes = [c for c in set(codes or []) if c]
	return set(frappe.get_all(OWN_ITEM, filters={"name": ["in", codes]}, pluck="name")) if codes else set()


def item_info(codes):
	"""{code: name, uom, own, is_stock_item, disabled, franchise, mrp (own items only)} for BDF and own items."""
	codes = [c for c in set(codes or []) if c]
	if not codes:
		return {}
	out = {}
	for i in frappe.get_all("Item", filters={"name": ["in", codes]},
							fields=["name", "item_name", "stock_uom", "is_stock_item", "disabled", "image", "item_group"]):
		out[i.name] = frappe._dict(item_name=i.item_name, uom=i.stock_uom, own=0, is_stock_item=i.is_stock_item,
								   disabled=i.disabled, image=i.image, item_group=i.item_group, franchise=None)
	for i in frappe.get_all(OWN_ITEM, filters={"name": ["in", codes]},
							fields=["name", "item_name", "uom", "disabled", "franchise", "mrp", "barcode", "item_group",
									"cost_rate"]):
		# the group from the common item list (Bakery, Cold Drinks...), else "Own items"
		out[i.name] = frappe._dict(item_name=i.item_name, uom=i.uom, own=1, is_stock_item=1, disabled=i.disabled,
								   franchise=i.franchise, mrp=flt(i.mrp), cost_rate=flt(i.cost_rate), barcode=i.barcode, image=None,
								   item_group=i.item_group or _("Own items"))
	return out


def set_item_doctypes(rows):
	"""Before the links are checked: point each row's item_code at Item or Franchise Item."""
	own = own_codes([d.item_code for d in rows or []])
	for d in rows or []:
		d.item_doctype = OWN_ITEM if d.item_code in own else "Item"


def item_doctype(info):
	return OWN_ITEM if info and info.own else "Item"


# units an own item can be sold / received in parts of (0.5 Kg); every other unit is whole numbers only
PART_UOMS = ("Kg", "Gram", "Litre")


def qty_allowed(uom, qty):
	"""Whole units only, unless the unit is a weight / volume (Kg, Gram, Litre)."""
	return abs(flt(qty) - round(flt(qty))) < 0.0001 or uom in PART_UOMS


def loose_items(franchise):
	"""{item_code: kg in one stock unit} the franchise may sell by weight (Franchise POS Settings > Loose Items)."""
	out = {}
	for r in get_settings().get("loose_items") or []:
		if r.item_code and (not r.franchise or r.franchise == franchise):
			out[r.item_code] = flt(r.weight_per_unit) or flt(
				frappe.get_cached_value("Item", r.item_code, "weight_per_unit")) or 1.0
	return out


# ---------------------------------------------------------------- ledger writes (system only)

def add_ledger_rows(rows):
	"""SYSTEM ACTION: ledger rows are written only by code, as a result of a submitted document.
	No user ever gets Create on Franchise Stock Ledger, so nobody can add stock by hand."""
	rows = [r for r in rows if flt(r.get("qty"))]
	if not rows:
		return
	rows = set_ledger_rates(rows)
	ts, user = now(), frappe.session.user
	own = own_codes([r["item_code"] for r in rows])
	fields = ["name", "creation", "modified", "owner", "modified_by", "docstatus", "franchise", "franchise_code", "item_code",
			"item_doctype", "item_name",
			"uom", "posting_date", "posting_time", "qty", "mrp", "entry_type", "voucher_type", "voucher_no", "remarks"]
	values = [
		(frappe.generate_hash(length=12), ts, ts, user, user, 0, r["franchise"], r["franchise"], r["item_code"],
		OWN_ITEM if r["item_code"] in own else "Item", r.get("item_name"),
		r.get("uom"), r["posting_date"], r.get("posting_time"), flt(r["qty"]), rate_key(r["mrp"]), r["entry_type"], r["voucher_type"],
		r["voucher_no"], r.get("remarks"))
		for r in rows
	]
	frappe.db.bulk_insert(LEDGER, fields, values)


def remove_ledger_rows(voucher_type, voucher_no):
	"""SYSTEM ACTION: a cancelled document takes its ledger rows away with it.
	A row on a day that is already closed is never changed: the closed day's counted stock is the starting point
	for every later balance (see get_balances). Such a row is reversed on the first open day instead."""
	rows = frappe.get_all(
		LEDGER, filters={"voucher_type": voucher_type, "voucher_no": voucher_no},
		fields=["name", "franchise", "item_code", "item_name", "uom", "posting_date", "qty", "mrp", "entry_type"],
	)
	if not rows:
		return
	closed, delete, reverse = {}, [], []
	for r in rows:
		if r.franchise not in closed:
			closed[r.franchise] = last_closed_date(r.franchise)
		c = closed[r.franchise]
		(reverse if c and getdate(r.posting_date) <= c else delete).append(r)
	if delete:
		frappe.db.delete(LEDGER, {"name": ["in", [r.name for r in delete]]})
	add_ledger_rows([{
		"franchise": r.franchise, "item_code": r.item_code, "item_name": r.item_name, "uom": r.uom,
		"posting_date": receipt_stock_date(r.franchise, today()), "posting_time": nowtime(), "qty": -flt(r.qty),
		"mrp": flt(r.mrp) or None, "entry_type": r.entry_type, "voucher_type": voucher_type, "voucher_no": voucher_no,
		"remarks": f"{voucher_no} cancelled after {_fmt(r.posting_date)} was closed",
	} for r in reverse])


# ---------------------------------------------------------------- reads

def close_snapshot(franchise, on_or_before=None, before=None, items=None):
	"""The counted closing stock of the latest submitted Day Close (on or before / strictly before a date).
	Returns (close date, {(item_code, mrp): row with qty, item_name, uom}); (None, {}) when no day is closed yet.
	mrp 0 = a row counted before stock was kept by rate (see rate_key / _at_todays_mrp).
	Every later balance starts from here and adds only the ledger rows after that day, so reading stock costs the
	same on day 1 and in year 5. Closed days never change (see remove_ledger_rows), which keeps this exact."""
	cond, vals = "", {"f": franchise}
	if on_or_before:
		cond += " and posting_date <= %(d)s"
		vals["d"] = getdate(on_or_before)
	if before:
		cond += " and posting_date < %(b)s"
		vals["b"] = getdate(before)
	close = frappe.db.sql(
		f"""select name, posting_date from `tabFranchise Day Close`
		where franchise = %(f)s and docstatus = 1 {cond} order by posting_date desc limit 1""", vals)
	if not close:
		return None, {}
	icond, ivals = "", {"p": close[0][0]}
	if items:
		icond = " and item_code in %(items)s"
		ivals["items"] = tuple(items)
	rows = frappe.db.sql(
		f"""select item_code, item_name, uom, ifnull(mrp, 0) mrp, actual_qty qty from `tabFranchise Day Close Item`
		where parent = %(p)s and parenttype = 'Franchise Day Close' {icond}""", ivals, as_dict=True)
	out = {}
	for r in rows:
		key = (r.item_code, rate_key(r.mrp))
		if key in out:
			out[key].qty = flt(out[key].qty) + flt(r.qty)
		else:
			out[key] = r
	return getdate(close[0][1]), out


def get_balances(franchise, upto_date=None, items=None):
	"""{item_code: qty in hand}: the last Day Close count + the ledger rows after it."""
	since, base = close_snapshot(franchise, on_or_before=upto_date, items=items)
	out = {}
	for (code, _mrp), r in base.items():
		out[code] = out.get(code, 0) + flt(r.qty)
	cond, vals = "", {"franchise": franchise}
	if since:
		cond += " and posting_date > %(since)s"
		vals["since"] = since
	if upto_date:
		cond += " and posting_date <= %(upto)s"
		vals["upto"] = upto_date
	if items:
		cond += " and item_code in %(items)s"
		vals["items"] = tuple(items)
	rows = frappe.db.sql(
		f"select item_code, sum(qty) from `tab{LEDGER}` where franchise = %(franchise)s {cond} group by item_code", vals
	)
	for code, qty in rows:
		out[code] = out.get(code, 0) + flt(qty)
	return {code: flt(qty, 3) for code, qty in out.items()}


# ---------------------------------------------------------------- stock by rate (MRP)

def rate_key(mrp):
	"""An MRP as a dict key: rupees and paise (25 and 25.0 are the same rate). 0 = not known."""
	return flt(mrp, 2)


def _at_todays_mrp(by_code, on_date=None):
	"""{code: {mrp: qty}} -> the same with rate 0 (stock booked before it was kept by rate) moved to the item's MRP
	of the day."""
	zero = [c for c, d in by_code.items() if 0 in d]
	if zero:
		cur = get_mrp(zero, on_date, quiet=True)
		for c in zero:
			q = by_code[c].pop(0)
			k = rate_key(cur.get(c))
			by_code[c][k] = by_code[c].get(k, 0) + q
	return by_code


def get_rate_balances(franchise, upto_date=None, items=None):
	"""{item_code: {mrp: qty in hand}}: like get_balances, kept apart per MRP. Zero rates are left out."""
	since, base = close_snapshot(franchise, on_or_before=upto_date, items=items)
	out = defaultdict(dict)
	for (code, mrp), r in base.items():
		out[code][mrp] = out[code].get(mrp, 0) + flt(r.qty)
	cond, vals = "", {"franchise": franchise}
	if since:
		cond += " and posting_date > %(since)s"
		vals["since"] = since
	if upto_date:
		cond += " and posting_date <= %(upto)s"
		vals["upto"] = upto_date
	if items:
		cond += " and item_code in %(items)s"
		vals["items"] = tuple(items)
	for code, mrp, qty in frappe.db.sql(
		f"""select item_code, ifnull(mrp, 0), sum(qty) from `tab{LEDGER}` where franchise = %(franchise)s {cond}
		group by item_code, ifnull(mrp, 0)""", vals):
		k = rate_key(mrp)
		out[code][k] = out[code].get(k, 0) + flt(qty)
	_at_todays_mrp(out, upto_date)
	return {c: {m: flt(q, 3) for m, q in d.items() if flt(q, 3)} for c, d in out.items()}


def rates_in_hand(by_rate, current=None):
	"""The MRPs with stock in hand, oldest first: today's MRP is the newest, the others go by price (prices go up)."""
	current = rate_key(current)
	have = [m for m, q in (by_rate or {}).items() if flt(q) > 0]
	return sorted(have, key=lambda m: (m == current, m))


def default_rate(by_rate, current):
	"""The rate to bill at when none is chosen: the oldest stock in hand first, else today's MRP."""
	have = rates_in_hand(by_rate, current)
	return have[0] if have else rate_key(current)


def take_from_rates(by_rate, qty, current):
	"""Stock going out with no rate chosen (wastage, return to BDF, a recount short): oldest rate first.
	Returns [(mrp, qty)] and takes them off by_rate. Anything beyond the stock in hand goes out at today's MRP."""
	out, left = [], flt(qty, 6)
	for m in rates_in_hand(by_rate, current):
		if left <= 0:
			break
		part = min(left, flt(by_rate[m]))
		out.append((m, part))
		by_rate[m] = flt(by_rate[m]) - part
		left = flt(left - part, 6)
	if left > 0:
		m = rate_key(current)
		out.append((m, left))
		by_rate[m] = flt(by_rate.get(m)) - left
	return out


def set_ledger_rates(rows):
	"""Every ledger row gets an MRP. Rows that bring one (bills, deliveries, Day Close rows) keep it.
	Stock coming in with none is at today's MRP; stock going out with none comes off the oldest rate first
	(one row may become two: 3 at Rs. 25 and 2 at Rs. 27)."""
	need = [r for r in rows if not flt(r.get("mrp"))]
	if not need:
		return rows
	by_shop = defaultdict(set)
	for r in need:
		by_shop[r["franchise"]].add(r["item_code"])
	books, cur = {}, {}
	for shop, codes in by_shop.items():
		books[shop] = get_rate_balances(shop, items=list(codes))
		cur[shop] = get_mrp(list(codes), quiet=True)
	out = []
	for r in rows:
		if flt(r.get("mrp")):
			out.append(r)
			continue
		shop, code, qty = r["franchise"], r["item_code"], flt(r["qty"])
		now_rate = rate_key(cur[shop].get(code))
		book = books[shop].setdefault(code, {})
		if qty > 0:
			out.append(dict(r, mrp=now_rate))
			book[now_rate] = flt(book.get(now_rate)) + qty
		else:
			out.extend(dict(r, qty=-part, mrp=m) for m, part in take_from_rates(book, -qty, now_rate))
	return out


def get_mrp(item_codes, on_date=None, quiet=False):
	"""{item_code: MRP per stock unit} from the MRP price list in Franchise POS Settings.
	A franchise's own item has its own MRP, set by the franchise on the Franchise Item.
	quiet: no MRP price list set = BDF items at 0 instead of an error (stock booking must never fail on it)."""
	item_codes = tuple(set(c for c in (item_codes or []) if c))
	if not item_codes:
		return {}
	own = dict(frappe.get_all(OWN_ITEM, filters={"name": ["in", item_codes]}, fields=["name", "mrp"], as_list=True))
	item_codes = tuple(c for c in item_codes if c not in own)
	if not item_codes:
		return {c: flt(v) for c, v in own.items()}
	price_list = get_settings().mrp_price_list
	if not price_list:
		if quiet:
			return {c: flt(v) for c, v in own.items()}
		frappe.throw(_("Set the MRP Price List in Franchise POS Settings."))
	rows = frappe.db.sql(
		"""select ip.item_code, ip.price_list_rate
		from `tabItem Price` ip join `tabItem` i on i.name = ip.item_code
		where ip.price_list = %(pl)s and ip.selling = 1 and ip.item_code in %(items)s
			and (ifnull(ip.uom, '') = '' or ip.uom = i.stock_uom)
			and ifnull(ip.customer, '') = ''
			and (ip.valid_from is null or ip.valid_from <= %(d)s)
			and (ip.valid_upto is null or ip.valid_upto >= %(d)s)
		order by ip.valid_from asc, ip.modified asc""",
		{"pl": price_list, "items": item_codes, "d": on_date or today()},
	)
	out = {r[0]: flt(r[1]) for r in rows}  # the newest valid price wins
	out.update({c: flt(v) for c, v in own.items()})
	return out


def last_closed_date(franchise, exclude=None):
	cond = "and name != %(x)s" if exclude else ""
	d = frappe.db.sql(
		f"select max(posting_date) from `tabFranchise Day Close` where franchise = %(f)s and docstatus = 1 {cond}",
		{"f": franchise, "x": exclude},
	)[0][0]
	return getdate(d) if d else None


def pos_start_date(franchise):
	"""The shop's first Franchise POS day: when its first stock reached the POS or its first bill, whichever is
	earlier. Days before that never need a close."""
	d = frappe.db.sql(
		f"""select least(
			ifnull((select min(date(creation)) from `tab{LEDGER}` where franchise = %(f)s), '9999-12-31'),
			ifnull((select min(posting_date) from `tabFranchise Sale` where franchise = %(f)s and docstatus = 1), '9999-12-31'))""",
		{"f": franchise},
	)[0][0]
	d = getdate(d) if d else None
	return None if not d or d.year == 9999 else d


def pending_close_date(franchise, before=None):
	"""The oldest day before `before` (default today) that is not closed yet; None = nothing pending.
	EVERY day counts, with or without bills (the user's rule, 2026-11-18): days are closed one after another,
	starting from the shop's first POS day."""
	closed = last_closed_date(franchise)
	nxt = getdate(add_days(closed, 1)) if closed else pos_start_date(franchise)
	if nxt and nxt < getdate(before or today()):
		return nxt
	return None


def pending_receipts(franchise, upto_date=None):
	"""BDF deliveries the franchise has not confirmed yet (optionally only those invoiced up to a date)."""
	filters = {"franchise": franchise, "docstatus": 0}
	if upto_date:
		filters["invoice_date"] = ["<=", getdate(upto_date)]
	return frappe.get_all(RECEIPT, filters=filters, fields=["name", "sales_invoice", "invoice_date", "total_invoiced_qty"],
						order_by="invoice_date, creation")


def receipt_stock_date(franchise, invoice_date):
	"""The franchise day a confirmed delivery is booked on: the invoice date, but never a closed day and never
	after today (if today is already closed, tomorrow)."""
	day = min(getdate(invoice_date), getdate(today()))
	closed = last_closed_date(franchise)
	if closed and day <= closed:
		day = getdate(add_days(closed, 1))
	return day


def invoice_stock_rows(sales_invoice):
	"""Stock items of a BDF invoice in stock units, one row per item: qty and net rate per stock unit."""
	rows = frappe.db.sql(
		"""select sii.item_code, max(sii.item_name) item_name, max(sii.stock_uom) uom,
			sum(ifnull(nullif(sii.stock_qty, 0), sii.qty * ifnull(nullif(sii.conversion_factor, 0), 1))) qty,
			sum(sii.base_net_amount) amount
		from `tabSales Invoice Item` sii join `tabItem` i on i.name = sii.item_code and i.is_stock_item = 1
		where sii.parent = %s and sii.parenttype = 'Sales Invoice'
		group by sii.item_code order by min(sii.idx)""",
		sales_invoice, as_dict=True,
	)
	for r in rows:
		r.qty = flt(r.qty, 3)
		r.rate = flt(flt(r.amount) / r.qty, 4) if r.qty else 0
	return rows


def _fmt(d):
	return frappe.format(getdate(d), {"fieldtype": "Date"})


def check_day_open(franchise, posting_date, need_previous_closed=True):
	"""A bill can be made only on a day that is not closed, and (for new bills) only after every
	earlier day with bills has been closed."""
	closed = last_closed_date(franchise)
	if closed and getdate(posting_date) <= closed:
		frappe.throw(
			_("The day is already closed up to {0}. Bills cannot be made or changed for {1}.").format(
				_fmt(closed), _fmt(posting_date)
			)
		)
	if need_previous_closed:
		pending = pending_close_date(franchise, before=posting_date)
		if pending:
			frappe.throw(
				_("Close the day for {0} first. Billing opens after that.").format(_fmt(pending)),
				title=_("Day close pending"),
			)


def auto_close_days():
	"""SYSTEM ACTION (scheduler, hourly): a day with bills that is still not closed after
	"Auto close after (days)" is closed by the system with the book stock as the count and no wastage.
	It is marked Auto Closed so the sales team can see that nobody counted the stock."""
	after = get_settings().auto_close_after_days
	after = 2 if after is None else int(after)
	if after <= 0:
		return
	cutoff = getdate(add_days(today(), -after))
	for franchise in frappe.get_all("Customer", filters={"custom_franchise_pos": 1, "disabled": 0}, pluck="name"):
		try:
			for _i in range(31):  # at most a month of missed days per run
				day = pending_close_date(franchise)
				if not day or day > cutoff:
					break
				# a day cannot close with a delivery still waiting: the system takes it in full first
				_auto_receive(franchise, upto_date=day)
				doc = frappe.get_doc({
					"doctype": "Franchise Day Close", "franchise": franchise, "posting_date": day,
					"auto_closed": 1, "remarks": _("Closed by the system: not closed by the franchise within {0} days.").format(after),
				})
				doc.flags.ignore_permissions = True
				doc.insert()
				doc.submit()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(frappe.get_traceback(), f"Franchise POS auto close failed: {franchise}")


def _auto_receive(franchise, upto_date):
	from dairy.franchise_pos.doctype.franchise_stock_receipt.franchise_stock_receipt import confirm

	for r in pending_receipts(franchise, upto_date):
		confirm(frappe.get_doc(RECEIPT, r.name), auto=True)


def auto_receive_deliveries():
	"""SYSTEM ACTION (scheduler, hourly): a delivery not confirmed within "Auto receive after (days)" of its invoice
	date is taken in full by the system and marked Auto Received."""
	after = get_settings().auto_receive_after_days
	after = 1 if after is None else int(after)
	if after <= 0:
		return
	cutoff = getdate(add_days(today(), -after))
	for franchise in frappe.get_all(RECEIPT, filters={"docstatus": 0, "invoice_date": ["<=", cutoff]}, pluck="franchise",
									distinct=True):
		try:
			_auto_receive(franchise, cutoff)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(frappe.get_traceback(), f"Franchise POS auto receive failed: {franchise}")


def run_hourly():
	from dairy.franchise_pos.doctype.franchise_item.franchise_item import auto_disable_unused

	auto_receive_deliveries()
	auto_close_days()
	auto_disable_unused()


def day_figures(franchise, posting_date):
	"""Per item and MRP for one day: opening, received, sold (net of sale returns), returned to BDF, system closing.
	One item at two MRPs gives two rows (old packs and new packs are counted apart).
	Wastage / adjustment rows of the same day are left out: they are what the Day Close itself decides.
	Opening = the last Day Close count before this day + the ledger rows after it (normally none) + a recount
	(Franchise Reconciliation) of this day, which is counted before the day's billing."""
	posting_date = getdate(posting_date)
	since, base = close_snapshot(franchise, before=posting_date)
	rows = frappe.db.sql(
		f"""select l.item_code, ifnull(l.mrp, 0) mrp, max(l.item_name) item_name, max(l.uom) uom,
			sum(if(l.posting_date < %(d)s or l.entry_type in %(recount)s, l.qty, 0)) opening_qty,
			sum(if(l.posting_date = %(d)s and l.entry_type in %(received)s, l.qty, 0)) received_qty,
			sum(if(l.posting_date = %(d)s and l.entry_type in ('Sale', 'Sale Return'), -l.qty, 0)) sold_qty,
			sum(if(l.posting_date = %(d)s and l.entry_type = 'Returned to BDF', -l.qty, 0)) returned_qty
		from `tab{LEDGER}` l
		where l.franchise = %(f)s and l.posting_date > %(since)s and l.posting_date <= %(d)s
			and not (l.posting_date = %(d)s and l.entry_type in ('Wastage', 'Stock Adjustment'))
		group by l.item_code, ifnull(l.mrp, 0)""",
		{"f": franchise, "d": posting_date, "since": since or "1900-01-01", "recount": RECOUNT_TYPES,
		"received": RECEIVED_TYPES}, as_dict=True,
	)
	figs = ("opening_qty", "received_qty", "sold_qty", "returned_qty")
	parts = [r for r in rows]
	for (code, mrp), b in base.items():
		parts.append(frappe._dict(item_code=code, mrp=mrp, item_name=b.item_name, uom=b.uom, opening_qty=flt(b.qty),
								  received_qty=0, sold_qty=0, returned_qty=0))
	# rows with no rate (booked before stock was kept by rate) are at the item's MRP of the day
	zero = list({r.item_code for r in parts if not rate_key(r.mrp)})
	cur = get_mrp(zero, posting_date, quiet=True) if zero else {}
	moved = {}
	for r in parts:
		k = (r.item_code, rate_key(r.mrp) or rate_key(cur.get(r.item_code)))
		if k in moved:
			for f in figs:
				moved[k][f] = flt(moved[k][f]) + flt(r[f])
			moved[k].item_name = moved[k].item_name or r.item_name
			moved[k].uom = moved[k].uom or r.uom
		else:
			moved[k] = frappe._dict(r, mrp=k[1])
	out = []
	for r in moved.values():
		for k in figs:
			r[k] = flt(r[k], 3)
		r.expected_qty = flt(r.opening_qty + r.received_qty - r.sold_qty - r.returned_qty, 3)
		if r.opening_qty or r.received_qty or r.sold_qty or r.returned_qty:
			out.append(r)
	own = own_codes([r.item_code for r in out])
	for r in out:
		r.item_doctype = OWN_ITEM if r.item_code in own else "Item"
	out.sort(key=lambda r: (r.item_doctype == OWN_ITEM, r.item_name or "", r.mrp))
	return out


def opening_cash(franchise, posting_date, exclude=None):
	"""Cash in the drawer at the start of a day, as per the system:
	the base = the latest of (cash left after the last Day Close before this day, the counted cash of a
	Franchise Reconciliation dated after that close and on or before this day), plus the cash sales of any
	not-yet-closed days between the base and this day. `exclude` = a document name to leave out (itself)."""
	d = getdate(posting_date)
	close = frappe.db.sql(
		"""select posting_date, cash_in_drawer from `tabFranchise Day Close`
		where franchise = %s and docstatus = 1 and posting_date < %s and name != %s
		order by posting_date desc limit 1""", (franchise, d, exclude or ""))
	close_date = getdate(close[0][0]) if close else None
	recon = frappe.db.sql(
		f"""select posting_date, counted_cash from `tab{RECON}`
		where franchise = %s and docstatus = 1 and include_cash = 1 and posting_date <= %s
			and posting_date > %s and name != %s
		order by posting_date desc, creation desc limit 1""", (franchise, d, close_date or "1900-01-01", exclude or ""))
	if recon:
		base, sales_cond, since = flt(recon[0][1]), "posting_date >= %(since)s", getdate(recon[0][0])
	else:
		base, sales_cond, since = (flt(close[0][1]) if close else 0), "posting_date > %(since)s", close_date or "1900-01-01"
	sales = frappe.db.sql(
		f"""select sum(if(is_return, -grand_total, grand_total)) from `tabFranchise Sale`
		where franchise = %(f)s and docstatus = 1 and ifnull(payment_mode, 'Cash') = 'Cash'
			and {sales_cond} and posting_date < %(d)s""", {"f": franchise, "since": since, "d": d})[0][0]
	return flt(base + flt(sales), 2)


def day_sales(franchise, posting_date):
	"""Bill totals of one day, split by payment mode (returns are taken off), the discount given, and the net
	sales of BDF items vs the franchise's own items (each bill's discount shared over its lines by amount)."""
	rows = frappe.db.sql(
		"""select payment_mode, is_return, count(*) n, sum(grand_total) amount
		from `tabFranchise Sale` where franchise = %s and posting_date = %s and docstatus = 1
		group by payment_mode, is_return""",
		(franchise, posting_date), as_dict=True,
	)
	out = frappe._dict(bill_count=0, total_sales=0.0, return_amount=0.0, net_sales=0.0,
					cash_sales=0.0, upi_sales=0.0, card_sales=0.0, credit_sales=0.0)
	for r in rows:
		amount = flt(r.amount)
		key = f"{(r.payment_mode or 'Cash').lower()}_sales"
		if r.is_return:
			out.return_amount += amount
			out[key] = out.get(key, 0) - amount
		else:
			out.bill_count += r.n
			out.total_sales += amount
			out[key] = out.get(key, 0) + amount
	out.net_sales = flt(out.total_sales - out.return_amount, 2)
	split = frappe.db.sql(
		"""select sum(if(s.is_return, -1, 1) * ifnull(s.discount_amount, 0)) discount
		from `tabFranchise Sale` s where s.franchise = %s and s.posting_date = %s and s.docstatus = 1""",
		(franchise, posting_date))[0][0]
	out.discount_amount = flt(split, 2)
	out.bdf_sales = out.own_sales = 0.0
	for dt, amount in frappe.db.sql(
		"""select i.item_doctype, sum(if(s.is_return, -1, 1) * ifnull(i.net_amount, i.amount))
		from `tabFranchise Sale Item` i join `tabFranchise Sale` s on s.name = i.parent
		where s.franchise = %s and s.posting_date = %s and s.docstatus = 1 group by i.item_doctype""",
		(franchise, posting_date)):
		out["own_sales" if dt == OWN_ITEM else "bdf_sales"] += flt(amount, 2)
	return out


# ---------------------------------------------------------------- BDF Sales Invoice -> franchise stock

def on_sales_invoice_submit(doc, method=None):
	"""A BDF invoice to a POS franchise = a delivery. The franchise confirms it (Franchise Stock Receipt) and only
	the good quantity becomes its stock. A credit note against an invoice with a delivery goes through that delivery
	(see apply_credit_note); any other credit note (negative quantities) = stock returned to BDF, booked at once."""
	if not is_pos_franchise(doc.customer) or doc.get("is_debit_note"):
		return
	rows = invoice_stock_rows(doc.name)
	if not rows:
		return
	day = receipt_stock_date(doc.customer, doc.posting_date)  # never book on a day already closed
	confirm_needed = get_settings().confirm_deliveries
	# stock in at the MRP of the invoice date; stock sent back comes off the oldest rate first (set_ledger_rates)
	mrp = get_mrp([r.item_code for r in rows], doc.posting_date, quiet=True)

	def ledger_row(r):
		return {
			"franchise": doc.customer, "item_code": r.item_code, "item_name": r.item_name, "uom": r.uom,
			"posting_date": day, "posting_time": doc.posting_time, "qty": r.qty,
			"mrp": mrp.get(r.item_code) if r.qty > 0 else None,
			"entry_type": "Returned to BDF" if r.qty < 0 else "Received from BDF",
			"voucher_type": "Sales Invoice", "voucher_no": doc.name,
		}

	if doc.get("is_return"):
		receipt = doc.get("return_against") and frappe.db.get_value(
			RECEIPT, {"sales_invoice": doc.return_against, "docstatus": ["<", 2]})
		if receipt:
			from dairy.franchise_pos.doctype.franchise_stock_receipt.franchise_stock_receipt import apply_credit_note

			add_ledger_rows([ledger_row(r) for r in apply_credit_note(receipt, doc)])
		else:
			add_ledger_rows([ledger_row(r) for r in rows if r.qty < 0])
		return

	ledger = [ledger_row(r) for r in rows if r.qty < 0 or not confirm_needed]
	add_ledger_rows(ledger)
	if confirm_needed and any(r.qty > 0 for r in rows):
		# SYSTEM ACTION: the dispatch user submitting the invoice is not the one who confirms it
		receipt = frappe.get_doc({"doctype": RECEIPT, "franchise": doc.customer, "sales_invoice": doc.name})
		receipt.flags.ignore_permissions = True
		receipt.insert()


def on_sales_invoice_cancel(doc, method=None):
	if doc.get("is_return") and doc.get("return_against"):
		from dairy.franchise_pos.doctype.franchise_stock_receipt.franchise_stock_receipt import remove_credit_note

		for name in frappe.get_all(RECEIPT, filters={"sales_invoice": doc.return_against, "docstatus": ["<", 2]}, pluck="name"):
			remove_credit_note(name, doc.name)
	for r in frappe.get_all(RECEIPT, filters={"sales_invoice": doc.name, "docstatus": ["<", 2]}, fields=["name", "docstatus"]):
		if r.docstatus == 0:
			frappe.delete_doc(RECEIPT, r.name, ignore_permissions=True, force=True)
		else:
			receipt = frappe.get_doc(RECEIPT, r.name)
			receipt.flags.ignore_permissions = True
			receipt.flags.from_invoice_cancel = True
			receipt.cancel()
	if frappe.db.exists(LEDGER, {"voucher_type": "Sales Invoice", "voucher_no": doc.name}):
		remove_ledger_rows("Sales Invoice", doc.name)


# ---------------------------------------------------------------- desk helper

@frappe.whitelist()
def get_item_info(franchise, item_code):
	"""Desk form: MRP and stock in hand when an item is picked on a Franchise Sale."""
	frappe.has_permission("Franchise Sale", "read", throw=True)
	item = item_info([item_code]).get(item_code) or frappe._dict()
	by_rate = get_rate_balances(franchise, items=[item_code]).get(item_code, {})
	return {
		"item_name": item.item_name, "uom": item.uom, "item_doctype": item_doctype(item),
		# the oldest stock in hand first (old packs at their own MRP), else today's MRP
		"rate": default_rate(by_rate, get_mrp([item_code]).get(item_code, 0)),
		"balance": flt(sum(by_rate.values()), 3),
	}
