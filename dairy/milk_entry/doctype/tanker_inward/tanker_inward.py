import frappe
from frappe.model.document import Document
from frappe.utils import flt
from frappe.utils.background_jobs import is_job_enqueued

# All quantities are calculated in KG. Litre fields are display only: litre = kg / KG_PER_LITRE
KG_PER_LITRE = 1.03
BULK_MILK_SUPPLIER_GROUP = "Bulk Milk Purchase"
KG_TO_LITRE_FACTOR = 0.9709
BULK_MANDATORY_FIELDS = (
	"rate", "bill_qty_in_kg", "bill_fat", "bill_snf", "received_qty_in_kg", "received_fat", "received_snf",
)


def kg_to_litre(kg):
	return flt(kg) / KG_PER_LITRE


def get_milk_conversion_factor(item_code, uom):
	"""Stock UOM per Kg / Litre of a milk item. Skim Milk has no Kg in its UOM table, so it is worked out here."""
	stock_uom = frappe.get_cached_value("Item", item_code, "stock_uom")
	if stock_uom not in ("Kg", "Litre"):
		frappe.throw(f"Item {item_code} is stocked in {stock_uom}. A Bulk Inward needs an Item stocked in Kg or Litre")
	if uom == stock_uom:
		return 1
	return KG_TO_LITRE_FACTOR if uom == "Kg" else KG_PER_LITRE


def unlink_purchase_invoice(doc, method=None):
	"""Purchase Invoice on_trash: the Tanker Inward that made it must not block the delete."""
	for name in frappe.get_all("Tanker Inward", {"purchase_invoice": doc.name}, pluck="name"):
		frappe.db.set_value("Tanker Inward", name, "purchase_invoice", None, update_modified=False)


def get_milk_rate(dcs, milk_type, date, bmc=None):
	"""FAT and SNF rate per KG for valuing milk at a DCS on a date.
	The DCS's latest submitted simplified Milk Rate, else (for a CP) the rate of the BMC it delivers to,
	else the defaults in Farmer Incentive Settings. Returns (fat_rate, snf_rate, source)."""
	rate = _get_simplified_rate(dcs, milk_type, date)
	if rate:
		return flt(rate.fat_rate_in_kg), flt(rate.snf_rate_in_kg), rate.name

	rate = _get_simplified_rate(bmc, milk_type, date) if bmc else None
	if rate:
		return flt(rate.fat_rate_in_kg), flt(rate.snf_rate_in_kg), f"{rate.name} (BMC rate)"

	settings = frappe.get_cached_doc("Farmer Incentive Settings")
	fat_rate = flt(settings.get("default_fat_rate_per_kg"))
	snf_rate = flt(settings.get("default_snf_rate_per_kg"))
	if fat_rate or snf_rate:
		return fat_rate, snf_rate, "Default (Farmer Incentive Settings)"
	return 0, 0, "No rate"


def _get_simplified_rate(warehouse, milk_type, date):
	rate = frappe.db.sql(
		"""
		SELECT mr.name, mr.fat_rate_in_kg, mr.snf_rate_in_kg
		FROM `tabMilk Rate` mr
		INNER JOIN `tabWarehouse Child` wc ON wc.parent = mr.name AND wc.parenttype = 'Milk Rate'
		WHERE mr.simplified_milk_rate = 1
			AND mr.docstatus = 1
			AND mr.milk_type = %s
			AND mr.effective_date <= %s
			AND wc.warehouse_id = %s
		ORDER BY mr.effective_date DESC, mr.creation DESC
		LIMIT 1
		""",
		(milk_type, date, warehouse),
		as_dict=True,
	)
	return rate[0] if rate else None


def get_cp_difference(tanker_inwards):
	"""Milk gained or lost between the CPs and the BMC: the differences of the CP Tanker Inwards, each counted once."""
	total = frappe._dict(kg=0, kg_fat=0, kg_snf=0, amount=0)
	tanker_inwards = tuple({name for name in tanker_inwards if name})
	if not tanker_inwards:
		return total
	quantity = frappe.db.sql(
		"""
		SELECT SUM(qty_in_kg) AS kg, SUM(kg_fat) AS kg_fat, SUM(kg_snf) AS kg_snf
		FROM `tabDifference of DCS and Tanker Milk Received`
		WHERE parent IN %s AND parenttype = 'Tanker Inward'
			AND parentfield = 'difference_of_dcs_and_tanker_milk_received'
		""",
		(tanker_inwards,),
		as_dict=True,
	)[0]
	total.update({key: flt(value) for key, value in quantity.items()})
	total.amount = flt(
		frappe.db.sql("SELECT SUM(difference_amount) FROM `tabTanker Inward` WHERE name IN %s", (tanker_inwards,))[0][0]
	)
	return total


def get_loss_tolerance():
	return flt(frappe.get_cached_doc("Farmer Incentive Settings").get("tanker_loss_tolerance"))


def get_paid_amount(dcs, date, shift, milk_type):
	"""Amount paid to farmers (Milk Entry Total) for one DCS, date and shift."""
	return flt(
		frappe.db.sql(
			"""
			SELECT SUM(total) FROM `tabMilk Entry`
			WHERE dcs_id = %s AND date = %s AND shift = %s AND milk_type = %s AND docstatus = 1
			""",
			(dcs, date, shift, milk_type),
		)[0][0]
	)


def get_cp_inward_value(tanker_inward):
	"""Received amount and received KG of a submitted CP Tanker Inward, for valuing its milk at the BMC."""
	cp = frappe.db.get_value("Tanker Inward", tanker_inward, ["received_amount"], as_dict=True)
	if not cp:
		return 0, 0
	received_kg = flt(
		frappe.db.sql(
			"""
			SELECT SUM(qty_in_kg) FROM `tabMilk Received From Tanker`
			WHERE parent = %s AND parenttype = 'Tanker Inward' AND parentfield = 'milk_received_from_tanker'
			""",
			tanker_inward,
		)[0][0]
	)
	return flt(cp.received_amount), received_kg


