import re
from statistics import median

import frappe
from frappe.utils import add_days, cint, date_diff, flt, getdate, today

from dairy.dairy.page.vehicle_expense_dashboard.service_analysis import analyse

# ---------------------------------------------------------------------------
# Vehicle Fuel and Service Dashboard, from "BDF Vehicle Log" (Fuel Refill / Service).
#
# Date   : Entry Date. Logs before Nov 2025 have no Entry Date, so Date is used for them.
# Amount : submitted logs only. Drafts are listed separately and never added to a total.
# Average: total km / total litres, only from fills with a believable reading. A fill whose km/l is
#          under half or over double the vehicle's own normal is listed as Wrong KM and left out.
# Normal : the vehicle's middle km/l over the 12 months before the selected period.
# ---------------------------------------------------------------------------

DOCTYPE = "BDF Vehicle Log"
NORMAL_DAYS = 365
MIN_FILLS_FOR_NORMAL = 10
EXPIRY_WARNING_DAYS = 30
MAX_KM_GAP = 1000

FIELDS = [
	"name", "type", "docstatus", "vehicle", "entry_date", "date", "creation", "supplier", "supplier_name",
	"route_cost_center", "invoice_reference", "fuel_qty", "fuel_price", "total_fuel_amount", "purchase_invoice",
	"last_odometer_reading", "current_odometer_reading", "service_kilometer", "total_amount",
]  # fmt: skip


def _logs(filters):
	# get_list: Role Permission Manager and user permissions decide which logs are shown
	return frappe.get_list(DOCTYPE, filters=filters, fields=FIELDS, limit_page_length=0)


def _submitted(from_date, to_date):
	between = ["between", [from_date, to_date]]
	return _logs({"docstatus": 1, "entry_date": between}) + _logs(
		{"docstatus": 1, "entry_date": ["is", "not set"], "date": between}
	)


def _is_generator(name, vehicle):
	return vehicle.get("custom_type") == "DG" or bool(
		re.search(r"\bdg\b", f"{name} {vehicle.get('make') or ''}", re.IGNORECASE)
	)


def _prepare(log, vehicles):
	log.day = getdate(log.entry_date or log.date or log.creation)
	log.issues = []
	log.generator = _is_generator(log.vehicle, vehicles.get(log.vehicle) or {})
	log.km = log.kmpl = 0
	if log.type == "Fuel Refill":
		log.amount = flt(log.total_fuel_amount) or flt(log.fuel_qty) * flt(log.fuel_price)
		last, current = cint(log.last_odometer_reading), cint(log.current_odometer_reading)
		if not log.generator and last and current > last and flt(log.fuel_qty):
			log.km = current - last
			log.kmpl = log.km / flt(log.fuel_qty)
	else:
		log.amount = flt(log.total_amount)
	return log


def _believable(kmpl, normal):
	return bool(kmpl and normal and normal / 2 <= kmpl <= normal * 2)


def _mark_fuel_issues(fuel, reference):
	slips, previous = {}, {}
	for r in sorted(fuel, key=lambda r: (r.day, cint(r.current_odometer_reading), r.creation)):
		if r.day > getdate(today()):
			r.issues.append("Future Date")
		if not r.generator:
			if not r.km:
				r.issues.append("KM Missing")
			elif reference.get(r.vehicle) and not _believable(r.kmpl, reference[r.vehicle]):
				r.issues.append("Wrong KM")
			# The reading should start where this vehicle's last fill ended; if not, it is often the wrong vehicle
			# The last two fills are compared, so the correct entry after a wrong one is not marked too
			if r.km:
				ends = previous.setdefault(r.vehicle, [])
				if ends and all(abs(cint(r.last_odometer_reading) - end) > MAX_KM_GAP for end in ends[-2:]):
					r.issues.append("KM Not Continuing")
				ends.append(cint(r.current_odometer_reading))
		slip = (r.invoice_reference or "").strip().lower()
		if slip:
			slips.setdefault((r.supplier, slip), []).append(r)
	for same in slips.values():
		if len(same) > 1:
			for r in same:
				r.issues.append("Same Slip")


def _expiries(vehicles):
	rows = []
	for v in vehicles.values():
		if v.custom_not_in_use:
			continue
		for field, label in (
			("end_date", "Insurance"),
			("custom_pollution_validity", "PUC"),
			("custom_fitness_validity", "Fitness"),
		):
			if v.get(field):
				days = date_diff(v.get(field), today())
				if days <= EXPIRY_WARNING_DAYS:
					rows.append({"vehicle": v.name, "document": label, "date": v.get(field), "days": days})
	return sorted(rows, key=lambda d: d["days"])


def _service_items(names):
	"""Rows of logs the user is already allowed to read"""
	items = {}
	if names:
		for d in frappe.get_all(
			"BDF Vehicle Service",
			filters={"parenttype": DOCTYPE, "parent": ["in", names]},
			fields=["parent", "service_item", "amount"],
			order_by="parent, idx",
		):
			items.setdefault(d.parent, []).append({"item": d.service_item, "amount": flt(d.amount)})
	return items


