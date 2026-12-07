import frappe
from frappe.utils import now_datetime

# Records the Swahili walk opens (spec 0033 AC-13, AC-14). Every name starts with
# "ZZT ", so seeded data can never equal a msgid and be taken for English chrome.
PARTY = "ZZT Walk Customer"
ITEM = "ZZT Walk Item"


def seed_walk_records() -> dict[str, str]:
	"""Seeds a customer, an item, a submitted invoice and a saved POS sale (submitting
	one needs an open shift; its receipt prints the same), once per site, and returns
	the two invoice names."""
	if not frappe.conf.allow_tests:
		frappe.throw("The walk records need a test site")
	income = leaf_account("Income")
	if not frappe.db.exists("Books Party", PARTY):
		frappe.get_doc({"doctype": "Books Party", "name": PARTY, "role": "Customer"}).insert(
			ignore_permissions=True
		)
	if not frappe.db.exists("Books Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Books Item",
				"name": ITEM,
				"item_usage": "Sales",
				"unit": "Unit",
				"rate": 100,
				"income_account": income,
			}
		).insert(ignore_permissions=True)
	invoices = {
		"invoice": sales_invoice(is_pos=0),
		"pos": sales_invoice(is_pos=1),
	}
	frappe.db.commit()
	return invoices


def sales_invoice(is_pos: int) -> str:
	existing = frappe.db.get_value(
		"Books Sales Invoice", {"party": PARTY, "is_pos": is_pos, "docstatus": ("<", 2)}, "name"
	)
	if existing:
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "Books Sales Invoice",
			"party": PARTY,
			"date": now_datetime(),
			"is_pos": is_pos,
			"items": [{"item": ITEM, "rate": 100, "quantity": 1}],
		}
	)
	doc.insert(ignore_permissions=True)
	if not is_pos:
		doc.submit()
	return doc.name


def leaf_account(root_type: str) -> str:
	return frappe.db.get_value("Books Account", {"root_type": root_type, "is_group": 0}, "name")