class TankerInward(Document):
	def is_bulk_inward(self):
		return self.inward_type == "Bulk Inward"

	def before_submit(self):
		if self.is_bulk_inward():
			self.submit_bulk_inward()
			return

		diff_qty = sum(flt(diff.qty_in_kg) for diff in self.difference_of_dcs_and_tanker_milk_received)

		if flt(self.si_qty_in_kg) > 0 and not self.sales_item:
			frappe.throw("Sales Item is Mandatory")

		if diff_qty > 0 and not self.excess_warehouse:
			frappe.throw("Difference is Posotive. So Excess Warehouse Is Mandatory")
		if diff_qty < 0 and not self.loss_warehouse:
			frappe.throw("Difference is Negative. So Loss Warehouse Is Mandatory")

		self.material_transfer_from_dcs_to_tanker()

		if flt(self.si_qty_in_kg) > 0:
			self.material_transfer_from_tanker_to_sales()
		if flt(self.sr_qty_in_kg) > 0:
			self.material_transfer_from_sales_to_tanker()

		self.material_transfer_from_tanker_to_plant(round(diff_qty, 3))
		if diff_qty > 0:
			self.material_receipt_to_excess(round(diff_qty, 3))
		if diff_qty < 0:
			self.material_transfer_from_tanker_to_loss(round(abs(diff_qty), 3))

	def submit_bulk_inward(self):
		# Bulk milk bought from a supplier: the received milk of every item goes straight into its
		# warehouse, and one draft Purchase Invoice with all the items is made for accounts to submit
		self.create_stock_entry(
			stock_entry_type="Material Receipt",
			items=[{
				"item_code": row.item_code,
				"qty": flt(row.received_qty_in_kg, 3),
				"uom": "Kg",
				"conversion_factor": get_milk_conversion_factor(row.item_code, "Kg"),
				"t_warehouse": row.warehouse,
			} for row in self.bulk_inward_items],
			user_remark=self.vehicle_number
		)
		self.purchase_invoice = self.create_bulk_purchase_invoice()

	def create_bulk_purchase_invoice(self):
		pi = frappe.new_doc("Purchase Invoice")
		pi.supplier = self.supplier
		pi.company = frappe.get_cached_value("Cost Center", self.cost_center, "company")
		pi.cost_center = self.cost_center
		pi.set_posting_time = 1
		pi.posting_date = self.tanker_inward_date
		pi.bill_date = self.tanker_inward_date
		pi.due_date = self.tanker_inward_date
		pi.update_stock = 0
		pi.custom_tanker_inward = self.name
		remarks = [f"Bulk milk from Tanker Inward {self.name}"]
		for row in self.bulk_inward_items:
			per_litre = row.rate_per == "Litre"
			uom = "Litre" if per_litre else "Kg"
			pi.append("items", {
				"item_code": row.item_code,
				"qty": flt(row.received_qty_in_litre if per_litre else row.received_qty_in_kg, 3),
				"uom": uom,
				"conversion_factor": get_milk_conversion_factor(row.item_code, uom),
				"rate": flt(row.rate),
				"cost_center": self.cost_center,
			})
			remarks.append(
				f"{row.item_name or row.item_code}: "
				f"Bill {flt(row.bill_qty_in_kg, 3)} KG, FAT {flt(row.bill_fat, 2)} / SNF {flt(row.bill_snf, 2)}; "
				f"Received {flt(row.received_qty_in_kg, 3)} KG, FAT {flt(row.received_fat, 2)} / SNF {flt(row.received_snf, 2)}; "
				f"Difference {flt(row.diff_qty_in_kg, 3)} KG, Amount {flt(row.diff_amount, 2)}"
			)
		pi.remarks = "\n".join(remarks)
		pi.insert()
		return pi.name

	@frappe.whitelist()
	def make_bulk_purchase_invoice(self):
		"""Make the draft Purchase Invoice again after the old one was deleted."""
		self.check_permission("read")
		if self.docstatus != 1 or not self.is_bulk_inward() or not self.bulk_inward_items:
			frappe.throw("Purchase Invoice can be made only from a submitted Bulk Inward with items")
		existing = frappe.db.get_value(
			"Purchase Invoice", {"custom_tanker_inward": self.name, "docstatus": ["<", 2]}
		)
		if existing:
			frappe.throw(f"Purchase Invoice {existing} already exists for this Tanker Inward")
		self.db_set("purchase_invoice", self.create_bulk_purchase_invoice())
		return self.purchase_invoice

	def before_cancel(self):
		submitted = frappe.db.get_value("Purchase Invoice", {"custom_tanker_inward": self.name, "docstatus": 1})
		if submitted:
			frappe.throw(f"Cancel Purchase Invoice {submitted} first, then cancel this Tanker Inward")

	def on_cancel(self):
		self.delete_draft_purchase_invoices()

	def on_trash(self):
		self.delete_draft_purchase_invoices()
		# Frappe blocks the delete even for cancelled linked documents, so take the link off those
		for doctype in ("Purchase Invoice", "Stock Entry"):
			for name in frappe.get_all(doctype, {"custom_tanker_inward": self.name, "docstatus": 2}, pluck="name"):
				frappe.db.set_value(doctype, name, "custom_tanker_inward", None, update_modified=False)

	def delete_draft_purchase_invoices(self):
		"""The draft Purchase Invoice was made by this document, so it goes with it."""
		for name in frappe.get_all("Purchase Invoice", {"custom_tanker_inward": self.name, "docstatus": 0}, pluck="name"):
			if not frappe.has_permission("Purchase Invoice", "delete", doc=name):
				frappe.msgprint(f"Draft Purchase Invoice {name} is not deleted, as you do not have the Delete permission")
				continue
			# unlink_purchase_invoice takes the link off this Tanker Inward
			frappe.delete_doc("Purchase Invoice", name)
			if self.purchase_invoice == name:
				self.purchase_invoice = None

	def validate_bulk_inward(self):
		if self.supplier and frappe.db.get_value("Supplier", self.supplier, "supplier_group") != BULK_MILK_SUPPLIER_GROUP:
			frappe.throw(f"Supplier {self.supplier} is not in Supplier Group {BULK_MILK_SUPPLIER_GROUP}")
		if not self.bulk_inward_items:
			frappe.throw("Add at least one Item for a Bulk Inward")

		for row in self.bulk_inward_items:
			row.warehouse = row.warehouse or self.plant_warehouse
			if not row.warehouse:
				frappe.throw(f"Row {row.idx}: set a Warehouse, or the Plant Warehouse")
			for fieldname in BULK_MANDATORY_FIELDS:
				if flt(row.get(fieldname)) <= 0:
					frappe.throw(f"Row {row.idx}: {row.meta.get_label(fieldname)} must be greater than 0")
			get_milk_conversion_factor(row.item_code, "Kg")

		# A Bulk Inward has no DCS / CP / tanker milk
		self.cp_collection = 0
		for table in (
			"milk_received_from_dcs",
			"milk_received_from_cp_tanker",
			"milk_received_from_tanker",
			"difference_of_dcs_and_tanker_milk_received",
		):
			self.set(table, [])

	def calculate_bulk_inward(self):
		for row in self.bulk_inward_items:
			for stage in ("bill", "received"):
				kg = flt(row.get(f"{stage}_qty_in_kg"), 3)
				litre = flt(kg_to_litre(kg), 3)
				row.set(f"{stage}_qty_in_kg", kg)
				row.set(f"{stage}_qty_in_litre", litre)
				row.set(f"{stage}_kg_fat", flt(kg * flt(row.get(f"{stage}_fat")) / 100, 3))
				row.set(f"{stage}_kg_snf", flt(kg * flt(row.get(f"{stage}_snf")) / 100, 3))
				row.set(f"{stage}_amount", flt((litre if row.rate_per == "Litre" else kg) * flt(row.rate), 2))
			for field in ("qty_in_kg", "qty_in_litre", "fat", "snf", "kg_fat", "kg_snf", "amount"):
				row.set(f"diff_{field}", flt(flt(row.get(f"received_{field}")) - flt(row.get(f"bill_{field}")), 3))

		def total(fieldname):
			return sum(flt(row.get(fieldname)) for row in self.bulk_inward_items)

		self.bulk_qty_in_kg = total("received_qty_in_kg")
		self.bulk_qty_in_litre = total("received_qty_in_litre")
		self.bulk_kg_fat = total("received_kg_fat")
		self.bulk_kg_snf = total("received_kg_snf")
		self.bulk_fat = self.bulk_kg_fat / self.bulk_qty_in_kg * 100
		self.bulk_snf = self.bulk_kg_snf / self.bulk_qty_in_kg * 100
		self.bulk_bill_qty_in_kg = total("bill_qty_in_kg")
		self.bulk_diff_qty_in_kg = total("diff_qty_in_kg")
		self.bulk_bill_amount = total("bill_amount")
		self.bulk_received_amount = total("received_amount")
		self.bulk_diff_amount = total("diff_amount")

	def material_receipt_to_tanker(self, qty):
		self.create_stock_entry(
			stock_entry_type="Material Receipt",
			items=[{
				"item_code": self.get_item(),
				"qty": qty,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"t_warehouse": self.tanker_warehouse
			}],
			user_remark = self.vehicle_number
		)

	def material_receipt_to_excess(self, qty):
		self.create_stock_entry(
			stock_entry_type="Material Receipt",
			items=[{
				"item_code": self.get_item(),
				"qty": qty,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"t_warehouse": self.excess_warehouse
			}],
			user_remark = self.vehicle_number
		)

	@frappe.whitelist()
	def material_transfer_from_dcs_to_tanker(self):
		items = []
		item_code = self.get_item()

    # -------------------------
    # 1. DCS (keep as-is)
    # -------------------------
		for itm in self.get('milk_received_from_dcs'):
			items.append({
				"item_code": item_code,
				"qty": itm.qty_in_kg,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"s_warehouse": itm.dcs,
				"t_warehouse": self.tanker_warehouse
			})

    # -------------------------
    # 2. CP Tanker (AGGREGATED)
    # -------------------------
		total_cp_qty = sum(
        (itm.qty_in_kg or 0)
        for itm in self.get('milk_received_from_cp_tanker')
    )

		if total_cp_qty > 0:
			items.append({
				"item_code": item_code,
				"qty": total_cp_qty,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"s_warehouse": self.dcs,
				"t_warehouse": self.tanker_warehouse
			})

    # -------------------------
    # 3. Create Stock Entry
    # -------------------------
		if items:
			self.create_stock_entry(
            stock_entry_type="Material Transfer",
            items=items
        )
	@frappe.whitelist()
	def material_transfer_from_tanker_to_plant(self, diff_qty=0):
		item_code = self.get_item()

		total_tanker_qty = sum(
        (itm.qty_in_kg or 0)
        for itm in self.get('milk_received_from_tanker')
    )

    # 🔥 YOUR EXACT REQUIREMENT
		plant_qty = total_tanker_qty

		if diff_qty > 0:
			plant_qty -= diff_qty  # subtract only when excess

		if plant_qty <= 0:
			frappe.throw("Invalid tanker to plant quantity")

		self.create_stock_entry(
			stock_entry_type="Material Transfer",
			items=[{
				"item_code": item_code,
				"qty": plant_qty,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"s_warehouse": self.tanker_warehouse,
				"t_warehouse": self.plant_warehouse
			}]
		)

	@frappe.whitelist()
	def material_transfer_from_tanker_to_sales(self):
		liter_qty = round(self.si_qty_in_kg * 0.9709, 3)
		items = [
			{
				"item_code": self.get_item(),
				"qty": self.si_qty_in_kg,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"s_warehouse": self.tanker_warehouse,
			},
			{
				"item_code": self.sales_item,
				"qty": liter_qty,
				"uom": "Litre",
				"conversion_factor": 1,
				"t_warehouse": self.si_dcs
			}
		]
		self.create_stock_entry(stock_entry_type="Repack", items=items)

	@frappe.whitelist()
	def material_transfer_from_sales_to_tanker(self):
		liter_qty = round(self.sr_qty_in_kg * 0.9709, 3)
		items = [
			{
				"item_code": self.sales_item,
				"qty": liter_qty,
				"uom": "Litre",
				"conversion_factor": 1,
				"s_warehouse": self.si_dcs,
			},
			{
				"item_code": self.get_item(),
				"qty": self.sr_qty_in_kg,
				"uom": "Kg",
				"conversion_factor": 0.9709,
				"t_warehouse": self.tanker_warehouse
			}
		]
		self.create_stock_entry(stock_entry_type="Repack", items=items)

	@frappe.whitelist()
	def material_transfer_from_tanker_to_loss(self, qty):
		items = []
		items.append({
			"item_code": self.get_item(),
			"qty": qty,
			"uom": "Kg",
			"conversion_factor": 0.9709,
			"s_warehouse": self.tanker_warehouse,
			"t_warehouse": self.loss_warehouse
		})
		self.create_stock_entry(stock_entry_type="Material Transfer", items=items)

	@frappe.whitelist()
	def material_transfer_from_tanker_to_excess(self, qty):
		items = []
		items.append({
			"item_code": self.get_item(),
			"qty": qty,
			"uom": "Kg",
			"conversion_factor": 0.9709,
			"s_warehouse": self.tanker_warehouse,
			"t_warehouse": self.excess_warehouse
		})
		self.create_stock_entry(stock_entry_type="Material Transfer", items=items)

	def create_stock_entry(self, stock_entry_type, items, user_remark = None):
		# try:
		stock_entry = frappe.new_doc("Stock Entry")
		stock_entry.stock_entry_type = stock_entry_type

		for item in items:
			stock_entry.append("items", item)
		stock_entry.custom_tanker_inward = self.name
		if user_remark:
			stock_entry.custom_user_remark = user_remark
		stock_entry.save()
		stock_entry.submit()

	@frappe.whitelist()
	def get_material_receipt(self):
		return sum(flt(diff.qty_in_kg) for diff in self.difference_of_dcs_and_tanker_milk_received if flt(diff.qty_in_kg) > 0)

	def validate(self):
		if self.is_bulk_inward():
			self.validate_bulk_inward()
			return

		self.validate_own_collection_mandatory()
		self.validate_duplicate_shift()
		self.clear_cp_tanker_rows_for_cp_collection()
		self.validate_cp_tanker_inwards()

	def validate_own_collection_mandatory(self):
		# Mandatory only for Own Collection (mandatory_depends_on in the doctype is checked by the form only)
		missing = [
			self.meta.get_label(fieldname)
			for fieldname in (
				"milk_received_from_dcs",
				"tanker_warehouse",
				"excess_warehouse",
				"loss_warehouse",
				"si_dcs",
				"sales_item",
			)
			if not self.get(fieldname)
		]
		if missing:
			frappe.throw("Mandatory fields required: " + ", ".join(missing), frappe.MandatoryError)

	def validate_duplicate_shift(self):
		"""The milk of one DCS, date and shift can be in one Tanker Inward only (draft or submitted)."""
		shifts = {(str(row.date), row.shift) for row in self.milk_received_from_dcs if row.date and row.shift}
		if not (self.dcs and shifts):
			return

		dates = [date for date, _shift in shifts]
		others = frappe.db.sql(
			"""
			SELECT ti.name, ti.docstatus, ti.owner, row.date, row.shift
			FROM `tabTanker Inward` ti
			INNER JOIN `tabMilk Received From DCS` row
				ON row.parent = ti.name AND row.parenttype = 'Tanker Inward'
				AND row.parentfield = 'milk_received_from_dcs'
			WHERE ti.docstatus < 2
				AND ti.name != %(name)s
				AND ti.dcs = %(dcs)s
				AND ti.milk_type = %(milk_type)s
				AND row.date BETWEEN %(from_date)s AND %(to_date)s
			ORDER BY row.date, row.shift DESC, ti.name
			""",
			{
				"name": self.name or "",
				"dcs": self.dcs,
				"milk_type": self.milk_type,
				"from_date": min(dates),
				"to_date": max(dates),
			},
			as_dict=True,
		)
		duplicates = [
			f"{frappe.utils.formatdate(d.date)} {d.shift}: "
			f"{frappe.utils.get_link_to_form('Tanker Inward', d.name)} "
			f"({'Submitted' if d.docstatus else 'Draft'}, by {d.owner})"
			for d in others
			if (str(d.date), d.shift) in shifts
		]
		if duplicates:
			frappe.throw(
				f"{self.milk_type} milk of {self.dcs} is already entered for:<br>" + "<br>".join(duplicates),
				title="Duplicate Tanker Inward",
			)

	def clear_cp_tanker_rows_for_cp_collection(self):
		# A CP collection inward itself never receives milk from other CP tankers
		if self.dcs and frappe.get_cached_value("Warehouse", self.dcs, "custom_cp_warehouse"):
			self.cp_collection = 1
			self.milk_received_from_cp_tanker = []

	def validate_cp_tanker_inwards(self):
		all_ids = [row.tanker_id for row in self.milk_received_from_cp_tanker if row.tanker_id]
		tanker_ids = set(all_ids)
		if not tanker_ids:
			return

		repeated = sorted({tanker_id for tanker_id in tanker_ids if all_ids.count(tanker_id) > 1})
		if repeated:
			frappe.throw(f"CP Tanker Inward added more than once: {', '.join(repeated)}")

		if self.name in tanker_ids:
			frappe.throw(f"Tanker Inward {self.name} can not be added as its own CP Tanker Inward.")

		already_used = frappe.get_all(
			"Other Inward",
			filters={
				"parenttype": "Tanker Inward",
				"parentfield": "milk_received_from_cp_tanker",
				"tanker_id": ["in", list(tanker_ids)],
				"parent": ["!=", self.name],
				"docstatus": 1,
			},
			fields=["tanker_id", "parent"],
		)
		if already_used:
			used = ", ".join(sorted({f"{d.tanker_id} (in {d.parent})" for d in already_used}))
			frappe.throw(f"CP Tanker Inward already used in another submitted Tanker Inward: {used}")

	def before_save(self):
		if self.is_bulk_inward():
			self.calculate_bulk_inward()
			return

		if flt(self.si_qty_in_kg) < flt(self.sr_qty_in_kg):
			frappe.throw(f"Return Qty Can Not Greater Than Sales Qty.")

		self.set_litre_from_kg()
		self.calculate_cp_totals()
		self.calculate_dcs_and_cp_totals()
		self.set_difference_row()
		self.calculate_amounts()

	def calculate_amounts(self):
		"""Value every stage in money.
		Collected = actual paid to farmers (Milk Entry Total); CP tanker = the CP inward's received value;
		depot sale/return and the difference = KG FAT x FAT rate + KG SNF x SNF rate."""
		for row in self.milk_received_from_dcs:
			row.amount = get_paid_amount(row.dcs, row.date, row.shift, self.milk_type)

		for row in self.milk_received_from_cp_tanker:
			cp_amount, cp_kg = get_cp_inward_value(row.tanker_id) if row.tanker_id else (0, 0)
			row.amount = cp_amount * flt(row.qty_in_kg) / cp_kg if cp_kg else 0

		rate_date = self.tanker_inward_date or self.to_date or frappe.utils.today()
		self.fat_rate, self.snf_rate, self.rate_source = get_milk_rate(
			self.dcs, self.milk_type, rate_date, bmc=self.plant_warehouse if self.cp_collection else None
		)

		def value(kg_fat, kg_snf):
			return flt(kg_fat) * flt(self.fat_rate) + flt(kg_snf) * flt(self.snf_rate)

		self.collected_amount = sum(flt(row.amount) for row in self.milk_received_from_dcs)
		self.cp_amount = sum(flt(row.amount) for row in self.milk_received_from_cp_tanker)
		self.depot_sale_amount = value(self.si_kg_fat, self.si_kg_snf)
		self.depot_return_amount = value(self.sr_kg_fat, self.sr_kg_snf)
		self.expected_amount = (
			flt(self.collected_amount) + flt(self.cp_amount)
			- flt(self.depot_sale_amount) + flt(self.depot_return_amount)
		)

		diff_kg_fat = sum(flt(row.kg_fat) for row in self.difference_of_dcs_and_tanker_milk_received)
		diff_kg_snf = sum(flt(row.kg_snf) for row in self.difference_of_dcs_and_tanker_milk_received)
		self.diff_fat_amount = diff_kg_fat * flt(self.fat_rate)
		self.diff_snf_amount = diff_kg_snf * flt(self.snf_rate)
		self.difference_amount = flt(self.diff_fat_amount) + flt(self.diff_snf_amount)
		self.received_amount = flt(self.expected_amount) + flt(self.difference_amount)

		# Loss before the milk reached this BMC, from the CP Tanker Inwards picked here
		cp_diff = get_cp_difference([row.tanker_id for row in self.milk_received_from_cp_tanker])
		self.cp_diff_kg = cp_diff.kg
		self.cp_diff_kg_fat = cp_diff.kg_fat
		self.cp_diff_kg_snf = cp_diff.kg_snf
		self.cp_diff_amount = cp_diff.amount
		self.total_difference_amount = flt(self.cp_diff_amount) + flt(self.difference_amount)

		# Tolerance is on KG FAT: loss beyond tolerance % of the expected KG FAT
		expected_kg_fat = flt(self.kg_fat) - flt(self.si_kg_fat) + flt(self.sr_kg_fat)
		self.loss_tolerance = get_loss_tolerance()
		self.loss_above_tolerance = int(
			diff_kg_fat < 0
			and expected_kg_fat > 0
			and abs(diff_kg_fat) > expected_kg_fat * flt(self.loss_tolerance) / 100
		)

	def set_litre_from_kg(self):
		for table, litre_field in (
			("milk_received_from_dcs", "qty_in_liter"),
			("milk_received_from_tanker", "qty_in_liter"),
			("milk_received_from_cp_tanker", "qty_in_litre"),
		):
			for row in self.get(table):
				row.set(litre_field, kg_to_litre(row.qty_in_kg))

		self.si_qty_in_liter = kg_to_litre(self.si_qty_in_kg)
		self.sr_qty_in_liter = kg_to_litre(self.sr_qty_in_kg)

	def calculate_cp_totals(self):
		rows = self.milk_received_from_cp_tanker
		self.total_qty_in_kg1 = sum(flt(row.qty_in_kg) for row in rows)
		self.total_qty_in_litre1 = kg_to_litre(self.total_qty_in_kg1)
		self.kg_fat1 = sum(flt(row.kg_fat) for row in rows)
		self.kg_snf1 = sum(flt(row.kg_snf) for row in rows)
		self.fat1 = (self.kg_fat1 / self.total_qty_in_kg1) * 100 if self.total_qty_in_kg1 else 0
		self.snf1 = (self.kg_snf1 / self.total_qty_in_kg1) * 100 if self.total_qty_in_kg1 else 0

	def set_difference_row(self):
		# Tanker received minus (DCS + CP collection - depot sales + sales return), all in KG
		expected_kg = flt(self.total_qty_in_kg) - flt(self.si_qty_in_kg) + flt(self.sr_qty_in_kg)
		expected_kg_fat = flt(self.kg_fat) - flt(self.si_kg_fat) + flt(self.sr_kg_fat)
		expected_kg_snf = flt(self.kg_snf) - flt(self.si_kg_snf) + flt(self.sr_kg_snf)
		# FAT/SNF % of the expected milk comes from its KG FAT/SNF; percentages can not be added or subtracted
		expected_fat = (expected_kg_fat / expected_kg) * 100 if expected_kg else 0
		expected_snf = (expected_kg_snf / expected_kg) * 100 if expected_kg else 0

		tanker_rows = self.milk_received_from_tanker
		tanker_kg = sum(flt(m.qty_in_kg) for m in tanker_rows)
		if tanker_kg:
			tanker_fat = sum(flt(m.fat) * flt(m.qty_in_kg) for m in tanker_rows) / tanker_kg
			tanker_snf = sum(flt(m.snf) * flt(m.qty_in_kg) for m in tanker_rows) / tanker_kg
		else:
			tanker_fat = tanker_snf = 0

		qty_kg = tanker_kg - expected_kg

		self.difference_of_dcs_and_tanker_milk_received.clear()
		diff_row = self.append("difference_of_dcs_and_tanker_milk_received", {})
		diff_row.dcs = self.dcs
		diff_row.qty_in_kg = qty_kg
		diff_row.qty_in_liter = kg_to_litre(qty_kg)
		diff_row.fat = tanker_fat - expected_fat
		diff_row.snf = tanker_snf - expected_snf
		diff_row.kg_fat = sum(flt(m.kg_fat) for m in tanker_rows) - expected_kg_fat
		diff_row.kg_snf = sum(flt(m.kg_snf) for m in tanker_rows) - expected_kg_snf

	def calculate_dcs_and_cp_totals(self):
		dcs_kg = sum(flt(row.qty_in_kg) for row in self.milk_received_from_dcs)
		dcs_kg_fat = sum(flt(row.kg_fat) for row in self.milk_received_from_dcs)
		dcs_kg_snf = sum(flt(row.kg_snf) for row in self.milk_received_from_dcs)

		final_kg = dcs_kg + flt(self.total_qty_in_kg1)
		final_kg_fat = dcs_kg_fat + flt(self.kg_fat1)
		final_kg_snf = dcs_kg_snf + flt(self.kg_snf1)

		self.total_qty_in_kg = final_kg
		self.total_qty_in_liter = kg_to_litre(final_kg)
		self.kg_fat = final_kg_fat
		self.kg_snf = final_kg_snf
		self.fat = (final_kg_fat / final_kg) * 100 if final_kg else 0
		self.snf = (final_kg_snf / final_kg) * 100 if final_kg else 0

	@frappe.whitelist()
	def get_milk_entry_data(self):
		date_range_query = """
			WITH RECURSIVE DateRange AS (
				SELECT %s AS date  -- Start date
				UNION ALL
				SELECT DATE_ADD(date, INTERVAL 1 DAY)
				FROM DateRange
				WHERE date < %s     -- End date
			)
			SELECT date FROM DateRange;
		"""
		date_params = (self.from_date, self.to_date)
		all_dates = frappe.db.sql(date_range_query, date_params, as_dict=True)
		date_shift_list = []
		n = len(all_dates)

		def shift_exists(date_shift_list, date, shift):
			return any(entry['date'] == date and entry['shift'] == shift for entry in date_shift_list)

		for row in range(n):
			current_date = all_dates[row]['date']
			if self.from_date == self.to_date and self.from_shift == "Morning" and self.to_shift == "Morning":
				if not shift_exists(date_shift_list, current_date, "Morning"):
					date_shift_list.append({"date": current_date, "shift": "Morning"})
				break 

			if row == 0:
				if self.from_shift == "Morning":
					if not shift_exists(date_shift_list, current_date, "Morning"):
						date_shift_list.append({"date": current_date, "shift": "Morning"})
					if not shift_exists(date_shift_list, current_date, "Evening"):
						date_shift_list.append({"date": current_date, "shift": "Evening"})
				elif self.from_shift == "Evening":
					if not shift_exists(date_shift_list, current_date, "Evening"):
						date_shift_list.append({"date": current_date, "shift": "Evening"})

			elif row == n - 1:
				if self.to_shift == "Morning":
					if not shift_exists(date_shift_list, current_date, "Morning"):
						date_shift_list.append({"date": current_date, "shift": "Morning"})
				elif self.to_shift == "Evening":
					if not shift_exists(date_shift_list, current_date, "Morning"):
						date_shift_list.append({"date": current_date, "shift": "Morning"})
					if not shift_exists(date_shift_list, current_date, "Evening"):
						date_shift_list.append({"date": current_date, "shift": "Evening"})

			else:
				if not shift_exists(date_shift_list, current_date, "Morning"):
					date_shift_list.append({"date": current_date, "shift": "Morning"})
				if not shift_exists(date_shift_list, current_date, "Evening"):
					date_shift_list.append({"date": current_date, "shift": "Evening"})


		dcs_data = {}

		for param in date_shift_list:
			milk_entry_sql_query = """
				SELECT 
					dcs_id as dcs,
					date as date,
					shift as shift,
					SUM(volume) / 1.03 as ack_liter,
					SUM(volume) as ack_kg,
					((SUM(fat_kg) / SUM(volume)) * 100) as ack_fat,
					((SUM(snf_kg) / SUM(volume)) * 100) as ack_snf,
					SUM(fat_kg) as ack_kg_fat,
					SUM(snf_kg) as ack_kg_snf,
					SUM(total) as paid_amount
				FROM 
					`tabMilk Entry`
				WHERE 
					date = %s 
					AND shift = %s
					AND dcs_id = %s
					AND docstatus = 1
					AND milk_type = %s
				GROUP BY 
					date, shift, dcs_id
			"""
			milk_data = frappe.db.sql(milk_entry_sql_query, (param['date'], param['shift'], self.dcs, self.milk_type), as_dict=True)

			for data in milk_data:
				key = (data['dcs'], data['date'], data['shift'])  
				if key not in dcs_data:
					dcs_data[key] = {
						'total_liter': data['ack_liter'],
						'total_kg': data['ack_kg'],
						'total_fat': data['ack_fat'],
						'total_snf': data['ack_snf'],
						'total_kg_fat': data['ack_kg_fat'],
						'total_kg_snf': data['ack_kg_snf'],
						'paid_amount': flt(data['paid_amount']),
						'count': 1,
						'date': data['date'],
						'shift': data['shift'],
						'dcs': data['dcs']
					}
				else:
					dcs_data[key]['total_liter'] += data['ack_liter']
					dcs_data[key]['total_kg'] += data['ack_kg']
					dcs_data[key]['total_fat'] += data['ack_fat']
					dcs_data[key]['total_snf'] += data['ack_snf']
					dcs_data[key]['total_kg_fat'] += data['ack_kg_fat']
					dcs_data[key]['total_kg_snf'] += data['ack_kg_snf']
					dcs_data[key]['paid_amount'] += flt(data['paid_amount'])
					dcs_data[key]['count'] += 1
					
		total_qty_in_liter, total_qty_in_kg, fat, snf, kg_fat, kg_snf = 0, 0, 0, 0, 0, 0
		self.milk_received_from_dcs.clear()
		for key, values in dcs_data.items():
			count = values['count']
			total_qty_in_liter += values['total_liter']
			total_qty_in_kg += values['total_kg']
			fat += values['total_fat'] / count
			snf += values['total_snf'] / count
			# kg_fat += values['total_kg_fat']
			# kg_snf += values['total_kg_snf']
			self.append('milk_received_from_dcs', {
				'date': values['date'],
				'shift': values['shift'],
				'dcs': values['dcs'],
				'qty_in_liter': values['total_liter'],
				'qty_in_kg': values['total_kg'],
				'fat': values['total_fat'] / count,
				'snf': values['total_snf'] / count,
				'kg_fat': values['total_kg_fat'],
				'kg_snf': values['total_kg_snf'],
				'amount': values['paid_amount'],
			})
		self.calculate_dcs_and_cp_totals()

	@frappe.whitelist()
	def get_weight(self):
		weight = None
		item = self.get_item()
		if item:
			weight = frappe.db.get_value("Item", {"name": item}, "weight_per_unit")
		
		return weight

	def get_item(self):
		item = None
		if self.milk_type == "Cow":
			item = frappe.db.get_single_value("Dairy Settings", "cow_pro")
		elif self.milk_type == "Buffalo":
			item = frappe.db.get_single_value("Dairy Settings", "buf_pro")
		elif self.milk_type == "Mix":
			item = frappe.db.get_single_value("Dairy Settings", "mix_pro")
		else:
			frappe.throw("Set Milk Type")
		return item

	@frappe.whitelist()
	def get_linked_stock_entries(self):
		stock_entries = frappe.get_all("Stock Entry",filters={"custom_tanker_inward": self.name, "docstatus": 1},fields=["name"], pluck='name')
		return len(stock_entries)

	@frappe.whitelist()
	def get_sales_summary(self):
		if self.si_qty_in_kg and self.sr_qty_in_kg:
			total_qty_in_liter = round(self.total_qty_in_liter, 3)
			total_qty_in_kg = round(self.total_qty_in_kg, 3)
			fat = round(self.fat, 3)
			snf = round(self.snf, 3)
			kg_fat = round(self.kg_fat, 3)
			kg_snf = round(self.kg_snf, 3)

			si_qty_in_liter = round(self.si_qty_in_liter, 3)
			si_qty_in_kg = round(self.si_qty_in_kg, 3)
			si_fat = round(self.si_fat, 3)
			si_snf = round(self.si_snf, 3)
			si_kg_fat = round(self.si_kg_fat, 3)
			si_kg_snf = round(self.si_kg_snf, 3)

			sr_qty_in_liter = round(self.sr_qty_in_liter, 3)
			sr_qty_in_kg = round(self.sr_qty_in_kg, 3)
			sr_fat = round(self.sr_fat, 3)
			sr_snf = round(self.sr_snf, 3)
			sr_kg_fat = round(self.sr_kg_fat, 3)
			sr_kg_snf = round(self.sr_kg_snf, 3)

			# Derived calculations with already rounded values
			total_sale_qty_ltr = round(si_qty_in_liter - sr_qty_in_liter, 3)
			total_sale_qty_kg = round(si_qty_in_kg - sr_qty_in_kg, 3)
			total_sale_fat = round(((si_kg_fat - sr_kg_fat) / total_sale_qty_kg) * 100, 3) if total_sale_qty_kg else 0
			total_sale_snf = round(((si_kg_snf - sr_kg_snf) / total_sale_qty_kg) * 100, 3) if total_sale_qty_kg else 0
			total_sale_kg_fat = round(si_kg_fat - sr_kg_fat, 3)
			total_sale_kg_snf = round(si_kg_snf - sr_kg_snf, 3)

			dcs_bal_qty_ltr = round(total_qty_in_liter - total_sale_qty_ltr, 3)
			dcs_bal_qty_kg = round(total_qty_in_kg - total_sale_qty_kg, 3)
			dcs_bal_kg_fat = round(kg_fat - total_sale_kg_fat, 3)
			dcs_bal_kg_snf = round(kg_snf - total_sale_kg_snf, 3)
			dcs_bal_fat = round((dcs_bal_kg_fat / dcs_bal_qty_kg) * 100, 3) if dcs_bal_qty_kg else 0
			dcs_bal_snf = round((dcs_bal_kg_snf / dcs_bal_qty_kg) * 100, 3) if dcs_bal_qty_kg else 0

			self.milk_sales_summary = f"""
				<table style="width:60%; border-collapse: collapse; text-align:center; font-size:13px; margin:-35px 0;">
					<thead>
						<tr style="background-color:#f9f9f9;">
							<th style="border:1px solid #ddd; padding:4px;">Description</th>
							<th style="border:1px solid #ddd; padding:4px;">Qty (Ltr)</th>
							<th style="border:1px solid #ddd; padding:4px;">Qty (Kg)</th>
							<th style="border:1px solid #ddd; padding:4px;">FAT</th>
							<th style="border:1px solid #ddd; padding:4px;">SNF</th>
							<th style="border:1px solid #ddd; padding:4px;">KG FAT</th>
							<th style="border:1px solid #ddd; padding:4px;">KG SNF</th>
						</tr>
					</thead>
					<tbody>
						<tr>
							<td style="border:1px solid #ddd; padding:4px;"><b>DCS COLLECTION MILK</b></td>
							<td style="border:1px solid #ddd; padding:4px;">{total_qty_in_liter}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_qty_in_kg}</td>
							<td style="border:1px solid #ddd; padding:4px;">{fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{snf}</td>
							<td style="border:1px solid #ddd; padding:4px;">{kg_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{kg_snf}</td>
						</tr>
						<tr>
							<td style="border:1px solid #ddd; padding:4px;"><b>GIVEN TO SALE WAREHOUSE</b></td>
							<td style="border:1px solid #ddd; padding:4px;">{si_qty_in_liter}</td>
							<td style="border:1px solid #ddd; padding:4px;">{si_qty_in_kg}</td>
							<td style="border:1px solid #ddd; padding:4px;">{si_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{si_snf}</td>
							<td style="border:1px solid #ddd; padding:4px;">{si_kg_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{si_kg_snf}</td>
						</tr>
						<tr>
							<td style="border:1px solid #ddd; padding:4px;"><b>RETURN MILK IN SALE BALANCE</b></td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_qty_in_liter}</td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_qty_in_kg}</td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_snf}</td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_kg_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{sr_kg_snf}</td>
						</tr>
						<tr>
							<td style="border:1px solid #ddd; padding:4px;"><b>TOTAL SALE WAREHOUSE TRANSFER</b></td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_qty_ltr}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_qty_kg}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_snf}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_kg_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{total_sale_kg_snf}</td>
						</tr>
						<tr>
							<td style="border:1px solid #ddd; padding:4px;"><b>DCS COLLECTION MILK BALANCE</b></td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_qty_ltr}</td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_qty_kg}</td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_snf}</td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_kg_fat}</td>
							<td style="border:1px solid #ddd; padding:4px;">{dcs_bal_kg_snf}</td>
						</tr>
					</tbody>
				</table>
			"""

	# def before_save(self):
	# 	# for row in self.milk_received_from_dcs:
	# 	# 	# frappe.throw(str(row.qty_in_liter))
	# 	# 	total = row.qty_in_liter - self.si_qty_in_liter + self.sr_qty_in_liter
	# 	# for d in self.milk_received_from_tanker:
	# 	# 	data = total - d.qty_in_kg
	# 	# for i in self.difference_of_dcs_and_tanker_milk_received:
	# 	# 	i.qty_in_liter = data
	# 	# 		# frappe.throw(str(data))

	# 	if self.si_qty_in_liter < self.sr_qty_in_liter:
	# 		frappe.throw(f"SR Qty In Liter Can Not Greater Than SI Qty in Liter")

	# 	dcs_row = self.milk_received_from_dcs[0] if self.milk_received_from_dcs else None
	# 	tanker_row = self.milk_received_from_tanker[0] if self.milk_received_from_tanker else None
	
	# 	total_qty = flt(dcs_row.qty_in_liter) - flt(self.si_qty_in_liter) + flt(self.sr_qty_in_liter) - flt(tanker_row.qty_in_liter)
	# 	qty_data = round(flt(total_qty), 3)

	# 	total_qty_in_kg = flt(dcs_row.qty_in_kg) + self.si_qty_in_kg + self.sr_qty_in_kg + tanker_row.qty_in_kg / 4
	# 	qty_in_kg_data = round(flt(total_qty_in_kg), 3)
		

	# 	diff_row = self.append("difference_of_dcs_and_tanker_milk_received", {})
	# 	diff_row.dcs = self.sr_dcs
	# 	diff_row.qty_in_kg = qty_in_kg_data
	# 	diff_row.qty_in_liter = qty_data
	# 	diff_row.fat = 5
	# 	diff_row.snf = 5
	# 	# diff_row.qty_in_liter = flt(total)
	# 	# frappe.throw(str(total))

