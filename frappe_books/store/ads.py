"""TikTok and Meta ad pixels on the store: which pages may load one, and what each network is told (spec 0046).

Every amount is worked out here; the page's script only passes it on. Nothing in this module may stop a page or an
order, so callers go through `quietly`, and nothing it returns says who a buyer is.
"""

import re
from collections.abc import Callable
from contextlib import suppress
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from typing import NamedTuple

import frappe
from frappe import _
from frappe.utils import now_datetime

from frappe_books.accounting.money import as_decimal
from frappe_books.store.locks import where

SETTINGS = "Books Store Settings"
ORDER = "Books Online Order"
SHOP = "shop"
CHECKOUT = "checkout"
FALLBACK_CURRENCY = "USD"
# An order this old is no longer news to an ad account (AC-10).
PURCHASE_AGE = timedelta(hours=24)
VALUE_PLACES = Decimal("0.01")
PRICE_PLACES = Decimal("0.0001")

# Copied from each network's own page on 2026-12-25. Neither lists TZS. Meta's page doesn't say whether it covers
# pixel events, so add a currency there only once its Test events tool shows it is taken.
TIKTOK_CURRENCIES = frozenset(
	"AED ARS AUD BDT BHD BIF BOB BRL CAD CHF CLP CNY COP CRC CZK DKK DZD EGP EUR GBP GTQ HKD HNL HUF IDR ILS INR "
	"ISK JPY KES KHR KRW KWD KZT MAD MOP MXN MYR NGN NIO NOK NZD OMR PEN PHP PKR PLN PYG QAR RON RUB SAR SEK SGD "
	"THB TRY TWD UAH USD VES VND ZAR".split()
)
META_CURRENCIES = frozenset(
	"AED ARS AUD BOB BRL CAD CHF CLP CNY COP CRC CZK DKK EUR GBP GTQ HKD HNL HUF IDR ILS INR ISK JPY KRW MOP MXN "
	"MYR NIO NOK NZD PEN PHP PLN PYG QAR RON RUB SAR SEK SGD THB TRY TWD USD UYU VEF VND ZAR".split()
)


class Network(NamedTuple):
	label: str
	field: str
	# Neither network publishes the form of its ids, so these are loose on purpose (AC-2). `validateAdPixel` in
	# `StoreSettings.ts` has the same patterns.
	plain: re.Pattern
	snippets: tuple[re.Pattern, ...]
	currencies: frozenset[str]


NETWORKS = {
	"tiktok": Network(
		label="TikTok",
		field="tiktok_pixel_id",
		# At least one letter, so a Meta id pasted in the wrong field is refused.
		plain=re.compile(r"(?=[0-9]*[A-Za-z])[A-Za-z0-9]{10,40}"),
		snippets=(re.compile(r"""ttq\s*\.\s*load\s*\(\s*(['"])(?P<id>[^'"]*)\1"""),),
		currencies=TIKTOK_CURRENCIES,
	),
	"meta": Network(
		label="Meta (Facebook and Instagram)",
		field="meta_pixel_id",
		plain=re.compile(r"[0-9]{10,20}"),
		snippets=(
			re.compile(r"""fbq\s*\(\s*(['"])init\1\s*,\s*(['"])(?P<id>[^'"]*)\2"""),
			re.compile(r"""facebook\.com/tr\?id=(?P<id>[^&'"\s<>]*)"""),
		),
		currencies=META_CURRENCIES,
	),
}


def read_id(network: str, pasted: str | None) -> str | None:
	"""The pixel id in what a Manager pasted, the id alone or the network's whole code (AC-2); "" for nothing, None
	when no single id can be read from it."""
	pasted = (pasted or "").strip()
	plain = NETWORKS[network].plain
	if not pasted or plain.fullmatch(pasted):
		return pasted
	found = {match["id"] for snippet in NETWORKS[network].snippets for match in snippet.finditer(pasted)}
	if len(found) != 1:
		return None
	(pixel,) = found
	return pixel if plain.fullmatch(pixel) else None


def checked_ids(settings: dict) -> dict[str, str]:
	"""The ids of the networks that are set. A direct database write skips the controller, so each is checked
	again and one that fails is left out (AC-17)."""
	return {
		key: value
		for key, network in NETWORKS.items()
		if (value := settings.get(network.field)) and network.plain.fullmatch(value)
	}


def takes_currency(network: str, currency: str) -> bool:
	return currency in NETWORKS[network].currencies


def names_of(networks) -> str | None:
	"""The networks as a buyer reads them: "TikTok", or two joined with "and" (AC-13)."""
	names = [NETWORKS[key].label for key in networks]
	return _("{0} and {1}").format(*names) if len(names) == 2 else next(iter(names), None)


