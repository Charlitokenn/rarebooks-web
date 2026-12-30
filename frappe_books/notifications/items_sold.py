"""One push for each item sold, in a POS sale or a fulfilled online order (spec 0052).

The sale waits for none of this: the hooks read only the invoice they are given and queue a job for after the
commit. The job reads the sale again, writes every message and sends them. Neither a push nor a log names the
customer, so only `where` of an error is kept, since what Frappe logs by itself holds the local values.
"""

import functools
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

import frappe
from frappe import _
from frappe.query_builder.functions import Sum

from frappe_books.accounting.invoice import row_discount
from frappe_books.accounting.money import as_decimal, rounded, sum_decimal
from frappe_books.commerce.loyalty import redemption_amount
from frappe_books.inventory.stock import format_quantity
from frappe_books.notifications import fcm
from frappe_books.notifications.events import TRANSACTION_ERRORS, may_read, pos_sale_paid
from frappe_books.notifications.item_pictures import picture_address
from frappe_books.notifications.sending import (
	address_messages,
	event_enabled,
	log_problem,
	queue_after_commit,
	recipients,
	send_job,
)
from frappe_books.store.locks import ORDER, where

INVOICE = "Books Sales Invoice"
ITEM = "Books Item"
LEDGER = "Books Stock Ledger Entry"
EVENT = "items_sold"
JOB_TIMEOUT = 300
LOG_TITLE = "Books push: items sold failed"
MAX_ITEMS = 5
MAX_NAME_LENGTH = 60

# How much of the sale is settled when it is made. `points` is settled with loyalty points.
PAID, POINTS, PARTLY, UNPAID = "paid", "points", "partly", "unpaid"


@dataclass
class SoldItem:
	"""One item of a sale, its rows added up (AC-1)."""

	name: str
	quantity: Decimal
	amount: Decimal
	discount: Decimal
	is_free: bool
	unit: str = ""
	# None when the item's stock isn't tracked.
	left: Decimal | None = None
	image: str | None = None


# The hooks


def _logs_only_where(step):
	"""Run a step of a hook without ever failing the sale; None when it failed (AC-11).

	As `never_blocks_the_action`, but with a log that can't hold the customer's name.
	"""

	@functools.wraps(step)
	def guarded(*args, **kwargs):
		savepoint = "books_items_sold"
		problem = None
		frappe.db.savepoint(savepoint)
		try:
			return step(*args, **kwargs)
		except TRANSACTION_ERRORS:
			raise
		except Exception as error:
			problem = where(error)
			frappe.db.rollback(save_point=savepoint)
		log_problem(LOG_TITLE, problem)
		return None

	return guarded


def pos_sale_submitted(invoice, amounts: list):
	"""A POS sale was made and `amounts` taken for it: the total push, then the job of its items (AC-5).

	Each step has its own guard, so an error in the item part leaves the total push as it was.
	"""
	plan = _plan(invoice, amounts)
	if not plan:
		pos_sale_paid(invoice, amounts)
		return
	told_total = False
	if not plan["replaces_total"]:
		told_total = bool(pos_sale_paid(invoice, amounts, more_items=plan["more_items"]))
	_queue(invoice.name, plan["state"], tell_rest=not told_total)


@_logs_only_where
def online_order_fulfilled(order, invoice):
	"""An online order became a sale. Its own pushes say what was paid, so this adds no total (spec 0045)."""
	if fcm.is_configured() and event_enabled(EVENT):
		_queue_job(invoice.name, PAID if order.is_paid else UNPAID, tell_rest=True)


@_logs_only_where
def _plan(invoice, amounts: list) -> dict | None:
	"""What the item pushes of this sale mean for its total push; None when there are none."""
	if not fcm.is_configured() or not event_enabled(EVENT):
		return None
	items = _sold_items(invoice)
	if not items:
		return None
	replaces_total = False
	if len(items) == 1:
		amount = rounded(items[0].amount * as_decimal(invoice.exchange_rate or 1))
		replaces_total = amount == rounded(sum_decimal(amounts))
	return {
		"state": _state(invoice),
		"replaces_total": replaces_total,
		"more_items": max(len(items) - MAX_ITEMS, 0),
	}


def _state(invoice) -> str:
	"""How far the sale is settled, from the balance its counter payments left."""
	outstanding = as_decimal(invoice.outstanding_amount)
	if outstanding <= 0:
		return POINTS if redemption_amount(invoice) > 0 else PAID
	return PARTLY if outstanding < as_decimal(invoice.base_grand_total) else UNPAID


@_logs_only_where
def _queue(invoice: str, state: str, tell_rest: bool):
	_queue_job(invoice, state, tell_rest)


def _queue_job(invoice: str, state: str, tell_rest: bool):
	queue_after_commit(
		"send_items_sold",
		LOG_TITLE,
		timeout=JOB_TIMEOUT,
		invoice=invoice,
		seller=frappe.session.user,
		state=state,
		tell_rest=tell_rest,
	)


# The job


def send_items_sold(invoice: str, seller: str, state: str, tell_rest: bool):
	"""Tell the Managers who may open the sale, but not `seller`, what was sold."""
	problem = None
	try:
		send_job(_messages(invoice, seller, state, tell_rest))
	except Exception as error:
		problem = where(error)
	if problem:
		log_problem(LOG_TITLE, problem)