@frappe.whitelist()
def get_cp_tanker_inwards(from_date, to_date, bmc_warehouse, milk_type, current_name=None, cp_warehouses=None):
	"""Submitted CP Tanker Inwards that delivered milk to `bmc_warehouse` in the date range
	and are not yet used in another submitted Tanker Inward. One row per Milk Received From Tanker row."""
	frappe.has_permission("Tanker Inward", "read", throw=True)

	cp_filters = {"custom_cp_warehouse": 1}
	cp_warehouses = frappe.parse_json(cp_warehouses) if cp_warehouses else []
	if cp_warehouses:
		cp_filters["name"] = ["in", cp_warehouses]
	cp_warehouses = frappe.get_all("Warehouse", filters=cp_filters, pluck="name")
	if not cp_warehouses:
		return []

	return frappe.db.sql(
		"""
		SELECT
			ti.name AS tanker_id,
			ti.dcs,
			ti.from_date,
			ti.to_date,
			ti.from_shift,
			ti.to_shift,
			mrt.qty_in_liter AS qty_in_litre,
			mrt.qty_in_kg,
			mrt.fat,
			mrt.snf,
			mrt.kg_fat,
			mrt.kg_snf,
			IFNULL(ti.received_amount * mrt.qty_in_kg / NULLIF((
				SELECT SUM(t2.qty_in_kg) FROM `tabMilk Received From Tanker` t2
				WHERE t2.parent = ti.name AND t2.parenttype = 'Tanker Inward'
					AND t2.parentfield = 'milk_received_from_tanker'
			), 0), 0) AS amount
		FROM `tabTanker Inward` ti
		INNER JOIN `tabMilk Received From Tanker` mrt
			ON mrt.parent = ti.name
			AND mrt.parenttype = 'Tanker Inward'
			AND mrt.parentfield = 'milk_received_from_tanker'
		WHERE
			ti.docstatus = 1
			AND ti.dcs IN %(cp_warehouses)s
			AND ti.plant_warehouse = %(bmc_warehouse)s
			AND ti.milk_type = %(milk_type)s
			AND ti.from_date <= %(to_date)s
			AND ti.to_date >= %(from_date)s
			AND ti.name != %(current_name)s
			AND NOT EXISTS (
				SELECT 1 FROM `tabOther Inward` oi
				WHERE oi.tanker_id = ti.name
					AND oi.parenttype = 'Tanker Inward'
					AND oi.parentfield = 'milk_received_from_cp_tanker'
					AND oi.docstatus = 1
					AND oi.parent != %(current_name)s
			)
		ORDER BY ti.from_date, ti.dcs, ti.name, mrt.idx
		""",
		{
			"cp_warehouses": cp_warehouses,
			"bmc_warehouse": bmc_warehouse,
			"milk_type": milk_type,
			"from_date": from_date,
			"to_date": to_date,
			"current_name": current_name or "",
		},
		as_dict=True,
	)


