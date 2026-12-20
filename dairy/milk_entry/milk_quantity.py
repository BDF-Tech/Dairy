"""KG and litre of a Milk Entry, the same way for every date.

Milk Entry.volume was in LITRE until the evening of 31 May 2026 and is in KG since then. The field `litre`
(label "Weight") has been in KG all along, so KG is always read from there."""

from frappe.utils import flt, getdate

KG_PER_LITRE = 1.03
VOLUME_IN_KG_FROM = getdate("2026-06-01")


def set_quantities(entry):
	"""Set kg, qty_litre, fat_kg, snf_kg and clr_kg. Needs date, volume, litre, fat, snf (and clr, *_kg)."""
	entry.kg = flt(entry.litre)
	if not entry.kg:
		# A few entries were saved without their weight, and so without FAT KG and SNF KG
		in_kg = getdate(entry.date) >= VOLUME_IN_KG_FROM
		entry.kg = flt(entry.volume) * (1 if in_kg else KG_PER_LITRE)
		for field in ("fat", "snf", "clr"):
			entry[f"{field}_kg"] = entry.kg * flt(entry.get(field)) / 100
	entry.qty_litre = entry.kg / KG_PER_LITRE
