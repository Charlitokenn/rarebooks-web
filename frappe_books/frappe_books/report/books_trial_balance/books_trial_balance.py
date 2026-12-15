from frappe_books.accounting.locations import check_sees_every_location
from frappe_books.reports import financial_statements as statements
from frappe_books.reports.filters import with_defaults


def execute(filters=None):
	# Combined for the whole site, so not for a user limited to some locations (spec 0029 AC-17).
	check_sees_every_location()
	filters = with_defaults(filters, get_default_filters())
	return statements.get_trial_balance_columns(), statements.get_trial_balance(filters)


def get_default_filters():
	return statements.get_trial_balance_default_filters()
