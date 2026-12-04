import re
from difflib import SequenceMatcher

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowtime, today

from dairy.franchise_pos.stock import (
	add_ledger_rows,
	get_balances,
	need_pos_franchise,
	qty_allowed,
	receipt_stock_date,
)

OWN_ITEM = "Franchise Item"
SIMILAR = 0.85  # how close two names must be (0-1) to count as "looks like the same item"


class FranchiseItem(Document):
	"""An item the franchise buys from its own supplier (bread, cold drinks...). The franchise sets its MRP
	itself; BDF checks it at reconciliation. Its stock and sales are kept apart from BDF items."""

	def validate(self):
		need_pos_franchise(self.franchise)
		self.franchise_code = self.franchise
		self.item_name = " ".join((self.item_name or "").split())
		if not self.item_name:
			frappe.throw(_("Enter the item name."))
		if flt(self.mrp) <= 0:
			frappe.throw(_("Enter the MRP."))
		self.barcode = (self.barcode or "").strip() or None
		if self.merged_into and not self.disabled:
			frappe.throw(_("This item was merged into {0}. Use that item.").format(self.merged_into))

		# the same name, ignoring capitals, spaces, symbols and word order (KISSAN-BREAD-10 = Bread Kissan 10)
		other = same_item(self.franchise, self.item_name, self.name)
		if other:
			frappe.throw(_("{0} is already in your items ({1}).").format(frappe.bold(other.item_name), other.name),
						title=_("Item already there"))
		if self.is_new() and flt(self.opening_qty):
			# opening stock puts stock in the shop's book without a bill or receipt: same people as a recount
			_check_merge_access(_("Only staff who can make a Franchise Reconciliation can enter opening stock."))
			if flt(self.opening_qty) < 0:
				frappe.throw(_("Opening stock cannot be less than zero."))
			if not qty_allowed(self.uom, self.opening_qty):
				frappe.throw(_("{0} is counted in whole {1}.").format(self.item_name, self.uom))
		if self.barcode and frappe.db.get_value(
			OWN_ITEM, {"franchise": self.franchise, "barcode": self.barcode, "name": ["!=", self.name or ""]}
		):
			frappe.throw(_("Another item already has barcode {0}.").format(self.barcode))


	def after_insert(self):
		qty = flt(self.opening_qty, 3)
		if qty:
			# a recount row on the first open day: folded into that day's opening, so the Day Close stays right
			add_ledger_rows([{
				"franchise": self.franchise, "item_code": self.name, "item_name": self.item_name, "uom": self.uom,
				"posting_date": receipt_stock_date(self.franchise, today()), "posting_time": nowtime(), "qty": qty,
				"entry_type": "Stock Reconciliation", "voucher_type": OWN_ITEM, "voucher_no": self.name,
				"remarks": _("Opening stock"),
			}])


# ---------------------------------------------------------------- name matching

def _words(name):
	"""Words and numbers apart: "Coke-250ml" -> coke, 250, ml."""
	return re.findall(r"[a-z]+|[0-9]+", (name or "").lower())


def name_key(name):
	"""Capitals, spaces, symbols and word order left out: "KISSAN-BREAD-10" -> "10 bread kissan"."""
	return " ".join(sorted(_words(name)))


def is_similar(a, b):
	"""Looks like the same item: the same numbers (Bread 10 is not Bread 20) and the words nearly the same,
	in any order, with small spelling slips allowed (Kissan / Kisshan)."""
	wa, wb = _words(a), _words(b)
	if sorted(w for w in wa if w.isdigit()) != sorted(w for w in wb if w.isdigit()):
		return False
	ta = " ".join(sorted(w for w in wa if not w.isdigit()))
	tb = " ".join(sorted(w for w in wb if not w.isdigit()))
	if not ta or not tb:
		return ta == tb
	return ta == tb or SequenceMatcher(None, ta, tb).ratio() >= SIMILAR


def _other_items(franchise, exclude=None):
	return frappe.get_all(OWN_ITEM, filters={"franchise": franchise, "name": ["!=", exclude or ""]},
						  fields=["name", "item_name", "uom", "mrp", "disabled", "merged_into"])


def same_item(franchise, item_name, exclude=None):
	"""An item of the franchise with the same name (capitals, symbols, word order left out), if any."""
	key = name_key(item_name)
	return next((o for o in _other_items(franchise, exclude) if not o.merged_into and name_key(o.item_name) == key), None)


def similar_items(franchise, item_name, exclude=None):
	"""Items of the same franchise (in use, not merged) that look like `item_name`."""
	return [o for o in _other_items(franchise, exclude)
			if not o.disabled and not o.merged_into and is_similar(item_name, o.item_name)]


