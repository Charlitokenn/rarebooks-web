"""What staff do with an online order in /books: see it, mark it paid, keep it longer, fulfil it, cancel it
(spec 0045).

Each action takes the order's name, locks and reads the order itself, and never trusts what the browser says about
it. Nothing reaches the accounts until `fulfil`, which posts the invoice, its shipment and any payment in one
transaction. `status`, `is_paid` and `hold_until` change only here, always by a document save, so the history and
the store's listing follow.

Locks are taken in the order shop, order row, items. They come before the first plain read, which fixes what the
transaction sees.
"""

import re
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, getdate, now_datetime

from frappe_books import notifications
from frappe_books.accounting.locations import SALES_FALLBACK, allowed_location_names, default_location
from frappe_books.accounting.money import as_decimal
from frappe_books.accounting.payment import (
	default_payment_account,
	map_invoice_payment,
	validate_payment_details,
)
from frappe_books.inventory.stock import format_quantity, shelf_quantities
from frappe_books.store import pages
from frappe_books.store.catalogue import available_quantities, inventory_on
from frappe_books.store.locks import ORDER, lock_shop, where
from frappe_books.store.orders import ITEM_DOCTYPE
from frappe_books.store.settings import DOCTYPE as SETTINGS
from frappe_books.store.settings import public_settings
from frappe_books.subscription.lock import refuse_when_locked

INVOICE = "Books Sales Invoice"
PAYMENT_FIELDS = ("paid_on", "paid_method", "payment_reference", "payment_clearance_date")
CANCEL_REASONS = ("Buyer asked", "Out of stock", "Not paid", "Fake order", "Other")
# Set only when the order's invoice is cancelled (AC-22).
SALE_CANCELLED = "Sale cancelled"
MAX_NOTE_LENGTH = 300
MAX_REFERENCE_LENGTH = 140
MAX_CANCELLED_AT_ONCE = 100

# What staff send to a buyer. In English for every shop, and with no buyer details (AC-14).
WHATSAPP_TEXTS = {
	"waiting": (
		"Hello, this is {store}. We have your order {number} for {total}. "
		"Please pay so we can keep your items: {link}"
	),
	"preparing": "Hello, this is {store}. We received your order {number} and are preparing it: {link}",
	"ended": (
		"Hello, this is {store}. We no longer keep the items of your order {number}. "
		"Do you still want them? {link}"
	),
	"fulfilled": "Hello, this is {store}. Thank you for your order {number}: {link}",
	"cancelled": "Hello, this is {store}. Your order {number} was cancelled: {link}",
}


# Reading


@frappe.whitelist(methods=["POST"])
def order_details(name: str, location: str | None = None) -> dict:
	"""What the order's screen shows beside its fields, and which actions apply now (AC-2, AC-4).

	`location` lists the shortages at another place than the one the order ships from, for the Fulfil dialog.
	"""
	order = frappe.get_doc(ORDER, name)
	order.check_permission("read")
	return _details(order, location)


def _details(order, picked: str | None = None) -> dict:
	actions = _actions(order) if frappe.has_permission(INVOICE, "submit") else []
	locations = _pickable_locations(order) if "fulfil" in actions else []
	ship_from = order.location or default_location(SALES_FALLBACK)
	if picked and picked not in locations:
		picked = None
	invoice = order.sales_invoice
	settings = public_settings()
	store = pages.store_identity(settings)
	page_url = f"{store['url']}/order/{order.token}"
	return {
		"status": order.status,
		"is_paid": cint(order.is_paid),
		"hold_ended": _hold_ended(order),
		"actions": actions,
		"shortages": _shortages(order, picked or order.location) if "fulfil" in actions else [],
		"locations": locations,
		"ship_from": ship_from if ship_from in locations else None,
		"payment_method": order.payment_method,
		"sales_invoice": {"name": invoice, "status": frappe.get_doc(INVOICE, invoice).status}
		if invoice
		else None,
		"whatsapp_url": _whatsapp_url(order, store["name"], page_url),
		"phone": order.phone,
		"page_url": page_url,
		"history": _history(order),
	}


