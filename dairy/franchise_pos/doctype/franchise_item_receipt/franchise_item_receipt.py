import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowtime, today

from dairy.franchise_pos.stock import (
	OWN_ITEM,
	add_ledger_rows,
	check_day_open,
	need_pos_franchise,
	qty_allowed,
	remove_ledger_rows,
)


class FranchiseItemReceipt(Document):
	"""The franchise's own items coming in from its own supplier: adds to its stock book."""

	def validate(self):
		need_pos_franchise(self.franchise)
		self.franchise_code = self.franchise
		self.posting_date = self.posting_date or today()
		if getdate(self.posting_date) > getdate(today()):
			frappe.throw(_("Stock cannot be received in the future."))
		check_day_open(self.franchise, self.posting_date, need_previous_closed=False)
		if not self.items:
			frappe.throw(_("Add at least one item."))
		codes = [d.item_code for d in self.items]
		if len(codes) != len(set(codes)):
			frappe.throw(_("The same item is entered twice. Keep one line per item."))
		info = {i.name: i for i in frappe.get_all(
			OWN_ITEM, filters={"name": ["in", codes]},
			fields=["name", "item_name", "uom", "franchise", "disabled", "auto_disabled", "mrp", "cost_rate"])}
		self.total_qty = 0
		for d in self.items:
			i = info.get(d.item_code)
			if not i or i.franchise != self.franchise:
				frappe.throw(_("Row {0}: {1} is not an item of this franchise.").format(d.idx, d.item_code))
			if i.disabled and not i.auto_disabled:  # stopped by the system for no use: new stock brings it back
				frappe.throw(_("Row {0}: {1} is disabled.").format(d.idx, i.item_name))
			if flt(d.qty) <= 0:
				frappe.throw(_("Row {0}: quantity must be more than zero.").format(d.idx))
			d.item_name, d.uom = i.item_name, i.uom
			# the MRP printed on this stock; empty = the item's MRP
			d.mrp = flt(d.mrp, 2) or flt(i.mrp, 2)
			if d.mrp < 0:
				frappe.throw(_("Row {0}: MRP cannot be negative.").format(d.idx))
			d.cost_rate = flt(d.cost_rate, 2) or flt(i.cost_rate, 2)
			if d.cost_rate < 0:
				frappe.throw(_("Row {0}: purchase rate cannot be negative.").format(d.idx))
			if not qty_allowed(d.uom, d.qty):
				frappe.throw(_("Row {0}: {1} is counted in whole {2}.").format(d.idx, d.item_name, d.uom))
			self.total_qty += flt(d.qty)

	def on_submit(self):
		# items the system stopped for no use are in use again
		codes = [d.item_code for d in self.items]
		frappe.db.set_value(OWN_ITEM, {"name": ["in", codes], "auto_disabled": 1}, {"disabled": 0, "auto_disabled": 0})
		for d in self.items:  # the latest purchase rate is the item's: bills made from now on use it for profit
			if flt(d.cost_rate):
				frappe.db.set_value(OWN_ITEM, d.item_code, "cost_rate", flt(d.cost_rate, 2))
		# stock at a new MRP: that becomes the item's MRP for new bills; the older stock keeps its own MRP
		for d in self.items:
			if flt(d.mrp) and flt(d.mrp, 2) != flt(frappe.db.get_value(OWN_ITEM, d.item_code, "mrp"), 2):
				frappe.db.set_value(OWN_ITEM, d.item_code, "mrp", flt(d.mrp, 2))
		add_ledger_rows([{
			"franchise": self.franchise, "item_code": d.item_code, "item_name": d.item_name, "uom": d.uom,
			"posting_date": self.posting_date, "posting_time": nowtime(), "qty": flt(d.qty), "mrp": flt(d.mrp),
			"entry_type": "Received from Supplier", "voucher_type": self.doctype, "voucher_no": self.name,
			"remarks": self.supplier_name,
		} for d in self.items])

	def before_cancel(self):
		check_day_open(self.franchise, self.posting_date, need_previous_closed=False)

	def on_cancel(self):
		remove_ledger_rows(self.doctype, self.name)
