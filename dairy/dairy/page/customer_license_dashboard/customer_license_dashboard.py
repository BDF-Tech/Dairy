import frappe
from frappe.utils import add_months, cint, date_diff, getdate, today

# ---------------------------------------------------------------------------
# License & Agreement Dashboard
#
# One expiry view over three sources:
#   1. Customer   - FSSAI licence (custom fields food_license_number / _validity)
#   2. Vehicle    - Insurance (policy_no / end_date), Pollution, Fitness
#   3. License and Agreement - everything else (own licences, agreements, AMC...)
#
# Every row carries a Category and a Type so the page can filter on them.
#
# Status buckets (relative to today):
#   Expired        expiry <  today                       -> red
#   Expiring Soon  today <= expiry <= today + 3 months   -> yellow
#   Valid          expiry >  today + 3 months            -> green
#   Not Set        number recorded but no expiry date    -> grey
#
# Lists use frappe.get_list so the user's role / user permissions apply.
# ---------------------------------------------------------------------------

EXPIRING_WINDOW_MONTHS = 3

# (type label, number field, start field, expiry field, extra field + label)
VEHICLE_DOCS = [
	("Vehicle Insurance", "policy_no", "start_date", "end_date", ("insurance_company", "Insurer")),
	("Pollution (PUC)", "custom_pollution", None, "custom_pollution_validity", None),
	("Fitness", "custom_fitness", None, "custom_fitness_validity", None),
]


def _status(expiry, cutoff, now):
	if not expiry:
		return "Not Set"
	if expiry < now:
		return "Expired"
	if expiry <= cutoff:
		return "Expiring Soon"
	return "Valid"


def _row(**kw):
	kw.setdefault("start_date", None)
	kw.setdefault("customer_group", None)
	kw.setdefault("route", None)
	kw.setdefault("disabled", 0)
	kw.setdefault("extra", [])
	return frappe._dict(kw)


def _customer_rows(include_disabled, include_unset):
	filters = {} if include_disabled else {"disabled": 0}
	or_filters = None
	if not include_unset:
		or_filters = [["food_license_number", "is", "set"], ["food_license_validity", "is", "set"]]
	customers = frappe.get_list(
		"Customer",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name", "customer_name", "customer_group", "custom_route_master as route",
			"disabled", "food_license_number", "food_license_validity",
		],
		limit_page_length=0,
	)
	return [
		_row(
			ref_doctype="Customer", ref_name=c.name,
			title=c.customer_name or c.name, subtitle=c.name,
			category="Licence", doc_type="FSSAI (Customer)",
			number=c.food_license_number, expiry_date=c.food_license_validity,
			customer_group=c.customer_group, route=c.route, disabled=c.disabled,
			extra=[["Customer Group", c.customer_group], ["Route", c.route]],
		)
		for c in customers
	]


def _vehicle_rows(include_disabled, include_unset):
	fields = {"name", "license_plate", "make", "model", "custom_not_in_use"}
	for _t, num, start, exp, extra in VEHICLE_DOCS:
		fields.update(f for f in (num, start, exp, extra and extra[0]) if f)
	filters = {} if include_disabled else {"custom_not_in_use": 0}
	vehicles = frappe.get_list("Vehicle", filters=filters, fields=list(fields), limit_page_length=0)

	rows = []
	for v in vehicles:
		desc = " ".join(x for x in (v.make, v.model) if x)
		for doc_type, num, start, exp, extra in VEHICLE_DOCS:
			if not include_unset and not (v.get(num) or v.get(exp)):
				continue
			info = [["Vehicle", desc or None]]
			if extra:
				info.append([extra[1], v.get(extra[0])])
			rows.append(_row(
				ref_doctype="Vehicle", ref_name=v.name,
				title=v.license_plate or v.name, subtitle=doc_type,
				category="Vehicle", doc_type=doc_type,
				number=v.get(num), start_date=v.get(start) if start else None,
				expiry_date=v.get(exp), disabled=v.custom_not_in_use, extra=info,
			))
	return rows


def _register_rows(include_disabled):
	filters = {} if include_disabled else {"status": "Active"}
	docs = frappe.get_list(
		"License and Agreement",
		filters=filters,
		fields=[
			"name", "title", "license_type", "category", "document_number", "status",
			"party_type", "party", "issued_by", "location", "start_date", "expiry_date",
		],
		limit_page_length=0,
	)
	return [
		_row(
			ref_doctype="License and Agreement", ref_name=d.name,
			title=d.title, subtitle=d.name + (f" · {d.status}" if d.status != "Active" else ""),
			category=d.category or "Other", doc_type=d.license_type,
			number=d.document_number, start_date=d.start_date, expiry_date=d.expiry_date,
			disabled=0 if d.status == "Active" else 1,
			extra=[
				["Party", d.party or d.issued_by],
				["Location", d.location],
			],
		)
		for d in docs
	]


@frappe.whitelist()
def get_license_overview(include_disabled=0, include_unlicensed=0):
	include_disabled = cint(include_disabled)
	include_unset = cint(include_unlicensed)

	rows = (
		_customer_rows(include_disabled, include_unset)
		+ _vehicle_rows(include_disabled, include_unset)
		+ _register_rows(include_disabled)
	)

	now = getdate(today())
	cutoff = getdate(add_months(now, EXPIRING_WINDOW_MONTHS))

	# Same FSSAI number on several customers is usually a data-entry slip.
	fssai_count = {}
	for r in rows:
		if r.ref_doctype == "Customer" and (r.number or "").strip():
			key = r.number.strip()
			fssai_count[key] = fssai_count.get(key, 0) + 1

	for r in rows:
		expiry = getdate(r.expiry_date) if r.expiry_date else None
		r.status = _status(expiry, cutoff, now)
		r.days_left = date_diff(expiry, now) if expiry else None
		r.duplicate = r.ref_doctype == "Customer" and fssai_count.get((r.number or "").strip(), 0) > 1

	rows.sort(key=lambda r: (r.expiry_date is None, str(r.expiry_date or ""), r.title or ""))

	return {
		"rows": rows,
		"today": str(now),
		"cutoff": str(cutoff),
		"customer_groups": sorted({r.customer_group for r in rows if r.customer_group}),
		"categories": sorted({r.category for r in rows if r.category}),
		"doc_types": sorted({r.doc_type for r in rows if r.doc_type}),
	}
