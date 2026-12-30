"""The pushes of online orders (spec 0045 AC-18, AC-19).

An order waits for none of this: the action only queues a job with the order's name once it is committed, and the
job finds who to tell. A push names no buyer. Neither does a log, so only `where` of an error is kept, since what
Frappe logs by itself holds the local values.
"""

import frappe
from frappe import _

from frappe_books.accounting.money import as_decimal
from frappe_books.notifications import fcm
from frappe_books.notifications.events import may_read
from frappe_books.notifications.sending import (
	build_messages,
	event_enabled,
	log_problem,
	queue_after_commit,
	send_job,
)
from frappe_books.store.locks import ORDER, where

STAFF_ROLES = ("Books User", "Books Manager", "System Manager")
LOG_TITLE = "Books push: online order failed"


def online_order_placed(order):
	"""Tell the staff who may read the order that it came in (AC-18)."""
	_queue("send_order_placed", order.name)


def online_order_paid(order):
	"""Tell the Managers, but not the one who marked it paid (AC-19)."""
	_queue("send_order_paid", order.name, marked_by=frappe.session.user)


def send_order_placed(order: str):
	"""Job of `online_order_placed`."""
	_send(_placed_messages, order)


def send_order_paid(order: str, marked_by: str):
	"""Job of `online_order_paid`."""
	_send(_paid_messages, order, marked_by)


def _queue(job: str, order: str, **values):
	if fcm.is_configured():
		queue_after_commit(job, LOG_TITLE, order=order, **values)


def _send(messages, *values):
	problem = None
	try:
		send_job(messages(*values))
	except Exception as error:
		problem = where(error)
	if problem:
		log_problem(LOG_TITLE, problem)


def _placed_messages(name: str) -> list[dict]:
	if not event_enabled("online_order") or not frappe.db.exists(ORDER, name):
		return []
	order = frappe.get_doc(ORDER, name)
	total = _total(order)

	def build(lang: str) -> dict:
		if order.fulfilment == "Pickup":
			body = _("{0}, pickup at {1}", lang=lang).format(total, order.pickup_label)
		else:
			body = _("{0}, delivery", lang=lang).format(total)
		return {
			"title": _("New online order {0}", lang=lang).format(name),
			"body": body,
			"link": _link(name),
			"tag": f"online_order:{name}",
		}

	return build_messages(build, roles=STAFF_ROLES, may_get=may_read(order))


def _paid_messages(name: str, marked_by: str) -> list[dict]:
	if not event_enabled("payment_received") or not frappe.db.exists(ORDER, name):
		return []
	total = _total(frappe.get_doc(ORDER, name))

	def build(lang: str) -> dict:
		return {
			"title": _("Payment received", lang=lang),
			"body": _("Order {0}: {1}", lang=lang).format(name, total),
			"link": _link(name),
			"tag": f"online_order_paid:{name}",
		}

	return build_messages(build, exclude_user=marked_by)


def _total(order) -> str:
	from frappe_books.store.pages import money_text

	return money_text(as_decimal(order.grand_total), order.currency)


def _link(name: str) -> str:
	return f"/books/edit/OnlineOrder/{name}"
