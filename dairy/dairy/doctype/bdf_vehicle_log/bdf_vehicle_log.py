# Copyright (c) 2026, Qunatbit and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

DIESEL_ITEM = "TRN002"
PETROL_ITEM = "TRN003"
SERVICE_ITEM = "TRN015"
SERVICE_INVOICE_SERIES = "PINV-26-27"


class BDFVehicleLog(Document):
	def before_insert(self):
		self.remark = "Fuel" if self.type == "Fuel Refill" else "Service"

	def validate(self):
		if self.type == "Fuel Refill":
			self.set_distance_and_mileage()
			self.total_fuel_amount = flt(self.fuel_qty) * flt(self.fuel_price)
		elif self.type == "Service":
			self.total_amount = sum(flt(d.amount) for d in self.service_items)

	def before_submit(self):
		if self.type == "Fuel Refill":
			self.make_fuel_invoice()
		elif self.type == "Service":
			self.make_service_invoices()

	def set_distance_and_mileage(self):
		last, current = cint(self.last_odometer_reading), cint(self.current_odometer_reading)
		if last > current:
			frappe.throw(_("Past Odometer Reading cannot be greater than Current Odometer Reading"))
		if last and current:
			self.distance_travelled = current - last
			if flt(self.fuel_qty):
				self.mileage = self.distance_travelled / flt(self.fuel_qty)

	def make_fuel_invoice(self):
		invoice = self.new_invoice(self.supplier)
		invoice.bill_no = self.invoice_reference
		invoice.append(
			"items",
			{
				"item_code": DIESEL_ITEM if self.fuel_type == "Diesel" else PETROL_ITEM,
				"qty": self.fuel_qty,
				"rate": self.fuel_price,
			},
		)
		invoice.insert()
		self.purchase_invoice = invoice.name

	def make_service_invoices(self):
		"""One draft Purchase Invoice for each supplier in Service Items"""
		totals = {}
		for d in self.service_items:
			totals[d.supplier] = totals.get(d.supplier, 0) + flt(d.amount)

		for supplier, amount in totals.items():
			invoice = self.new_invoice(supplier)
			invoice.naming_series = SERVICE_INVOICE_SERIES
			invoice.append("items", {"item_code": SERVICE_ITEM, "qty": 1, "rate": amount})
			invoice.insert()
			self.append("invoices", {"supplier": supplier, "purchase_invoice": invoice.name})

	def new_invoice(self, supplier):
		invoice = frappe.new_doc("Purchase Invoice")
		invoice.set_posting_time = 1
		invoice.posting_date = self.date
		invoice.supplier = supplier
		invoice.vehicle = self.vehicle
		invoice.custom_remark = self.remark
		invoice.cost_center = self.route_cost_center
		return invoice
