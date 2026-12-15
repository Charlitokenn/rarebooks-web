from frappe_books.subscription.state import clear_retired_lipa_namba_reports


def execute():
	"""Spec 0035 AC-11: the 0034 transaction ID report is gone, so clear the two fields it wrote."""
	clear_retired_lipa_namba_reports()