def _messages(name: str, seller: str, state: str, tell_rest: bool) -> list[dict]:
	"""The push of the rest first, then the items from the lowest amount to the highest, so the biggest usually
	lands on top (AC-5)."""
	if not fcm.is_configured() or frappe.db.get_value(INVOICE, name, "docstatus") != 1:
		return []
	invoice = frappe.get_doc(INVOICE, name)
	sale = frappe.get_doc(ORDER, invoice.online_order) if invoice.online_order else invoice
	by_language = recipients(seller, may_get=may_read(sale))
	if not by_language:
		return []

	skipped = sale.delivery_fee_item if invoice.online_order else None
	items = _sold_items(invoice, skipped)
	shown = sorted(items, key=lambda item: (-item.amount, item.name))[:MAX_ITEMS]
	_add_details(shown)

	link = (
		f"/books/edit/OnlineOrder/{sale.name}" if invoice.online_order else f"/books/edit/SalesInvoice/{name}"
	)
	builds = []
	if tell_rest and len(items) > MAX_ITEMS:
		builds.append(_rest_message(invoice, len(items) - MAX_ITEMS, state, link))
	builds.extend(_item_message(invoice, item, state, link) for item in reversed(shown))
	return [message for build in builds for message in address_messages(build, by_language)]


def _sold_items(invoice, skipped: str | None = None) -> list[SoldItem]:
	rows = {}
	for row in invoice.items:
		if row.item and row.item != skipped:
			rows.setdefault(row.item, []).append(row)
	# What the customer pays for a row, with tax and after every discount, before loyalty points (AC-3).
	total_field = "item_discounted_total" if invoice.discount_after_tax else "item_taxed_total"
	return [
		SoldItem(
			name=name,
			quantity=sum_decimal(row.quantity for row in of_item),
			amount=sum_decimal(row.get(total_field) for row in of_item),
			discount=sum_decimal(row_discount(invoice, row) for row in of_item),
			is_free=all(row.is_free_item for row in of_item),
		)
		for name, of_item in rows.items()
	]


def _add_details(items: list[SoldItem]):
	"""The stock unit, what is left at all locations (AC-4) and the picture of each item."""
	names = [item.name for item in items]
	stored = {
		row.name: row
		for row in frappe.get_all(
			ITEM, filters={"name": ["in", names]}, fields=["name", "unit", "track_item", "image"]
		)
	}
	tracked = []
	if frappe.db.get_single_value("Books Accounting Settings", "enable_inventory"):
		tracked = [name for name, row in stored.items() if row.track_item]
	left = _stock_left(tracked)
	for item in items:
		if row := stored.get(item.name):
			item.unit = row.unit or ""
			item.image = picture_address(row.name, row.image)
		if item.name in tracked:
			item.left = left.get(item.name, Decimal(0))


def _stock_left(names: list[str]) -> dict[str, Decimal]:
	"""A plain read: unlike the low stock check it takes no lock, so it never holds up a till."""
	if not names:
		return {}
	sle = frappe.qb.DocType(LEDGER)
	rows = (
		frappe.qb.from_(sle)
		.select(sle.item, Sum(sle.quantity))
		.where(sle.item.isin(names))
		.groupby(sle.item)
		.run()
	)
	return {item: as_decimal(quantity) for item, quantity in rows}


# The texts


def _item_message(invoice, item: SoldItem, state: str, link: str) -> Callable[[str], dict]:
	def build(lang: str) -> dict:
		sold = " ".join((_with_unit(item.quantity, item.unit), item.name[:MAX_NAME_LENGTH].rstrip()))
		body = [_money_line(invoice, item, state, lang)]
		if item.left is not None:
			body.insert(0, _("{0} left", lang=lang).format(_with_unit(item.left, item.unit)))
		message = {
			"title": _("Sold: {0}", lang=lang).format(sold),
			"body": ". ".join(body),
			"link": link,
			"tag": f"sold:{invoice.name}:{item.name}",
		}
		if item.image:
			message["image"] = item.image
		return message

	return build


def _with_unit(quantity: Decimal, unit: str) -> str:
	return " ".join(part for part in (format_quantity(quantity), unit) if part)


def _money_line(invoice, item: SoldItem, state: str, lang: str) -> str:
	if item.is_free:
		return _("Free", lang=lang)
	amount = _money(item.amount, invoice.currency)
	if item.discount > 0:
		text = {
			PAID: _("Paid {0}, discount {1}", lang=lang),
			POINTS: _("{0}, discount {1}, points used", lang=lang),
			PARTLY: _("{0}, discount {1}, partly paid", lang=lang),
			UNPAID: _("{0}, discount {1}, not paid yet", lang=lang),
		}[state]
		return text.format(amount, _money(item.discount, invoice.currency))
	return {
		PAID: _("Paid {0}", lang=lang),
		POINTS: _("{0}, points used", lang=lang),
		PARTLY: _("{0}, partly paid", lang=lang),
		UNPAID: _("{0}, not paid yet", lang=lang),
	}[state].format(amount)


def _rest_message(invoice, count: int, state: str, link: str) -> Callable[[str], dict]:
	total = _money(as_decimal(invoice.grand_total), invoice.currency)

	def build(lang: str) -> dict:
		if state == PARTLY:
			body = _("Sale total: {0}, partly paid", lang=lang)
		elif state == UNPAID:
			body = _("Sale total: {0}, not paid yet", lang=lang)
		else:
			body = _("Sale total: {0}", lang=lang)
		return {
			"title": _("More items sold: {0}", lang=lang).format(count),
			"body": body.format(total),
			"link": link,
			"tag": f"sold:{invoice.name}:more",
		}

	return build


def _money(amount: Decimal, currency: str) -> str:
	from frappe_books.store.pages import money_text

	return money_text(amount, currency)
