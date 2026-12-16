"""Bulk Inward view of the Tanker Inward Summary: milk bought from suppliers, one row per item."""

import frappe
from frappe import _
from frappe.utils import flt

SUM_FIELDS = [
	f"{stage}_{field}"
	for stage in ("bill", "received", "diff")
	for field in ("kg", "litre", "kg_fat", "kg_snf", "amount")
]
DIFF_FIELDS = ("diff_kg", "diff_litre", "diff_kg_fat", "diff_kg_snf", "diff_amount")
DETAILED_ONLY = {
	"warehouse", "challan_number", "vehicle_number", "rate_per",
	"bill_litre", "bill_kg_fat", "bill_kg_snf",
	"received_litre", "received_kg_fat", "received_kg_snf",
	"diff_litre",
}


def execute(filters):
	data = get_rows(filters)
	totals = get_total_rows(data)
	return get_columns(filters), data + totals, get_legend(), None, get_cards(totals[0]) if totals else []


def get_rows(filters):
	conditions = [
		"ti.docstatus = 1",
		"ti.inward_type = 'Bulk Inward'",
		"ti.tanker_inward_date BETWEEN %(from_date)s AND %(to_date)s",
	]
	if filters.supplier:
		conditions.append("ti.supplier = %(supplier)s")

	rows = frappe.db.sql(
		f"""
		SELECT
			ti.name AS id, ti.tanker_inward_date AS date, ti.supplier, s.supplier_name,
			ti.challan_number, ti.vehicle_number, ti.purchase_invoice,
			CASE pi.docstatus WHEN 0 THEN 'Draft' WHEN 1 THEN 'Submitted' WHEN 2 THEN 'Cancelled' END AS pi_status,
			b.name AS item_row, b.item_code, b.item_name, b.rate_per, b.rate,
			IFNULL(b.warehouse, ti.plant_warehouse) AS warehouse,
			b.bill_qty_in_kg AS bill_kg, b.bill_qty_in_litre AS bill_litre, b.bill_fat, b.bill_snf,
			b.bill_kg_fat, b.bill_kg_snf, b.bill_amount,
			b.received_qty_in_kg AS received_kg, b.received_qty_in_litre AS received_litre, b.received_fat, b.received_snf,
			b.received_kg_fat, b.received_kg_snf, b.received_amount,
			b.diff_qty_in_kg AS diff_kg, b.diff_qty_in_litre AS diff_litre, b.diff_fat, b.diff_snf,
			b.diff_kg_fat, b.diff_kg_snf, b.diff_amount,
			ti.bulk_qty_in_kg, ti.bulk_qty_in_litre, ti.bulk_fat, ti.bulk_snf, ti.bulk_kg_fat, ti.bulk_kg_snf,
			IF(pi.docstatus < 2, pi.net_total, NULL) AS pi_amount
		FROM `tabTanker Inward` ti
		LEFT JOIN `tabTanker Inward Bulk Item` b
			ON b.parent = ti.name AND b.parenttype = 'Tanker Inward' AND b.parentfield = 'bulk_inward_items'
		LEFT JOIN `tabSupplier` s ON s.name = ti.supplier
		LEFT JOIN `tabPurchase Invoice` pi ON pi.name = ti.purchase_invoice
		WHERE {" AND ".join(conditions)}
		ORDER BY ti.tanker_inward_date, ti.name, b.idx
		""",
		filters,
		as_dict=True,
	)
	for row in rows:
		if not row.item_row:
			set_received_only(row)
	if filters.item_code:
		rows = [row for row in rows if row.item_code == filters.item_code]
	return rows


def set_received_only(row):
	"""Inwards made before the item table hold only what was received; the amount is on the Purchase Invoice."""
	item = row.purchase_invoice and frappe.db.get_value(
		"Purchase Invoice Item", {"parent": row.purchase_invoice}, ["item_code", "item_name", "rate"], as_dict=True
	)
	if item:
		row.update(item)
		row.rate_per = "KG"
	row.received_kg = row.bulk_qty_in_kg
	row.received_litre = row.bulk_qty_in_litre
	row.received_fat = row.bulk_fat
	row.received_snf = row.bulk_snf
	row.received_kg_fat = row.bulk_kg_fat
	row.received_kg_snf = row.bulk_kg_snf
	row.received_amount = row.pi_amount


