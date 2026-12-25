from itertools import count

import frappe

from frappe_books.series import NUMBER_SERIES
from frappe_books.setup import insert_standard_series

DOCTYPE = "Books Online Order"


def execute():
	"""Give existing sites the WEB- series, and make it the default when none is set (spec 0044 AC-22)."""
	defaults_field = NUMBER_SERIES[DOCTYPE][2]
	prefix = _usable_prefix()
	insert_standard_series(DOCTYPE, prefix)
	if not frappe.db.get_single_value("Books Defaults", defaults_field):
		frappe.db.set_single_value("Books Defaults", defaults_field, prefix)


def _usable_prefix():
	"""WEB-, or WEB2- and so on when the shop already numbers something else with it."""
	prefix, reference_type, _field = NUMBER_SERIES[DOCTYPE]
	stem, number = prefix.removesuffix("-"), count(2)
	while frappe.db.get_value("Books Number Series", prefix, "reference_type") not in (None, reference_type):
		prefix = f"{stem}{next(number)}-"
	return prefix
