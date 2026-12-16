import frappe
from frappe import _
from frappe.utils import flt

from dairy.milk_entry.doctype.tanker_inward.tanker_inward import kg_to_litre
from dairy.milk_entry.report.tanker_inward_summary import bulk_inward

# Each stage is reported as KG, Litre, FAT %, SNF %, KG FAT, KG SNF and Amount.
# FAT % and SNF % are always KG FAT / KG x 100, never an average of percentages.
STAGES = ("collected", "expected", "received", "diff")
SUM_FIELDS = (
	[f"{s}_{f}" for s in STAGES for f in ("kg", "litre", "kg_fat", "kg_snf", "amount")]
	+ ["depot_kg", "depot_amount", "diff_fat_amount", "diff_snf_amount"]
	+ [f"{leg}_diff_{f}" for leg in ("cp", "total") for f in ("kg", "kg_fat", "kg_snf", "amount")]
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("Please set From Date and To Date."))
	if filters.inward_type == "Bulk Inward":
		return bulk_inward.execute(filters)

	data = [make_row(inward) for inward in get_inwards(filters)]
	totals = get_total_rows(data)
	summary = get_report_summary(totals[0], filters) if totals else []
	message = (get_journey_table(totals[0], filters) if totals else "") + get_legend()
	return get_columns(filters), data + totals, message, None, summary


def get_leg(filters):
	"""The journey of the inwards listed: CP Collection inwards take milk from a CP to the BMC."""
	return _("CP → BMC") if filters.cp_collection else _("BMC → Plant")


def get_legend():
	"""Collapsed "How it is calculated" box shown above the report."""
	rows = (
		(_("Collected KG / KG FAT / KG SNF"), _("Milk collected from farmers: Milk Entries of the DCS and of the CPs")),
		(_("Collected Amount (Paid)"), _("Amount paid to farmers (Milk Entry Total) at the DCS and the CPs")),
		(_("Depot Sale (net)"), _("Milk sold at the depot - milk returned. Amount = KG FAT x FAT Rate + KG SNF x SNF Rate")),
		(_("CP → BMC gain / loss"), _("What the BMC received from the CPs - what the CPs collected, from the CP Tanker Inwards picked in this inward")),
		(_("Expected"), _("Collected + CP → BMC gain / loss - Depot Sale (net)")),
		(_("Received KG / KG FAT / KG SNF"), _("What was measured in the tanker")),
		(_("FAT % / SNF %"), _("KG FAT / KG x 100 and KG SNF / KG x 100")),
		(_("BMC → Plant KG"), _("Received KG - Expected KG")),
		(_("BMC → Plant KG FAT"), _("Received KG FAT - Expected KG FAT")),
		(_("BMC → Plant KG SNF"), _("Received KG SNF - Expected KG SNF")),
		(_("Gain / Loss Amount"), _("Difference in KG FAT x FAT Rate + difference in KG SNF x SNF Rate. Example: -1.2 x 375 + -1.2 x 250 = -750")),
		(_("Total"), _("CP → BMC gain / loss + BMC → Plant gain / loss")),
		(_("Received Amount (Balance)"), _("Expected Amount + BMC → Plant amount")),
		(_("FAT Rate / SNF Rate"), _("The DCS's Milk Rate, else (for a CP) the BMC's rate, else the default in Farmer Incentive Settings. With no rate, the amount is 0")),
		(_("Loss Above Tolerance"), _("Yes when the KG FAT loss of this inward (not CP → BMC) is more than the Loss Tolerance % of Expected KG FAT")),
		(_("Litre"), _("KG / 1.03")),
	)
	body = "".join(f"<tr><td><b>{label}</b></td><td>{meaning}</td></tr>" for label, meaning in rows)
	return f"""<details>
		<summary style="cursor: pointer;"><b>{_("How is this calculated?")}</b></summary>
		<div style="margin: 8px 0;">{_("Minus (red) = loss, plus (green) = gain.")}</div>
		<table class="table table-bordered table-sm" style="max-width: 900px;">{body}</table>
	</details>"""


