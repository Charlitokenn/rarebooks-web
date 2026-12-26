"""The buyer's cart, priced and checked live (spec 0043).

The cart itself is kept in the buyer's browser, so nothing in it is trusted. `quote` can be called by a guest: it
reads, never writes, and answers with the cart already drawn. Checkout (`checkout.py`, spec 0044) calls
`build_cart` too, so what a buyer sees is what they are asked to pay.
"""

import re
from decimal import Decimal

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from markupsafe import escape

from frappe_books.store import ads, pages
from frappe_books.store.catalogue import (
	LISTED,
	PICTURE_FIELDS,
	available_quantities,
	inventory_on,
	small_picture,
)
from frappe_books.store.pages import MAX_LINE_QTY
from frappe_books.store.settings import DOCTYPE, public_settings, store_prices
from frappe_books.store.totals import store_totals

# `MAX_CART_LINES` in `cart_script.html` is the same number.
MAX_CART_LINES = 50
MAX_NAME_LENGTH = 140
# Many buyers can share one address of their phone company, so this only slows a flood (AC-18).
QUOTE_CALLS_PER_MINUTE = 300
SEEN_PRICE_PATTERN = re.compile(r"^\d{1,12}(\.\d{1,4})?$", re.ASCII)

DELIVERY = "delivery"
PICKUP = "pickup"

# Why a line can't be ordered (AC-9).
SOLD_OUT = "sold_out"
NO_PRICE = "no_price"
TOO_MANY = "too_many"


@frappe.whitelist(allow_guest=True, methods=["POST"])
@frappe.read_only()
@rate_limit(limit=QUOTE_CALLS_PER_MINUTE, seconds=60)
def quote(lines: list, fulfil: dict | None = None, seen: dict | None = None) -> dict:
	"""The buyer's cart drawn as HTML, with what their browser must drop or keep (AC-18).

	`seen` maps an item to the price the buyer last saw, as text.
	"""
	# English only for now, as the store's pages are (spec 0041 AC-17).
	frappe.local.lang = "en"
	if closed := closed_answer():
		return closed
	check_line_count(lines)

	cart = build_cart(clean_lines(lines), fulfil)
	currency = cart["settings"]["currency"]
	changes = _price_changes(cart["lines"], seen or {}, currency)
	return {
		"state": pages.OPEN,
		"html": _draw(cart, changes) if cart["lines"] else "",
		"notices": said([*cart_notices(cart), *changes.values()]),
		"dropped": cart["dropped"],
		"fulfil": cart["fulfil"],
		"seen": _seen_prices(cart["lines"], seen or {}),
		# The buyer's own quantities, so the header says the same here as on every other page.
		"count": sum(line["asked"] for line in cart["lines"]),
		"can_checkout": cart["can_checkout"],
		"ads": ads.quietly(_ad_events, cart),
	}


def _ad_events(cart: dict) -> dict | None:
	"""InitiateCheckout, for the page to send when the buyer goes on to checkout (spec 0046 AC-7)."""
	lines = [(line["item"], line["qty"], line["price"]) for line in cart["lines"] if line["orderable"]]
	return ads.cart_events(lines, cart["totals"]["total"], cart["settings"]["currency"])


def closed_answer() -> dict | None:
	"""What a store that is not open answers a guest's call with; one that never opened isn't there at all."""
	state = pages.root_state()
	if state == pages.DEFAULT:
		raise frappe.DoesNotExistError
	return {"state": pages.CLOSED} if state == pages.CLOSED else None


def check_line_count(lines: list) -> None:
	if len(lines) > MAX_CART_LINES:
		frappe.throw(_("Your cart has too many lines."))


def clean_lines(lines: list) -> list[dict]:
	"""The lines that can be read, as the browser's own script reads them; one line for each item (AC-18)."""
	quantities = {}
	for line in lines:
		if not isinstance(line, dict):
			continue
		item, qty = line.get("item"), line.get("qty")
		if not isinstance(item, str) or not 0 < len(item) <= MAX_NAME_LENGTH:
			continue
		# `type`, since True is an int too.
		if type(qty) is not int or not 1 <= qty <= MAX_LINE_QTY:
			continue
		quantities[item] = min(quantities.get(item, 0) + qty, MAX_LINE_QTY)
	return [{"item": item, "qty": qty} for item, qty in quantities.items()]


def build_cart(lines: list[dict], fulfil: dict | None) -> dict:
	"""Check cleaned `lines` against what the store lists, charges and has in stock right now (AC-4).

	Each line keeps the buyer's quantity as `asked`; `qty` is what can be ordered. Nothing here comes from the
	catalogue, which may be a minute old. A stock count never leaves this function above 5.
	"""
	settings = public_settings()
	choices = _choices(settings)
	fulfil, choice_dropped = _resolve_choice(fulfil, choices)
	items = _listed([line["item"] for line in lines])
	names = list(items)
	prices = store_prices(names)
	tracked = [name for name, row in items.items() if row.track_item] if inventory_on() else []
	stock = _stock(tracked, fulfil)

	priced = [
		_priced_line(line, items[line["item"]], prices.get(line["item"], Decimal(0)), stock.get(line["item"]))
		for line in lines
		if line["item"] in items
	]
	totals = store_totals(priced, fulfil, settings)
	return {
		"settings": settings,
		"lines": priced,
		"dropped": [line["item"] for line in lines if line["item"] not in items],
		"choices": choices,
		"fulfil": fulfil,
		"choice_dropped": choice_dropped,
		"totals": totals,
		"can_checkout": bool(fulfil and totals["lines"]),
	}


