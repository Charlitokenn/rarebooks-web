import frappe

from frappe_books.inventory.opening_stock import default_equity_account

SETTINGS = "Books Inventory Settings"


def execute():
	"""Give existing sites the chart's Opening Balance Equity as their opening stock account (spec 0031 AC-13).

	Only an empty field is filled, and only with an Equity ledger of that exact name, so running it again
	changes nothing and `bench migrate` never throws on a chart without one.
	"""
	if frappe.db.get_single_value(SETTINGS, "opening_stock_equity"):
		return
	if account := default_equity_account():
		frappe.db.set_single_value(SETTINGS, "opening_stock_equity", account)
