import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowtime, today

from dairy.franchise_pos.stock import (
	set_item_doctypes,
	RECON,
	_fmt,
	add_ledger_rows,
	get_balances,
	get_mrp,
	get_settings,
	item_doctype,
	item_info,
	last_closed_date,
	need_pos_franchise,
	opening_cash,
	pending_receipts,
	remove_ledger_rows,
)


class FranchiseReconciliation(Document):
	"""Opening (a running shop's stock and cash on its first POS day) or a later recount.
	The difference between the counted and the system stock goes into the Franchise Stock Ledger on the count
	date; the counted cash becomes the opening cash of that day's Day Close. Desk only, for BDF staff."""

	def _validate_links(self):
		# BDF item or the franchise's own item: set before Frappe checks the item links (insert checks them first)
		set_item_doctypes(self.items)
		super()._validate_links()

	def validate(self):
		need_pos_franchise(self.franchise)
		self.franchise_code = self.franchise  # the Link shows the customer's name; this shows the code
		self.posting_date = self.posting_date or today()
		if getdate(self.posting_date) > getdate(today()):
			frappe.throw(_("A count cannot be dated in the future."))
		closed = last_closed_date(self.franchise)
		if closed and getdate(self.posting_date) <= closed:
			frappe.throw(_("The day is already closed up to {0}. Date the count on a later day.").format(_fmt(closed)))
		if self.purpose == "Opening":
			other = frappe.db.get_value(
				RECON, {"franchise": self.franchise, "purpose": "Opening", "docstatus": ["<", 2],
						"name": ["!=", self.name or ""]})
			if other:
				frappe.throw(_("This franchise already has an Opening ({0}). Use a Reconciliation instead.").format(other))
		waiting = pending_receipts(self.franchise, self.posting_date)
		if waiting:
			frappe.throw(
				_("Confirm the BDF delivery first (invoice {0}). Otherwise its stock is counted twice.").format(
					", ".join(r.sales_invoice for r in waiting)),
				title=_("Delivery not confirmed"),
			)
		self.set_figures()
		self.set_cash()
		if self.docstatus == 1 and (self.flags.stock_differs or flt(self.cash_difference)) \
				and not (self.remarks or "").strip():
			frappe.throw(_("Stock or cash differs from the system. Write the reason."), title=_("Reason needed"))

	def set_figures(self):
		"""System qty always comes from the ledger at the count date; only Counted Qty is the user's."""
		seen = set()
		for d in self.items:
			if d.item_code in seen:
				frappe.throw(_("Row {0}: item {1} is entered twice.").format(d.idx, frappe.bold(d.item_code)))
			seen.add(d.item_code)
		codes = list(seen)
		balances = get_balances(self.franchise, upto_date=self.posting_date, items=codes) if codes else {}
		mrp = get_mrp(codes, self.posting_date) if codes and get_settings().mrp_price_list else {}
		info = item_info(codes)

		keep = []
		for d in self.items:
			i = info.get(d.item_code)
			if not i or not i.is_stock_item or (i.own and i.franchise != self.franchise):
				frappe.throw(_("Row {0}: {1} is not a stock item of this franchise.").format(d.idx, d.item_code))
			d.item_name, d.uom, d.item_doctype = i.item_name, i.uom, item_doctype(i)
			d.system_qty = flt(balances.get(d.item_code), 3)
			# not counted = taken as equal to the system
			d.counted_qty = flt(d.system_qty if d.counted_qty is None else d.counted_qty, 3)
			if d.counted_qty < 0:
				frappe.throw(_("{0}: counted qty cannot be negative.").format(d.item_name))
			d.difference_qty = flt(d.counted_qty - d.system_qty, 3)
			d.mrp = flt(mrp.get(d.item_code))
			d.difference_value = flt(d.difference_qty * d.mrp, 2)
			if d.system_qty or d.counted_qty:  # a row with nothing on either side means nothing
				keep.append(d)
		if len(keep) != len(self.items):
			self.set("items", keep)
			for n, d in enumerate(self.items, 1):
				d.idx = n

		self.total_system_qty = flt(sum(flt(d.system_qty) for d in self.items), 3)
		self.total_counted_qty = flt(sum(flt(d.counted_qty) for d in self.items), 3)
		self.total_difference_qty = flt(sum(flt(d.difference_qty) for d in self.items), 3)
		self.total_difference_value = flt(sum(flt(d.difference_value) for d in self.items), 2)
		self.flags.stock_differs = any(flt(d.difference_qty) for d in self.items)

	def set_cash(self):
		if not self.include_cash:
			self.system_cash = self.counted_cash = self.cash_difference = 0
			return
		self.system_cash = opening_cash(self.franchise, self.posting_date, exclude=self.name)
		self.counted_cash = flt(self.counted_cash, 2)
		if self.counted_cash < 0:
			frappe.throw(_("Counted cash cannot be negative."))
		self.cash_difference = flt(self.counted_cash - self.system_cash, 2)

	def before_submit(self):
		if not self.items and not self.include_cash:
			frappe.throw(_("Nothing to save: add the counted items or tick Count Cash Too."))

	def on_submit(self):
		entry_type = "Opening Stock" if self.purpose == "Opening" else "Stock Reconciliation"
		add_ledger_rows([{
			"franchise": self.franchise, "item_code": d.item_code, "item_name": d.item_name, "uom": d.uom,
			"posting_date": self.posting_date, "posting_time": nowtime(), "qty": flt(d.difference_qty),
			"entry_type": entry_type, "voucher_type": self.doctype, "voucher_no": self.name,
			"remarks": f"{self.purpose}: counted {flt(d.counted_qty)}, system {flt(d.system_qty)}",
		} for d in self.items if flt(d.difference_qty)])

	def on_cancel(self):
		# a row on a day closed since then is reversed on the first open day, never deleted
		remove_ledger_rows(self.doctype, self.name)

	@frappe.whitelist()
	def get_stock(self):
		"""Desk button: every item the shop has in stock, plus (for an Opening) every MRP list item, with the
		system qty filled in and Counted Qty left empty to type in."""
		need_pos_franchise(self.franchise)
		balances = get_balances(self.franchise, upto_date=self.posting_date or today())
		codes = {c for c, q in balances.items() if flt(q)}
		if self.purpose == "Opening" and get_settings().mrp_price_list:
			codes |= set(frappe.db.sql_list(
				"""select distinct ip.item_code from `tabItem Price` ip join `tabItem` i on i.name = ip.item_code
				where ip.price_list = %s and ip.selling = 1 and i.is_stock_item = 1 and i.disabled = 0""",
				get_settings().mrp_price_list))
		# the shop's own items in use, even at zero stock, so they can be counted too
		codes |= set(frappe.get_all("Franchise Item", filters={"franchise": self.franchise, "disabled": 0,
					 "merged_into": ["is", "not set"]}, pluck="name"))
		entered = {d.item_code: d.counted_qty for d in self.items}
		names = item_info(list(codes))
		mrp = get_mrp(list(codes), self.posting_date) if codes and get_settings().mrp_price_list else {}
		self.set("items", [])
		for code in sorted(codes, key=lambda c: (names[c].own, names[c].item_name or c) if c in names else (0, c)):
			if code not in names:
				continue
			self.append("items", {
				"item_code": code, "item_doctype": item_doctype(names[code]), "item_name": names[code].item_name,
				"uom": names[code].uom,
				"system_qty": flt(balances.get(code), 3), "counted_qty": entered.get(code), "mrp": flt(mrp.get(code)),
			})
		if self.include_cash:
			self.system_cash = opening_cash(self.franchise, self.posting_date or today(), exclude=self.name)
		return self.as_dict()


def on_doctype_update():
	frappe.db.add_index(RECON, ["franchise", "posting_date"])