def get_report_summary(total, filters):
	"""Cards, in money: Collected - Depot Sale + each step's difference = Balance Received."""
	sign = lambda value: "Green" if value >= 0 else "Red"
	card = lambda label, value, indicator: {"label": label, "value": value, "datatype": "Currency", "indicator": indicator}

	cards = [
		card(_("Collected Amount (Paid)"), total.collected_amount, "Blue"),
		card(_("Depot Sale (net)"), total.depot_amount, "Grey"),
	]
	if not filters.cp_collection:
		cards.append(card(_("CP → BMC Gain / Loss"), total.cp_diff_amount, sign(total.cp_diff_amount)))
	cards.append(card(_("{0} Gain / Loss").format(get_leg(filters)), total.diff_amount, sign(total.diff_amount)))
	if not filters.cp_collection:
		cards.append(card(_("Total Gain / Loss"), total.total_diff_amount, sign(total.total_diff_amount)))
	cards.append(card(_("Balance Received"), total.received_amount, "Blue"))
	return cards


def get_journey_table(total, filters):
	"""How the collected milk became the balance, step by step, in KG, KG FAT, KG SNF and money."""
	fields = ("kg", "kg_fat", "kg_snf", "amount")
	stage = lambda prefix: [flt(total.get(f"{prefix}_{field}")) for field in fields]
	collected, cp_diff, diff, received = stage("collected"), stage("cp_diff"), stage("diff"), stage("received")
	# What is neither collected, lost nor received was sold at the depot
	depot = [c + l + d - r for c, l, d, r in zip(collected, cp_diff, diff, received)]

	rows = [(_("Collected from farmers"), collected, False)]
	if not filters.cp_collection:
		rows.append((_("CP → BMC gain / loss"), cp_diff, True))
	if abs(depot[0]) > 0.005 or abs(depot[3]) > 0.005:
		rows.append((_("Depot sale (less)"), [-value for value in depot], False))
	rows.append((_("{0} gain / loss").format(get_leg(filters)), diff, True))
	rows.append((_("Balance received"), received, False))
	if not filters.cp_collection:
		rows.append((_("Total gain / loss"), [a + b for a, b in zip(cp_diff, diff)], True))

	def cell(value, signed, currency):
		colour = ("var(--red-600)" if value < 0 else "var(--green-600)") if signed and round(value, 2) else "inherit"
		text = frappe.utils.fmt_money(value, precision=2, currency=currency)
		return f'<td class="text-right" style="color: {colour};">{text}</td>'

	currency = frappe.db.get_default("currency")
	body = "".join(
		f"<tr><td><b>{label}</b></td>"
		+ "".join(cell(value, signed, currency if field == "amount" else None) for field, value in zip(fields, values))
		+ "</tr>"
		for label, values, signed in rows
	)
	head = "".join(f'<th class="text-right">{label}</th>' for label in (_("KG"), _("KG FAT"), _("KG SNF"), _("Amount")))
	return f"""<table class="table table-bordered table-sm" style="max-width: 900px;">
		<thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table>"""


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
			-- A CP inward is the CP to BMC step itself, so it has no earlier step
			IF(ti.cp_collection = 1, 0, ti.cp_diff_kg) AS cp_diff_kg,
			IF(ti.cp_collection = 1, 0, ti.cp_diff_kg_fat) AS cp_diff_kg_fat,
			IF(ti.cp_collection = 1, 0, ti.cp_diff_kg_snf) AS cp_diff_kg_snf,
			IF(ti.cp_collection = 1, 0, ti.cp_diff_amount) AS cp_diff_amount,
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
		# Collected = DCS milk + CP milk as collected from farmers. The inward holds the CP milk
		# as received at the BMC, so the CP to BMC difference is taken back out.
		collected_kg=flt(ti.total_qty_in_kg) - flt(ti.cp_diff_kg),
		collected_kg_fat=flt(ti.kg_fat) - flt(ti.cp_diff_kg_fat),
		collected_kg_snf=flt(ti.kg_snf) - flt(ti.cp_diff_kg_snf),
		collected_amount=flt(ti.collected_amount) + flt(ti.cp_amount) - flt(ti.cp_diff_amount),
		cp_diff_kg=flt(ti.cp_diff_kg),
		cp_diff_kg_fat=flt(ti.cp_diff_kg_fat),
		cp_diff_kg_snf=flt(ti.cp_diff_kg_snf),
		cp_diff_amount=flt(ti.cp_diff_amount),
		total_diff_kg=flt(ti.cp_diff_kg) + flt(ti.diff_kg),
		total_diff_kg_fat=flt(ti.cp_diff_kg_fat) + flt(ti.diff_kg_fat),
		total_diff_kg_snf=flt(ti.cp_diff_kg_snf) + flt(ti.diff_kg_snf),
		total_diff_amount=flt(ti.cp_diff_amount) + flt(ti.difference_amount),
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


