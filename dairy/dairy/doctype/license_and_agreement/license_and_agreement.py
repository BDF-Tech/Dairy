# Copyright (c) 2026, BDF and contributors
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class LicenseandAgreement(Document):
	def validate(self):
		if self.start_date and self.expiry_date and getdate(self.expiry_date) < getdate(self.start_date):
			frappe.throw(_("Expiry / End Date cannot be before Start Date"))
		if self.party and not self.party_type:
			frappe.throw(_("Select Party Type"))
