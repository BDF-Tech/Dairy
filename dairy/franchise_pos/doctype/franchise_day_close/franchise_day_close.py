import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today

from dairy.franchise_pos.stock import (
	set_item_doctypes,
	add_ledger_rows,
	day_figures,
	day_sales,
	get_mrp,
	item_doctype,
	item_info,
	last_closed_date,
	need_pos_franchise,
	opening_cash,
	pending_close_date,
	pending_receipts,
	rate_key,
	remove_ledger_rows,
)


class FranchiseDayClose(Document):
	"""End of day for a franchise: opening / received / sold / closing per item, wastage, sold without bill,
	and the counted stock. The counted closing becomes tomorrow's opening.
	Sold without bill: stock sold in the rush with no bill made. On submit one bill is made for it
	("missed bills"), so it counts as a sale everywhere and its cash is expected in the drawer."""

	def _validate_links(self):
		# BDF item or the franchise's own item: set before Frappe checks the item links (insert checks them first)
		set_item_doctypes(self.items)
		super()._validate_links()

	def validate(self):
		need_pos_franchise(self.franchise)
		self.franchise_code = self.franchise  # the Link shows the customer's name; this shows the code
		self.posting_date = self.posting_date or today()
		if getdate(self.posting_date) > getdate(today()):
			frappe.throw(_("A day cannot be closed in advance."))
		other = frappe.db.get_value(
			"Franchise Day Close",
			{"franchise": self.franchise, "posting_date": self.posting_date, "docstatus": ["<", 2], "name": ["!=", self.name or ""]},
		)
		if other:
			frappe.throw(_("Day Close {0} already exists for this date.").format(other))
		closed = last_closed_date(self.franchise, exclude=self.name)
		if closed and getdate(self.posting_date) <= closed:
			frappe.throw(_("The day is already closed up to {0}.").format(frappe.format(closed, {"fieldtype": "Date"})))
		pending = pending_close_date(self.franchise, before=self.posting_date)
		if pending:
			frappe.throw(_("Close {0} first: days are closed in order.").format(frappe.format(pending, {"fieldtype": "Date"})))
		waiting = pending_receipts(self.franchise, self.posting_date)
		if waiting:
			frappe.throw(
				_("Confirm the BDF delivery first (invoice {0}). Its stock must be counted before the day closes.").format(
					", ".join(r.sales_invoice for r in waiting)),
				title=_("Delivery not confirmed"),
			)
		self.set_figures()
		self.set_cash()

	def set_figures(self):
		"""System figures always come from the ledger; only Wastage, Sold without Bill and Counted Closing are the user's.
		One row per item and MRP: old packs and new packs of one item are counted apart."""
		entered = {(d.item_code, rate_key(d.mrp)): d for d in self.items}
		rows = day_figures(self.franchise, self.posting_date)
		per_item = {}
		for r in rows:
			per_item.setdefault(r.item_code, []).append(r)
		for (code, mrp), d in list(entered.items()):
			# a row with no MRP (desk, older app): the item's only row
			if not mrp and len(per_item.get(code, [])) == 1:
				entered.setdefault((code, per_item[code][0].mrp), d)
		known = {(r.item_code, r.mrp) for r in rows}
		# an item counted on the shelf that the book does not know about (opening stock on day one)
		extra = [k for k in entered if k not in known and not (not k[1] and k[0] in per_item)]
		if extra:
			info = item_info([k[0] for k in extra])
			today_mrp = get_mrp([k[0] for k in extra if not k[1]], self.posting_date, quiet=True)
			for code, mrp in extra:
				i = info.get(code)
				if not i or (i.own and i.franchise != self.franchise):
					continue
				mrp = mrp or rate_key(today_mrp.get(code))
				if (code, mrp) in known:
					continue
				known.add((code, mrp))
				entered[(code, mrp)] = entered.get((code, mrp)) or entered.get((code, 0))
				rows.append(frappe._dict(item_code=code, mrp=mrp, item_name=i.item_name, uom=i.uom,
										item_doctype=item_doctype(i), opening_qty=0, received_qty=0, sold_qty=0,
										returned_qty=0, expected_qty=0))

		self.set("items", [])
		for r in rows:
			old = entered.get((r.item_code, r.mrp))
			wastage = flt(old.wastage_qty) if old else 0
			if wastage < 0:
				frappe.throw(_("{0}: wastage cannot be negative.").format(r.item_name))
			missed = 0 if self.auto_closed or not old else flt(old.missed_qty, 6)
			if missed < 0:
				frappe.throw(_("{0}: sold without bill cannot be negative.").format(r.item_name))
			if missed > flt(r.expected_qty - wastage, 6) + 0.0001:
				frappe.throw(_("{0}: sold without bill ({1}) is more than the stock left after wastage ({2}).").format(
					r.item_name, flt(missed, 3), flt(r.expected_qty - wastage, 3)))
			book = flt(r.expected_qty - wastage - missed, 3)
			# not counted = taken as equal to the book
			actual = flt(old.actual_qty) if old and old.actual_qty is not None else book
			if actual < 0:
				frappe.throw(_("{0}: counted closing cannot be negative.").format(r.item_name))
			self.append("items", {
				"item_code": r.item_code, "item_doctype": r.get("item_doctype") or "Item", "item_name": r.item_name,
				"uom": r.uom, "mrp": r.mrp, "opening_qty": r.opening_qty, "received_qty": r.received_qty, "sold_qty": r.sold_qty,
				"returned_qty": r.returned_qty, "expected_qty": r.expected_qty,
				"wastage_qty": wastage, "missed_qty": missed, "actual_qty": actual, "difference_qty": flt(actual - book, 3),
			})
		self.update(day_sales(self.franchise, self.posting_date))
		self.set_missed_amount()

	def set_missed_amount(self):
		"""Value at MRP of the stock sold without bill: the bill made on submit (no discount)."""
		if self.missed_bill:
			return  # already made: its value is in the day's sales
		missed = [d for d in self.items if flt(d.missed_qty)]
		for d in missed:  # each row is billed at its own MRP (old packs at the old MRP)
			if not flt(d.mrp):
				frappe.throw(_("{0}: MRP is not set, so it cannot be billed as sold without bill.").format(d.item_name))
		self.missed_payment_mode = self.missed_payment_mode or "Cash"
		self.missed_amount = flt(sum(flt(flt(d.missed_qty) * flt(d.mrp), 2) for d in missed), 2)

	def set_cash(self):
		"""Cash in the drawer: yesterday's cash left (or a recount of today) + today's cash sales = expected. The franchise counts the
		cash, says what it took out (bank deposit / owner), and the rest is tomorrow's opening cash."""
		# yesterday's cash left, or the cash counted by a Franchise Reconciliation of this day
		self.opening_cash = opening_cash(self.franchise, self.posting_date, exclude=self.name)
		# sold without bill for cash: the money is in the drawer, the bill is made on submit
		unbilled = flt(self.missed_amount) if self.missed_payment_mode == "Cash" and not self.missed_bill else 0
		self.expected_cash = flt(self.opening_cash + flt(self.cash_sales) + unbilled, 2)
		if self.auto_closed:
			# nobody counted: take the book figure, take nothing out
			self.counted_cash, self.cash_handed_over = self.expected_cash, 0
		self.counted_cash = flt(self.counted_cash, 2)
		self.cash_handed_over = flt(self.cash_handed_over, 2)
		if self.counted_cash < 0 or self.cash_handed_over < 0:
			frappe.throw(_("Cash amounts cannot be negative."))
		if self.cash_handed_over > self.counted_cash:
			frappe.throw(_("Cash taken out ({0}) cannot be more than the cash counted ({1}).").format(
				self.cash_handed_over, self.counted_cash))
		self.cash_difference = flt(self.counted_cash - self.expected_cash, 2)
		self.cash_in_drawer = flt(self.counted_cash - self.cash_handed_over, 2)
		if self.cash_difference and not (self.cash_remarks or "").strip() and self.docstatus == 1:
			frappe.throw(_("Cash is {0} by {1}. Write the reason for the difference.").format(
				_("short") if self.cash_difference < 0 else _("extra"), abs(self.cash_difference)),
				title=_("Cash difference"))

	def before_submit(self):
		self.make_missed_bill()

	def make_missed_bill(self):
		"""One bill for everything sold without bill, at MRP, on this day. Made before the day is marked closed
		(a closed day takes no bills). It moves the stock (Sale) and the day's sales and cash like any bill."""
		missed = [d for d in self.items if flt(d.missed_qty)]
		if not missed or self.missed_bill:
			return
		bill = frappe.get_doc({
			"doctype": "Franchise Sale", "franchise": self.franchise, "posting_date": self.posting_date,
			"posting_time": "23:59:00", "payment_mode": self.missed_payment_mode or "Cash",
			"source": self.source or "Desk", "missed_bills": 1, "buyer_name": _("Sold without bill"),
			"remarks": _("Sold without bill during the day, billed at Day Close."),
			"items": [{"item_code": d.item_code, "qty": flt(d.missed_qty), "rate": flt(d.mrp)} for d in missed],
		})
		bill.insert()
		bill.submit()
		self.missed_bill, self.missed_amount = bill.name, bill.grand_total
		# the day's sales and cash now include the bill
		self.update(day_sales(self.franchise, self.posting_date))
		self.set_cash()

	def on_submit(self):
		rows = []
		for d in self.items:
			base = {
				"franchise": self.franchise, "item_code": d.item_code, "item_name": d.item_name, "uom": d.uom,
				"posting_date": self.posting_date, "posting_time": "23:59:59", "mrp": flt(d.mrp),
				"voucher_type": self.doctype, "voucher_no": self.name,
			}
			if flt(d.wastage_qty):
				rows.append(dict(base, qty=-flt(d.wastage_qty), entry_type="Wastage"))
			if flt(d.difference_qty):
				rows.append(dict(base, qty=flt(d.difference_qty), entry_type="Stock Adjustment",
								remarks="Counted closing differs from the book"))
		add_ledger_rows(rows)

	def before_cancel(self):
		closed = last_closed_date(self.franchise, exclude=self.name)
		if closed and closed > getdate(self.posting_date):
			frappe.throw(_("Only the latest Day Close can be cancelled. Cancel the later ones first."))

	def on_cancel(self):
		remove_ledger_rows(self.doctype, self.name)
		# the day is open again: its missed-bills bill goes with this Day Close
		if self.missed_bill and frappe.db.get_value("Franchise Sale", self.missed_bill, "docstatus") == 1:
			frappe.get_doc("Franchise Sale", self.missed_bill).cancel()

	@frappe.whitelist()
	def get_stock(self):
		"""Desk button: fill the item rows for the chosen franchise and date."""
		need_pos_franchise(self.franchise)
		self.set_figures()
		self.set_cash()
		return self.as_dict()


def on_doctype_update():
	frappe.db.add_index("Franchise Day Close", ["franchise", "posting_date"])
