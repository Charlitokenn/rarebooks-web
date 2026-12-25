"""Turning a cart into an online order (spec 0044).

`review` draws what the buyer would order, and `place_order` saves it when nothing changed since they looked. Both
work everything out again with the cart's own `build_cart`; nothing the browser says about money is ever stored.

Orders of one shop are placed one at a time: `_lock_shop` is held until Frappe commits at the end of the request,
so each order sees the stock the one before it holds. Only `place_order` takes that lock, never the counter.
"""

import re
import traceback
from contextlib import suppress
from decimal import Decimal

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, cint, now_datetime

from frappe_books.store import cart as store_cart
from frappe_books.store import orders, pages
from frappe_books.store.buyer import customer_for, read_buyer
from frappe_books.store.cart import DELIVERY, PICKUP, TOO_MANY, build_cart
from frappe_books.store.catalogue import inventory_on
from frappe_books.store.settings import DOCTYPE, public_settings

REVIEWS_PER_MINUTE = 300
ORDERS_PER_HOUR = 60
LOCK_WAIT_SECONDS = 5
# A phone number may keep stock aside with this many unpaid orders at once (AC-18).
MAX_WAITING_ORDERS = 3
# The key of paying on delivery or pickup among the payment options, whose own keys are row names.
ON_DELIVERY = "on_delivery"
AMOUNT_PATTERN = re.compile(r"\d{1,18}(\.\d{1,9})?", re.ASCII)
# What another request can cause at the same moment, a customer just made with the same name included.
TRY_AGAIN = (frappe.QueryDeadlockError, frappe.DuplicateEntryError, frappe.UniqueValidationError)


class NotOrderable(Exception):
	"""The store's own setup can't take this order (AC-17). The text is a reason for the log, never shown."""


@frappe.whitelist(allow_guest=True, methods=["POST"])
@frappe.read_only()
@rate_limit(limit=REVIEWS_PER_MINUTE, seconds=60)
def review(lines: list, fulfil: dict | None = None, request_key: str | None = None) -> dict:
	"""What the buyer would order right now, or the order their key already placed (AC-3)."""
	frappe.local.lang = "en"
	if closed := store_cart.closed_answer():
		return closed
	if placed := orders.placed_with(request_key):
		return {"state": "exists", **placed}
	store_cart.check_line_count(lines)
	cart = build_cart(store_cart.clean_lines(lines), fulfil)
	left_out = [
		_("{0} can't be ordered right now and was left out.").format(line["item"])
		for line in cart["lines"]
		if not line["orderable"]
	]
	return _review_answer(cart, [*store_cart.cart_notices(cart), *left_out])


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=ORDERS_PER_HOUR, seconds=60 * 60)
def place_order(
	lines: list | None = None,
	fulfil: dict | None = None,
	buyer: dict | None = None,
	payment: str | None = None,
	agreed: dict | None = None,
	request_key: str | None = None,
	website: str | None = None,
) -> dict:
	"""Save the order, when it is still what the buyer agreed to (AC-6 to AC-8, AC-13).

	Every argument but `website` is needed. `website` is a field no person sees. Any answer but `placed` leaves nothing behind.
	"""
	# Frappe copies this into every Error Log, and it holds the buyer's details (AC-20).
	frappe.local.form_dict = frappe._dict()
	frappe.local.lang = "en"
	if closed := store_cart.closed_answer():
		return closed
	# Checked here, since Frappe answers a missing argument with an error it logs with all that was sent.
	if None in (lines, fulfil, buyer, payment, agreed) or not orders.is_key(request_key):
		frappe.throw(_("This order can't be read."))
	store_cart.check_line_count(lines)
	if website:
		return _refused(_not_placed())

	is_delivery = fulfil.get("mode") == DELIVERY
	answer = problem = None
	# A try that lost to another request at the same moment is made once more (AC-19).
	for _try in range(2):
		try:
			# Read before the lock, so no other buyer waits for it.
			typed, errors = read_buyer(buyer, is_delivery)
			# A fresh transaction, then the lock as its first query: the first plain read fixes what the
			# transaction sees, so a read before the lock would miss the order it waited for.
			frappe.db.rollback()
			_lock_shop()
			answer = _place(
				store_cart.clean_lines(lines),
				fulfil,
				typed,
				errors,
				payment.strip(),
				agreed,
				request_key,
			)
			break
		except TRY_AGAIN:
			answer = _refused(_busy())
			_undo()
		except frappe.QueryTimeoutError:
			answer = _refused(_busy())
			break
		except NotOrderable as error:
			answer = _refused(_("This store can't take this order right now. Message the shop."))
			problem = f"{type(error).__name__}: {error}"
			break
		except Exception as error:
			answer = _refused(_not_placed())
			problem = _where(error)
			break

	if answer["state"] != "placed":
		_undo()
	if problem:
		# Outside the `except`, so nothing that logs can pick up the error itself, whose text and local values
		# may hold the buyer's details.
		with suppress(Exception):
			frappe.log_error(title="Books store checkout", message=problem)
	# What Frappe wanted to say, a taken customer name for one, is not for the buyer.
	frappe.clear_messages()
	return answer


