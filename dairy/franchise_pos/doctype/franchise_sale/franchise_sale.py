import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowtime, today

from dairy.franchise_pos.stock import (
	set_item_doctypes,
	add_ledger_rows,
	check_day_open,
	default_rate,
	get_mrp,
	get_rate_balances,
	rate_key,
	rates_in_hand,
	get_settings,
	item_doctype,
	item_info,
	loose_items,
	need_pos_franchise,
	qty_allowed,
	remove_ledger_rows,
)


class FranchiseSale(Document):
	"""The bill a franchise gives its own buyer. It only moves the franchise's stock book:
	no BDF stock ledger, no BDF accounts."""

	def _validate_links(self):
		# BDF item or the franchise's own item: set before Frappe checks the item links (insert checks them first)
		set_item_doctypes(self.items)
		super()._validate_links()

	def validate(self):
		need_pos_franchise(self.franchise)
		self.franchise_code = self.franchise  # the Link shows the customer's name; this shows the code
		self.posting_date = self.posting_date or today()
		self.posting_time = self.posting_time or nowtime()
		if getdate(self.posting_date) > getdate(today()):
			frappe.throw(_("A bill cannot be dated in the future."))
		check_day_open(self.franchise, self.posting_date)
		if not self.is_return:
			self.return_against = None
		self.set_items()

	def set_items(self):
		"""Lines at MRP (a return: at the bill's own rates), loose lines by weight, then the bill discount.
		Stock of one item at two MRPs (old packs, new packs): each line is at the MRP the shop picked, as long as
		there is stock at it (or it is today's MRP); with none picked, the oldest stock in hand first."""
		if not self.items:
			frappe.throw(_("Add at least one item."))
		codes = list({d.item_code for d in self.items})

		info = item_info(codes)
		loose = loose_items(self.franchise)
		orig = self.return_lines() if self.is_return else {}
		if not self.is_return:
			today_mrp = get_mrp(codes, self.posting_date)
			by_rate = get_rate_balances(self.franchise, items=codes)
			for d in self.items:
				cur = today_mrp.get(d.item_code)
				ok = set(rates_in_hand(by_rate.get(d.item_code), cur)) | {rate_key(cur)}
				d.rate = rate_key(d.rate) if rate_key(d.rate) in ok else default_rate(by_rate.get(d.item_code), cur)
		keys = [(d.item_code, rate_key(d.rate)) for d in self.items]
		if len(keys) != len(set(keys)):
			frappe.throw(_("The same item is entered twice at the same MRP. Keep one line per item and MRP."))

		self.total_qty = self.total = 0
		for d in self.items:
			i = info.get(d.item_code)
			if not i:
				frappe.throw(_("Row {0}: item {1} not found.").format(d.idx, d.item_code))
			if i.own and i.franchise != self.franchise:
				frappe.throw(_("Row {0}: {1} is another franchise's item.").format(d.idx, i.item_name))
			if i.disabled and not self.is_return:
				frappe.throw(_("Row {0}: {1} is disabled.").format(d.idx, frappe.bold(i.item_name)))
			d.item_name, d.uom, d.item_doctype = i.item_name, i.uom, item_doctype(i)

			# loose sale: the weight decides the quantity (e.g. 0.5 kg of a 5 kg pack = 0.1 pack)
			o = orig.get((d.item_code, rate_key(d.rate)))
			kg = loose.get(d.item_code)
			if self.is_return and o and flt(o.weight_kg) and flt(o.qty):
				kg = flt(o.weight_kg) / flt(o.qty)
			elif self.is_return:
				kg = None
			if kg and flt(d.weight_kg) > 0:
				d.qty = flt(flt(d.weight_kg) / kg, 6)
			if flt(d.qty) <= 0:
				frappe.throw(_("Row {0}: quantity must be more than zero.").format(d.idx))
			if kg:
				d.weight_kg = flt(flt(d.qty) * kg, 3)
			else:
				d.weight_kg = 0
				# BDF items: whole units unless listed for loose sale; own items: as their unit allows (Kg can be 0.5)
				whole = abs(flt(d.qty) - round(flt(d.qty))) < 0.0001
				if not (whole or (i.own and qty_allowed(d.uom, d.qty))):
					frappe.throw(_("Row {0}: {1} is sold in whole {2} only (loose sale is not allowed for it).").format(
						d.idx, frappe.bold(d.item_name), d.uom))

			# a sale: the MRP set above; a return: the rate of the bill line it reverses
			d.rate = flt(o.rate) if self.is_return else flt(d.rate)
			if not d.rate:
				frappe.throw(_("Row {0}: MRP is not set for {1}.").format(d.idx, frappe.bold(d.item_name)))
			# own items: the shop's purchase rate at the time, for the profit report (a return: the bill's own)
			d.cost_rate = flt(o.cost_rate) if self.is_return else (flt(i.cost_rate) if i.own else 0)
			d.amount = flt(flt(d.qty) * d.rate, 2)
			self.total_qty += flt(d.qty)
			self.total += d.amount
		self.total = flt(self.total, 2)
		self.total_qty = flt(self.total_qty, 3)
		self.set_discount(orig)

	def set_discount(self, orig):
		"""A discount on the whole bill (Rs. or %), up to the limit in Franchise POS Settings, with a reason.
		It is shared over the lines by amount, so BDF items and own items each carry their part.
		A return gives back the discount of the lines it returns."""
		if self.is_return:
			for d in self.items:
				o = orig.get((d.item_code, rate_key(d.rate)))
				d.discount_amount = flt(flt(o.discount_amount) / flt(o.qty) * flt(d.qty), 2) if o and flt(o.qty) else 0
			self.discount_amount = flt(sum(flt(d.discount_amount) for d in self.items), 2)
			self.discount_type, self.discount_value = "Amount", self.discount_amount
		else:
			value = flt(self.discount_value)
			if value < 0:
				frappe.throw(_("Discount cannot be negative."))
			if self.discount_type == "Percent":
				value = min(value, 100)
				self.discount_amount = flt(self.total * value / 100, 2)
			else:
				self.discount_type = "Amount"
				self.discount_amount = flt(value, 2)
			if self.discount_amount:
				limit = flt(get_settings().max_discount_percent)
				if limit <= 0:
					frappe.throw(_("Discount is not allowed on bills."))
				if self.discount_amount > flt(self.total * limit / 100, 2) + 0.001:
					frappe.throw(_("Discount can be at most {0}% of the bill (Rs. {1}).").format(
						flt(limit, 2), flt(self.total * limit / 100, 2)), title=_("Discount too high"))
				if not self.discount_reason:
					frappe.throw(_("Choose the reason for the discount."))
			else:
				self.discount_value, self.discount_reason = 0, None
			left = self.discount_amount
			for n, d in enumerate(self.items, 1):
				share = left if n == len(self.items) else (
					flt(self.discount_amount * d.amount / self.total, 2) if self.total else 0)
				d.discount_amount = share
				left = flt(left - share, 2)
		for d in self.items:
			d.net_amount = flt(flt(d.amount) - flt(d.discount_amount), 2)
		self.grand_total = flt(self.total - flt(self.discount_amount), 2)

	def return_lines(self):
		"""Checks the return against the original bill and gives back that bill's lines (rate, discount, weight)."""
		if not self.return_against:
			frappe.throw(_("Choose the bill this return is against."))
		orig = frappe.db.get_value(
			"Franchise Sale", self.return_against,
			["franchise", "docstatus", "is_return", "payment_mode", "discount_reason"], as_dict=True
		)
		if not orig or orig.docstatus != 1 or orig.is_return:
			frappe.throw(_("{0} is not a submitted bill.").format(self.return_against))
		if orig.franchise != self.franchise:
			frappe.throw(_("Bill {0} belongs to another franchise.").format(self.return_against))
		self.payment_mode = orig.payment_mode
		self.discount_reason = orig.discount_reason

		# keyed by (item, rate): one item can be on the bill twice, at two MRPs
		sold = {
			(r.item_code, rate_key(r.rate)): r
			for r in frappe.get_all(
				"Franchise Sale Item", filters={"parent": self.return_against, "parenttype": "Franchise Sale"},
				fields=["item_code", "qty", "rate", "weight_kg", "discount_amount", "cost_rate"],
			)
		}
		already = {}
		for code, rate, qty in frappe.db.sql(
			"""select i.item_code, i.rate, sum(i.qty) from `tabFranchise Sale Item` i
			join `tabFranchise Sale` s on s.name = i.parent
			where s.return_against = %s and s.docstatus = 1 and s.is_return = 1 and s.name != %s
			group by i.item_code, i.rate""",
			(self.return_against, self.name or ""),
		):
			k = (code, rate_key(rate))
			already[k] = already.get(k, 0) + flt(qty)
		for d in self.items:
			# no rate given (desk, older app): the item's only line on the bill
			lines = [k for k in sold if k[0] == d.item_code]
			if not rate_key(d.rate) and len(lines) == 1:
				d.rate = lines[0][1]
			key = (d.item_code, rate_key(d.rate))
			o = sold.get(key)
			if not o:
				frappe.throw(_("Row {0}: {1} is not on bill {2}.").format(d.idx, d.item_code, self.return_against))
			if flt(o.weight_kg) and flt(d.weight_kg) > 0 and flt(o.qty):
				d.qty = flt(flt(d.weight_kg) * flt(o.qty) / flt(o.weight_kg), 6)
			left = flt(o.qty) - flt(already.get(key))
			if flt(d.qty) > left + 0.0001:
				frappe.throw(
					_("Row {0}: only {1} of {2} can still be returned.").format(d.idx, flt(left, 3), d.item_code)
				)
		return sold

	def before_submit(self):
		# checked before anything is written, so a refused bill leaves no trace
		if not self.is_return and not get_settings().allow_negative_stock:
			# per MRP: 3 old packs in hand cannot be billed as 5 old packs
			by_rate = get_rate_balances(self.franchise, items=list({d.item_code for d in self.items}))
			for d in self.items:
				have = flt(by_rate.get(d.item_code, {}).get(rate_key(d.rate)))
				if flt(d.qty) > have + 0.0001:
					frappe.throw(
						_("Not enough stock of {0} at MRP {1}: {2} {3} in hand, {4} billed.").format(
							frappe.bold(d.item_name), frappe.format(d.rate, {"fieldtype": "Currency"}), have, d.uom,
							flt(d.qty)
						),
						title=_("Not enough stock"),
					)

	def on_submit(self):
		sign = 1 if self.is_return else -1
		add_ledger_rows([
			{
				"franchise": self.franchise, "item_code": d.item_code, "item_name": d.item_name, "uom": d.uom,
				"posting_date": self.posting_date, "posting_time": self.posting_time, "qty": sign * flt(d.qty),
				"mrp": flt(d.rate), "entry_type": "Sale Return" if self.is_return else "Sale",
				"voucher_type": self.doctype, "voucher_no": self.name,
			}
			for d in self.items
		])

	def before_cancel(self):
		check_day_open(self.franchise, self.posting_date, need_previous_closed=False)
		if not self.is_return and frappe.db.exists(
			"Franchise Sale", {"return_against": self.name, "docstatus": 1, "is_return": 1}
		):
			frappe.throw(_("This bill has a return against it. Cancel the return first."))

	def on_cancel(self):
		remove_ledger_rows(self.doctype, self.name)


def on_doctype_update():
	frappe.db.add_index("Franchise Sale", ["franchise", "posting_date"])
