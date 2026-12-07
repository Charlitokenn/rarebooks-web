from frappe_books.language import enable_swahili


def execute():
	"""Enable Kiswahili on an existing site, as a new site starts with it (spec 0033 AC-8).

	A patch runs once, so a System Manager who disables it afterwards is respected.
	"""
	enable_swahili()