def page_ads(kind: str, ids: dict[str, str]) -> dict | None:
	"""What a page carries so its script may load a pixel; None for no pixel (AC-4).

	Guests only: the store shares its address with /books, so a network's file would run with a staff session.
	"""
	if not ids or frappe.session.user != "Guest":
		return None
	return {"kind": kind, **{key: ids.get(key) for key in NETWORKS}}


def item_events(item: str, price: Decimal, currency: str) -> dict:
	"""One of `item` for each network that is set: ViewContent, and the pattern for AddToCart (AC-8)."""
	return _events([(item, 1, price)], price, currency)


def cart_events(lines: list[tuple[str, int, Decimal]], total: Decimal, currency: str) -> dict | None:
	"""InitiateCheckout for the lines that can be ordered; None with nothing to order or no network set."""
	return _events(lines, total, currency, counted=True) or None if lines else None


def purchase(order: str) -> dict | None:
	"""The Purchase of a saved order, with an id that can't lead back to it (AC-10). None once the order is a day
	old or cancelled, and when no network is set."""
	if not checked_ids(_stored()):
		return None
	sale = frappe.db.get_value(
		ORDER, order, ["token", "date", "status", "currency", "grand_total"], as_dict=True
	)
	if sale.status == "Cancelled" or sale.date < now_datetime() - PURCHASE_AGE:
		return None
	rows = frappe.get_all(
		f"{ORDER} Item",
		filters={"parent": order, "parenttype": ORDER, "parentfield": "items"},
		fields=["item", "quantity", "rate"],
		parent_doctype=ORDER,
		order_by="idx",
	)
	lines = [(row.item, int(row.quantity), as_decimal(row.rate)) for row in rows]
	return {
		"id": sha256(f"ads:{sale.token}".encode()).hexdigest()[:32],
		"events": _events(lines, as_decimal(sale.grand_total), sale.currency, counted=True),
	}


def quietly(build: Callable, *args):
	"""What `build` returns, or None when it fails: ads never break the store (AC-16).

	Logged at most once per request, and outside the `except`, so nothing that logs can pick up the error itself.
	"""
	problem = None
	try:
		return build(*args)
	except Exception as error:
		problem = where(error)
	if not frappe.local.flags.store_ads_failed:
		frappe.local.flags.store_ads_failed = True
		# Frappe copies the request into every Error Log, and checkout's holds the key of an order.
		frappe.local.form_dict = frappe._dict()
		with suppress(Exception):
			frappe.log_error(title="Books store ads", message=problem)
	return None


def _events(lines: list[tuple], total: Decimal, currency: str, counted: bool = False) -> dict:
	stored = _stored()
	rate = as_decimal(stored.get("usd_rate"))
	shapes = {"tiktok": _tiktok_event, "meta": _meta_event}
	events = {}
	for key in checked_ids(stored):
		# What an amount is divided by to be in a currency the network takes; None leaves amounts out (AC-9).
		if takes_currency(key, currency):
			divisor, sent = Decimal(1), currency
		else:
			divisor, sent = (rate if rate > 0 else None), FALLBACK_CURRENCY
		events[key] = shapes[key](
			[(item, qty, _number(price, divisor, PRICE_PLACES)) for item, qty, price in lines], counted
		)
		value = _number(total, divisor, VALUE_PLACES)
		if value is not None:
			events[key].update(value=value, currency=sent)
	return events


def _tiktok_event(lines: list[tuple], _counted: bool) -> dict:
	return {
		"contents": [
			{
				"content_id": item,
				"content_name": item,
				"content_type": "product",
				"quantity": qty,
				**({} if price is None else {"price": price}),
			}
			for item, qty, price in lines
		]
	}


def _meta_event(lines: list[tuple], counted: bool) -> dict:
	event = {
		"contents": [
			{"id": item, "quantity": qty, **({} if price is None else {"item_price": price})}
			for item, qty, price in lines
		],
		"content_ids": [item for item, _qty, _price in lines],
		"content_type": "product",
	}
	return {**event, "num_items": sum(qty for _item, qty, _price in lines)} if counted else event


def _number(amount: Decimal, divisor: Decimal | None, places: Decimal) -> float | None:
	"""A JSON number, rounded as the last step; None for no price or no rate."""
	if divisor is None or amount <= 0:
		return None
	return float((amount / divisor).quantize(places, rounding=ROUND_HALF_UP))


def _stored() -> dict:
	return frappe.db.get_singles_dict(SETTINGS)
