import re
from statistics import median

import frappe
from frappe.utils import cint, date_diff, flt

# ---------------------------------------------------------------------------
# Which vehicle takes more service, and what the entries suggest as the reason.
#
# Always 12 months up to the To Date: service is irregular, so one month says nothing.
# KM      : litres filled x the vehicle's own average, so fills with a missing KM still count.
# Compared: per 1,000 km, with the middle value of similar vehicles (same Type; all pickups together).
#           A type with fewer than 3 vehicles is compared with every vehicle.
# Reasons are pointers from the numbers, not a mechanic's finding.
# ---------------------------------------------------------------------------

# Item names are typed by hand, in many spellings. The first match wins, so the order matters.
WORK = [
	("Body and paint", r"\bdent|paint|fabricat|radium|door|glass|bonnet|mudg|mirror|garnish|handle"),
	("Brakes", r"br[ae]+c?k|kit pad|shoe|wheel cyl|wc assy|disk (rot|set)"),
	("Clutch", r"clutch|cltuch|csc assy"),
	("Steering", r"steering|strg|tie rod|tryroa?d|t r end|king pin|taan rod|tochan"),
	("Engine oil", r"engine oil|all fleet|maximile (ultra(?! cool)|elite|syntec)|e700|turbo\+7|life max green"),
	("Tyres and wheels", r"tyre|new tube|tube opening|stephen|stepn|^wheels?$|wheel (all?i|ass)"),
	("Cooling system", r"radiator|water pump|thermostat|egr cool"),
	(
		"Filters, coolant and small oils",
		r"filter|cool[ea]nt|ultra cool|gre?a?s[ei]|\boil\b(?!.*(seal|pump|switch))|80w90|85w140|ep ?90|urea|"
		r"\bdef\b|waste|cotta?n|fluid|valvoline",
	),
	(
		"Gearbox and axle",
		r"gear|crown|q ?box|\bhub\b|sa[fp]+[ah]+[td]|cent(re|er) be|uni joint|differential|counter|sync|5th gare",
	),
	(
		"Suspension",
		r"kamani|shak|shackle|jhulla|patta|patti|^jai \d|leaf|spring|shocker|silent|\bbush|cent(re|er) bolt|balance rod",
	),
	(
		"Battery and electrical",
		r"batter|wiring|harness|head ?l|bulb|light|relay|fuse|horn|sensor|\bself\b|armature|switch|wire|"
		r"electri|scantool|diagnos|lamp|\bh4\b|led\b|jointer",
	),
	(
		"Engine and fuel system",
		r"engine|piston|turbo|cylinder|gasket|timing|head bolt|valve|fuel|diesel|injector|nozzle|egr|fip|dpf|"
		r"block|cam|conrod|c rod|main bearing|mounting|front pipe|fornt pipe|exhaust|air lock|belt",
	),
	("Labour and checkup", r"labou?r|check ?up|service|25 point"),
]

# What repeated work of one kind usually points to
CHECK = {
	"Brakes": "hard braking, overloading, or poor quality pads",
	"Clutch": "driving with the foot on the clutch, or overloading",
	"Steering": "bad roads, or wheel alignment",
	"Tyres and wheels": "overloading, wrong air pressure, or wheel alignment",
	"Cooling system": "engine heating, or a leak",
	"Gearbox and axle": "overloading, or oil not changed on time",
	"Suspension": "overloading, or bad roads",
	"Battery and electrical": "the alternator, or loose wiring",
	"Engine and fuel system": "engine health, or fuel quality",
	"Body and paint": "accidents, or rough use",
}

HIGH = 1.3  # 30% above similar vehicles
BIG_JOB_SHARE = 0.3
MIN_REPEATS = 4
MIN_REPEAT_AMOUNT = 5000
MAIN_WORK_SHARE = 0.2
OLD_YEARS = 5
OLD_KM = 400000


def work_type(item):
	for label, pattern in WORK:
		if re.search(pattern, item or "", re.IGNORECASE):
			return label
	return "Other parts"


def _group(vehicle_type):
	return "Pickup" if (vehicle_type or "").lower().endswith("pickup") else vehicle_type or ""


def _middle(values):
	values = [v for v in values if v]
	return median(values) if values else 0


def _collect(logs, items, vehicles, types, reference, believable):
	out = {}
	for r in logs:
		v = out.setdefault(
			r.vehicle,
			frappe._dict(
				vehicle=r.vehicle, generator=r.generator, amount=0, entries=0, days=set(), litres=0, good_km=0,
				good_litres=0, work={}, jobs=[], oil=[], readings=[], odometer=0, fills=[],
			),  # fmt: skip
		)
		if r.type == "Fuel Refill":
			v.litres += flt(r.fuel_qty)
			if believable(r.kmpl, reference.get(r.vehicle)):
				v.good_km += r.km
				v.good_litres += flt(r.fuel_qty)
				v.fills.append((r.day, r.km))
				v.readings.append((r.day, cint(r.current_odometer_reading)))
			continue
		v.amount += r.amount
		v.entries += 1
		v.days.add(r.day)
		for d in items.get(r.name, []):
			kind = work_type(d["item"])
			w = v.work.setdefault(kind, {"amount": 0, "days": set()})
			w["amount"] += d["amount"]
			w["days"].add(r.day)
			v.jobs.append((d["amount"], d["item"], r.day))
			if kind == "Engine oil":
				v.oil.append(r.day)
	for v in out.values():
		trusted = v.good_litres and v.good_litres >= v.litres * 0.4
		v.km = v.good_km / v.good_litres * v.litres if trusted else 0
		v.per_1000 = v.amount / v.km * 1000 if v.km else 0
		# Middle of the last readings, so one wrongly typed KM does not count
		v.odometer = cint(_middle([km for day, km in sorted(v.readings)[-7:]]))
		v.group = _group(types.get(v.vehicle))
		year = re.search(r"\b(20\d\d)\b", str((vehicles.get(v.vehicle) or {}).get("model") or ""))
		v.year = cint(year.group(1)) if year else 0
	return out