def _actions(order) -> list[str]:
	"""The actions that apply to the order as it is now, the main one first (AC-4)."""
	if order.status not in ("Open", "Expired"):
		return []
	if order.is_paid:
		return ["fulfil", "mark_unpaid", "change_customer", "cancel"]
	first = ["fulfil", "mark_paid"] if order.pay_on_delivery else ["mark_paid", "fulfil"]
	return [*first, "keep_longer", "change_customer", "cancel"]


def _hold_ended(order) -> bool:
	if order.status == "Expired":
		return True
	return order.status == "Open" and not order.is_paid and get_datetime(order.hold_until) <= now_datetime()


def _whatsapp_url(order, store: str, link: str) -> str:
	if order.status == "Fulfilled":
		state = "fulfilled"
	elif order.status == "Cancelled":
		state = "cancelled"
	elif _hold_ended(order):
		state = "ended"
	else:
		state = "preparing" if order.is_paid or order.pay_on_delivery else "waiting"
	text = WHATSAPP_TEXTS[state].format(store=store, number=order.name, total=_total(order), link=link)
	return f"https://wa.me/{re.sub(r'[^0-9]', '', order.phone)}?text={quote(text, safe='')}"


def _total(order) -> str:
	return pages.money_text(as_decimal(order.grand_total), order.currency)


# The history (AC-25)


def _history(order) -> list[dict]:
	"""What was done with the order, newest first, from the changes Frappe keeps of each save."""
	versions = frappe.get_all(
		"Version",
		filters={"ref_doctype": ORDER, "docname": order.name},
		fields=["owner", "creation", "data"],
		order_by="creation desc, name desc",
	)
	names = {}
	history = []
	for version in versions:
		changes = {row[0]: row[2] for row in frappe.parse_json(version.data).get("changed") or []}
		for text, by_books in reversed(_history_texts(changes)):
			if version.owner not in names:
				names[version.owner] = frappe.db.get_value("User", version.owner, "full_name")
			history.append(
				{
					"when": version.creation,
					"user": "Books" if by_books else names[version.owner] or version.owner,
					"text": text,
				}
			)
	return history


def _history_texts(changes: dict) -> list[tuple[str, bool]]:
	"""One save's changes as sentences, each with whether the hourly job did it. A value is the text Frappe
	stored when it was saved."""
	texts = []
	if "is_paid" in changes:
		if cint(changes["is_paid"]):
			paid = ", ".join(
				value for value in (changes.get("paid_method"), changes.get("payment_reference")) if value
			)
			texts.append(_("Marked as paid: {0}").format(paid) if paid else _("Marked as paid"))
		else:
			texts.append(_("Marked as not paid"))
	if "hold_until" in changes:
		texts.append(_("Kept until {0}").format(changes["hold_until"]))
	if "party" in changes:
		texts.append(_("Customer changed to {0}").format(changes["party"]))
	status = changes.get("status")
	if status == "Fulfilled":
		texts.append(_("Fulfilled"))
	elif status == "Cancelled":
		reason = changes.get("cancel_reason")
		texts.append(_("Cancelled: {0}").format(_(reason)) if reason else _("Cancelled"))
	elif status == "Expired" and "is_paid" not in changes:
		return [*((text, False) for text in texts), (_("Expired"), True)]
	return [(text, False) for text in texts]


# Actions


@frappe.whitelist(methods=["POST"])
def mark_paid(
	name: str,
	payment_method: str,
	paid_on: str,
	reference: str | None = None,
	clearance_date: str | None = None,
) -> dict:
	"""The buyer paid the whole total. Posts nothing until the order is fulfilled (AC-5)."""

	def work(order):
		_check_can_come_back(order)
		_set_paid(order, payment_method, paid_on, reference, clearance_date)
		order.status = "Open"
		_save(order)
		notifications.online_order_paid(order)

	return _act(name, "mark_paid", work, brings_back=True)


@frappe.whitelist(methods=["POST"])
def mark_unpaid(name: str) -> dict:
	"""Undo `mark_paid`; an order whose hold ended meanwhile expires in the same step (AC-6)."""

	def work(order):
		order.is_paid = 0
		order.update(dict.fromkeys(PAYMENT_FIELDS))
		if _hold_ended(order):
			order.status = "Expired"
		_save(order)

	return _act(name, "mark_unpaid", work)


