import frappe
from frappe import _
from frappe.utils import flt

from dairy.milk_entry.doctype.tanker_inward.tanker_inward import kg_to_litre

# Each stage is reported as KG, Litre, FAT %, SNF %, KG FAT, KG SNF and Amount.
# FAT % and SNF % are always KG FAT / KG x 100, never an average of percentages.
STAGES = ("collected", "expected", "received", "diff")
SUM_FIELDS = (
	[f"{s}_{f}" for s in STAGES for f in ("kg", "litre", "kg_fat", "kg_snf", "amount")]
	+ ["depot_kg", "depot_amount", "diff_fat_amount", "diff_snf_amount"]
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set From Date and To Date."))

	data = [make_row(inward) for inward in get_inwards(filters)]
	totals = get_total_rows(data)
	summary = get_report_summary(totals[0]) if totals else []
	return get_columns(filters.show), data + totals, get_legend(), None, summary


def get_legend():
	"""Collapsed "How it is calculated" box shown above the report."""
	rows = (
		(_("Collected KG / KG FAT / KG SNF"), _("Milk Entries of the DCS + CP tankers")),
		(_("Collected Amount (Paid)"), _("Milk Entry Total paid to farmers + value of CP tanker milk")),
		(_("Depot Sale (net)"), _("Milk sold at the depot - milk returned. Amount = KG FAT x FAT Rate + KG SNF x SNF Rate")),
		(_("Expected"), _("Collected - Depot Sale (net)")),
		(_("Received KG / KG FAT / KG SNF"), _("What was measured in the tanker")),
		(_("FAT % / SNF %"), _("KG FAT / KG x 100 and KG SNF / KG x 100")),
		(_("Diff KG"), _("Received KG - Expected KG")),
		(_("Diff KG FAT"), _("Received KG FAT - Expected KG FAT")),
		(_("Diff KG SNF"), _("Received KG SNF - Expected KG SNF")),
		(_("Diff Amount"), _("Diff KG FAT x FAT Rate + Diff KG SNF x SNF Rate. Example: -1.2 x 375 + -1.2 x 250 = -750")),
		(_("Received Amount (Balance)"), _("Expected Amount + Diff Amount")),
		(_("FAT Rate / SNF Rate"), _("The DCS's Milk Rate, else the default rate in Farmer Incentive Settings. With no rate, Diff Amount is 0")),
		(_("Loss Above Tolerance"), _("Yes when the KG FAT loss is more than the Loss Tolerance % of Expected KG FAT")),
		(_("Litre"), _("KG / 1.03")),
	)
	body = "".join(f"<tr><td><b>{label}</b></td><td>{meaning}</td></tr>" for label, meaning in rows)
	return f"""<details>
		<summary style="cursor: pointer;"><b>{_("How is this calculated?")}</b></summary>
		<div style="margin: 8px 0;">{_("Minus (red) = loss, plus (green) = gain.")}</div>
		<table class="table table-bordered table-sm" style="max-width: 900px;">{body}</table>
	</details>"""


def get_report_summary(total):
	"""Cards above the report: what was collected, what went out or was lost, and the balance received.
	Collected - Depot Sale + Difference = Balance Received."""
	sign = lambda value: "Green" if value >= 0 else "Red"
	return [
		{"label": _("Collected KG"), "value": round(total.collected_kg, 2), "datatype": "Float", "indicator": "Blue"},
		{"label": _("Collected Amount (Paid)"), "value": total.collected_amount, "datatype": "Currency", "indicator": "Blue"},
		{"label": _("Depot Sale (net) KG"), "value": round(total.depot_kg, 2), "datatype": "Float", "indicator": "Grey"},
		{"label": _("Depot Sale (net) Amount"), "value": total.depot_amount, "datatype": "Currency", "indicator": "Grey"},
		{"label": _("Gain / Loss KG"), "value": round(total.diff_kg, 2), "datatype": "Float", "indicator": sign(total.diff_kg)},
		{"label": _("Gain / Loss KG FAT"), "value": round(total.diff_kg_fat, 3), "datatype": "Float", "indicator": sign(total.diff_kg_fat)},
		{"label": _("Gain / Loss Amount"), "value": total.diff_amount, "datatype": "Currency", "indicator": sign(total.diff_amount)},
		{"label": _("Balance Received KG"), "value": round(total.received_kg, 2), "datatype": "Float", "indicator": "Blue"},
		{"label": _("Balance Received Amount"), "value": total.received_amount, "datatype": "Currency", "indicator": "Blue"},
	]


def get_inwards(filters):
	conditions = ["ti.docstatus = 1", "ti.tanker_inward_date BETWEEN %(from_date)s AND %(to_date)s",
		"IFNULL(ti.inward_type, 'Own Collection') != 'Bulk Inward'"]
	conditions.append("ti.cp_collection = 1" if filters.cp_collection else "IFNULL(ti.cp_collection, 0) = 0")
	if filters.dcs:
		conditions.append("ti.dcs IN %(dcs)s")
		filters.dcs = tuple(filters.dcs)
	if filters.loss_above_tolerance:
		conditions.append("ti.loss_above_tolerance = 1")

	return frappe.db.sql(
		f"""
		SELECT
			ti.name, ti.tanker_inward_date, ti.dcs, ti.from_date, ti.from_shift, ti.to_date, ti.to_shift,
			ti.total_qty_in_kg, ti.kg_fat, ti.kg_snf,
			ti.si_qty_in_kg, ti.si_kg_fat, ti.si_kg_snf, ti.sr_qty_in_kg, ti.sr_kg_fat, ti.sr_kg_snf,
			ti.fat_rate, ti.snf_rate, ti.rate_source,
			ti.collected_amount, ti.cp_amount, ti.depot_sale_amount, ti.depot_return_amount,
			ti.expected_amount, ti.received_amount,
			ti.diff_fat_amount, ti.diff_snf_amount, ti.difference_amount, ti.loss_above_tolerance,
			IFNULL(mrt.kg, 0) AS received_kg, IFNULL(mrt.kg_fat, 0) AS received_kg_fat,
			IFNULL(mrt.kg_snf, 0) AS received_kg_snf,
			IFNULL(d.kg, 0) AS diff_kg, IFNULL(d.kg_fat, 0) AS diff_kg_fat, IFNULL(d.kg_snf, 0) AS diff_kg_snf
		FROM `tabTanker Inward` ti
		LEFT JOIN (
			SELECT parent, SUM(qty_in_kg) AS kg, SUM(kg_fat) AS kg_fat, SUM(kg_snf) AS kg_snf
			FROM `tabMilk Received From Tanker`
			WHERE parenttype = 'Tanker Inward' AND parentfield = 'milk_received_from_tanker'
			GROUP BY parent
		) mrt ON mrt.parent = ti.name
		LEFT JOIN (
			SELECT parent, SUM(qty_in_kg) AS kg, SUM(kg_fat) AS kg_fat, SUM(kg_snf) AS kg_snf
			FROM `tabDifference of DCS and Tanker Milk Received`
			WHERE parenttype = 'Tanker Inward' AND parentfield = 'difference_of_dcs_and_tanker_milk_received'
			GROUP BY parent
		) d ON d.parent = ti.name
		WHERE {" AND ".join(conditions)}
		ORDER BY ti.tanker_inward_date, ti.dcs, ti.name
		""",
		filters,
		as_dict=True,
	)


def make_row(ti):
	depot_kg = flt(ti.si_qty_in_kg) - flt(ti.sr_qty_in_kg)
	row = frappe._dict(
		id=ti.name,
		date=ti.tanker_inward_date,
		dcs=ti.dcs,
		period=f"{frappe.format(ti.from_date, 'Date')} {ti.from_shift or ''} - "
		f"{frappe.format(ti.to_date, 'Date')} {ti.to_shift or ''}",
		# Collected = DCS milk + CP tankers (total_qty_in_kg already holds both)
		collected_kg=flt(ti.total_qty_in_kg),
		collected_kg_fat=flt(ti.kg_fat),
		collected_kg_snf=flt(ti.kg_snf),
		collected_amount=flt(ti.collected_amount) + flt(ti.cp_amount),
		depot_kg=depot_kg,
		depot_amount=flt(ti.depot_sale_amount) - flt(ti.depot_return_amount),
		expected_kg=flt(ti.total_qty_in_kg) - depot_kg,
		expected_kg_fat=flt(ti.kg_fat) - flt(ti.si_kg_fat) + flt(ti.sr_kg_fat),
		expected_kg_snf=flt(ti.kg_snf) - flt(ti.si_kg_snf) + flt(ti.sr_kg_snf),
		expected_amount=flt(ti.expected_amount),
		received_kg=flt(ti.received_kg),
		received_kg_fat=flt(ti.received_kg_fat),
		received_kg_snf=flt(ti.received_kg_snf),
		received_amount=flt(ti.received_amount),
		diff_kg=flt(ti.diff_kg),
		diff_kg_fat=flt(ti.diff_kg_fat),
		diff_kg_snf=flt(ti.diff_kg_snf),
		diff_fat_amount=flt(ti.diff_fat_amount),
		diff_snf_amount=flt(ti.diff_snf_amount),
		diff_amount=flt(ti.difference_amount),
		fat_rate=flt(ti.fat_rate),
		snf_rate=flt(ti.snf_rate),
		rate_source=ti.rate_source or _("Not worked out"),
		loss_above_tolerance=ti.loss_above_tolerance,
	)
	set_derived(row)
	return row


def set_derived(row):
	"""Litre, weighted FAT/SNF %, and per KG / per litre value, from the summed fields."""
	for stage in STAGES:
		row[f"{stage}_litre"] = kg_to_litre(row[f"{stage}_kg"])
		if stage != "diff":
			kg = row[f"{stage}_kg"]
			row[f"{stage}_fat"] = row[f"{stage}_kg_fat"] / kg * 100 if kg else 0
			row[f"{stage}_snf"] = row[f"{stage}_kg_snf"] / kg * 100 if kg else 0
	# FAT/SNF % difference = received % minus expected %
	row.diff_fat = row.received_fat - row.expected_fat if row.received_kg else 0
	row.diff_snf = row.received_snf - row.expected_snf if row.received_kg else 0
	row.received_per_kg = row.received_amount / row.received_kg if row.received_kg else 0
	row.received_per_litre = row.received_amount / row.received_litre if row.received_litre else 0


DIFF_SUM_FIELDS = ("diff_kg", "diff_litre", "diff_kg_fat", "diff_kg_snf", "diff_fat_amount", "diff_snf_amount", "diff_amount")


def get_total_rows(rows):
	"""One Total row for every column. Under it, the difference columns split into
	all gains (positive values) and all losses (negative values); Gain + Loss = Total in each column."""
	if not rows:
		return []

	total = frappe._dict(id=_("Total ({0} inwards)").format(len(rows)), is_total=1)
	for field in SUM_FIELDS:
		total[field] = sum(flt(r.get(field)) for r in rows)
	set_derived(total)
	total.loss_above_tolerance = sum(flt(r.loss_above_tolerance) for r in rows)

	gain = frappe._dict(id=_("Total Gain"), is_total=1)
	loss = frappe._dict(id=_("Total Loss"), is_total=1)
	for field in DIFF_SUM_FIELDS:
		gain[field] = sum(flt(r.get(field)) for r in rows if flt(r.get(field)) > 0)
		loss[field] = sum(flt(r.get(field)) for r in rows if flt(r.get(field)) < 0)
	return [total, gain, loss]


# Columns shown in the Summary view, in this order; Detailed shows every column
SUMMARY_COLUMNS = (
	"id", "date", "dcs",
	"expected_kg", "expected_fat", "expected_snf",
	"received_kg", "received_fat", "received_snf",
	"diff_kg", "diff_kg_fat", "diff_kg_snf",
	"collected_amount", "diff_amount", "loss_above_tolerance",
)


def get_columns(show=None):
	columns = get_all_columns()
	if show == "Detailed":
		return columns
	by_name = {c["fieldname"]: c for c in columns}
	return [by_name[name] for name in SUMMARY_COLUMNS]


def get_all_columns():
	columns = [
		{"label": _("Tanker Inward"), "fieldname": "id", "fieldtype": "Link", "options": "Tanker Inward", "width": 180},
		{"label": _("Inward Date"), "fieldname": "date", "fieldtype": "Date", "width": 140},
		{"label": _("DCS / BMC"), "fieldname": "dcs", "fieldtype": "Link", "options": "Warehouse", "width": 200},
		{"label": _("Milk Period"), "fieldname": "period", "fieldtype": "Data", "width": 240},
	]

	def stage_columns(prefix, title):
		return [
			{"label": _("{0} KG").format(title), "fieldname": f"{prefix}_kg", "fieldtype": "Float", "precision": 2, "width": 150},
			{"label": _("{0} Litre").format(title), "fieldname": f"{prefix}_litre", "fieldtype": "Float", "precision": 2, "width": 150},
			{"label": _("{0} FAT %").format(title), "fieldname": f"{prefix}_fat", "fieldtype": "Float", "precision": 2, "width": 140},
			{"label": _("{0} SNF %").format(title), "fieldname": f"{prefix}_snf", "fieldtype": "Float", "precision": 2, "width": 140},
			{"label": _("{0} KG FAT").format(title), "fieldname": f"{prefix}_kg_fat", "fieldtype": "Float", "precision": 3, "width": 150},
			{"label": _("{0} KG SNF").format(title), "fieldname": f"{prefix}_kg_snf", "fieldtype": "Float", "precision": 3, "width": 150},
		]

	columns += stage_columns("collected", _("Collected"))
	columns.append({"label": _("Collected Amount (Paid)"), "fieldname": "collected_amount", "fieldtype": "Currency", "width": 180})
	columns += [
		{"label": _("Depot Sale (net) KG"), "fieldname": "depot_kg", "fieldtype": "Float", "precision": 2, "width": 160},
		{"label": _("Depot Sale (net) Amount"), "fieldname": "depot_amount", "fieldtype": "Currency", "width": 180},
	]
	columns += stage_columns("expected", _("Expected"))
	columns.append({"label": _("Expected Amount"), "fieldname": "expected_amount", "fieldtype": "Currency", "width": 180})
	columns += stage_columns("received", _("Received"))
	columns += [
		{"label": _("Received Amount"), "fieldname": "received_amount", "fieldtype": "Currency", "width": 180},
		{"label": _("Received Per KG"), "fieldname": "received_per_kg", "fieldtype": "Currency", "width": 150},
		{"label": _("Received Per Litre"), "fieldname": "received_per_litre", "fieldtype": "Currency", "width": 150},
	]
	columns += stage_columns("diff", _("Diff"))
	columns += [
		{"label": _("FAT Rate / KG"), "fieldname": "fat_rate", "fieldtype": "Currency", "width": 150},
		{"label": _("SNF Rate / KG"), "fieldname": "snf_rate", "fieldtype": "Currency", "width": 150},
		{"label": _("Rate Source"), "fieldname": "rate_source", "fieldtype": "Data", "width": 180},
		{"label": _("Diff FAT Amount"), "fieldname": "diff_fat_amount", "fieldtype": "Currency", "width": 170},
		{"label": _("Diff SNF Amount"), "fieldname": "diff_snf_amount", "fieldtype": "Currency", "width": 170},
		{"label": _("Diff Amount"), "fieldname": "diff_amount", "fieldtype": "Currency", "width": 170},
		{"label": _("Loss Above Tolerance"), "fieldname": "loss_above_tolerance", "fieldtype": "Int", "width": 150},
	]
	return columns