def _listed(names: list[str]) -> dict[str, dict]:
	"""The listed items among `names`, by exact name: MariaDB also matches another letter case (AC-4)."""
	if not names:
		return {}
	rows = frappe.get_all(
		"Books Item",
		filters={**LISTED, "name": ["in", names]},
		fields=["name", "unit", "track_item", *PICTURE_FIELDS],
	)
	found = {row.name: row for row in rows}
	return {name: found[name] for name in names if name in found}


def _stock(tracked: list[str], fulfil: dict | None) -> dict[str, int]:
	"""Whole units of each tracked item, at the chosen pickup point or over every location (AC-7)."""
	location = None
	if fulfil and fulfil["mode"] == PICKUP:
		location = frappe.db.get_value(
			"Books Store Pickup Point", {"name": fulfil["point"], "parent": DOCTYPE}, "location"
		)
		if not location:
			# Without a filter this would count every location's stock as this point's.
			return dict.fromkeys(tracked, 0)
	available = available_quantities(tracked, location)
	return {name: pages.whole_units(available.get(name, Decimal(0))) for name in tracked}


def _priced_line(line: dict, row: dict, price: Decimal, n: int | None) -> dict:
	"""One line by the rules of AC-7 to AC-9; `n` is None when the item's stock is not counted."""
	asked = qty = line["qty"]
	limit = MAX_LINE_QTY
	left = problem = None
	if n is not None:
		_line, limit = pages.item_limit({"track_item": True}, n, True)
		if not limit:
			problem = SOLD_OUT
		elif limit < MAX_LINE_QTY:
			left = n
			# A line that can't be ordered keeps the buyer's quantity (AC-9).
			qty = min(asked, n) if price > 0 else asked
			# A box drawn above its own max would be cut down, and saved, by a buyer who only passes through it.
			limit = max(limit, qty)
		elif asked > n:
			problem = TOO_MANY
	if price <= 0 and not problem:
		problem = NO_PRICE
	return {
		"item": row.name,
		"unit": row.unit or None,
		"store_image": row.store_image or None,
		"image_small": small_picture(row),
		"asked": asked,
		"qty": qty,
		"price": price,
		"limit": limit,
		"left": left,
		"problem": problem,
		"orderable": problem is None,
	}


def _choices(settings: dict) -> list[dict]:
	"""The ways a buyer can get an order now (AC-6)."""
	choices = []
	if settings["offer_delivery"]:
		fee = settings["delivery_fee"]
		choices.append(
			{
				"mode": DELIVERY,
				"point": None,
				"label": _("Delivery") if fee > 0 else _("Free delivery"),
				"fee": pages.money_text(fee, settings["currency"]) if fee > 0 else None,
			}
		)
	if settings["offer_pickup"]:
		choices += [
			{
				"mode": PICKUP,
				"point": point["key"],
				"label": _("Pickup at {0}").format(point["label"]),
				"name": point["label"],
				"address": point["address"],
				"opening_hours": point["opening_hours"],
			}
			for point in settings["pickup_points"]
		]
	return choices


def _resolve_choice(fulfil: dict | None, choices: list[dict]) -> tuple[dict | None, bool]:
	"""The choice in effect, and whether the buyer's earlier one is no longer offered (AC-6)."""
	wanted = _read_choice(fulfil)
	offered = [_choice_key(choice) for choice in choices]
	dropped = bool(wanted) and wanted not in offered
	if len(offered) == 1:
		wanted = offered[0]
	elif dropped:
		wanted = None
	return ({"v": 1, "mode": wanted[0], "point": wanted[1]} if wanted and offered else None), dropped


def _read_choice(fulfil: dict | None) -> tuple[str, str | None] | None:
	if not isinstance(fulfil, dict) or type(fulfil.get("v")) is not int or fulfil["v"] != 1:
		return None
	mode, point = fulfil.get("mode"), fulfil.get("point")
	if mode == DELIVERY:
		return DELIVERY, None
	return (PICKUP, point) if mode == PICKUP and isinstance(point, str) else None


def _choice_key(choice: dict) -> tuple[str, str | None]:
	return choice["mode"], choice["point"]


def _last_seen(seen: dict, item: str) -> Decimal | None:
	"""The price the buyer last saw for `item`; 0 is "Ask for price", which is no price (AC-10)."""
	old = seen.get(item)
	if not isinstance(old, str) or not SEEN_PRICE_PATTERN.fullmatch(old):
		return None
	return Decimal(old) or None