@frappe.whitelist(methods=["POST"])
def keep_longer(name: str) -> dict:
	"""Keep the items for the shop's hold hours from now, never shorter than they were kept (AC-8)."""

	def work(order):
		_check_can_come_back(order)
		hours = cint(frappe.db.get_single_value(SETTINGS, "hold_hours"))
		until = add_to_date(now_datetime(), hours=hours, as_datetime=True)
		order.hold_until = max(get_datetime(order.hold_until), until)
		order.status = "Open"
		_save(order)

	return _act(name, "keep_longer", work, brings_back=True)


@frappe.whitelist(methods=["POST"])
def fulfil(name: str, money: str, payment: dict | None = None, location: str | None = None) -> dict:
	"""Turn the order into a posted sale: its invoice, shipment and payment, all or nothing (AC-9).

	`money` says what the screen showed or staff answered: `paid`, or for an unpaid order `now` (with `payment`)
	or `not_yet`.
	"""

	def work(order):
		if money not in (("paid",) if order.is_paid else ("now", "not_yet")):
			_refuse_changed(order)
		_check_can_come_back(order)
		if money == "now":
			paid = payment or {}
			_set_paid(
				order,
				paid.get("payment_method"),
				paid.get("paid_on"),
				paid.get("reference"),
				paid.get("clearance_date"),
			)
		ships_from = _checked_ship_location(order, location)
		if shortages := _shortages(order, ships_from):
			frappe.throw("\n".join(_shortage_text(shortage) for shortage in shortages))

		invoice = _make_invoice(order, ships_from)
		if order.is_paid:
			_make_payment(order, invoice)
		order.status = "Fulfilled"
		order.location = ships_from
		_save(order)
		if money == "now":
			notifications.online_order_paid(order)
		notifications.online_order_fulfilled(order, invoice)

	return _act(name, "fulfil", work, brings_back=True, lock_items=True)


@frappe.whitelist(methods=["POST"])
def change_customer(name: str, party: str) -> dict:
	"""Sell to another customer; the buyer's typed name and phones stay (AC-23)."""

	def work(order):
		role = frappe.db.get_value("Books Party", party, "role")
		if role not in ("Customer", "Both") or not frappe.has_permission("Books Party", "read", doc=party):
			frappe.throw(_("Pick a customer."))
		order.party = party
		_save(order)

	return _act(name, "change_customer", work)


@frappe.whitelist(methods=["POST"])
def cancel_order(name: str, reason: str, was_paid: bool, note: str | None = None) -> dict:
	"""End the order and its hold for good. A paid order keeps its payment fields (AC-13)."""
	reason, note = _read_reason(reason, note)

	def work(order):
		if bool(order.is_paid) != was_paid:
			_refuse_changed(order)
		_cancel(order, reason, note)

	return _act(name, "cancel", work)


@frappe.whitelist(methods=["POST"])
def cancel_orders(names: list, reason: str, note: str | None = None) -> dict:
	"""Cancel many unpaid orders in one transaction, and say why any was skipped (AC-16)."""
	reason, note = _read_reason(reason, note)
	names = list(dict.fromkeys(str(name) for name in names))
	if not names:
		frappe.throw(_("Pick at least one order."))
	if len(names) > MAX_CANCELLED_AT_ONCE:
		frappe.throw(_("Pick at most {0} orders.").format(MAX_CANCELLED_AT_ONCE))

	def work():
		answer = {"cancelled": [], "skipped": []}
		found = {row.name for row in _lock_orders(names)}
		for name in sorted(names):
			order = frappe.get_doc(ORDER, name) if name in found else None
			if skipped := _why_skipped(order):
				answer["skipped"].append({"name": name, "reason": skipped})
			else:
				_cancel(order, reason, note)
				answer["cancelled"].append(name)
		return answer

	_check_rights()
	return _in_fresh_transaction(work)


def _why_skipped(order) -> str | None:
	if not order or not order.has_permission("read"):
		return _("Not found.")
	if order.status == "Fulfilled":
		return _("Already fulfilled.")
	if order.status == "Cancelled":
		return _("Already cancelled.")
	return _("Paid. Open it to cancel.") if order.is_paid else None


# Not actions of the screen: the hourly job and an undone sale


