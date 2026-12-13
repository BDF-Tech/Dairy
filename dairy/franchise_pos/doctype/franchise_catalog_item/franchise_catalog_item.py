import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class FranchiseCatalogItem(Document):
	"""One entry of the common list of other items. Shops pick from it (Franchise Item.catalog_item) instead of
	typing their own name, so ten shops selling the same bread have one name, one group, one unit."""

	def validate(self):
		from dairy.franchise_pos.doctype.franchise_item.franchise_item import name_key

		self.item_name = " ".join((self.item_name or "").split())
		self.item_group = " ".join((self.item_group or "").split()) or None
		self.barcode = (self.barcode or "").strip() or None
		if flt(self.mrp) < 0:
			frappe.throw(_("MRP cannot be negative."))
		key = name_key(self.item_name)
		for o in frappe.get_all("Franchise Catalog Item", filters={"name": ["!=", self.name or ""]}, fields=["name", "item_name"]):
			if name_key(o.item_name) == key:
				frappe.throw(_("{0} is already in the list ({1}).").format(frappe.bold(o.item_name), o.name),
							 title=_("Already in the list"))

	def on_update(self):
		# the shops that picked it follow the list's name and group (their unit, MRP and stock stay theirs)
		if self.has_value_changed("item_name") or self.has_value_changed("item_group"):
			frappe.db.set_value("Franchise Item", {"catalog_item": self.name},
								{"item_name": self.item_name, "item_group": self.item_group})