AMOUNT_FIELDS = (
	"fat_rate", "snf_rate", "rate_source", "collected_amount", "cp_amount", "depot_sale_amount",
	"depot_return_amount", "expected_amount", "received_amount", "diff_fat_amount", "diff_snf_amount",
	"difference_amount", "loss_tolerance", "loss_above_tolerance", "cp_diff_kg", "cp_diff_kg_fat",
	"cp_diff_kg_snf", "cp_diff_amount", "total_difference_amount",
)


def recalculate_amounts(from_date=None, to_date=None):
	"""Work out the money fields again on submitted Own Collection Tanker Inwards, without touching stock.
	CP inwards go first, as a BMC inward values its CP milk at the CP inward's received amount.
	Run after changing Milk Rates or the default rates:
	bench --site <site> execute dairy.milk_entry.doctype.tanker_inward.tanker_inward.recalculate_amounts --kwargs "{'from_date': '2026-11-01'}"
	"""
	filters = {"docstatus": 1}
	if from_date and to_date:
		filters["tanker_inward_date"] = ["between", [from_date, to_date]]
	elif from_date:
		filters["tanker_inward_date"] = [">=", from_date]
	elif to_date:
		filters["tanker_inward_date"] = ["<=", to_date]

	names = [
		d.name
		for d in frappe.get_all(
			"Tanker Inward",
			filters=filters,
			fields=["name", "inward_type"],
			order_by="cp_collection desc, tanker_inward_date asc, name asc",
		)
		if d.inward_type != "Bulk Inward"
	]
	for count, name in enumerate(names, 1):
		doc = frappe.get_doc("Tanker Inward", name)
		doc.calculate_amounts()
		doc.db_set({field: doc.get(field) for field in AMOUNT_FIELDS}, update_modified=False)
		for row in doc.milk_received_from_dcs + doc.milk_received_from_cp_tanker:
			row.db_set("amount", row.amount, update_modified=False)
		if count % 500 == 0:
			frappe.db.commit()
	frappe.db.commit()
	return len(names)