def _times(work, kind, v):
	return len(work[kind]["days"]) / v.km * 10000 if v.km and kind in work else 0


def _reasons(v, similar, to_date, change):
	reasons = []
	usual_km = _middle([s.km for s in similar])
	if v.km and usual_km and v.km >= usual_km * HIGH:
		reasons.append(["Runs more", f"about {_n(v.km)} km in the year, similar vehicles about {_n(usual_km)} km"])

	told = set()
	big = max(v.jobs, default=None)
	if big and big[0] >= v.amount * BIG_JOB_SHARE and big[0] >= 5000:
		reasons.append(["One big job", f"{big[1]} for ₹ {_n(big[0])} on {big[2]:%d %b %Y}, {big[0] / v.amount:.0%} of the total"])
		told.add(work_type(big[1]))

	repeated = []
	for kind, w in v.work.items():
		times = len(w["days"])
		if kind not in CHECK or kind in told or times < MIN_REPEATS or w["amount"] < MIN_REPEAT_AMOUNT:
			continue
		usual = _middle([_times(s.work, kind, s) for s in similar])
		mine = _times(v.work, kind, v)
		if not v.km or not usual or mine >= usual * HIGH:
			repeated.append((w["amount"], kind, times))
	for amount, kind, times in sorted(repeated, reverse=True)[:2]:
		reasons.append(["Same work again and again", f"{kind} {times} times, ₹ {_n(amount)}. Check {CHECK[kind]}"])
		told.add(kind)

	main = max(((w["amount"], kind) for kind, w in v.work.items() if kind in CHECK), default=None)
	if main and main[1] not in told and main[0] >= max(v.amount * MAIN_WORK_SHARE, MIN_REPEAT_AMOUNT):
		reasons.append(["Where the money went", f"{main[1]}, ₹ {_n(main[0])}, {main[0] / v.amount:.0%} of the total"])

	age = to_date.year - v.year if v.year else 0
	if age >= OLD_YEARS or v.odometer >= OLD_KM:
		parts = [f"{v.year} model" if v.year else "", f"{_n(v.odometer)} km on the meter" if v.odometer else ""]
		reasons.append(["Older vehicle", ", ".join(p for p in parts if p)])

	if change is not None and change <= -10:
		reasons.append(["Fuel average is also down", f"{-change:.0f}% below its usual, so have the engine and brakes checked"])
	return reasons


def _n(value):
	"""1234567 -> 12,34,567"""
	text = str(round(value))
	head, tail = text[:-3], text[-3:]
	return (re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head) + "," + tail) if head else tail


def _oil_gaps(v):
	"""KM run between engine oil changes. Bills within 15 days of each other are one change."""
	changes = []
	for day in sorted(set(v.oil)):
		if not changes or date_diff(day, changes[-1]) > 15:
			changes.append(day)
	gaps = [sum(km for day, km in v.fills if a < day <= b) for a, b in zip(changes, changes[1:])]
	since = sum(km for day, km in v.fills if day > changes[-1]) if changes else 0
	return changes, [g for g in gaps if g], since


def analyse(logs, items, vehicles, types, reference, believable, changes, to_date):
	data = _collect(logs, items, vehicles, types, reference, believable)
	running = [v for v in data.values() if v.km and not v.generator]
	oil = {v.vehicle: _oil_gaps(v) for v in running}

	out = []
	for v in data.values():
		if not v.amount and v.vehicle not in oil:
			continue
		same = [s for s in running if s.group and s.group == v.group and s is not v]
		similar = same if len(same) >= 2 else [s for s in running if s is not v]
		usual = _middle([s.per_1000 for s in similar])
		done, _own, since = oil.get(v.vehicle, ([], [], 0))
		# A truck runs much further on one oil change than a pickup, so this needs vehicles of its own kind
		gaps = [g for s in [v, *similar] for g in oil.get(s.vehicle, ([], [], 0))[1]] if similar is same else []
		usual_gap = _middle(gaps)
		out.append(
			{
				"vehicle": v.vehicle,
				"generator": v.generator,
				"amount": v.amount,
				"entries": v.entries,
				"visits": len(v.days),
				"km": v.km,
				"per_1000": v.per_1000,
				"usual_per_1000": usual,
				"compared_with": _group(types.get(v.vehicle)) if similar is same else "",
				"times": v.per_1000 / usual if usual and v.per_1000 else 0,
				"work": sorted(
					({"kind": k, "amount": w["amount"], "times": len(w["days"])} for k, w in v.work.items()),
					key=lambda w: -w["amount"],
				),
				"reasons": _reasons(v, similar, to_date, changes.get(v.vehicle)) if v.amount else [],
				"oil_date": done[-1] if done else None,
				"oil_km": since,
				"oil_usual": usual_gap,
				"oil_due": bool(done and usual_gap and since > usual_gap * HIGH),
			}
		)
	return sorted(out, key=lambda v: -v["amount"])