def similar_groups(franchise=None):
	"""Groups of 2+ items of one franchise that look alike: what BDF should check and merge."""
	filters = {"disabled": 0, "merged_into": ["is", "not set"]}
	if franchise:
		filters["franchise"] = franchise
	rows = frappe.get_list(OWN_ITEM, filters=filters, fields=["name", "item_name", "franchise", "franchise_name", "uom",
															 "mrp"], order_by="franchise, item_name", limit_page_length=0)
	by_shop, groups = {}, []
	for r in rows:
		by_shop.setdefault(r.franchise, []).append(r)
	for shop_rows in by_shop.values():
		seen = set()
		for i, a in enumerate(shop_rows):
			if a.name in seen:
				continue
			group = [a] + [b for b in shop_rows[i + 1:] if b.name not in seen and is_similar(a.item_name, b.item_name)]
			if len(group) > 1:
				seen.update(g.name for g in group)
				groups.append(group)
	if groups:
		balances = {}
		for shop in {g[0].franchise for g in groups}:
			balances.update(get_balances(shop, items=[x.name for g in groups for x in g if x.franchise == shop]))
		for g in groups:
			for x in g:
				x.balance = flt(balances.get(x.name), 3)
	return groups


# ---------------------------------------------------------------- merge (desk, BDF staff)

def _check_merge_access(message=None):
	# merging / opening stock change a shop's stock outside its own billing, like a recount:
	# same people as Franchise Reconciliation
	if not frappe.has_permission("Franchise Reconciliation", "create"):
		frappe.throw(message or _("Only staff who can make a Franchise Reconciliation can merge items."),
					 frappe.PermissionError)


@frappe.whitelist()
def find_similar(franchise=None):
	"""Desk: groups of look-alike items to merge."""
	_check_merge_access()
	return [[dict(x) for x in g] for g in similar_groups(franchise)]


@frappe.whitelist()
def merge_items(source, target):
	"""Merge a duplicate (source) into the item to keep (target), same franchise.
	The stock in hand moves over on the first open day (a recount row on each, so the Day Close stays right),
	the duplicate is stopped and marked "merged into". Old bills keep their own lines as they were."""
	_check_merge_access()
	if source == target:
		frappe.throw(_("Choose two different items."))
	src, tgt = frappe.get_doc(OWN_ITEM, source), frappe.get_doc(OWN_ITEM, target)
	src.check_permission("write")
	tgt.check_permission("write")
	if src.franchise != tgt.franchise:
		frappe.throw(_("Both items must belong to the same franchise."))
	if tgt.disabled or tgt.merged_into:
		frappe.throw(_("{0} is stopped or merged. Keep an item that is in use.").format(tgt.item_name))
	if src.merged_into:
		frappe.throw(_("{0} is already merged into {1}.").format(src.item_name, src.merged_into))
	if src.uom != tgt.uom:
		frappe.throw(_("{0} is counted in {1} and {2} in {3}. Only items with the same unit can be merged.").format(
			src.item_name, src.uom, tgt.item_name, tgt.uom))

	qty = flt(get_balances(src.franchise, items=[src.name]).get(src.name), 3)
	if qty:
		day = receipt_stock_date(src.franchise, today())  # never a closed day
		note = _("Merged {0} ({1}) into {2} ({3})").format(src.item_name, src.name, tgt.item_name, tgt.name)
		base = {"franchise": src.franchise, "uom": tgt.uom, "posting_date": day, "posting_time": nowtime(),
				"entry_type": "Stock Reconciliation", "voucher_type": OWN_ITEM, "voucher_no": tgt.name, "remarks": note}
		add_ledger_rows([
			dict(base, item_code=src.name, item_name=src.item_name, qty=-qty),
			dict(base, item_code=tgt.name, item_name=tgt.item_name, qty=qty),
		])
	barcode = src.barcode if src.barcode and not tgt.barcode else None  # the kept item takes over the barcode
	src.db_set({"disabled": 1, "merged_into": tgt.name, "barcode": None if barcode else src.barcode})
	if barcode:
		tgt.barcode = barcode
		tgt.save()
	src.add_comment("Info", _("Merged into {0}; {1} {2} moved.").format(tgt.name, qty, tgt.uom))
	tgt.add_comment("Info", _("{0} ({1}) merged into this item; {2} {3} moved.").format(src.item_name, src.name, qty, tgt.uom))
	return {"moved_qty": qty, "target": tgt.name}
