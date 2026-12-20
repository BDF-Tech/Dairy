# Copyright (c) 2023, Dexciss Technology Pvt Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from dairy.milk_entry.milk_quantity import KG_PER_LITRE, set_quantities

GROUP_FIELDS = {"DCS": "dcs_id", "Member": "member", "Shift": "shift", "Date": "date", "Status": "entry_status"}
# From docstatus, as Milk Entry's own status field says "Submitted" on drafts too
ENTRY_STATUS = {0: "Draft", 1: "Submitted"}
SUM_FIELDS = ("volume", "fat_kg", "snf_kg", "clr_kg", "total", "snf_deduction", "fat_deduction", "incentive",
	"billed_kg", "billed_amount", "amount_difference")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set From Date and To Date."))

	entries = get_entries(filters)
	group_field = GROUP_FIELDS.get((filters.group_by or "").strip())
	return get_columns(), get_rows(entries, group_field)


def get_entries(filters):
	"""Every draft and submitted Milk Entry once, with the Purchase Invoice it was billed in, if any."""
	conditions = ["me.docstatus < 2", "me.date BETWEEN %(from_date)s AND %(to_date)s"]
	values = {"from_date": filters.from_date, "to_date": filters.to_date}
	for key, column in (("dcs", "dcs_id"), ("member", "member"), ("shift", "shift")):
		value = (filters.get(key) or "").strip()
		if value:
			conditions.append(f"me.{column} = %({key})s")
			values[key] = value
	for docstatus, status in ENTRY_STATUS.items():
		if filters.get("status") == status:
			conditions.append(f"me.docstatus = {docstatus}")

	rows = frappe.db.sql(
		f"""
		SELECT
			me.name, me.docstatus, me.date, me.shift, me.member, sp.supplier_name AS member_name, me.dcs_id,
			me.volume, me.litre, me.fat, me.fat_kg, me.snf, me.snf_kg, me.clr, me.clr_kg, me.total,
			me.snf_deduction, me.fat_deduction, me.incentive
		FROM `tabMilk Entry` me
		LEFT JOIN `tabSupplier` sp ON sp.name = me.member
		WHERE {" AND ".join(conditions)}
		ORDER BY me.date, FIELD(me.shift, 'Morning', 'Evening'), me.dcs_id, me.member, me.name
		""",
		values,
		as_dict=True,
	)

	names = [row.name for row in rows]
	invoices = get_invoices(names)
	billing_rates = get_billing_rates(names)
	for row in rows:
		row.entry_status = ENTRY_STATUS[row.docstatus]
		recorded_quantity = flt(row.volume)  # litres until May 2026, rates were per litre then
		set_quantities(row)
		row.volume, row.litre = row.kg, row.qty_litre  # the columns Qty (KG) and Litre
		row.unit_price = get_rate(row)
		invoice = invoices.get(row.name)
		row.parent = invoice.parent if invoice else None
		row.status = invoice.status if invoice else _("Not Invoiced")
		if row.name in billing_rates:
			row.billed_kg = row.volume
			row.billed_amount = recorded_quantity * billing_rates[row.name]
			row.billing_rate = row.billed_amount / row.billed_kg if row.billed_kg else 0
			# Under a paisa per KG is only rounding
			difference = row.billing_rate - row.unit_price
			row.rate_difference = difference if abs(difference) >= 0.01 else 0
			row.amount_difference = row.rate_difference * row.billed_kg
	return rows


def get_invoices(milk_entries):
	"""{Milk Entry: its submitted Purchase Invoice}. Looked up on its own, as Purchase Receipt has no
	index on milk_entry and a join would scan it once per Milk Entry."""
	if not milk_entries:
		return {}
	receipts = frappe.get_all(
		"Purchase Receipt",
		filters={"milk_entry": ["in", milk_entries], "docstatus": 1},
		fields=["name", "milk_entry"],
	)
	if not receipts:
		return {}
	milk_entry_of = {r.name: r.milk_entry for r in receipts}
	invoices = frappe.db.sql(
		"""
		SELECT pii.purchase_receipt, pi.name AS parent, pi.status
		FROM `tabPurchase Invoice Item` pii
		INNER JOIN `tabPurchase Invoice` pi ON pi.name = pii.parent AND pi.docstatus = 1
		WHERE pii.purchase_receipt IN %s
		""",
		(tuple(milk_entry_of),),
		as_dict=True,
	)
	return {milk_entry_of[row.purchase_receipt]: row for row in invoices}