def _seen_prices(lines: list[dict], seen: dict) -> dict[str, str]:
	"""The prices for the browser to remember. A line that can't be ordered keeps its old one, since its change
	is not said until it can be (AC-10)."""
	prices = {}
	for line in lines:
		old = None if line["orderable"] else _last_seen(seen, line["item"])
		if price := old or max(line["price"], Decimal(0)):
			prices[line["item"]] = str(price)
	return prices


def _price_changes(lines: list[dict], seen: dict, currency: str) -> dict[str, str]:
	"""Map each item whose price is not the one the buyer last saw to the sentence that says so (AC-10)."""
	changes = {}
	for line in lines:
		old = _last_seen(seen, line["item"])
		if line["orderable"] and old and old != line["price"]:
			changes[line["item"]] = _("Price changed from {0} to {1}.").format(
				pages.money_text(old, currency), pages.money_text(line["price"], currency)
			)
	return changes


def cart_notices(cart: dict) -> list[str]:
	"""What this look at the cart had to change of what the buyer asked for."""
	notices = [
		_("{0} is no longer available and was removed from your cart.").format(item)
		for item in cart["dropped"]
	]
	if cart["choice_dropped"]:
		notices.append(_("Your earlier choice is no longer offered. Choose delivery or pickup again."))
	return notices + [
		_("Only {0} left, so we lowered your quantity of {1} to {0}.").format(line["qty"], line["item"])
		for line in cart["lines"]
		if line["qty"] < line["asked"]
	]


def said(notices: list[str]) -> list[str]:
	"""Notices as the escaped HTML the browser's script reads."""
	return [str(escape(notice)) for notice in notices]


def chosen_choice(cart: dict) -> dict | None:
	"""The way to get the order that is in effect, as `_choices` describes it."""
	fulfil = cart["fulfil"]
	return next((c for c in cart["choices"] if fulfil and _choice_key(c) == _read_choice(fulfil)), None)


def _draw(cart: dict, changes: dict[str, str]) -> str:
	"""The lines, the choices and the totals."""
	settings, totals = cart["settings"], cart["totals"]
	store = pages.store_identity(settings)
	chosen = chosen_choice(cart)
	point = chosen["name"] if chosen and chosen["mode"] == PICKUP else None

	def money(amount: Decimal) -> str:
		return pages.money_text(amount, settings["currency"])

	return frappe.get_template("templates/store/cart_fragment.html").render(
		{
			"lines": [_line_view(line, cart, store, point, changes, money) for line in cart["lines"]],
			"choices": [{**choice, "checked": choice is chosen} for choice in cart["choices"]],
			"subtotal": money(totals["subtotal"]),
			"delivery": delivery_text(cart, chosen, money),
			"tax": money(totals["tax"]) if totals["tax"] > 0 else None,
			"total_label": _("Total") if chosen else _("Total before delivery"),
			"total": money(totals["total"]),
			"left_out": len(totals["lines"]) < len(cart["lines"]),
			"can_checkout": cart["can_checkout"],
			"reason": _reason(cart),
		}
	)


def _line_view(line: dict, cart: dict, store: dict, point: str | None, changes: dict, money) -> dict:
	mark = None
	if line["problem"] == SOLD_OUT:
		mark = _("Not available at {0}").format(point) if point else _("Sold out")
	elif line["problem"] == TOO_MANY:
		mark = _("There isn't enough stock for this quantity. Try fewer.")
	elif line["left"]:
		mark = (
			_("Only {0} left at {1}").format(line["left"], point)
			if point
			else _("Only {0} left").format(line["left"])
		)
	paid = cart["totals"]["lines"].get(line["item"])
	card = pages.item_card({**line, "name": line["item"], "sold_out": line["problem"] == SOLD_OUT}, store)
	return {
		**card,
		"qty": line["qty"],
		"limit": line["limit"],
		"mark": mark,
		"change": changes.get(line["item"]),
		"orderable": line["orderable"],
		"amount": money(paid["amount"]) if paid else None,
	}


def delivery_text(cart: dict, chosen: dict | None, money) -> str | None:
	"""The delivery row of the totals; None leaves it out."""
	if not chosen:
		return _("Choose delivery or pickup") if cart["choices"] else None
	if chosen["mode"] == PICKUP:
		return _("Pickup, free")
	if cart["totals"]["delivery_fee"] > 0:
		return money(cart["totals"]["delivery_fee"])
	# With nothing to deliver no fee is counted, which is not the same as free.
	return _("Free") if cart["settings"]["delivery_fee"] <= 0 else None


def _reason(cart: dict) -> str | None:
	"""Why the buyer can't go on to checkout (AC-6, AC-14)."""
	if not cart["choices"]:
		return _("This store isn't taking orders right now.")
	if not cart["fulfil"]:
		return _("Choose delivery or pickup.")
	return None if cart["can_checkout"] else _("Nothing in your cart can be ordered right now.")