def expire_orders():
	"""Hourly job: an unpaid order whose hold ended is Expired (AC-17). Its stock was free already.

	Each order is locked and read again first, since it may have been paid or kept longer meanwhile. Each is
	saved on its own, so one that fails doesn't stop the rest.
	"""
	due = {"status": "Open", "is_paid": 0, "hold_until": ["<=", now_datetime()]}
	problems = set()
	for name in frappe.get_all(ORDER, filters=due, pluck="name", order_by="hold_until"):
		try:
			frappe.db.rollback()
			if not _lock_orders([name]):
				continue
			order = frappe.get_doc(ORDER, name)
			if order.status == "Open" and _hold_ended(order):
				order.status = "Expired"
				_save(order)
			frappe.db.commit()
		except Exception as error:
			problems.add(where(error))
			with suppress(Exception):
				frappe.db.rollback()
	# Outside the `except`, whose error and local values may hold a buyer's details.
	for problem in sorted(problems):
		frappe.log_error(title="Books online orders: expiry failed", message=problem)


def sale_cancelled(invoice):
	"""The order's invoice was cancelled, which ends the order too (AC-22)."""
	if not _lock_orders([invoice.online_order]):
		return
	order = frappe.get_doc(ORDER, invoice.online_order)
	if order.status == "Fulfilled":
		_cancel(order, SALE_CANCELLED, None)


# How an action runs


def _act(
	name: str, action: str, work: Callable, *, brings_back: bool = False, lock_items: bool = False
) -> dict:
	"""Do `work` on the locked order when the action still applies, and answer with its details.

	`brings_back` is for the actions that may hold stock again: they wait for the shop's checkouts (AC-7).
	"""

	def run():
		if brings_back:
			lock_shop()
		locked = _lock_orders([name])
		if not locked:
			frappe.throw(_("Order {0} not found.").format(name), frappe.DoesNotExistError)
		if lock_items and locked[0].status in ("Open", "Expired"):
			_lock_order_items(name)
		order = frappe.get_doc(ORDER, name)
		order.check_permission("read")
		if action not in _actions(order):
			_refuse_changed(order)
		work(order)
		return _details(order)

	_check_rights()
	return _in_fresh_transaction(run)


def _check_rights():
	"""Working an order needs the right to read it and to make sales, so it gives nobody a new power (AC-21).

	A locked site refuses here, before a lock on a row fails with words that name no subscription.
	"""
	frappe.has_permission(ORDER, "read", throw=True)
	frappe.has_permission(INVOICE, "submit", throw=True)
	refuse_when_locked(frappe._dict(doctype=ORDER))


def _in_fresh_transaction(work: Callable):
	"""Run `work`, once more when another request changed the same rows at the same moment (AC-15).

	Nothing is written yet when it starts over, so the rollbacks lose nothing.
	"""
	for _try in range(2):
		try:
			frappe.db.rollback()
			return work()
		except frappe.QueryDeadlockError:
			frappe.db.rollback()
			frappe.clear_messages()
		except frappe.QueryTimeoutError:
			frappe.db.rollback()
			frappe.clear_messages()
			frappe.throw(_("The store is busy. Try again."))
	frappe.throw(_("Something else changed at the same moment. Try again."))


def _lock_orders(names: list[str]) -> list:
	return frappe.db.get_values(
		ORDER,
		{"name": ["in", sorted(names)]},
		["name", "status"],
		as_dict=True,
		order_by="name",
		for_update=True,
	)


def _lock_order_items(name: str):
	"""Lock the order's items before the first plain read, as the shipment does later, so what a counter sale
	just took is seen instead of refused as a clash."""
	rows = frappe.db.get_values(
		ITEM_DOCTYPE, {"parent": name, "parenttype": ORDER}, "item", order_by="item", for_update=True
	)
	frappe.db.get_values(
		"Books Item",
		{"name": ["in", sorted({row[0] for row in rows})]},
		"name",
		order_by="name asc",
		for_update=True,
	)


def _refuse_changed(order):
	"""The order is no longer as the screen showed it: say what happened (AC-15)."""
	if order.status == "Fulfilled":
		frappe.throw(_("This order was just fulfilled. Check it again."))
	if order.status == "Cancelled":
		frappe.throw(_("This order was just cancelled. Check it again."))
	if order.status == "Expired":
		frappe.throw(_("This order expired. Check it again."))
	if order.is_paid:
		frappe.throw(_("This order was just marked as paid. Check it again."))
	frappe.throw(_("This order was just marked as not paid. Check it again."))


