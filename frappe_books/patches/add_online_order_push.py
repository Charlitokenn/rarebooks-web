from frappe_books.notifications.sending import store_default_events


def execute():
	"""Turn the new online order push on (spec 0045 AC-18); a value already set stays."""
	store_default_events()
