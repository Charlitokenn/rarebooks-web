"""Queueing a background job from a request whose work is already saved."""

import frappe
from frappe.utils.background_jobs import get_redis_conn


def enqueue_or_fail_fast(method: str, **values):
	"""`frappe.enqueue`, but a queue that is down raises at once.

	Frappe tries a lost queue 5 times, 1 second apart, so each job would hold up the user for 4 seconds (spec 0052
	AC-11). One try without those waits comes first; when it works, Frappe goes on with the same connection.
	"""
	get_redis_conn.__wrapped__()
	return frappe.enqueue(method, **values)