def get_total_rows(rows):
	if not rows:
		return []
	total = frappe._dict(id=_("Total ({0} inwards)").format(len({row.id for row in rows})), is_total=1)
	for field in SUM_FIELDS:
		total[field] = sum(flt(row.get(field)) for row in rows)
	for stage in ("bill", "received"):
		kg = total[f"{stage}_kg"]
		for part in ("fat", "snf"):
			total[f"{stage}_{part}"] = total[f"{stage}_kg_{part}"] / kg * 100 if kg else 0

	gain = frappe._dict(id=_("Total Gain"), is_total=1)
	loss = frappe._dict(id=_("Total Loss"), is_total=1)
	for field in DIFF_FIELDS:
		gain[field] = sum(flt(row.get(field)) for row in rows if flt(row.get(field)) > 0)
		loss[field] = sum(flt(row.get(field)) for row in rows if flt(row.get(field)) < 0)
	return [total, gain, loss]


def get_cards(total):
	def card(label, value, indicator, datatype="Currency"):
		return {"label": label, "value": value, "datatype": datatype, "indicator": indicator}

	return [
		card(_("Bill Amount"), total.bill_amount, "Blue"),
		card(_("Received Amount"), total.received_amount, "Blue"),
		card(_("Difference KG"), total.diff_kg, "Green" if total.diff_kg >= 0 else "Red", "Float"),
		card(_("Difference Amount"), total.diff_amount, "Green" if total.diff_amount >= 0 else "Red"),
	]


def get_legend():
	lines = (
		_("Difference = Received - As Per Bill. Minus (red) = short, plus (green) = extra."),
		_("Amount = KG or Litre x Rate. Low FAT / SNF is shown but has no amount."),
		_("Inwards made before the bill details were added show only Received, with the amount of their Purchase Invoice. They have no Bill or Difference."),
	)
	return f"""<details><summary style="cursor: pointer;"><b>{_("How is this calculated?")}</b></summary>
		<ul style="margin: 8px 0;">{"".join(f"<li>{line}</li>" for line in lines)}</ul></details>"""


def get_columns(filters):
	def link(label, fieldname, options, width):
		return {"label": label, "fieldname": fieldname, "fieldtype": "Link", "options": options, "width": width}

	def data(label, fieldname, width):
		return {"label": label, "fieldname": fieldname, "fieldtype": "Data", "width": width}

	def stage(prefix, title):
		numbers = (("kg", "KG", 2), ("litre", "Litre", 2), ("fat", "FAT %", 2), ("snf", "SNF %", 2),
			("kg_fat", "KG FAT", 3), ("kg_snf", "KG SNF", 3))
		return [
			{"label": f"{title} {_(label)}", "fieldname": f"{prefix}_{field}", "fieldtype": "Float", "precision": precision, "width": 140}
			for field, label, precision in numbers
		] + [{"label": f"{title} {_('Amount')}", "fieldname": f"{prefix}_amount", "fieldtype": "Currency", "width": 160}]

	columns = [
		link(_("Tanker Inward"), "id", "Tanker Inward", 180),
		{"label": _("Inward Date"), "fieldname": "date", "fieldtype": "Date", "width": 120},
		link(_("Supplier"), "supplier", "Supplier", 110),
		data(_("Supplier Name"), "supplier_name", 200),
		data(_("Challan Number"), "challan_number", 130),
		link(_("Vehicle"), "vehicle_number", "Vehicle", 130),
		link(_("Item"), "item_code", "Item", 100),
		data(_("Item Name"), "item_name", 150),
		link(_("Warehouse"), "warehouse", "Warehouse", 200),
		{"label": _("Rate"), "fieldname": "rate", "fieldtype": "Currency", "width": 110},
		data(_("Rate Per"), "rate_per", 90),
		*stage("bill", _("Bill")),
		*stage("received", _("Received")),
		*stage("diff", _("Difference")),
		link(_("Purchase Invoice"), "purchase_invoice", "Purchase Invoice", 170),
		data(_("PI Status"), "pi_status", 110),
	]
	if filters.show == "Detailed":
		return columns
	return [column for column in columns if column["fieldname"] not in DETAILED_ONLY]
