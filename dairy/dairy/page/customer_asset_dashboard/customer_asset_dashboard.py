import re

import frappe
from frappe.utils import cint, flt

# ---------------------------------------------------------------------------
# Customer Asset Dashboard
#
# What BDF has placed at customers, from the two tables on Customer > Assets Allocation:
#   custom_asset_details_table     -> "Assets - Customer"       (name, details/serial, qty, date)
#   custom_branding_material_child -> "Branding Material Child" (purchase receipt, item, value)
#
# Asset names are typed by hand ("VISI Cooler(Single Door) 425Ltr.", "Chaire"), so they are grouped
# into a type here. The typed name is still shown. A name that matches nothing is its own type.
# ---------------------------------------------------------------------------

ASSET_TYPES = [
	(r"visi", "VISI Cooler"),
	(r"deep\s*(fridge|freezer)", "Deep Fridge"),
	(r"lol+ipop", "Lollipop Board"),
	(r"glow|fl[ae]x", "Glow Shine / Flex Board"),
	(r"rate\s*list", "Rate List"),
	(r"complain", "Complaint Board"),
	(r"rake|rack", "Stand / Wall Rack"),
	(r"weigh", "Weight Machine"),
	(r"\bled\b|bulb|tube", "LED / Lights"),
	(r"ganj", "Steel Ganj"),
	(r"chair", "Chair"),
	(r"stool", "Stool"),
	(r"counter", "Counter"),
	(r"\btable\b", "Table"),
	(r"\bfan\b", "Fan"),
	(r"knife", "Knife"),
]

# These carry a maker's serial number, so a missing one is worth flagging
SERIAL_TYPES = ("VISI Cooler", "Deep Fridge")


def _asset_type(name):
	name = " ".join((name or "").split())
	for pattern, label in ASSET_TYPES:
		if re.search(pattern, name, re.IGNORECASE):
			return label
	return name or "Not Named"


def _serial(details):
	"""Serial number inside Asset Details. Sizes such as 4*2.5 are not serials."""
	match = re.search(r"\d{8,}", details or "")
	return match.group(0) if match else None


def _can_read(parentfield):
	"""Same rule as the Customer form: the table's permission level must be readable by one of the user's roles.
	(Asset Details is level 1, so Role Permission Manager decides who sees it.)"""
	meta = frappe.get_meta("Customer")
	field = meta.get_field(parentfield)
	return bool(field) and field.permlevel in meta.get_permlevel_access("read")


def _child_rows(doctype, parentfield, fields, customers):
	if not _can_read(parentfield):
		return []
	table = frappe.qb.DocType(doctype)
	rows = (
		frappe.qb.from_(table)
		.select(table.parent, *[table[f] for f in fields])
		.where((table.parenttype == "Customer") & (table.parentfield == parentfield))
		.orderby(table.parent, table.idx)
		.run(as_dict=True)
	)
	return [d for d in rows if d.parent in customers]


def _asset_rows(customers):
	rows = []
	for d in _child_rows(
		"Assets - Customer",
		"custom_asset_details_table",
		["asset_name", "asset_details", "qty", "date_of_assignment"],
		customers,
	):
		if not (d.asset_name or d.asset_details):
			continue
		asset_type = _asset_type(d.asset_name)
		serial = _serial(d.asset_details)
		issues = []
		if asset_type in SERIAL_TYPES and not serial:
			issues.append("No Serial")
		if d.date_of_assignment and str(d.date_of_assignment) < "2000":
			issues.append("Wrong Date")
		rows.append(
			frappe._dict(
				kind="Asset",
				customer=d.parent,
				type=asset_type,
				name=(d.asset_name or "").strip(),
				details=(d.asset_details or "").strip(),
				serial=serial,
				# qty is a text field; a row without a number still means one piece
				qty=flt(d.qty) or 1,
				date=str(d.date_of_assignment) if d.date_of_assignment else None,
				value=0,
				issues=issues,
			)
		)

	# One machine cannot be in two places: same type + serial on more than one row
	places = {}
	for r in rows:
		if r.serial:
			places.setdefault((r.type, r.serial), []).append(r)
	for same in places.values():
		if len(same) > 1:
			for r in same:
				r.issues.append("Same Serial")
				r.also_at = sorted({s.customer for s in same if s is not r})
	return rows


def _branding_rows(customers):
	return [
		frappe._dict(
			kind="Branding",
			customer=d.parent,
			type="Branding Material",
			name=d.item_name or d.item_code or "",
			details=" · ".join(x for x in (d.item_code, d.purchase_receipt) if x),
			qty=0,
			date=None,
			value=flt(d.value),
			issues=[],
		)
		for d in _child_rows(
			"Branding Material Child",
			"custom_branding_material_child",
			["purchase_receipt", "item_code", "item_name", "value"],
			customers,
		)
		if d.item_code or d.item_name or d.purchase_receipt or d.value
	]


@frappe.whitelist()
def get_asset_overview(include_disabled=0):
	# get_list: the user's role and user permissions on Customer decide what is shown
	customers = {
		c.name: c
		for c in frappe.get_list(
			"Customer",
			filters={} if cint(include_disabled) else {"disabled": 0},
			fields=["name", "customer_name", "customer_group", "custom_route_master as route", "disabled"],
			limit_page_length=0,
		)
	}
	rows = _asset_rows(customers) + _branding_rows(customers)
	for r in rows:
		c = customers[r.customer]
		r.update(
			customer_name=c.customer_name or c.name,
			customer_group=c.customer_group,
			route=c.route,
			disabled=c.disabled,
		)
	rows.sort(key=lambda r: (r.customer_name.lower(), r.customer))
	return {"rows": rows, "assets_hidden": not _can_read("custom_asset_details_table")}