def get_billing_rates(milk_entries):
	"""{Milk Entry: rate applied in its submitted Farmer Billing}"""
	if not milk_entries:
		return {}
	return {
		row.milk_entry: flt(row.rate)
		for row in frappe.db.sql(
			"SELECT milk_entry, rate FROM `tabFarmer Billing Details` WHERE docstatus = 1 AND milk_entry IN %s",
			(tuple(milk_entries),),
			as_dict=True,
		)
	}


def get_rate(row):
	return flt(row.total) / flt(row.volume) if flt(row.volume) else 0


def get_rows(entries, group_field):
	if not entries:
		return []

	rows = []
	if group_field:
		groups = {}
		for entry in entries:
			groups.setdefault(entry.get(group_field), []).append(entry)
		for key in sorted(groups, key=lambda k: str(k or "")):
			rows.append(get_total(groups[key], group_field))
			rows += groups[key]
	else:
		rows += entries

	rows.append(get_total(entries))
	return rows


def get_total(entries, group_field=None):
	"""Subtotal of a group, or the total of the report. Quantities and amounts are added up;
	FAT, SNF and CLR % and Rate are worked out from those sums, never added."""
	total = frappe._dict(is_total=1)
	for field in SUM_FIELDS:
		total[field] = sum(flt(entry.get(field)) for entry in entries)

	kg = total.volume
	total.litre = kg / KG_PER_LITRE
	total.unit_price = get_rate(total)
	if total.billed_kg:
		total.billing_rate = total.billed_amount / total.billed_kg
	else:
		total.amount_difference = None
	for field in ("fat", "snf", "clr"):
		total[field] = total[f"{field}_kg"] / kg * 100 if kg else 0

	if group_field:
		total[group_field] = entries[0].get(group_field)
		total.member_name = _("Subtotal ({0} entries)").format(len(entries))
		if group_field == "member":
			total.member_name = f"{entries[0].member_name or ''} - {total.member_name}"
	else:
		total.member_name = _("Total ({0} entries)").format(len(entries))
	return total


def get_columns():
	def column(label, fieldname, fieldtype, width=120, **extra):
		return {"label": label, "fieldname": fieldname, "fieldtype": fieldtype, "width": width, **extra}

	return [
		column(_("Date"), "date", "Date"),
		column(_("Shift"), "shift", "Data", 100),
		column(_("Member"), "member", "Link", 130, options="Supplier"),
		column(_("Member Name"), "member_name", "Data", 250),
		column(_("DCS"), "dcs_id", "Link", 200, options="Warehouse"),
		column(_("Milk Entry Status"), "entry_status", "Data", 140),
		column(_("Qty (KG)"), "volume", "Float", precision=2),
		column(_("Litre"), "litre", "Float", precision=2),
		column(_("Fat%"), "fat", "Percent", 100, precision=2),
		column(_("Fat(in kg)"), "fat_kg", "Float", precision=3),
		column(_("SNF%"), "snf", "Percent", 100, precision=2),
		column(_("SNF(in kg)"), "snf_kg", "Float", precision=3),
		column(_("CLR"), "clr", "Float", 100, precision=2),
		column(_("CLR(in kg)"), "clr_kg", "Float", precision=3),
		column(_("Milk Entry Rate"), "unit_price", "Currency", 140),
		column(_("Farmer Billing Rate"), "billing_rate", "Currency", 160),
		column(_("Rate Difference"), "rate_difference", "Currency", 140),
		column(_("Amount Difference"), "amount_difference", "Currency", 150),
		column(_("Amount"), "total", "Currency", 140),
		column(_("SNF Deduction"), "snf_deduction", "Currency", 140),
		column(_("FAT Deduction"), "fat_deduction", "Currency", 140),
		column(_("Incentive"), "incentive", "Currency"),
		column(_("Purchase Invoice"), "parent", "Link", 180, options="Purchase Invoice"),
		column(_("Invoice Status"), "status", "Data", 130),
	]