@frappe.whitelist()
def start_recalculate_amounts(from_date, to_date):
	"""Recalculate Amounts button of the Tanker Inward Summary: same work, in the background."""
	frappe.has_permission("Tanker Inward", "write", throw=True)
	from_date, to_date = frappe.utils.getdate(from_date), frappe.utils.getdate(to_date)
	if from_date > to_date:
		frappe.throw("From Date can not be after To Date")

	job_id = "tanker_inward_recalculate_amounts"
	if is_job_enqueued(job_id):
		frappe.throw("A recalculation is already running. Please wait for it to finish")
	frappe.enqueue(
		recalculate_amounts_and_notify,
		queue="long",
		timeout=3600,
		job_id=job_id,
		deduplicate=True,
		from_date=str(from_date),
		to_date=str(to_date),
		user=frappe.session.user,
	)


def recalculate_amounts_and_notify(from_date, to_date, user):
	period = f"{frappe.utils.formatdate(from_date)} to {frappe.utils.formatdate(to_date)}"
	try:
		count = recalculate_amounts(from_date, to_date)
	except Exception:
		frappe.db.rollback()
		frappe.log_error("Tanker Inward: recalculate amounts failed")
		frappe.db.commit()
		message, title, indicator = f"Recalculation for {period} stopped with an error. See Error Log.", "Recalculation Failed", "red"
	else:
		message, title, indicator = f"{count} Tanker Inwards recalculated for {period}. Refresh the report.", "Recalculation Done", "green"
	frappe.publish_realtime("msgprint", {"message": message, "title": title, "indicator": indicator}, user=user)