def _save(order):
	"""Never `db_set`, so the history has every change."""
	order.save(ignore_permissions=True, ignore_version=False)


def _cancel(order, reason: str, note: str | None):
	order.update({"status": "Cancelled", "cancel_reason": reason, "cancel_note": note})
	_save(order)


def _read_reason(reason: str, note: str | None) -> tuple[str, str | None]:
	note = (note or "").strip()
	if reason not in CANCEL_REASONS:
		frappe.throw(_("Pick a reason."))
	if reason == "Other" and not note:
		frappe.throw(_("Write a note that says why."))
	if len(note) > MAX_NOTE_LENGTH:
		frappe.throw(_("The note can be at most {0} characters.").format(MAX_NOTE_LENGTH))
	return reason, note or None


def _set_paid(order, method: str | None, paid_on: str | None, reference: str | None, clearance: str | None):
	"""Check and store how the buyer paid (AC-5)."""
	if not method or not frappe.db.exists("Books Payment Method", method):
		frappe.throw(_("Pick a payment method."))
	paid_date = _read_date(paid_on)
	if not paid_date:
		frappe.throw(_("Pick the date the buyer paid."))
	if paid_date > now_datetime().date():
		frappe.throw(_("The payment date can't be after today."))
	if paid_date < getdate(order.date):
		frappe.throw(_("The payment date can't be before the order's date."))
	reference = (reference or "").strip() or None
	if reference and len(reference) > MAX_REFERENCE_LENGTH:
		frappe.throw(_("The reference can be at most {0} characters.").format(MAX_REFERENCE_LENGTH))
	clearance_date = _read_date(clearance)
	validate_payment_details(method, reference, clearance_date)
	needs_clearance = frappe.db.get_value("Books Payment Method", method, "requires_clearance_date")
	order.update(
		{
			"is_paid": 1,
			"paid_on": paid_date,
			"paid_method": method,
			"payment_reference": reference,
			"payment_clearance_date": clearance_date if needs_clearance else None,
		}
	)


def _read_date(value: str | None):
	try:
		return datetime.strptime(value or "", "%Y-%m-%d").date()
	except ValueError:
		return None


# Stock


def _needed(order) -> dict[str, Decimal]:
	"""How much the order needs of each item whose stock is tracked; nothing while inventory is off."""
	if not inventory_on():
		return {}
	needed = {}
	for row in order.items:
		needed[row.item] = needed.get(row.item, Decimal(0)) + as_decimal(row.quantity)
	tracked = frappe.get_all("Books Item", {"name": ["in", list(needed)], "track_item": 1}, pluck="name")
	return {item: quantity for item, quantity in needed.items() if item in tracked}


def _check_can_come_back(order):
	"""An order whose hold ended may hold stock again only while the store could still sell it (AC-7)."""
	if not _hold_ended(order) or not (needed := _needed(order)):
		return
	is_pickup = order.fulfilment == "Pickup"
	available = available_quantities(list(needed), order.location if is_pickup else None)
	short = [
		_("Not enough stock to bring this order back: {0}, {1} left of {2}.").format(
			item, format_quantity(max(available.get(item, Decimal(0)), Decimal(0))), format_quantity(quantity)
		)
		for item, quantity in needed.items()
		if available.get(item, Decimal(0)) < quantity
	]
	if short:
		frappe.throw("\n".join(short))


def _pickable_locations(order) -> list[str]:
	"""Where staff may ship this order from; none when there is nothing to pick (AC-9)."""
	if not inventory_on() or (order.fulfilment == "Pickup" and order.location):
		return []
	return _usable_locations()


def _usable_locations() -> list[str]:
	everywhere = frappe.get_all("Books Location", pluck="name", order_by="name")
	allowed = allowed_location_names(doctype=INVOICE)
	return [name for name in everywhere if name in allowed] if allowed else everywhere


