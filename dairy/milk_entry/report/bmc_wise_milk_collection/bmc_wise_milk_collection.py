# Copyright (c) 2025, BDF and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from dairy.milk_entry.milk_quantity import KG_PER_LITRE, set_quantities

# From docstatus, as Milk Entry's own status field says "Submitted" on drafts too
ENTRY_STATUS = {0: "Draft", 1: "Submitted"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	entries = get_entries(filters)
	rows = get_dcs_rows(entries) if filters.dcstotal else get_farmer_rows(entries)
	if entries:
		rows.append(get_total(entries, dcs=_("GRAND TOTAL")))

	# The report makes its own grand total, so skip Frappe's total row: it adds up the daily totals,
	# FAT % and SNF % as well.
	skip_total_row = True
	return get_columns(), rows, None, None, None, skip_total_row


def get_entries(filters):
	docstatus = [d for d, status in ENTRY_STATUS.items() if filters.status in (None, "", status)]
	conditions = {"docstatus": ["in", docstatus], "date": ["between", [filters.from_date, filters.to_date]]}
	if filters.shift:
		conditions["shift"] = filters.shift
	for key, fieldname in (("dcs", "dcs_id"), ("member", "member")):
		value = filters.get(key)
		if value:
			conditions[fieldname] = ["in", value] if isinstance(value, list) else value

	suppliers = {s.name: s for s in frappe.get_all("Supplier", fields=["name", "supplier_name", "supplier_group"])}
	if filters.member_group:
		groups = filters.member_group if isinstance(filters.member_group, list) else [filters.member_group]
		conditions["member"] = ["in", [s.name for s in suppliers.values() if s.supplier_group in groups]]

	entries = frappe.get_all(
		"Milk Entry",
		filters=conditions,
		fields=["docstatus", "dcs_id", "date", "member", "shift", "volume", "litre", "fat", "snf", "fat_kg", "snf_kg"],
		order_by="date asc, dcs_id asc, member asc, shift asc",
	)
	for entry in entries:
		set_quantities(entry)
		supplier = suppliers.get(entry.member) or frappe._dict()
		entry.member_name = supplier.supplier_name
		entry.member_group = supplier.supplier_group
	return entries


def get_farmer_rows(entries):
	"""Every Milk Entry, with a total after each date."""
	rows = []
	for date, day_entries in group_by(entries, "date").items():
		for entry in day_entries:
			rows.append(
				{
					"date": entry.date,
					"dcs": entry.dcs_id,
					"member": entry.member,
					"member_name": entry.member_name,
					"member_group": entry.member_group,
					"shift": entry.shift,
					"entry_status": ENTRY_STATUS[entry.docstatus],
					"qty": entry.qty_litre,
					"qty_kg": entry.kg,
					"fat": entry.fat,
					"snf": entry.snf,
					"kg_fat": entry.fat_kg,
					"kg_snf": entry.snf_kg,
				}
			)
		rows.append(get_total(day_entries, date=date, dcs=_("TOTAL")))
	return rows


def get_dcs_rows(entries):
	"""One row per DCS, date and shift."""
	return [
		get_total(group, date=date, dcs=dcs, shift=shift, member_name=_("TOTAL"))
		for (dcs, date, shift), group in group_by(entries, "dcs_id", "date", "shift").items()
	]


def group_by(entries, *fieldnames):
	groups = {}
	for entry in entries:
		key = tuple(entry.get(f) for f in fieldnames)
		groups.setdefault(key if len(key) > 1 else key[0], []).append(entry)
	return groups


def get_total(entries, **labels):
	"""Quantities are added up. FAT and SNF % are worked out from the KG sums, so that a farmer who gives
	more milk counts for more. Never average the farmers' percentages."""
	kg = sum(flt(e.kg) for e in entries)
	kg_fat = sum(flt(e.fat_kg) for e in entries)
	kg_snf = sum(flt(e.snf_kg) for e in entries)
	drafts = sum(e.docstatus == 0 for e in entries)
	if drafts and drafts < len(entries):
		entry_status = _("{0} Draft, {1} Submitted").format(drafts, len(entries) - drafts)
	else:
		entry_status = ENTRY_STATUS[0 if drafts else 1]
	return {
		**labels,
		"entry_status": entry_status,
		"qty": kg / KG_PER_LITRE,
		"qty_kg": kg,
		"fat": kg_fat / kg * 100 if kg else 0,
		"snf": kg_snf / kg * 100 if kg else 0,
		"kg_fat": kg_fat,
		"kg_snf": kg_snf,
		"is_total": 1,
	}


def get_columns():
	return [
		{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 120},
		{"label": _("DCS"), "fieldname": "dcs", "fieldtype": "Link", "options": "Warehouse", "width": 120},
		{"label": _("Farmer"), "fieldname": "member", "fieldtype": "Link", "options": "Supplier", "width": 120},
		{"label": _("Farmer Name"), "fieldname": "member_name", "fieldtype": "Data", "width": 120},
		{"label": _("Farmer Group"), "fieldname": "member_group", "fieldtype": "Link", "options": "Supplier Group", "width": 120},
		{"label": _("Shift"), "fieldname": "shift", "fieldtype": "Data", "width": 120},
		{"label": _("Milk Entry Status"), "fieldname": "entry_status", "fieldtype": "Data", "width": 170},
		{"label": _("Qty (LITER)"), "fieldname": "qty", "fieldtype": "Float", "width": 120, "precision": 2},
		{"label": _("Qty (KG)"), "fieldname": "qty_kg", "fieldtype": "Float", "width": 120, "precision": 2},
		{"label": _("FAT"), "fieldname": "fat", "fieldtype": "Float", "width": 120, "precision": 2},
		{"label": _("SNF"), "fieldname": "snf", "fieldtype": "Float", "width": 120, "precision": 2},
		{"label": _("KG FAT"), "fieldname": "kg_fat", "fieldtype": "Float", "width": 120, "precision": 2},
		{"label": _("KG SNF"), "fieldname": "kg_snf", "fieldtype": "Float", "width": 120, "precision": 2},
	]
