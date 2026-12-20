"""Match Prompt's "Milk Purchase Register" Excel with Milk Entry, farmer by farmer.

Used by the "Match with Excel" button of Member Milk Ledger and BMC Wise Milk Collection.
The file is only read, never saved."""

import base64
import binascii
from datetime import date, datetime
from io import BytesIO

import frappe
from frappe import _
from frappe.utils import flt

from dairy.milk_entry.milk_quantity import set_quantities

MAX_FILE_SIZE = 10 * 1024 * 1024
# Excel heading -> our name
HEADINGS = {
	"member code": "code",
	"member name": "member_name",
	"mpp code": "mpp",
	"date": "date",
	"shift": "shift",
	"fat %": "fat",
	"snf %": "snf",
	"qty ltrs": "litre",
	"qty kgs": "kg",
	"rate": "rate",
	"amount": "amount",
}
NUMBERS = ("kg", "litre", "fat", "snf", "rate", "amount")
SHIFTS = {"M": "Morning", "E": "Evening"}
ENTRY_STATUS = {0: "Draft", 1: "Submitted"}
# The most that the Excel's own rounding can explain: it has KG to 1 decimal, the rest to 2 (FAT 1).
# Litre is not here: ERP does not store it, it follows from KG.
ROUNDING = {"kg": 0.05, "fat": 0.005, "snf": 0.005, "rate": 0.005, "amount": 0.005}
LABELS = {"kg": "KG", "fat": "FAT", "snf": "SNF", "rate": "Rate", "amount": "Amount"}


@frappe.whitelist(methods=["POST"])
def match_excel(dataurl: str) -> dict:
	frappe.has_permission("Milk Entry", "report", throw=True)
	return match(read_excel(decode(dataurl)))


def decode(dataurl):
	if len(dataurl) > MAX_FILE_SIZE * 4 / 3 + 200:
		frappe.throw(_("The file is too big. The limit is 10 MB."))
	try:
		return base64.b64decode(dataurl.split(",", 1)[-1], validate=True)
	except (binascii.Error, ValueError):
		frappe.throw(_("The file could not be read. Please upload it again."))


def read_excel(content):
	"""Farmer rows of the first sheet. Titles, subtotals and the Grand Total have no member code and date."""
	import openpyxl

	try:
		sheet = openpyxl.load_workbook(BytesIO(content), data_only=True).worksheets[0]
	except Exception:
		frappe.throw(_("This is not a valid .xlsx file."))

	columns, rows = None, []
	for number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
		if columns is None:
			found = {HEADINGS.get(str(c or "").strip().lower()): i for i, c in enumerate(cells)}
			found.pop(None, None)
			if "code" in found:
				missing = [h for h, name in HEADINGS.items() if name not in found]
				if missing:
					frappe.throw(_("These columns are missing in the Excel: {0}").format(", ".join(missing)))
				columns = found
			continue

		row = frappe._dict({name: cells[i] for name, i in columns.items()})
		code, entry_date = get_code(row.code), get_date(row.date)
		if not code or not entry_date:
			continue
		shift = SHIFTS.get(str(row.shift or "").strip()[:1].upper())
		if not shift:
			frappe.throw(_("Row {0}: shift {1} is not known.").format(number, frappe.bold(row.shift)))
		row.update({"code": code, "mpp": get_code(row.mpp), "date": entry_date, "shift": shift})
		for name in NUMBERS:
			row[name] = flt(row[name])
		rows.append(row)

	if columns is None:
		frappe.throw(_("No Member Code column found. Please upload the Milk Purchase Register Excel."))
	if not rows:
		frappe.throw(_("No farmer rows found in the Excel."))
	return rows


def get_code(value):
	"""'0553', 553 and 553.0 are the same code"""
	if isinstance(value, float) and value.is_integer():
		value = int(value)
	value = str(value if value is not None else "").strip()
	return value.lstrip("0") or ("0" if value else "")


def get_date(value):
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	for pattern in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
		try:
			return datetime.strptime(str(value or "").strip(), pattern).date()
		except ValueError:
			pass


def match(excel_rows):
	dcs_of = {
		get_code(w.custom_mpp_code): w.name
		for w in frappe.get_all(
			"Warehouse",
			filters={"custom_mpp_code": [">", 0]},
			fields=["name", "custom_mpp_code"],
			order_by="disabled desc",  # an enabled one wins when two have the same code
		)
	}
	suppliers = {
		s.name: s for s in frappe.get_all("Supplier", fields=["name", "supplier_name", "custom_member_code"])
	}
	known_codes = {get_code(s.custom_member_code) for s in suppliers.values()}

	excel, shifts = {}, set()
	for row in excel_rows:
		row.dcs = dcs_of.get(row.mpp)
		shifts.add((row.date, row.shift))
		excel.setdefault((row.dcs or row.mpp, row.date, row.shift, row.code), []).append(row)

	erp, cancelled = get_entries({r.dcs for r in excel_rows if r.dcs}, shifts, suppliers)

	rows = []
	for key in sorted(set(excel) | set(erp), key=lambda k: (k[1], k[2] != "Morning", str(k[0]), k[3].zfill(10))):
		pairs = get_pairs(excel.get(key, []), erp.get(key, []))
		rows += [compare(key, x, e, key in cancelled, known_codes) for x, e in pairs]

	return {"rows": rows, "summary": get_summary(rows), "totals": get_totals(excel_rows, erp)}