def assert_orderable(cart: dict, payment: str) -> dict:
	"""The payment and location values to copy on the order; raises `NotOrderable` when the store's setup can't
	take it (AC-17). `payment` is one of the options offered now."""
	stored = frappe.db.get_singles_dict(DOCTYPE)
	is_pickup = cart["fulfil"]["mode"] == PICKUP

	if payment == ON_DELIVERY:
		method = cint(stored.get("pay_on_delivery")) and stored.get("pay_on_delivery_method")
		copied = {"pay_on_delivery": 1, "payment_label": _on_delivery_label(cart["fulfil"])}
	else:
		option = frappe.db.get_value(
			"Books Store Payment Option",
			{"name": payment, "parent": DOCTYPE, "enabled": 1},
			["label", "instructions", "payment_method"],
			as_dict=True,
		)
		method = option and option.payment_method
		copied = option and {
			"pay_on_delivery": 0,
			"payment_label": option.label,
			"payment_instructions": option.instructions,
		}
	if not method or not frappe.db.exists("Books Payment Method", method):
		raise NotOrderable("no payment method")

	fee_item = cart["totals"]["fee_item"]
	if cart["totals"]["delivery_fee"] > 0 and not (
		fee_item
		and frappe.db.exists(
			"Books Item",
			{
				"name": fee_item,
				"item_type": "Service",
				"item_usage": ["in", ["Sales", "Both"]],
				"track_item": 0,
			},
		)
	):
		raise NotOrderable("no usable delivery fee item")

	location = stored.get("delivery_location")
	if is_pickup:
		location = frappe.db.get_value(
			"Books Store Pickup Point", {"name": cart["fulfil"]["point"], "parent": DOCTYPE}, "location"
		)
	if inventory_on() and not (location and frappe.db.exists("Books Location", location)):
		raise NotOrderable("no location")
	return {**copied, "payment_method": method, "location": location or None}


def _lock_shop() -> None:
	"""Wait for the shop's other orders (AC-8). The row is one that always exists and only a migration writes."""
	frappe.db.sql(
		"select name from `tabDocType` where name = %s for update wait %s",
		(orders.DOCTYPE, LOCK_WAIT_SECONDS),
	)


def _place(
	lines: list[dict],
	fulfil: dict,
	buyer: dict,
	errors: dict[str, str],
	payment: str,
	agreed: dict,
	request_key: str,
) -> dict:
	"""Everything that happens under the lock. Nothing here may roll back or commit, which would free it."""
	if closed := store_cart.closed_answer():
		return closed
	if placed := orders.placed_with(request_key):
		return {"state": "placed", "existing": True, **placed}

	settings = public_settings()
	if payment not in [option["key"] for option in _payment_options(settings, fulfil)]:
		errors["payment"] = (
			_("That way to pay is no longer offered. Choose another.")
			if payment
			else _("Choose how you want to pay.")
		)
	if errors:
		return {"state": "invalid", "errors": errors, "payment_html": _draw_payment(settings, fulfil)}
	if orders.waiting_orders(buyer["phone"]) >= MAX_WAITING_ORDERS:
		return _refused(
			_("You already have {0} orders waiting for payment. Message the shop to change them.").format(
				MAX_WAITING_ORDERS
			)
		)

	cart = build_cart(lines, fulfil)
	changes = _changes(cart, agreed)
	mode = cart["fulfil"] and cart["fulfil"]["mode"]
	# The address was checked for the way to deliver the browser sent, so it must be the one in effect.
	if changes or not cart["can_checkout"] or mode != fulfil.get("mode"):
		return {**_review_answer(cart, changes), "state": "changed"}

	order = _new_order(cart, buyer, assert_orderable(cart, payment), request_key)
	order.insert(ignore_permissions=True)
	return {
		"state": "placed",
		"existing": False,
		**orders.order_link(order.name, order.token, [row.item for row in order.items]),
	}


