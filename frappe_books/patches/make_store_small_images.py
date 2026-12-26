from frappe_books.store import sharing


def execute():
	"""Make the small copies of pictures already in the store before they existed (spec 0048 AC-7)."""
	sharing.queue_missing()
