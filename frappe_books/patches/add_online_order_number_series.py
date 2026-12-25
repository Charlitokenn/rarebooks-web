import frappe

from frappe_books.series import NUMBER_SERIES
from frappe_books.setup import insert_standard_series


def execute():
	"""Give existing sites the WEB- series, and make it the default when none is set (spec 0044 AC-22)."""
	prefix, _reference_type, defaults_field = NUMBER_SERIES["Books Online Order"]
	insert_standard_series("Books Online Order")
	if not frappe.db.get_single_value("Books Defaults", defaults_field):
		frappe.db.set_single_value("Books Defaults", defaults_field, prefix)