def _new_order(cart: dict, buyer: dict, copied: dict, request_key: str):
	totals, now = cart["totals"], now_datetime()
	hold_hours = cint(frappe.db.get_single_value(DOCTYPE, "hold_hours"))
	if cart["fulfil"]["mode"] == PICKUP:
		point = store_cart.chosen_choice(cart)
		how = {
			"fulfilment": "Pickup",
			"pickup_label": point["name"],
			"pickup_address": point["address"],
			"pickup_hours": point["opening_hours"],
		}
	else:
		how = {
			"fulfilment": "Delivery",
			"delivery_area": buyer["area"],
			"delivery_directions": buyer["directions"],
		}
	return frappe.get_doc(
		{
			"doctype": orders.DOCTYPE,
			"date": now,
			"hold_until": add_to_date(now, hours=hold_hours, as_datetime=True),
			"status": "Open",
			"is_paid": 0,
			"token": frappe.generate_hash(length=32),
			"request_key": request_key,
			"party": customer_for(buyer["name"], buyer["phone"]),
			"buyer_name": buyer["name"],
			"phone": buyer["phone"],
			"second_phone": buyer["second_phone"],
			"note": buyer["note"],
			**how,
			**copied,
			"currency": cart["settings"]["currency"],
			"subtotal": totals["subtotal"],
			"delivery_fee": totals["delivery_fee"],
			"delivery_fee_item": totals["fee_item"],
			"delivery_tax": totals["fee_tax_name"],
			"delivery_tax_amount": totals["fee_tax"],
			"tax_total": totals["tax"],
			"grand_total": totals["total"],
			"items": [
				{
					"item": line["item"],
					"quantity": line["qty"],
					"unit": line["unit"],
					"rate": line["price"],
					"amount": money["amount"],
					"tax": money["tax_name"],
					"tax_amount": money["tax"],
				}
				for line in cart["lines"]
				if (money := totals["lines"].get(line["item"]))
			],
		}
	)


def _review_answer(cart: dict, notices: list[str]) -> dict:
	reason = _reason(cart)
	return {
		"state": pages.OPEN,
		"html": _draw_summary(cart) if cart["totals"]["lines"] else "",
		"payment_html": _draw_payment(cart["settings"], cart["fulfil"]),
		"fulfil": cart["fulfil"],
		"agreed": _agreed(cart),
		"notices": store_cart.said(notices),
		"can_order": reason is None,
		"reason": reason,
	}


def _reason(cart: dict) -> str | None:
	"""Why the buyer can't place this order (AC-3)."""
	if not cart["lines"] and not cart["dropped"]:
		return _("Your cart is empty.")
	if not cart["choices"] or not _payment_options(cart["settings"], cart["fulfil"]):
		return _("This store isn't taking orders right now.")
	if not cart["totals"]["lines"]:
		return _("Nothing in your cart can be ordered right now.")
	return None if cart["fulfil"] else _("Choose delivery or pickup in your cart.")


def _payment_options(settings: dict, fulfil: dict | None) -> list[dict]:
	"""The ways to pay by key and label. Their instructions wait for the thank you page (AC-2)."""
	options = [{"key": option["key"], "label": option["label"]} for option in settings["payment_options"]]
	if settings["pay_on_delivery"]:
		options.append({"key": ON_DELIVERY, "label": _on_delivery_label(fulfil)})
	return options


def _on_delivery_label(fulfil: dict | None) -> str:
	return _("Pay on pickup") if fulfil and fulfil.get("mode") == PICKUP else _("Pay on delivery")


def _draw_payment(settings: dict, fulfil: dict | None) -> str:
	options = _payment_options(settings, fulfil)
	return frappe.get_template("templates/store/checkout_payment.html").render({"options": options})


def _draw_summary(cart: dict) -> str:
	totals, currency = cart["totals"], cart["settings"]["currency"]
	chosen = store_cart.chosen_choice(cart)

	def money(amount: Decimal) -> str:
		return pages.money_text(amount, currency)

	return frappe.get_template("templates/store/checkout_summary.html").render(
		{
			"lines": [
				{
					"name": line["item"],
					"qty": line["qty"],
					"price": pages.price_text(line["price"], line["unit"], currency),
					"amount": money(totals["lines"][line["item"]]["amount"]),
				}
				for line in cart["lines"]
				if line["orderable"]
			],
			"chosen": chosen,
			"subtotal": money(totals["subtotal"]),
			"delivery": store_cart.delivery_text(cart, chosen, money),
			"tax": money(totals["tax"]) if totals["tax"] > 0 else None,
			"total_label": _("Total") if chosen else _("Total before delivery"),
			"total": money(totals["total"]),
		}
	)