def ship_location(order, picked: str | None = None) -> str | None:
	"""Where the order ships from: the one place this is decided (AC-9).

	A pickup order always ships from its own location. Another ships from the picked one, else its own. None
	when nothing was picked for an order with no location, or while inventory is off for the default one.
	"""
	if not inventory_on():
		return order.location
	if order.fulfilment == "Pickup" and order.location:
		if picked and picked != order.location:
			frappe.throw(_("This order ships from {0}.").format(order.location))
		return order.location
	if picked and picked not in _usable_locations():
		frappe.throw(_("Pick a location you can use."))
	return picked or order.location


def _checked_ship_location(order, picked: str | None) -> str | None:
	location = ship_location(order, picked)
	if not location and inventory_on():
		frappe.throw(_("Pick a location you can use."))
	return location


def _shortages(order, location: str | None) -> list[dict]:
	"""Each item with less on the shelf at `location` than the order needs, by the shipment's own rule, so this
	and the shipment never disagree. Holds don't count (AC-12)."""
	needed = _needed(order) if location else {}
	if not needed:
		return []
	shelf = shelf_quantities(list(needed))
	usable = _usable_locations()
	shortages = []
	for item, quantity in needed.items():
		here = shelf.get((item, location), Decimal(0))
		if here < quantity:
			elsewhere = next(
				(other for other in usable if shelf.get((item, other), Decimal(0)) >= quantity), None
			)
			shortages.append(
				{
					"item": item,
					"needed": format_quantity(quantity),
					"here": format_quantity(here),
					"location": location,
					"elsewhere": elsewhere,
				}
			)
	return shortages


def _shortage_text(shortage: dict) -> str:
	text = _("{0}: {1} of {2} at {3}.").format(
		shortage["item"], shortage["here"], shortage["needed"], shortage["location"]
	)
	if shortage["elsewhere"]:
		text += " " + _("{0} has enough.").format(shortage["elsewhere"])
	return text


# The sale


def _make_invoice(order, location: str | None):
	"""Submit the order as a sales invoice of exactly what the buyer agreed to (AC-10, AC-11)."""
	rows = [
		{
			"item": row.item,
			"quantity": row.quantity,
			"unit": row.unit,
			"transfer_unit": row.unit,
			"rate": row.rate,
			"is_manual_rate": 1,
			# Never None, which would take the item's tax of today.
			"tax": row.tax or "",
		}
		for row in order.items
	]
	if as_decimal(order.delivery_fee) > 0:
		rows.append(
			{
				"item": order.delivery_fee_item,
				"quantity": 1,
				"rate": order.delivery_fee,
				"is_manual_rate": 1,
				"tax": order.delivery_tax or "",
			}
		)
	invoice = frappe.get_doc(
		{
			"doctype": INVOICE,
			"online_order": order.name,
			"party": order.party,
			"date": now_datetime(),
			"currency": order.currency,
			"exchange_rate": 1,
			"location": location,
			"is_pos": 0,
			"make_auto_payment": 0,
			"make_auto_stock_transfer": int(inventory_on()),
			"items": rows,
		}
	)
	# A Python flag, which no request can set.
	invoice.flags.from_online_order = True
	invoice.insert(ignore_permissions=True)
	invoice.submit()
	if as_decimal(invoice.grand_total) != as_decimal(order.grand_total):
		frappe.throw(
			_(
				"The tax changed since this order was placed. The buyer agreed to {0}, and the invoice would be"
				" {1}. Cancel this order, or make the sale by hand."
			).format(_total(order), pages.money_text(as_decimal(invoice.grand_total), order.currency))
		)
	return invoice


def _make_payment(order, invoice):
	"""Post the money the buyer paid, dated when they paid it (AC-9, AC-10)."""
	account = frappe.db.get_value(
		"Books Payment Method", order.paid_method, "account"
	) or default_payment_account(INVOICE)
	if not account:
		frappe.throw(_("Set a default payment account in Books Defaults."))
	paid_on = getdate(order.paid_on)
	payment = map_invoice_payment(
		INVOICE, invoice.name, ignore_permissions=True, payment_method=order.paid_method
	)
	payment.update(
		{
			"date": invoice.date if paid_on == getdate(invoice.date) else get_datetime(paid_on),
			"payment_account": account,
			"reference_id": order.payment_reference,
			"clearance_date": order.payment_clearance_date,
		}
	)
	payment.flags.ignore_permissions = True
	# The order's own push says it without the buyer's name (AC-19).
	payment.flags.books_counter_payment = True
	payment.insert()
	payment.submit()
