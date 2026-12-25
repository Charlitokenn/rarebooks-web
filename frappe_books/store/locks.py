"""The lock that makes one shop's online orders wait for each other, and the private log text of the store.

`place_order` and the staff actions that can bring a hold back take the lock, in the order shop, then order row,
then items (spec 0045). The counter never waits for it.
"""

import traceback

import frappe

ORDER = "Books Online Order"
LOCK_WAIT_SECONDS = 5


def lock_shop() -> None:
	"""Wait for the shop's other orders (spec 0044 AC-8). Held until the transaction ends.

	The row is one that always exists and only a migration writes.
	"""
	frappe.db.sql(
		"select name from `tabDocType` where name = %s for update wait %s",
		(ORDER, LOCK_WAIT_SECONDS),
	)


def where(error: Exception) -> str:
	"""The error's type and the lines it went through, never its text or its local values, which may hold the
	buyer's details (spec 0044 AC-20)."""
	steps = [
		f"{frame.filename}:{frame.lineno}" for frame in traceback.extract_tb(error.__traceback__, limit=-20)
	]
	return "\n".join([type(error).__name__, *steps])
