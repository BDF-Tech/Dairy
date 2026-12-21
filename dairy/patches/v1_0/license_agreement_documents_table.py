import frappe


def execute():
	"""License and Agreement: the single Attachment became the Documents table. Copy each old file into a row.
	The old column stays in the database (Frappe never drops it), so this can be run again safely."""
	if not frappe.db.has_column("License and Agreement", "attachment"):
		return
	rows = frappe.db.sql(
		"""SELECT name, title, attachment FROM `tabLicense and Agreement` la
		WHERE IFNULL(attachment, '') != '' AND NOT EXISTS (
			SELECT 1 FROM `tabLicense and Agreement Document` d
			WHERE d.parent = la.name AND d.parenttype = 'License and Agreement')""",
		as_dict=True,
	)
	for row in rows:
		frappe.get_doc(
			{
				"doctype": "License and Agreement Document",
				"parenttype": "License and Agreement",
				"parentfield": "documents",
				"parent": row.name,
				"idx": 1,
				"document_title": row.title,
				"file": row.attachment,
			}
		).db_insert()