def _agreed(cart: dict) -> dict:
	"""The numbers the summary shows, for the browser to send back with the order (AC-3, AC-6)."""
	fulfil, totals = cart["fulfil"], cart["totals"]
	chosen = store_cart.chosen_choice(cart)
	is_pickup = chosen and chosen["mode"] == PICKUP
	return {
		"mode": fulfil["mode"] if fulfil else None,
		"point": fulfil["point"] if fulfil else None,
		"pickup": [chosen["name"], chosen["address"], chosen["opening_hours"]] if is_pickup else None,
		"lines": [
			[line["item"], line["qty"], str(line["price"])] for line in cart["lines"] if line["orderable"]
		],
		"delivery_fee": str(totals["delivery_fee"]),
		"tax": str(totals["tax"]),
		"total": str(totals["total"]),
	}


def _read_agreed(agreed: dict) -> dict | None:
	"""`agreed` with its amounts as Decimals and its lines by item, so equal amounts compare as equal; None when
	it is not of the shape `_agreed` makes, or has more than a cart can hold."""
	try:
		if len(agreed["lines"]) > store_cart.MAX_CART_LINES:
			return None
		lines = {item: (qty, _amount(price)) for item, qty, price in agreed["lines"]}
		if len(lines) != len(agreed["lines"]) or not all(
			isinstance(item, str) and len(item) <= store_cart.MAX_NAME_LENGTH and type(qty) is int
			for item, (qty, _price) in lines.items()
		):
			return None
		return {
			"choice": (agreed["mode"], agreed["point"]),
			"pickup": agreed["pickup"],
			"lines": lines,
			**{key: _amount(agreed[key]) for key in ("delivery_fee", "tax", "total")},
		}
	except KeyError, TypeError, ValueError:
		return None


def _amount(text) -> Decimal:
	if not isinstance(text, str) or not AMOUNT_PATTERN.fullmatch(text):
		raise ValueError
	return Decimal(text)


def _changes(cart: dict, agreed: dict) -> list[str]:
	"""One sentence for each thing that is no longer what the buyer agreed to; empty when all of it is (AC-6).

	The old values come from the browser and are used for these words only.
	"""
	new, old = _read_agreed(_agreed(cart)), _read_agreed(agreed)
	if old == new:
		return []

	def money(amount: Decimal) -> str:
		return pages.money_text(amount, cart["settings"]["currency"])

	total = _("The total is now {0}.").format(money(new["total"]))
	if not old:
		return [total]
	changes = _line_changes(cart, old["lines"], new["lines"], money)
	if old["choice"] != new["choice"]:
		changes.append(_("Your earlier choice is no longer offered. Choose delivery or pickup in your cart."))
	elif old["pickup"] != new["pickup"]:
		changes.append(_("The pickup details changed. Check them below."))
	if old["delivery_fee"] != new["delivery_fee"]:
		changes.append(
			_("The delivery fee changed from {0} to {1}.").format(
				money(old["delivery_fee"]), money(new["delivery_fee"])
			)
		)
	# Tax follows every other change, so it is named only when it changed by itself.
	if not changes and old["tax"] != new["tax"]:
		changes.append(_("The tax changed from {0} to {1}.").format(money(old["tax"]), money(new["tax"])))
	if old["total"] != new["total"] or not changes:
		changes.append(total)
	return changes


def _line_changes(cart: dict, old: dict, new: dict, money) -> list[str]:
	changes = []
	asked = {line["item"]: line for line in cart["lines"]}
	for item, (qty, price) in new.items():
		old_qty, old_price = old.get(item, (0, price))
		if price != old_price:
			changes.append(
				_("Price of {0} changed from {1} to {2}.").format(item, money(old_price), money(price))
			)
		if qty > old_qty:
			changes.append(_("{0} is now in your order, quantity {1}.").format(item, qty))
		elif qty < old_qty:
			changes.append(_("Only {0} left, so we lowered your quantity of {1} to {0}.").format(qty, item))
	for item in old:
		if item in new:
			continue
		if item not in asked:
			changes.append(_("{0} is no longer available and was left out.").format(item))
		elif asked[item]["problem"] == TOO_MANY:
			changes.append(
				_("There isn't enough stock for your quantity of {0}. Lower it in your cart.").format(item)
			)
		else:
			changes.append(_("{0} can't be ordered right now and was left out.").format(item))
	return changes


def _refused(message: str) -> dict:
	return {"state": "refused", "message": message}


def _not_placed() -> str:
	return _("We couldn't place your order. Message the shop.")


def _busy() -> str:
	return _("The store is busy. Press Place order again.")


def _undo() -> None:
	# With the connection gone there is nothing to roll back, and that error must not escape with its details.
	with suppress(Exception):
		frappe.db.rollback()


def _where(error: Exception) -> str:
	"""The error's type and the lines it went through, never its text or its local values (AC-20)."""
	steps = [
		f"{frame.filename}:{frame.lineno}" for frame in traceback.extract_tb(error.__traceback__, limit=-20)
	]
	return "\n".join([type(error).__name__, *steps])
