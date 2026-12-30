from frappe_books.notifications.sending import store_default_events


def execute():
	"""Turn the items sold push on (spec 0052 AC-8); a value already set stays."""
	store_default_events()