def _attach_details(rows):
	names = [r.name for r in rows]
	if not names:
		return
	# Children and photos of logs the user is already allowed to read
	items, invoices, photos = _service_items(names), {}, {}
	for d in frappe.get_all(
		"BDF Vehicle Service PI",
		filters={"parenttype": DOCTYPE, "parent": ["in", names]},
		fields=["parent", "purchase_invoice"],
	):
		invoices.setdefault(d.parent, []).append(d.purchase_invoice)
	for d in frappe.get_all(
		"File",
		filters={"attached_to_doctype": DOCTYPE, "attached_to_name": ["in", names]},
		fields=["attached_to_name", "file_url"],
	):
		photos.setdefault(d.attached_to_name, []).append(d.file_url)
	for r in rows:
		r.service_items = items.get(r.name, [])
		r.invoices = [x for x in [r.purchase_invoice, *invoices.get(r.name, [])] if x]
		r.photos = photos.get(r.name, [])


def _vehicle_summary(rows, normal, reference):
	out = {}
	for r in rows:
		v = out.setdefault(
			r.vehicle,
			frappe._dict(
				vehicle=r.vehicle, generator=r.generator, fuel=0, litres=0, fills=0, service=0, services=0,
				km=0, _litres=0, _cost=0, good_fills=0,
			),  # fmt: skip
		)
		if r.type != "Fuel Refill":
			v.service += r.amount
			v.services += 1
			continue
		v.fuel += r.amount
		v.litres += flt(r.fuel_qty)
		v.fills += 1
		if _believable(r.kmpl, reference.get(r.vehicle)):
			v.km += r.km
			v._litres += flt(r.fuel_qty)
			v._cost += r.amount
			v.good_fills += 1
	for v in out.values():
		litres, cost = v.pop("_litres"), v.pop("_cost")
		v.kmpl = v.km / litres if litres else 0
		v.fuel_per_km = cost / v.km if v.km else 0
		v.normal = normal.get(v.vehicle) or 0
		v.change = (v.kmpl - v.normal) / v.normal * 100 if v.kmpl and v.normal else None
	return sorted(out.values(), key=lambda v: -(v.fuel + v.service))


@frappe.whitelist()
def get_vehicle_overview(from_date, to_date):
	from_date, to_date = getdate(from_date), getdate(to_date)
	if from_date > to_date:
		frappe.throw(frappe._("From Date cannot be after To Date"))

	vehicles = {}
	if frappe.has_permission("Vehicle", "read"):
		vehicles = {
			v.name: v
			for v in frappe.get_list(
				"Vehicle",
				fields=[
					"name", "make", "model", "custom_type", "custom_not_in_use", "end_date",
					"custom_pollution_validity", "custom_fitness_validity",
				],
				limit_page_length=0,
			)  # fmt: skip
		}

	rows = [_prepare(r, vehicles) for r in _submitted(from_date, to_date)]
	before = [
		_prepare(r, vehicles)
		for r in _submitted(add_days(from_date, -NORMAL_DAYS), add_days(from_date, -1))
	]
	drafts = [_prepare(r, vehicles) for r in _logs({"docstatus": 0})]

	def middle(logs):
		found = {}
		for r in logs:
			if r.kmpl:
				found.setdefault(r.vehicle, []).append(r.kmpl)
		return {v: median(x) for v, x in found.items() if len(x) >= MIN_FILLS_FOR_NORMAL}

	normal = middle(before)
	# A new vehicle has no earlier readings, so its readings are checked against this period
	reference = {**middle(rows), **normal}

	_mark_fuel_issues([r for r in rows if r.type == "Fuel Refill"], reference)
	_attach_details(rows + drafts)

	# Expense of the same number of days just before the period, per vehicle
	days = date_diff(to_date, from_date) + 1
	previous = {}
	if days <= NORMAL_DAYS:
		for r in before:
			if r.day >= getdate(add_days(from_date, -days)):
				previous[r.vehicle] = previous.get(r.vehicle, 0) + r.amount

	months = {}
	for r in rows:
		m = months.setdefault(
			r.day.strftime("%Y-%m"),
			{"fuel": 0, "service": 0, "litres": 0, "fills": 0, "services": 0},
		)
		if r.type == "Fuel Refill":
			m["fuel"] += r.amount
			m["litres"] += flt(r.fuel_qty)
			m["fills"] += 1
		else:
			m["service"] += r.amount
			m["services"] += 1

	keep = (
		"name", "type", "vehicle", "day", "amount", "supplier_name", "supplier", "route_cost_center",
		"invoice_reference", "fuel_qty", "fuel_price", "last_odometer_reading", "current_odometer_reading",
		"service_kilometer", "km", "kmpl", "issues", "service_items", "invoices", "photos",
	)  # fmt: skip

	def slim(logs):
		logs.sort(key=lambda r: (r.day, r.creation), reverse=True)
		return [{k: r.get(k) for k in keep} for r in logs]

	summary = _vehicle_summary(rows, normal, reference)
	types = {
		# Type on the Vehicle master; a generator without a type is still a DG
		name: (v.custom_type or "").strip() or ("DG" if _is_generator(name, v) else "")
		for name, v in vehicles.items()
	}
	year = [r for r in before + rows if r.day > getdate(add_days(to_date, -365))]

	return {
		"vehicles": summary,
		"service": analyse(
			year,
			_service_items([r.name for r in year if r.type == "Service"]),
			vehicles,
			types,
			reference,
			_believable,
			{v.vehicle: v.change for v in summary if v.good_fills >= 3},
			to_date,
		),
		"months": [{"month": k, **months[k]} for k in sorted(months)],
		"rows": slim(rows),
		"drafts": slim(drafts),
		"expiries": _expiries(vehicles),
		"types": types,
		"days": days,
		"previous": previous if days <= NORMAL_DAYS else None,
	}
