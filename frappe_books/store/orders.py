"""Reading online orders for the buyer who placed them: by the key their browser made, and by the token in the
address of the thank you page (spec 0044 AC-13, AC-15, AC-16).

An order is never found by its number here, since numbers can be guessed. Reads name their fields, and what a
buyer may see is chosen in `order_page`: the address may be forwarded, so it holds nothing that says who they are.
"""

import re

import frappe
from frappe import _
from frappe.utils import format_datetime, now_datetime

from frappe_books.accounting.money import as_decimal
from frappe_books.store import pages

DOCTYPE = "Books Online Order"
ITEM_DOCTYPE = "Books Online Order Item"
KEY_PATTERN = re.compile(r"[0-9a-f]{32}", re.ASCII)
TIME_FORMAT = "d MMM yyyy, HH:mm"
PAGE_FIELDS = (
	"name",
	"status",
	"is_paid",
	"hold_until",
	"phone",
	"fulfilment",
	"pickup_label",
	"pickup_address",
	"pickup_hours",
	"pay_on_delivery",
	"payment_label",
	"payment_instructions",
	"currency",
	"subtotal",
	"delivery_fee",
	"tax_total",
	"grand_total",
)


def is_key(value: str | None) -> bool:
	"""Whether `value` has the form of a request key or a token."""
	return bool(value and KEY_PATTERN.fullmatch(value))


def placed_with(request_key: str | None) -> dict | None:
	"""What the browser needs of the order this key already placed (AC-13)."""
	if not is_key(request_key):
		return None
	order = frappe.db.get_value(DOCTYPE, {"request_key": request_key}, ["name", "token"], as_dict=True)
	if not order:
		return None
	items = frappe.get_all(
		ITEM_DOCTYPE, filters=_rows_of(order.name), pluck="item", parent_doctype=DOCTYPE, order_by="idx"
	)
	return order_link(order.name, order.token, items)


def order_link(number: str, token: str, items: list[str]) -> dict:
	return {"number": number, "url": f"/order/{token}", "items": items}


def waiting_orders(phone: str) -> int:
	"""How many unpaid orders this phone number keeps stock aside with right now (AC-18)."""
	return frappe.db.count(
		DOCTYPE, {"phone": phone, "status": "Open", "is_paid": 0, "hold_until": [">", now_datetime()]}
	)


def order_page(token: str) -> dict | None:
	"""The thank you page, with the order as it stands now (AC-15, AC-16)."""
	if not is_key(token):
		return None
	order = frappe.db.get_value(DOCTYPE, {"token": token}, PAGE_FIELDS, as_dict=True)
	if not order:
		return None
	rows = frappe.get_all(
		ITEM_DOCTYPE,
		filters=_rows_of(order.name),
		fields=["item", "quantity", "unit", "rate", "amount"],
		parent_doctype=DOCTYPE,
		order_by="idx",
	)

	def money(amount) -> str:
		return pages.money_text(as_decimal(amount), order.currency)

	page = pages.shell()
	store, total = page["store"], money(order.grand_total)
	is_pickup = order.fulfilment == "Pickup"
	return {
		**page,
		"title": pages.page_title(_("Order {0}").format(order.name), page),
		"number": order.name,
		"state": _state(order, total),
		"lines": [
			{
				"name": row.item,
				"qty": int(row.quantity),
				"price": pages.price_text(as_decimal(row.rate), row.unit, order.currency),
				"amount": money(row.amount),
			}
			for row in rows
		],
		"subtotal": money(order.subtotal),
		"delivery": _("Pickup, free")
		if is_pickup
		else (money(order.delivery_fee) if order.delivery_fee else _("Free")),
		"tax": money(order.tax_total) if order.tax_total else None,
		"total": total,
		"pickup": {
			"label": _("Pickup at {0}").format(order.pickup_label),
			"address": order.pickup_address,
			"opening_hours": order.pickup_hours,
		}
		if is_pickup
		else None,
		"phone_end": order.phone[-3:],
		"message_url": pages.whatsapp_link(
			store["whatsapp_url"],
			_("Hello, I placed order {number} for {total}: {link}").format(
				number=order.name, total=total, link=f"{store['url']}/order/{token}"
			),
		),
	}


def _state(order, total: str) -> dict:
	"""What the buyer reads about their order; how to pay is there only while they should pay (AC-16)."""
	if order.status == "Fulfilled":
		return {"message": _("Your order is complete.")}
	if order.status == "Cancelled":
		return {"message": _("This order was cancelled.")}
	if order.status == "Open" and order.is_paid:
		return {"message": _("Payment received. The shop is preparing your order.")}
	if order.status != "Open" or order.hold_until <= now_datetime():
		return {"message": _("We no longer keep these items for you. Message the shop before you pay.")}
	kept = _("We keep your items until {0}.").format(format_datetime(order.hold_until, TIME_FORMAT))
	if order.pay_on_delivery:
		return {
			"message": _("Order received. You pay {0} when you get your order.").format(total),
			"kept": kept,
		}
	return {
		"message": _("Waiting for your payment."),
		"kept": kept,
		"pay": {
			"label": order.payment_label,
			"instructions": order.payment_instructions,
			"total": total,
			"reference": _("Write {0} as the payment reference.").format(order.name),
		},
	}


def _rows_of(order: str) -> dict:
	return {"parent": order, "parenttype": DOCTYPE, "parentfield": "items"}
