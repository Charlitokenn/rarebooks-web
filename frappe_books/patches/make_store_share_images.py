from frappe_books.store import sharing


def execute():
	"""Make the small share copies of items published before they existed (spec 0047 AC-13)."""
	sharing.queue_missing()