DIFF_SUM_FIELDS = ("diff_kg", "diff_litre", "diff_kg_fat", "diff_kg_snf", "diff_fat_amount", "diff_snf_amount", "diff_amount",
	"cp_diff_kg", "cp_diff_kg_fat", "cp_diff_kg_snf", "cp_diff_amount",
	"total_diff_kg", "total_diff_kg_fat", "total_diff_kg_snf", "total_diff_amount")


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
SUMMARY_STAGES = (
	"id", "date", "dcs",
	"expected_kg", "expected_fat", "expected_snf",
	"received_kg", "received_fat", "received_snf",
)
SUMMARY_COLUMNS = SUMMARY_STAGES + (
	"cp_diff_kg_fat", "cp_diff_amount",
	"diff_kg_fat", "diff_amount",
	"total_diff_kg", "total_diff_kg_fat", "total_diff_amount", "loss_above_tolerance",
)
CP_SUMMARY_COLUMNS = SUMMARY_STAGES + (
	"diff_kg", "diff_kg_fat", "diff_kg_snf", "collected_amount", "diff_amount", "loss_above_tolerance",
)


def get_columns(filters):
	columns = get_all_columns(get_leg(filters))
	if filters.cp_collection:
		# These inwards are the CP to BMC step themselves
		columns = [c for c in columns if not c["fieldname"].startswith(("cp_diff_", "total_diff_"))]
	if filters.show == "Detailed":
		return columns
	by_name = {c["fieldname"]: c for c in columns}
	return [by_name[name] for name in (CP_SUMMARY_COLUMNS if filters.cp_collection else SUMMARY_COLUMNS)]


def difference_columns(prefix, title):
	return [
		{"label": _("{0} KG").format(title), "fieldname": f"{prefix}_kg", "fieldtype": "Float", "precision": 2, "width": 150},
		{"label": _("{0} KG FAT").format(title), "fieldname": f"{prefix}_kg_fat", "fieldtype": "Float", "precision": 3, "width": 180},
		{"label": _("{0} KG SNF").format(title), "fieldname": f"{prefix}_kg_snf", "fieldtype": "Float", "precision": 3, "width": 180},
		{"label": _("{0} Amount").format(title), "fieldname": f"{prefix}_amount", "fieldtype": "Currency", "width": 180},
	]


def get_all_columns(leg):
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
	columns += difference_columns("cp_diff", _("CP → BMC"))
	columns += stage_columns("diff", leg)
	columns += [
		{"label": _("FAT Rate / KG"), "fieldname": "fat_rate", "fieldtype": "Currency", "width": 150},
		{"label": _("SNF Rate / KG"), "fieldname": "snf_rate", "fieldtype": "Currency", "width": 150},
		{"label": _("Rate Source"), "fieldname": "rate_source", "fieldtype": "Data", "width": 180},
		{"label": _("{0} FAT Amount").format(leg), "fieldname": "diff_fat_amount", "fieldtype": "Currency", "width": 170},
		{"label": _("{0} SNF Amount").format(leg), "fieldname": "diff_snf_amount", "fieldtype": "Currency", "width": 170},
		{"label": _("{0} Amount").format(leg), "fieldname": "diff_amount", "fieldtype": "Currency", "width": 180},
		{"label": _("Loss Above Tolerance"), "fieldname": "loss_above_tolerance", "fieldtype": "Int", "width": 150},
	]
	at = [c["fieldname"] for c in columns].index("loss_above_tolerance")
	columns[at:at] = difference_columns("total_diff", _("Total"))
	return columns