def get_entries(dcs, shifts, suppliers):
	"""Milk Entries of the DCS, dates and shifts that are in the Excel: ({key: [entry]}, {cancelled keys})"""
	entries, cancelled = {}, set()
	if not dcs:
		return entries, cancelled
	dates = [d for d, _shift in shifts]
	for e in frappe.get_list(
		"Milk Entry",
		filters={"dcs_id": ["in", list(dcs)], "date": ["between", [min(dates), max(dates)]]},
		fields=["name", "docstatus", "dcs_id", "date", "shift", "member", "volume", "litre", "fat", "snf", "unit_price", "total"],
		limit_page_length=0,
	):
		if (e.date, e.shift) not in shifts:
			continue
		supplier = suppliers.get(e.member) or frappe._dict()
		key = (e.dcs_id, e.date, e.shift, get_code(supplier.custom_member_code) or e.member)
		if e.docstatus == 2:
			cancelled.add(key)
			continue
		set_quantities(e)
		entries.setdefault(key, []).append(
			frappe._dict(
				name=e.name,
				status=ENTRY_STATUS[e.docstatus],
				member_name=supplier.supplier_name or e.member,
				kg=e.kg,
				litre=e.qty_litre,
				fat=flt(e.fat),
				snf=flt(e.snf),
				rate=flt(e.unit_price),
				amount=flt(e.total),
			)
		)
	return entries, cancelled


def get_pairs(excel, erp):
	"""Mostly one of each. When a farmer gave milk twice in a shift, pair the nearest quantities."""
	excel, erp, pairs = list(excel), list(erp), []
	while excel and erp:
		x, e = min(((x, e) for x in excel for e in erp), key=lambda p: abs(p[0].kg - p[1].kg))
		excel = [row for row in excel if row is not x]
		erp = [row for row in erp if row is not e]
		pairs.append((x, e))
	return pairs + [(x, None) for x in excel] + [(None, e) for e in erp]


def compare(key, x, e, is_cancelled, known_codes):
	dcs, entry_date, shift, code = key
	row = {
		"dcs": dcs,
		"date": str(entry_date),
		"shift": shift,
		"code": code,
		"member_name": (x or e).member_name,
		"milk_entry": e.name if e else None,
		"status": e.status if e else None,
	}
	for name in NUMBERS:
		row[f"excel_{name}"] = x[name] if x else None
		row[f"erp_{name}"] = flt(e[name], 3) if e else None
		row[f"diff_{name}"] = flt(e[name] - x[name], 3) if x and e else None

	if not e:
		row["result"] = "Only in Excel"
		if not x.dcs:
			row["remark"] = _("DCS code {0} not found in ERP").format(x.mpp)
		elif is_cancelled:
			row["remark"] = _("Milk Entry is cancelled in ERP")
		elif code not in known_codes:
			row["remark"] = _("Member code not found in ERP")
		else:
			row["remark"] = _("No Milk Entry in ERP")
	elif not x:
		row["result"] = "Only in ERP"
		row["remark"] = _("Not in the Excel")
	else:
		# 0.0001: decimals such as 0.05 are not exact in a computer
		wrong = [LABELS[n] for n, limit in ROUNDING.items() if abs(e[n] - x[n]) > limit + 0.0001]
		if wrong:
			row["result"] = "Different"
			row["remark"] = ", ".join(wrong)
		elif row["diff_kg"] or row["diff_amount"] or row["diff_rate"]:
			row["result"] = "Only Rounding"
			row["remark"] = ""
		else:
			row["result"] = "Same"
			row["remark"] = ""
	return row


def get_summary(rows):
	summary = {r: 0 for r in ("Same", "Only Rounding", "Different", "Only in Excel", "Only in ERP")}
	for row in rows:
		summary[row["result"]] += 1
	return summary


def get_totals(excel_rows, erp):
	def total(rows):
		kg = sum(r.kg for r in rows)
		return {
			"entries": len(rows),
			"kg": kg,
			"litre": sum(r.litre for r in rows),
			"fat": sum(r.kg * r.fat for r in rows) / kg if kg else 0,
			"snf": sum(r.kg * r.snf for r in rows) / kg if kg else 0,
			"amount": sum(r.amount for r in rows),
		}

	return {"excel": total(excel_rows), "erp": total([e for entries in erp.values() for e in entries])}
