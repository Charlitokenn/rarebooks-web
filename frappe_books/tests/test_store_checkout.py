"""The online store's checkout: what the buyer reviews, the order they place and what it holds (spec 0044).

A request runs on its own connection and commits by itself, so what an order leaves behind is found again and
deleted after each test.
"""

import json
import re
import time
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from threading import Thread
from unittest.mock import patch

import frappe
from frappe.model.delete_doc import delete_dynamic_links
from frappe.tests.test_api import make_request
from frappe.utils import add_to_date, format_datetime, now_datetime

from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	start_pos_shift,
)
from frappe_books.patches.add_online_order_number_series import execute as add_order_series
from frappe_books.store import buyer as store_buyer
from frappe_books.store import checkout as store_checkout
from frappe_books.store.buyer import customer_for, read_buyer, read_phone
from frappe_books.store.catalogue import available_quantities, get_catalogue, held_quantities
from frappe_books.store.pages import money_text
from frappe_books.store.settings import public_settings
from frappe_books.tests.accounting import (
	ensure_user,
	make_account,
	make_invoice,
	make_party,
	set_inventory_accounts,
	unique_name,
)
from frappe_books.tests.store_site import CLIENT, SETTINGS, fetch
from frappe_books.tests.subscription import SubscriptionTestMixin, lock_site, managed_site, unlock_site
from frappe_books.tests.test_location_tracking import give_location, make_location, set_tracking
from frappe_books.tests.test_store_cart import DELIVERY, StoreCartTestCase, text_of
from frappe_books.tests.test_store_pages import clear_translations

REVIEW = "/api/method/frappe_books.store.checkout.review"
PLACE = "/api/method/frappe_books.store.checkout.place_order"
ORDER = "Books Online Order"
ORDER_ITEM = "Books Online Order Item"
PARTY = "Books Party"
MANAGER = "books-order-manager@example.com"
BOOKS_USER = "books-order-user@example.com"
CASHIER = "books-order-cashier@example.com"
# Made up, and unlike anything else on the site, so a search for them finds only what a test left.
NAME = "Zawadi Mfanotest"
PHONE = "+255712000111"
TYPED_PHONE = "0712 000 111"
AREA = "Mikocheni Jaribio"
DIRECTIONS = "Behind the blue kiosk Jaribio"
NOTE = "Call at noon Jaribio"
PRIVATE = (NAME, PHONE, TYPED_PHONE, "712000111", AREA, DIRECTIONS, NOTE)
SCRIPT = "<script>alert(1)</script>"


class StoreCheckoutTestCase(StoreCartTestCase):
	def setUp(self):
		super().setUp()
		self.clear_limits()
		# What a test puts in stock is where the store's one pickup point is.
		self.shelf = frappe.get_doc(SETTINGS).pickup_points[0].location
		found = {
			doctype: set(frappe.get_all(doctype, pluck="name")) for doctype in (ORDER, PARTY, "Error Log")
		}
		self.addCleanup(self.remove_new, found)
		if frappe.db.get_single_value("System Settings", "country") != "Tanzania":
			country = frappe.db.get_single_value("System Settings", "country")
			self.addCleanup(self.set_country, country)
			self.set_country("Tanzania")

	def clear_limits(self):
		for method in ("review", "place_order"):
			frappe.cache.delete_keys(f"rl:frappe_books.store.checkout.{method}")

	def set_country(self, country):
		frappe.db.set_single_value("System Settings", "country", country)
		self.commit()
		frappe.clear_document_cache("System Settings", "System Settings")

	def remove_new(self, found):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		for doctype, before in found.items():
			new = [name for name in frappe.get_all(doctype, pluck="name") if name not in before]
			if not new:
				continue
			frappe.db.delete(doctype, {"name": ["in", new]})
			frappe.db.delete("Version", {"ref_doctype": doctype, "docname": ["in", new]})
			frappe.db.delete("Deleted Document", {"deleted_doctype": doctype, "deleted_name": ["in", new]})
			if doctype == ORDER:
				frappe.db.delete(ORDER_ITEM, {"parent": ["in", new]})
		self.commit()

	def send(self, url, data, status=200):
		self.commit()
		response = self.post_to(url, data)
		self.assertEqual(response.status_code, status, response.get_data(as_text=True)[:800])
		return response.json["message"] if status == 200 else response.json

	def post_to(self, url, data, headers=None):
		return make_request(
			target=CLIENT.post,
			args=(url,),
			kwargs={
				"data": json.dumps(data),
				"content_type": "application/json",
				"headers": {"X-Frappe-Site-Name": frappe.local.site, **(headers or {})},
			},
		)

	def lines(self, *lines):
		return [{"item": item, "qty": qty} for item, qty in lines]

	def review(self, *lines, fulfil=None, key=None):
		return self.send(REVIEW, {"lines": self.lines(*lines), "fulfil": fulfil, "request_key": key})

	def buyer(self, **typed):
		return {
			"name": NAME,
			"phone": TYPED_PHONE,
			"second_phone": "",
			"area": AREA,
			"directions": DIRECTIONS,
			"note": NOTE,
			**typed,
		}

	def body(self, *lines, fulfil=None, buyer=None, **values):
		"""What the browser sends for `lines` right after a review."""
		reviewed = self.review(*lines, fulfil=fulfil)
		payment = re.search(r'value="([^"]*)"', reviewed["payment_html"])
		return {
			"lines": self.lines(*lines),
			"fulfil": reviewed["fulfil"],
			"buyer": self.buyer(**(buyer or {})),
			"payment": payment and payment[1],
			"agreed": reviewed["agreed"],
			"request_key": frappe.generate_hash(length=32),
			"website": "",
			**values,
		}

	def place(self, *lines, state="placed", **values):
		answer = self.send(PLACE, self.body(*lines, **values))
		self.assertEqual(answer["state"], state, answer)
		frappe.db.rollback()
		return answer

	def order(self, answer):
		return frappe.get_doc(ORDER, answer["number"])

	def orders(self):
		# Sees what other connections saved, and keeps what the test itself changed.
		self.commit()
		return frappe.db.count(ORDER)

	def logged(self):
		"""Every Error Log there is, as text."""
		frappe.deferred_insert.save_to_db()
		return json.dumps(frappe.get_all("Error Log", fields=["*"]), default=str)

	@contextmanager
	def lock_held(self):
		"""Another buyer's order on its way: the test's own connection has the shop's lock."""
		frappe.db.rollback()
		store_checkout.lock_shop()
		try:
			yield
		finally:
			frappe.db.rollback()

	def start(self, *bodies):
		"""Send each body from its own thread; `finish()` waits for the answers, in the same order."""
		answers = [None] * len(bodies)

		def send(index, body):
			response = CLIENT.post(
				PLACE,
				data=json.dumps(body),
				content_type="application/json",
				headers={"X-Frappe-Site-Name": site},
			)
			answers[index] = json.loads(response.get_data(as_text=True)).get("message")
			response.close()

		site = frappe.local.site
		# Entered once here: `patch` is not safe to enter from two threads at a time.
		patched = patch("frappe.app.get_site_name", return_value=site)
		patched.start()
		threads = [Thread(target=send, args=each) for each in enumerate(bodies)]
		for thread in threads:
			thread.start()

		def finish():
			for thread in threads:
				thread.join()
			patched.stop()
			frappe.db.rollback()
			return answers

		return finish


class IntegrationTestCheckoutPage(StoreCheckoutTestCase):
	# covers: AC-1, AC-2, AC-19, AC-20
	def test_the_shell_holds_the_fields_and_no_choice_yet(self):
		for path in ("/checkout", "/checkout/"):
			html = self.html(path)
			self.assertIn("<title>Checkout · Kilima Hardware</title>", html)
			self.assertIn('<meta name="robots" content="noindex">', html)
		self.assertIn('method="post"', html)
		self.assertNotIn('type="submit"', html)
		self.assertNotRegex(html, r"<button(?![^>]*type=\"button\")")
		self.assertRegex(html, r'<button class="button place" type="button" disabled')
		self.assertIn("<section data-delivery hidden>", html)
		self.assertRegex(html, r"data-payment hidden")
		self.assertNotIn("Lipa Namba", html)
		self.assertNotIn("csrf", html.lower())
		self.assertIn("Turn on JavaScript to place your order.", html)
		self.assertRegex(html, r'id="phone"[^>]*type="tel"[^>]*autocomplete="tel"')
		head = fetch("/checkout", method="head")
		self.assertEqual((head.status_code, head.headers["Cache-Control"]), (200, "private, no-cache"))

	# covers: AC-2
	def test_the_privacy_link_is_there_only_with_the_policy(self):
		self.save_store(privacy_policy="")
		self.assertNotIn('class="inline-link"', self.html("/checkout"))
		self.save_store(privacy_policy="We keep your number to call you.")
		self.assertIn('<a class="inline-link" href="/policies/privacy">', self.html("/checkout"))

	# covers: AC-1, AC-15
	def test_what_is_not_there_is_the_stores_own_404(self):
		self.item("Hammer")
		number = self.place(("Hammer", 1))["number"]
		for path in (
			"/checkout/x",
			"/order",
			"/order/",
			"/order/x/y",
			f"/order/{number}",
			"/order/" + "0" * 32,
			"/order/" + "A" * 32,
		):
			with self.subTest(path):
				self.assertIn("<h1>Page not found</h1>", self.html(path, status=404))

	# covers: AC-1, AC-15, AC-25
	def test_closed_and_hidden_stores(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		url = self.send(PLACE, body)["url"]
		body["request_key"] = frappe.generate_hash(length=32)
		before = self.orders()
		self.save_store(store_enabled=0)
		for path in ("/checkout", url):
			self.assertIn("This store is closed right now.", self.html(path))
		self.assertEqual(self.review(("Hammer", 1)), {"state": "closed"})
		self.assertEqual(self.send(PLACE, body), {"state": "closed"})
		self.never_opened()
		for path in ("/checkout", url):
			self.assertEqual(fetch(path).status_code, 404, path)
		for method in (REVIEW, PLACE):
			self.assertEqual(self.post_to(method, body).status_code, 404, method)
		self.assertEqual(self.orders(), before)

	# covers: AC-1, AC-18
	def test_a_shop_with_no_number_offers_no_whatsapp(self):
		self.item("Hammer")
		url = self.place(("Hammer", 1))["url"]
		for path in ("/checkout", url):
			self.assertIn("wa.me", self.html(path))
		frappe.db.set_single_value(SETTINGS, "whatsapp_number", "")
		self.commit()
		for path in ("/checkout", url):
			html = self.html(path)
			self.assertNotIn("wa.me", html)
			self.assertNotIn("Message the shop</a>", html)

	# covers: AC-1, AC-4, AC-15
	def test_a_swahili_reader_still_gets_english(self):
		# Translations of its own, since a bench may not have compiled the app's Swahili.
		for text in ("Checkout", "Thank you", "Enter your name.", "Your cart is empty."):
			self.keep(
				frappe.get_doc(
					{
						"doctype": "Translation",
						"language": "sw",
						"source_text": text,
						"translated_text": f"Jaribio {text}",
					}
				).insert()
			)
		self.addCleanup(clear_translations)
		clear_translations()
		self.assertEqual(frappe._("Checkout", lang="sw"), "Jaribio Checkout")
		self.item("Hammer")
		url = self.place(("Hammer", 1))["url"]
		for path, heading in (("/checkout", "Checkout"), (url, "Thank you")):
			html = fetch(f"{path}?_lang=sw", headers={"Accept-Language": "sw"}).get_data(as_text=True)
			self.assertIn(f"<h1>{heading}</h1>", html)
			self.assertNotIn("Jaribio Checkout", html)
		body = self.body(("Hammer", 1), buyer={"name": ""})
		reviewed, answer = (
			self.post_to(method, data, {"Accept-Language": "sw"}).json["message"]
			for method, data in ((REVIEW, {"lines": []}), (PLACE, body))
		)
		self.assertEqual(reviewed["reason"], "Your cart is empty.")
		self.assertEqual(answer["errors"], {"name": "Enter your name."})


class IntegrationTestCheckoutReview(StoreCheckoutTestCase):
	# covers: AC-3, AC-20
	def test_the_answer_has_exactly_its_keys(self):
		self.two_points()
		self.item("Hammer", rate=1000, stock=9)
		answer = self.review(("Hammer", 2), fulfil=DELIVERY)
		self.assertEqual(
			set(answer),
			{"state", "html", "payment_html", "fulfil", "agreed", "notices", "can_order", "reason"},
		)
		self.assertEqual((answer["can_order"], answer["reason"], answer["notices"]), (True, None, []))
		self.assertEqual(answer["fulfil"], DELIVERY)
		self.assertEqual(
			{key: answer["agreed"][key] for key in ("mode", "point", "pickup")},
			{"mode": "delivery", "point": None, "pickup": None},
		)
		self.assertEqual(Decimal(answer["agreed"]["total"]), 7000)
		self.assertIn("2 \u00d7 Hammer", text_of(answer["html"]))
		secrets = json.dumps(answer)
		for hidden in ("Cash", self.shelf, "Fee secret", "Lipa Namba 123456"):
			self.assertNotIn(hidden, secrets)

	# covers: AC-2, AC-3
	def test_payment_names_follow_the_choice_and_one_is_picked_for_the_buyer(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=5)
		one = self.review(("Hammer", 1), fulfil=alpha)["payment_html"]
		self.assertEqual((one.count('type="radio"'), one.count("checked")), (1, 1))
		frappe.db.set_single_value(SETTINGS, {"pay_on_delivery": 1, "pay_on_delivery_method": "Cash"})
		pickup = self.review(("Hammer", 1), fulfil=alpha)["payment_html"]
		delivery = self.review(("Hammer", 1), fulfil=DELIVERY)["payment_html"]
		self.assertIn("Pay on pickup", pickup)
		self.assertIn("Pay on delivery", delivery)
		self.assertNotIn("checked", pickup + delivery)

	# covers: AC-3
	def test_why_nothing_can_be_ordered(self):
		self.two_points()
		self.item("Hammer", stock=0)
		self.item("Saw", stock=3)
		self.assertEqual(self.review()["reason"], "Your cart is empty.")
		self.assertEqual(
			self.review(("Hammer", 1), fulfil=DELIVERY)["reason"],
			"Nothing in your cart can be ordered right now.",
		)
		unsure = self.review(("Saw", 1))
		self.assertEqual(unsure["reason"], "Choose delivery or pickup in your cart.")
		self.assertIn("Total before delivery", unsure["html"])
		frappe.db.set_value("Books Store Payment Option", {"parent": SETTINGS}, "enabled", 0)
		closed = self.review(("Saw", 1), fulfil=DELIVERY)
		self.assertEqual(closed["reason"], "This store isn't taking orders right now.")
		self.assertFalse(closed["can_order"])

	# covers: AC-3, AC-20
	def test_notices_say_what_was_left_out_and_are_escaped(self):
		self.two_points()
		self.item("Nut & bolt", stock=0)
		self.item("Saw", stock=3)
		self.item("Custom", rate=0)
		answer = self.review(
			("Nut & bolt", 1), ("Saw", 9), ("Custom", 1), ("<b>Gone</b>", 1), fulfil=DELIVERY
		)
		self.assertEqual(
			answer["notices"],
			[
				"&lt;b&gt;Gone&lt;/b&gt; is no longer available and was removed from your cart.",
				"Only 3 left, so we lowered your quantity of Saw to 3.",
				"Nut &amp; bolt can&#39;t be ordered right now and was left out.",
				"Custom can&#39;t be ordered right now and was left out.",
			],
		)
		self.assertEqual([line[:2] for line in answer["agreed"]["lines"]], [["Saw", 3]])

	# covers: AC-20
	def test_what_the_shop_wrote_is_drawn_as_text(self):
		alpha, _beta = self.two_points()
		self.item("Nut & bolt", stock=5)
		# Written straight to the database, since a save cleans it.
		frappe.db.set_value(
			"Books Store Pickup Point",
			alpha["point"],
			{"label": SCRIPT, "address": SCRIPT, "opening_hours": SCRIPT},
		)
		frappe.db.set_value("Books Store Payment Option", {"parent": SETTINGS}, "label", SCRIPT)
		answer = self.review(("Nut & bolt", 1), fulfil=alpha)
		self.assertNotIn("<script", answer["html"] + answer["payment_html"])
		self.assertEqual(answer["html"].count("&lt;script&gt;"), 3)
		self.assertIn("Nut &amp; bolt", answer["html"])
		self.assertIn("&lt;script&gt;", answer["payment_html"])

	# covers: AC-20
	def test_an_address_opened_in_a_browser_orders_nothing(self):
		before = self.orders()
		for method in (REVIEW, PLACE):
			self.assertEqual(fetch(method).status_code, 403, method)
		self.assertEqual(self.orders(), before)

	# covers: AC-18, AC-20
	def test_bad_arguments_are_refused_without_a_trace(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		self.logged()
		before = self.logged()
		too_many = self.lines(*((f"Item {number}", 1) for number in range(51)))
		for bad in (
			{"lines": "x"},
			{"lines": too_many},
			{"buyer": "x"},
			{"agreed": []},
			{"fulfil": None},
			{"payment": {"a": 1}},
			{"request_key": "short"},
			{"request_key": "A" * 32},
			{"request_key": "0" * 32 + "\n"},
		):
			with self.subTest(bad):
				self.send(PLACE, {**body, **bad}, status=417)
		for name in ("lines", "fulfil", "buyer", "payment", "agreed", "request_key"):
			with self.subTest(missing=name):
				self.send(PLACE, {key: value for key, value in body.items() if key != name}, status=417)
		self.send(REVIEW, {"lines": too_many}, status=417)
		self.assertEqual(self.logged(), before)


class IntegrationTestPlaceOrder(StoreCheckoutTestCase):
	# covers: AC-7, AC-11, AC-12, AC-13, AC-22
	def test_a_pickup_order_is_saved_as_the_buyer_saw_it(self):
		alpha, _beta = self.two_points()
		vat = self.tax(18)
		self.item("Hammer", rate=1000, stock=5, tax=vat)
		self.item("Saw", rate="2500.50", stock=5)
		ledger = frappe.db.count("Books Stock Ledger Entry"), frappe.db.count("Books Ledger Entry")
		answer = self.place(("Hammer", 2), ("Saw", 1), fulfil=alpha)
		self.assertEqual(set(answer), {"state", "existing", "number", "url", "items", "ads"})
		self.assertEqual((answer["existing"], answer["items"]), (False, ["Hammer", "Saw"]))
		self.assertRegex(answer["number"], r"^WEB-\d{4}$")
		order = self.order(answer)
		self.assertEqual(answer["url"], f"/order/{order.token}")
		for field, value in {
			"status": "Open",
			"is_paid": 0,
			"buyer_name": NAME,
			"phone": PHONE,
			"note": NOTE,
			"fulfilment": "Pickup",
			"location": self.locations[0],
			"pickup_label": "Alpha",
			"pickup_address": "Mkwepu Street",
			"payment_label": "Lipa Namba",
			"payment_instructions": "Lipa Namba 123456, Kilima",
			"payment_method": "Cash",
			"pay_on_delivery": 0,
			"subtotal": Decimal("4500.50"),
			"delivery_fee": 0,
			"tax_total": 360,
			"grand_total": Decimal("4860.50"),
		}.items():
			self.assertEqual(
				Decimal(str(order.get(field))) if isinstance(value, Decimal) else order.get(field),
				value,
				field,
			)
		self.assertFalse(order.delivery_area or order.delivery_directions)
		self.assertEqual(order.hold_until - order.date, timedelta(hours=48))
		self.assertEqual(
			[(row.item, row.quantity, row.rate, row.amount, row.tax, row.tax_amount) for row in order.items],
			[("Hammer", 2, 1000, 2000, vat, 360), ("Saw", 1, 2500.5, 2500.5, None, 0)],
		)
		party = frappe.get_doc(PARTY, order.party)
		self.assertEqual((party.name, party.role, party.phone), (NAME, "Customer", PHONE))
		self.assertEqual(
			ledger, (frappe.db.count("Books Stock Ledger Entry"), frappe.db.count("Books Ledger Entry"))
		)

	# covers: AC-7, AC-11
	def test_a_delivery_order_copies_the_fee_with_its_tax(self):
		vat = self.tax(18)
		self.two_points(fee_tax=vat, pay_on_delivery=1, pay_on_delivery_method="Bank")
		self.item("Hammer", rate=1000, stock=5)
		order = self.order(self.place(("Hammer", 1), fulfil=DELIVERY, payment="on_delivery"))
		self.assertEqual(
			(order.fulfilment, order.delivery_area, order.delivery_directions, order.location),
			("Delivery", AREA, DIRECTIONS, self.shelf),
		)
		self.assertEqual(
			(order.pay_on_delivery, order.payment_label, order.payment_method), (1, "Pay on delivery", "Bank")
		)
		self.assertFalse(order.payment_instructions or order.pickup_label)
		self.assertEqual(
			(order.delivery_fee, order.delivery_fee_item, order.delivery_tax, order.delivery_tax_amount),
			(5000, "Fee secret", vat, 900),
		)
		self.assertEqual((order.subtotal, order.tax_total, order.grand_total), (1000, 900, 6900))

	# covers: AC-3, AC-13
	def test_the_same_key_never_orders_twice(self):
		self.item("Hammer", stock=1)
		body = self.body(("Hammer", 1))
		first = self.send(PLACE, body)
		count = self.orders()
		# The form and the cart no longer matter once the key has an order.
		again = self.send(PLACE, {**body, "buyer": {}, "agreed": {}, "payment": "", "lines": []})
		self.assertEqual(again, {**first, "existing": True})
		self.assertEqual(self.orders(), count)
		reviewed = self.review(("Hammer", 1), key=body["request_key"])
		self.assertEqual(
			reviewed, {"state": "exists", **{key: first[key] for key in ("number", "url", "items", "ads")}}
		)
		self.assertEqual(self.review(("Hammer", 1), key="nonsense")["state"], "open")

	# covers: AC-4, AC-7
	def test_the_second_phone_the_shops_hold_time_and_the_units_are_kept(self):
		self.save_store(hold_hours=5)
		self.item("Rope", rate=300, unit="Meter")
		order = self.order(self.place(("Rope", 3), buyer={"second_phone": "0754 000 222"}))
		self.assertEqual(order.second_phone, "+255754000222")
		self.assertEqual(order.hold_until - order.date, timedelta(hours=5))
		self.assertEqual(order.items[0].unit, "Meter")
		self.assertEqual(order.currency, public_settings()["currency"])

	# covers: AC-12
	def test_a_buyer_who_comes_back_is_the_same_customer(self):
		self.item("Hammer")
		first = self.order(self.place(("Hammer", 1)))
		customer = frappe.get_doc(PARTY, first.party).as_dict()
		second = self.order(self.place(("Hammer", 1), buyer={"name": "Other Mfanotest", "phone": PHONE}))
		self.assertEqual((second.party, second.buyer_name), (first.party, "Other Mfanotest"))
		self.assertEqual(frappe.get_doc(PARTY, first.party).as_dict(), customer)
		self.assertFalse(frappe.db.exists(PARTY, "Other Mfanotest"))

	# covers: AC-11
	def test_what_an_order_points_to_can_not_be_deleted(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		for doctype, name in (
			("Books Item", "Hammer"),
			(PARTY, order.party),
			("Books Location", order.location),
		):
			with self.subTest(doctype):
				self.assertRaises(frappe.LinkExistsError, frappe.delete_doc, doctype, name)

	# covers: AC-8, AC-13
	def test_the_same_key_sent_twice_at_once_gives_one_order(self):
		self.item("Hammer", stock=5)
		body = self.body(("Hammer", 1))
		before = self.orders()
		with self.lock_held():
			finish = self.start(body, body)
			time.sleep(0.7)
		answers = finish()
		self.assertEqual(sorted(answer["existing"] for answer in answers), [False, True])
		self.assertEqual(answers[0]["url"], answers[1]["url"])
		self.assertEqual(self.orders(), before + 1)

	# covers: AC-8, AC-6
	def test_two_buyers_can_not_both_have_the_last_unit(self):
		self.item("Hammer", stock=1)
		self.item("Saw")
		bodies = [
			self.body(("Hammer", 1), ("Saw", 1), buyer={"phone": f"071200011{number}"}) for number in (1, 2)
		]
		before = self.orders()
		with self.lock_held():
			finish = self.start(*bodies)
			time.sleep(0.7)
		answers = finish()
		self.assertEqual(sorted(answer["state"] for answer in answers), ["changed", "placed"])
		self.assertEqual(self.orders(), before + 1)
		loser = next(answer for answer in answers if answer["state"] == "changed")
		self.assertEqual(loser["notices"][0], "Hammer can&#39;t be ordered right now and was left out.")
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 0})

	# covers: AC-19
	def test_a_busy_store_says_so_after_five_seconds(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		before = self.orders()
		with self.lock_held():
			started = time.monotonic()
			answer = self.send_while_locked(body)
			waited = time.monotonic() - started
		self.assertEqual(
			answer, {"state": "refused", "message": "The store is busy. Press Place order again."}
		)
		self.assertTrue(4 < waited < 9, waited)
		self.assertEqual(self.orders(), before)

	def send_while_locked(self, body):
		# `send` commits, which would free the lock.
		return self.post_to(PLACE, body).json["message"]

	# covers: AC-19
	def test_a_lost_race_is_tried_once_more(self):
		self.item("Hammer")
		real, tries = store_checkout._place, []

		def lose(times):
			def attempt(*args):
				tries.append(1)
				if len(tries) <= times:
					raise frappe.QueryDeadlockError(NAME)
				return real(*args)

			return attempt

		for times, state in ((1, "placed"), (2, "refused")):
			tries.clear()
			body = self.body(("Hammer", 1))
			with patch("frappe_books.store.checkout._place", side_effect=lose(times)):
				answer = self.send(PLACE, body)
			self.assertEqual((answer["state"], len(tries)), (state, 2))
		self.assertEqual(answer["message"], "The store is busy. Press Place order again.")

	# covers: AC-12, AC-19, AC-20
	def test_a_customer_name_taken_at_that_moment_is_tried_once_more(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		frappe.get_doc({"doctype": PARTY, "name": NAME, "role": "Supplier"}).insert()
		real, tries = store_buyer._free_name, []

		def too_late(name, phone):
			"""The first look is from before someone else took the name."""
			tries.append(name)
			return name if len(tries) == 1 else real(name, phone)

		self.commit()
		with patch("frappe_books.store.buyer._free_name", too_late):
			response = self.post_to(PLACE, body)
		# Frappe's own words about the taken name are not there.
		self.assertEqual(set(response.json), {"message"})
		frappe.db.rollback()
		order = self.order(response.json["message"])
		self.assertEqual((len(tries), order.party), (2, f"{NAME} ({PHONE})"))
		self.assertEqual(frappe.db.count(PARTY, {"phone": PHONE}), 1)

	# covers: AC-1, AC-19
	def test_a_store_that_closes_while_an_order_waits_takes_no_order(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		before = self.orders()
		with self.secondary_connection():
			store_checkout.lock_shop()
		finish = self.start(body)
		try:
			self.wait_for_an_order_at_the_lock()
			self.save_store(store_enabled=0)
		finally:
			with self.secondary_connection():
				frappe.db.rollback()
			answers = finish()
		self.assertEqual(answers, [{"state": "closed"}])
		self.assertEqual(self.orders(), before)

	def wait_for_an_order_at_the_lock(self):
		for _try in range(40):
			if frappe.db.sql(
				"""select 1 from information_schema.processlist
				where info like '%%for update wait%%' and id != connection_id()"""
			):
				return
			time.sleep(0.1)
		self.fail("No order waits for the lock")

	# covers: AC-19, AC-20
	def test_a_failure_leaves_nothing_behind_and_nothing_private_in_the_log(self):
		self.two_points()
		self.item("Hammer", stock=5)
		body = self.body(("Hammer", 1), fulfil=DELIVERY)
		before = self.orders()

		def fail(order, *args, **kwargs):
			frappe.msgprint(f"{order.buyer_name} is wrong")
			raise ValueError(f"{order.buyer_name} {order.phone} {order.delivery_area} {order.note}")

		with patch(
			"frappe_books.frappe_books.doctype.books_online_order.books_online_order.BooksOnlineOrder.validate",
			fail,
			create=True,
		):
			response = self.post_to(PLACE, body)
		self.assertEqual(
			response.json,
			{"message": {"state": "refused", "message": "We couldn't place your order. Message the shop."}},
		)
		self.assertEqual(self.orders(), before)
		self.assertFalse(frappe.db.exists(PARTY, {"phone": PHONE}))
		logs = self.logged()
		self.assertIn("Books store checkout", logs)
		self.assertIn("ValueError", logs)
		for private in PRIVATE:
			self.assertNotIn(private, logs)


class IntegrationTestChangedOrder(StoreCheckoutTestCase):
	def changed(self, body, *notices):
		before = self.orders()
		answer = self.send(PLACE, body)
		self.assertEqual(answer["state"], "changed", answer)
		said = [text_of(notice) for notice in answer["notices"]]
		self.assertEqual(self.orders(), before)
		self.assertEqual(said, list(notices))
		return answer

	# covers: AC-6
	def test_each_change_is_named_and_places_nothing(self):
		alpha, _beta = self.two_points()
		vat = self.tax(18)
		hammer = self.item("Hammer", rate=1000, stock=12)
		saw = self.item("Saw", rate=500, stock=12)
		body = self.body(("Hammer", 10), ("Saw", 1), fulfil=alpha)

		def total(amount):
			return f"The total is now {self.money(amount)}."

		for rate in (1200, 900):
			hammer.db_set("rate", rate)
			self.changed(
				body,
				f"Price of Hammer changed from {self.money(1000)} to {self.money(rate)}.",
				total(rate * 10 + 500),
			)
		hammer.db_set("rate", 1000)
		self.move_stock("Hammer", -4)
		self.changed(
			body,
			"There isn't enough stock for your quantity of Hammer. Lower it in your cart.",
			total(500),
		)
		self.move_stock("Hammer", -5)
		self.changed(body, "Only 3 left, so we lowered your quantity of Hammer to 3.", total(3500))
		self.move_stock("Hammer", 9)
		saw.db_set("show_in_store", 0)
		self.changed(body, "Saw is no longer available and was left out.", total(10000))
		saw.db_set({"show_in_store": 1, "rate": 0})
		self.changed(body, "Saw can't be ordered right now and was left out.", total(10000))
		saw.db_set("rate", 500)
		saw.db_set("tax", vat)
		self.changed(body, f"The tax changed from {self.money(0)} to {self.money(90)}.", total(10590))
		saw.db_set("tax", None)
		frappe.db.set_value("Books Store Pickup Point", alpha["point"], "address", "New Street")
		answer = self.changed(body, "The pickup details changed. Check them below.")
		self.assertIn("New Street", answer["html"])
		frappe.db.set_value("Books Store Pickup Point", alpha["point"], "enabled", 0)
		self.assertIn(
			"Your earlier choice is no longer offered. Choose delivery or pickup in your cart.",
			[text_of(notice) for notice in self.send(PLACE, body)["notices"]],
		)

	def money(self, amount):
		return money_text(Decimal(amount), public_settings()["currency"])

	# covers: AC-6
	def test_a_new_fee_and_a_line_that_came_back(self):
		self.two_points()
		self.item("Hammer", rate=1000, stock=5)
		saw = self.item("Saw", rate=0, stock=5)
		body = self.body(("Hammer", 1), ("Saw", 2), fulfil=DELIVERY)
		frappe.db.set_single_value(SETTINGS, "delivery_fee", 7000)
		saw.db_set("rate", 500)
		self.changed(
			body,
			"Saw is now in your order, quantity 2.",
			f"The delivery fee changed from {self.money(5000)} to {self.money(7000)}.",
			f"The total is now {self.money(9000)}.",
		)

	# covers: AC-3, AC-6, AC-8
	def test_with_nothing_left_the_answer_says_why_and_offers_no_order(self):
		self.item("Hammer", rate=1000, stock=1)
		body = self.body(("Hammer", 1))
		self.place(("Hammer", 1), buyer={"phone": "0712000999"})
		answer = self.changed(
			body,
			"Hammer can't be ordered right now and was left out.",
			f"The total is now {self.money(0)}.",
		)
		self.assertEqual(
			(answer["can_order"], answer["reason"], answer["html"], answer["agreed"]["lines"]),
			(False, "Nothing in your cart can be ordered right now.", "", []),
		)

	# covers: AC-6, AC-7
	def test_numbers_from_the_browser_are_never_stored(self):
		self.item("Hammer", rate=1000)
		body = self.body(("Hammer", 2))
		agreed = body["agreed"]
		total = f"The total is now {self.money(2000)}."
		for tampered in (
			{},
			{**agreed, "lines": None},
			{**agreed, "lines": [["Hammer", 2, 1000]]},
			{**agreed, "lines": [["Hammer", True, "1000"]]},
			{**agreed, "total": "1e9"},
			{**agreed, "total": "9" * 40},
		):
			with self.subTest(tampered):
				self.changed({**body, "agreed": tampered}, total)
		self.changed(
			{**body, "agreed": {**agreed, "lines": [["Hammer", 2, "1"]], "total": "2"}},
			f"Price of Hammer changed from {self.money(1)} to {self.money(1000)}.",
			total,
		)
		self.changed({**body, "agreed": {**agreed, "total": "1"}}, total)
		# The same amounts written another way are the same amounts.
		same = {**agreed, "lines": [["Hammer", 2, "1000.000"]], "total": "2000.00"}
		order = self.order(self.send(PLACE, {**body, "agreed": same}))
		self.assertEqual((order.items[0].rate, order.grand_total), (1000, 2000))

	# covers: AC-4, AC-6
	def test_another_way_to_deliver_than_the_one_in_effect_is_not_ordered(self):
		self.item("Hammer", rate=1000)
		body = self.body(("Hammer", 1))
		self.assertEqual(
			self.send(PLACE, {**body, "fulfil": {"v": 1, "mode": "pickup", "point": "x"}})["state"], "placed"
		)
		body["request_key"] = frappe.generate_hash(length=32)
		self.changed({**body, "fulfil": DELIVERY})


class IntegrationTestHolds(StoreCheckoutTestCase):
	def order_with(self, **values):
		"""An order written straight to the database, as the staff's actions of spec 0045 would leave it."""
		order = frappe.get_doc(
			{
				"doctype": ORDER,
				"status": "Open",
				"hold_until": add_to_date(now_datetime(), hours=1),
				"location": self.shelf,
				**values,
			}
		)
		order.name = unique_name("WEB-T")
		order.items[0].update({"parent": order.name, "parenttype": ORDER, "parentfield": "items"})
		order.db_insert()
		order.items[0].name = unique_name("row")
		order.items[0].db_insert()
		self.keep(order)
		return order

	# covers: AC-9, AC-11
	def test_a_delivery_hold_is_never_sold_again_through_a_pickup_point(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=5)
		town, warehouse = self.locations
		self.shelf = warehouse
		self.move_stock("Hammer", 2)
		frappe.db.set_single_value(SETTINGS, "delivery_location", warehouse)
		order = self.order(self.place(("Hammer", 4), fulfil=DELIVERY))
		self.assertEqual(held_quantities(["Hammer"]), {("Hammer", warehouse): 4})
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 3})
		self.assertEqual(available_quantities(["Hammer"], town), {"Hammer": 3})
		self.assertLessEqual(available_quantities(["Hammer"], warehouse)["Hammer"], 0)
		self.assertIn("Only 3 left", self.html("/item/Hammer"))
		self.assertIn("Only 3 left", text_of(self.quote(("Hammer", 5), fulfil=alpha)["html"]))
		# Time passes by itself.
		order.db_set("hold_until", now_datetime() - timedelta(seconds=1))
		self.commit()
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 7})
		self.assertEqual(available_quantities(["Hammer"], town), {"Hammer": 5})
		order.db_set("is_paid", 1)
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 3})

	# covers: AC-9
	def test_only_open_orders_hold(self):
		self.item("Hammer", stock=5)
		for status in ("Fulfilled", "Cancelled", "Expired"):
			self.order_with(status=status, is_paid=1, items=[{"item": "Hammer", "quantity": 1}])
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 5})
		self.order_with(items=[{"item": "Hammer", "quantity": 2}])
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 3})

	# covers: AC-9
	def test_the_listing_follows_every_change_of_an_order(self):
		self.item("Hammer", stock=1)

		def sold_out():
			return next(item for item in get_catalogue() if item["name"] == "Hammer")["sold_out"]

		self.assertFalse(sold_out())
		order = self.order(self.place(("Hammer", 1)))
		self.assertTrue(sold_out())
		order.db_set("status", "Cancelled")
		self.commit()
		self.assertFalse(sold_out())
		order.db_set("status", "Open")
		self.commit()
		self.assertTrue(sold_out())
		order.delete()
		self.commit()
		self.assertFalse(sold_out())

	# covers: AC-11
	def test_with_inventory_off_the_location_is_copied_and_nothing_is_checked(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=1)
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 0)
		order = self.order(self.place(("Hammer", 5), fulfil=alpha))
		self.assertEqual((order.location, order.items[0].quantity), (self.locations[0], 5))

	# covers: AC-10
	def test_the_counter_sells_what_is_on_hold_even_while_an_order_is_placed(self):
		self.item("Hammer", stock=4)
		self.place(("Hammer", 4))
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 0})
		self.commit()
		with self.secondary_connection():
			store_checkout.lock_shop()
		started = time.monotonic()
		start_pos_shift()
		frappe.db.set_single_value("Books Defaults", "shipment_location", self.shelf)
		frappe.db.set_single_value("Books Pos Settings", "inventory", self.shelf)
		# What a real receipt would have left for the cost of the next sale.
		frappe.db.set_value("Books Stock Ledger Entry", {"item": "Hammer"}, "stock_queue", "[[4, 1]]")
		receivable = make_account("Checkout Receivable", account_type="Receivable").name
		cogs = make_account("Checkout COGS", root_type="Expense", account_type="Cost of Goods Sold").name
		set_inventory_accounts(
			make_account("Checkout Stock", account_type="Stock").name, self.stock_account, cogs
		)
		party = make_party(receivable).name
		sale = make_invoice("Books Sales Invoice", party, receivable, "Hammer", self.income, is_pos=1)
		sale.items[0].item_discount_percent = 0
		sale.submit()
		shipment = frappe.get_doc(
			{
				"doctype": "Books Shipment",
				"party": party,
				"date": now_datetime(),
				"items": [{"item": "Hammer", "location": self.shelf, "quantity": 2, "rate": 25}],
			}
		).insert()
		shipment.submit()
		self.assertEqual((sale.docstatus, shipment.docstatus), (1, 1))
		self.assertLess(time.monotonic() - started, 4)
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": -4})
		frappe.db.rollback()


class IntegrationTestBuyer(StoreCheckoutTestCase):
	def errors(self, is_delivery=True, **typed):
		return read_buyer(self.buyer(**typed), is_delivery)[1]

	# covers: AC-4
	def test_each_field_has_its_limit_and_its_message(self):
		for typed, errors in (
			({}, {}),
			({"name": " A "}, {"name": "Enter your name."}),
			({"name": "Al"}, {}),
			({"name": "x" * 100}, {}),
			({"name": "x" * 101}, {"name": "Use at most 100 characters."}),
			({"name": ["x"]}, {"name": "Enter your name."}),
			({"area": "ab"}, {"area": "Tell us where to deliver."}),
			({"area": "x" * 200}, {}),
			({"area": "x" * 201}, {"area": "Use at most 200 characters."}),
			({"directions": "x" * 300}, {}),
			({"directions": "x" * 301}, {"directions": "Use at most 300 characters."}),
			({"note": "x" * 500}, {}),
			({"note": "x" * 501}, {"note": "Use at most 500 characters."}),
			({"second_phone": ""}, {}),
		):
			with self.subTest(typed):
				self.assertEqual(self.errors(**typed), errors)
		example = "Enter a phone number we can reach you on, for example 0621 234 567."
		self.assertEqual(
			self.errors(phone="", second_phone="12"), {"phone": example, "second_phone": example}
		)
		buyer, errors = read_buyer(self.buyer(area="", directions="x" * 999), False)
		self.assertEqual((buyer["area"], buyer["directions"], errors), ("", "", {}))

	# covers: AC-4, AC-20
	def test_text_is_cleaned_and_otherwise_stored_as_typed(self):
		buyer, _errors = read_buyer(
			self.buyer(
				name=" A & B \u0000\nLtd ",
				note=f"One\r\nTwo\u0007 {SCRIPT}",
				directions="A\rB \ud800",
			),
			True,
		)
		self.assertEqual(
			(buyer["name"], buyer["note"], buyer["directions"]),
			("A & B Ltd", "One\nTwo scriptalert(1)/script", "A\nB"),
		)

	# covers: AC-4, AC-7
	def test_the_longest_texts_fit_the_order(self):
		self.two_points()
		self.item("Hammer", stock=5)
		typed = {"name": "N" * 100, "area": "ä" * 200, "directions": "d" * 300, "note": "n" * 500}
		order = self.order(self.place(("Hammer", 1), fulfil=DELIVERY, buyer=typed))
		self.assertEqual(
			(order.buyer_name, order.delivery_area, order.delivery_directions, order.note),
			tuple(typed.values()),
		)

	# covers: AC-4, AC-20
	def test_a_name_with_signs_and_a_script_reach_the_order_harmless(self):
		self.item("Hammer")
		order = self.order(self.place(("Hammer", 1), buyer={"name": "A & B", "note": SCRIPT}))
		self.assertEqual((order.buyer_name, order.party), ("A & B", "A & B"))
		self.assertEqual(order.note, "scriptalert(1)/script")

	# covers: AC-4, AC-17
	def test_all_errors_come_at_once_with_the_ways_to_pay(self):
		self.two_points()
		self.item("Hammer", stock=5)
		body = self.body(
			("Hammer", 1), fulfil=DELIVERY, buyer={"name": "", "phone": "1", "area": ""}, payment=""
		)
		answer = self.send(PLACE, body)
		self.assertEqual(
			(answer["state"], set(answer["errors"])), ("invalid", {"name", "phone", "area", "payment"})
		)
		self.assertEqual(answer["errors"]["payment"], "Choose how you want to pay.")
		self.assertIn("Lipa Namba", answer["payment_html"])
		self.assertNotIn("123456", answer["payment_html"])

	# covers: AC-5
	def test_phone_numbers(self):
		for text, number in (
			("0712 000 111", PHONE),
			("+255 712 000 111", PHONE),
			("00255712000111", PHONE),
			("255712000111", PHONE),
			("+254 712 000 111", "+254712000111"),
			("712", None),
			# One digit short, which the library reads as a number that starts with 0.
			("071234567", None),
			("+255071234567", None),
			("+255 0712 000 111", PHONE),
			# Italian numbers do start with 0.
			("+39 06 1234 5678", "+390612345678"),
			("", None),
			("call me", None),
			("+999 123", None),
		):
			with self.subTest(text):
				self.assertEqual(read_phone(text, "TZ"), number)
		self.assertIsNone(read_phone("0712 000 111", None))
		self.assertEqual(read_phone("+255712000111", None), PHONE)
		with patch("frappe_books.store.buyer.company_country", return_value=None):
			self.assertEqual(self.errors(), {"phone": "Start the number with + and your country code."})
			self.assertEqual(self.errors(phone=PHONE), {})

	# covers: AC-4, AC-8
	def test_what_the_buyer_typed_is_read_before_the_shop_is_locked(self):
		steps = []

		def step(name, real):
			def run(*args):
				steps.append(name)
				return real(*args)

			return patch(f"frappe_books.store.checkout.{name}", run)

		self.item("Hammer")
		with step("read_buyer", store_checkout.read_buyer), step("lock_shop", store_checkout.lock_shop):
			self.place(("Hammer", 1))
		self.assertEqual(steps, ["read_buyer", "lock_shop"])

	# covers: AC-4
	def test_a_huge_text_is_refused_without_being_cleaned(self):
		huge = "a" * (store_buyer.MAX_TYPED + 1)
		with patch("frappe_books.store.buyer.unicodedata.category") as category:
			errors = self.errors(
				name=huge, phone=huge, second_phone=huge, area=huge, directions=huge, note=huge
			)
		category.assert_not_called()
		self.assertEqual(set(errors), {"name", "phone", "second_phone", "area", "directions", "note"})

	# covers: AC-6
	def test_agreed_lines_no_cart_can_have_are_not_told_back(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		for lines in (
			[[f"Forged {n}", 1, "1"] for n in range(51)],
			[["Forged " * 30, 1, "1"]],
		):
			with self.subTest(len(lines)):
				answer = self.send(PLACE, {**body, "agreed": {**body["agreed"], "lines": lines}})
				self.assertEqual(answer["state"], "changed")
				self.assertEqual(len(answer["notices"]), 1)
				self.assertRegex(answer["notices"][0], "^The total is now ")

	# covers: AC-5
	def test_numbers_and_the_example_follow_the_shops_country(self):
		with patch("frappe_books.store.buyer.company_country", return_value="Kenya"):
			buyer, errors = read_buyer(self.buyer(phone="0712 000 111", second_phone="+255712000111"), True)
			self.assertEqual(errors, {})
			self.assertEqual((buyer["phone"], buyer["second_phone"]), ("+254712000111", PHONE))
			self.assertEqual(
				self.errors(phone="12"),
				{"phone": "Enter a phone number we can reach you on, for example 0712 123456."},
			)

	def party(self, name, phone, role="Customer", days_ago=1):
		doc = frappe.get_doc({"doctype": PARTY, "name": name, "role": role, "phone": phone}).insert()
		doc.db_set("creation", add_to_date(now_datetime(), days=-days_ago), update_modified=False)
		return doc.name

	# covers: AC-12
	def test_the_oldest_customer_with_the_number_is_used_and_left_alone(self):
		self.party("Supplier Jaribio", PHONE, role="Supplier", days_ago=9)
		self.party("Kenyan Jaribio", "+254712000111", days_ago=8)
		self.party("New Jaribio", PHONE)
		old = self.party("Old Jaribio", "0712-000 111", role="Both", days_ago=5)
		before = frappe.get_doc(PARTY, old).as_dict()
		self.assertEqual(customer_for(NAME, PHONE), old)
		self.assertEqual(frappe.get_doc(PARTY, old).as_dict(), before)

	# covers: AC-12
	def test_a_taken_name_gets_the_phone_and_then_a_number(self):
		self.party(NAME, "0700 000 000", role="Supplier")
		self.assertEqual(customer_for(NAME, PHONE), f"{NAME} ({PHONE})")
		frappe.db.set_value(PARTY, f"{NAME} ({PHONE})", "phone", "")
		self.assertEqual(customer_for(NAME, PHONE), f"{NAME} ({PHONE}) 2")
		frappe.db.set_value(PARTY, f"{NAME} ({PHONE}) 2", "phone", "")
		self.assertEqual(customer_for(NAME, PHONE), f"{NAME} ({PHONE}) 3")


class IntegrationTestCheckoutRefusals(StoreCheckoutTestCase):
	CANT = "This store can't take this order right now. Message the shop."

	def refused(self, body, message):
		before = self.orders()
		self.assertEqual(self.send(PLACE, body), {"state": "refused", "message": message})
		self.assertEqual(self.orders(), before)

	# covers: AC-17
	def test_a_store_that_can_not_take_the_order_says_so_and_logs_it_once(self):
		self.two_points()
		self.item("Hammer", stock=5)
		body = self.body(("Hammer", 1), fulfil=DELIVERY)
		self.logged()
		for change, undo, reason in (
			(
				lambda: frappe.db.set_value("Books Item", "Fee secret", "item_usage", "Purchases"),
				lambda: frappe.db.set_value("Books Item", "Fee secret", "item_usage", "Both"),
				"no usable delivery fee item",
			),
			(
				lambda: frappe.db.set_single_value(SETTINGS, "delivery_location", None),
				lambda: frappe.db.set_single_value(SETTINGS, "delivery_location", self.shelf),
				"no location",
			),
			(
				lambda: frappe.db.set_value(
					"Books Store Payment Option", {"parent": SETTINGS}, "payment_method", "Gone"
				),
				lambda: frappe.db.set_value(
					"Books Store Payment Option", {"parent": SETTINGS}, "payment_method", "Cash"
				),
				"no payment method",
			),
		):
			with self.subTest(reason):
				before = self.logged().count(reason)
				change()
				self.refused(body, self.CANT)
				logs = self.logged()
				self.assertEqual(logs.count(f"NotOrderable: {reason}"), 1, before)
				for private in PRIVATE:
					self.assertNotIn(private, logs)
				undo()
		self.assertEqual(self.send(PLACE, body)["state"], "placed")

	# covers: AC-17
	def test_a_pickup_point_with_no_location_and_a_lost_method_can_not_take_an_order(self):
		alpha, _beta = self.two_points(pay_on_delivery=1, pay_on_delivery_method="Cash")
		self.item("Hammer")
		body = self.body(("Hammer", 1), fulfil=alpha, payment="on_delivery")
		location = frappe.db.get_value("Books Store Pickup Point", alpha["point"], "location")
		frappe.db.set_value("Books Store Pickup Point", alpha["point"], "location", None)
		self.refused(body, self.CANT)
		self.assertIn("NotOrderable: no location", self.logged())
		frappe.db.set_value("Books Store Pickup Point", alpha["point"], "location", location)
		frappe.db.set_single_value(SETTINGS, "pay_on_delivery_method", "Gone")
		self.refused(body, self.CANT)
		frappe.db.set_single_value(SETTINGS, "pay_on_delivery_method", "Cash")
		self.assertEqual(self.send(PLACE, body)["state"], "placed")

	# covers: AC-15, AC-17
	def test_free_delivery_needs_no_fee_item(self):
		self.two_points(delivery_fee=0)
		self.item("Hammer", rate=1000, stock=5)
		frappe.db.set_value("Books Item", "Fee secret", "item_usage", "Purchases")
		answer = self.place(("Hammer", 1), fulfil=DELIVERY)
		order = self.order(answer)
		self.assertEqual((order.delivery_fee, order.delivery_fee_item, order.grand_total), (0, None, 1000))
		text = text_of(self.html(answer["url"]))
		self.assertIn("Delivery Free", text)
		self.assertNotIn("Tax", text)

	# covers: AC-4, AC-17
	def test_a_way_to_pay_that_is_gone_comes_back_as_a_field(self):
		self.save_store(pay_on_delivery=1, pay_on_delivery_method="Cash")
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		frappe.db.set_value("Books Store Payment Option", {"parent": SETTINGS}, "enabled", 0)
		answer = self.send(PLACE, body)
		self.assertEqual(
			answer["errors"], {"payment": "That way to pay is no longer offered. Choose another."}
		)
		self.assertIn("Pay on pickup", answer["payment_html"])
		self.assertNotIn("Lipa Namba", answer["payment_html"])

	# covers: AC-18
	def test_a_phone_keeps_stock_aside_with_three_unpaid_orders(self):
		self.item("Hammer")
		# Numbers written another way are the same number.
		numbers = (TYPED_PHONE, PHONE, "00255712000111")
		orders = [self.order(self.place(("Hammer", 1), buyer={"phone": phone})) for phone in numbers]
		message = "You already have 3 orders waiting for payment. Message the shop to change them."
		self.refused(self.body(("Hammer", 1)), message)
		self.place(("Hammer", 1), buyer={"phone": "0712000999"})
		orders[0].db_set("is_paid", 1)
		orders.append(self.order(self.place(("Hammer", 1))))
		self.refused(self.body(("Hammer", 1)), message)
		orders[1].db_set("hold_until", now_datetime() - timedelta(seconds=1))
		self.place(("Hammer", 1))

	# covers: AC-13, AC-18
	def test_the_third_order_sent_again_is_still_the_buyers_own(self):
		self.item("Hammer")
		for _order in range(2):
			self.place(("Hammer", 1))
		body = self.body(("Hammer", 1))
		third = self.send(PLACE, body)
		self.assertEqual(self.send(PLACE, body), {**third, "existing": True})

	# covers: AC-18
	def test_the_field_no_person_sees_must_stay_empty(self):
		self.item("Hammer")
		self.refused(
			self.body(("Hammer", 1), website="https://spam.example"),
			"We couldn't place your order. Message the shop.",
		)
		# It counts before the key, so it never tells whether a key has an order.
		body = self.body(("Hammer", 1))
		self.assertEqual(self.send(PLACE, body)["state"], "placed")
		self.refused({**body, "website": "x"}, "We couldn't place your order. Message the shop.")

	# covers: AC-18
	def test_too_many_tries_are_stopped(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1), website="x")
		self.assertEqual((store_checkout.REVIEWS_PER_MINUTE, store_checkout.ORDERS_PER_HOUR), (300, 60))
		statuses = [self.post_to(PLACE, body).status_code for _try in range(61)]
		self.assertEqual((set(statuses[:60]), statuses[60]), ({200}, 429))


class IntegrationTestOrderPage(StoreCheckoutTestCase):
	def placed(self, **values):
		self.two_points(pay_on_delivery=1, pay_on_delivery_method="Cash")
		self.item("Hammer", rate=1000, stock=9)
		return self.place(("Hammer", 2), **values)

	# covers: AC-15, AC-16, AC-20
	def test_the_page_says_how_to_pay_and_never_who_the_buyer_is(self):
		answer = self.placed(fulfil=DELIVERY)
		order = self.order(answer)
		response = fetch(answer["url"])
		self.assertEqual(response.headers["Cache-Control"], "private, no-store")
		self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
		self.assertIn("noindex", response.get_data(as_text=True))
		self.assertEqual(fetch(answer["url"], method="head").status_code, 200)
		html = self.html(answer["url"])
		text = text_of(html)
		kept = format_datetime(order.hold_until, "d MMM yyyy, HH:mm")
		for part in (
			"Thank you",
			order.name,
			"Waiting for your payment.",
			"Lipa Namba 123456, Kilima",
			f"Write {order.name} as the payment reference.",
			f"We keep your items until {kept}.",
			"2 \u00d7 Hammer",
			"We deliver to the address you gave us.",
			"111",
		):
			self.assertIn(part, text)
		self.assertRegex(html, r'href="https://wa\.me/255712345678\?text=Hello[^"]*' + order.token)
		for private in (*PRIVATE, self.shelf, "Cash", order.request_key):
			self.assertNotIn(private, html)

	# covers: AC-15
	def test_the_page_shows_the_order_as_it_was_placed(self):
		self.two_points()
		point = frappe.get_doc(SETTINGS).pickup_points[1]
		hammer = self.item("Hammer", rate=1000)
		answer = self.place(("Hammer", 1), fulfil={"v": 1, "mode": "pickup", "point": point.name})
		hammer.db_set("rate", 9999)
		frappe.db.set_value("Books Store Pickup Point", point.name, "address", "Moved Street")
		self.commit()
		text = text_of(self.html(answer["url"]))
		self.assertIn("Pickup at Beta Uhuru Street 9 to 5", text)
		self.assertNotIn("We deliver to", text)
		self.assertNotIn("9,999", text)
		self.assertNotIn("Moved Street", text)

	# covers: AC-16, AC-20
	def test_the_hold_time_is_plain_and_stored_text_is_never_html(self):
		self.item("Hammer")
		answer = self.place(("Hammer", 1))
		frappe.db.set_value(
			ORDER,
			answer["number"],
			{
				"hold_until": "2099-12-06 04:30:59",
				**dict.fromkeys(
					(
						"payment_label",
						"payment_instructions",
						"pickup_label",
						"pickup_address",
						"pickup_hours",
					),
					SCRIPT,
				),
			},
		)
		self.commit()
		html = self.html(answer["url"])
		self.assertIn("We keep your items until 6 Dec 2099, 04:30.", html)
		self.assertNotIn("<script", html)
		self.assertEqual(html.count("&lt;script&gt;alert(1)"), 5)

	# covers: AC-16
	def test_each_state_has_its_words(self):
		answer = self.placed(fulfil=DELIVERY)
		order = self.order(answer)
		past = now_datetime() - timedelta(minutes=1)
		lapsed = "We no longer keep these items for you. Message the shop before you pay."
		for values, message in (
			({"hold_until": past}, lapsed),
			({"is_paid": 1}, "Payment received. The shop is preparing your order."),
			({"status": "Fulfilled"}, "Your order is complete."),
			({"status": "Cancelled", "is_paid": 0}, "This order was cancelled."),
			({"status": "Expired"}, lapsed),
		):
			with self.subTest(message):
				order.db_set(values)
				self.commit()
				text = text_of(self.html(answer["url"]))
				self.assertIn(message, text)
				for gone in ("Lipa Namba", "payment reference", "We keep your items"):
					self.assertNotIn(gone, text)

	# covers: AC-16
	def test_paying_on_delivery_needs_no_reference(self):
		text = text_of(self.html(self.placed(fulfil=DELIVERY, payment="on_delivery")["url"]))
		self.assertRegex(text, r"Order received\. You pay \S+ 7,000\S* when you get your order\.")
		self.assertIn("We keep your items until", text)
		self.assertNotIn("payment reference", text)


class IntegrationTestOrderAccess(StoreCheckoutTestCase):
	def setUp(self):
		super().setUp()
		ensure_user(MANAGER, "Books Manager")
		ensure_user(BOOKS_USER, "Books User")
		ensure_user(CASHIER, "Books Cashier")
		self.item("Hammer", stock=5)
		self.placed = self.order(self.place(("Hammer", 1)))
		self.commit()
		self.addCleanup(frappe.set_user, "Administrator")

	# covers: AC-21
	def test_staff_read_and_nobody_writes(self):
		for user, allowed in ((MANAGER, {"read", "delete"}), (BOOKS_USER, {"read"}), (CASHIER, set())):
			for permission in ("read", "write", "create", "delete", "share", "email"):
				self.assertEqual(
					frappe.has_permission(ORDER, permission, self.placed, user=user),
					permission in allowed,
					(user, permission),
				)
		frappe.set_user(CASHIER)
		self.assertRaises(frappe.PermissionError, frappe.client.get, ORDER, self.placed.name)
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.PermissionError, self.placed.save)
		self.assertRaises(frappe.PermissionError, frappe.copy_doc(self.placed).insert)
		self.assertRaises(
			frappe.PermissionError, frappe.client.set_value, ORDER, self.placed.name, "is_paid", 1
		)

	# covers: AC-20, AC-21
	def test_a_guest_can_not_read_orders_by_their_number(self):
		resource = "/api/resource/Books%20Online%20Order"
		for path in (resource, f"{resource}/{self.placed.name}"):
			response = fetch(path)
			self.assertEqual(response.status_code, 403, path)
			for private in PRIVATE:
				self.assertNotIn(private, response.get_data(as_text=True))
		self.assertEqual(fetch(f"{resource}/{self.placed.name}", method="delete").status_code, 403)
		self.assertTrue(frappe.db.exists(ORDER, self.placed.name))

	# covers: AC-21
	def test_a_fulfilled_order_stays_and_another_leaves_only_its_number(self):
		frappe.set_user(MANAGER)
		self.placed.db_set("status", "Fulfilled")
		with self.assertRaisesRegex(frappe.ValidationError, "A fulfilled online order can't be deleted."):
			frappe.delete_doc(ORDER, self.placed.name)
		self.placed.db_set("status", "Cancelled")
		self.placed.reload()
		self.placed.note = "Changed"
		self.placed.save(ignore_permissions=True, ignore_version=False)
		version = {"ref_doctype": ORDER, "docname": self.placed.name}
		self.assertTrue(frappe.db.exists("Version", version))
		frappe.delete_doc(ORDER, self.placed.name)
		# Frappe does this in a background job after the commit.
		delete_dynamic_links(ORDER, self.placed.name)
		self.assertFalse(frappe.db.exists("Version", version))
		kept = frappe.db.get_value("Deleted Document", {"deleted_name": self.placed.name}, "data")
		self.assertEqual(json.loads(kept), {"doctype": ORDER, "name": self.placed.name})
		self.assertFalse(frappe.db.exists(ORDER_ITEM, {"parent": self.placed.name}))

	# covers: AC-21
	def test_a_limited_user_sees_the_orders_of_their_location(self):
		shelf, tracking = (
			self.placed.location,
			frappe.db.get_single_value("Books Accounting Settings", "enable_location_tracking"),
		)
		self.addCleanup(self.commit)
		self.addCleanup(set_tracking, tracking)
		self.addCleanup(frappe.db.delete, "User Permission", {"user": BOOKS_USER})
		self.addCleanup(frappe.cache.hdel, "user_permissions", BOOKS_USER)
		set_tracking(1)

		def seen():
			frappe.cache.hdel("user_permissions", BOOKS_USER)
			frappe.set_user(BOOKS_USER)
			try:
				listed = self.placed.name in frappe.get_list(ORDER, pluck="name")
				# One order opened by its number follows the same rule as the list.
				self.assertEqual(frappe.has_permission(ORDER, "read", self.placed), listed)
				return listed
			finally:
				frappe.set_user("Administrator")

		self.assertTrue(seen())
		other = make_location("Order Shelf")
		give_location(BOOKS_USER, other)
		self.assertFalse(seen())
		give_location(BOOKS_USER, shelf)
		self.assertTrue(seen())
		self.placed.db_set("location", None)
		self.assertFalse(seen())
		frappe.db.delete("User Permission", {"user": BOOKS_USER})
		self.assertTrue(seen())
		frappe.db.delete("Books Location", {"name": other})

	# covers: AC-22
	def test_the_series_is_there_and_can_be_changed(self):
		series = frappe.get_doc("Books Number Series", "WEB-")
		self.assertEqual((series.start, series.pad_zeros, series.reference_type), (1, 4, "OnlineOrder"))
		self.assertTrue(frappe.db.get_single_value("Books Defaults", "online_order_number_series"))

	def other_series(self):
		"""A shop's own series for its online orders."""
		self.addCleanup(frappe.db.delete, "Series", {"name": "SHOP-"})
		return self.keep(
			frappe.get_doc(
				{
					"doctype": "Books Number Series",
					"name": "SHOP-",
					"start": 7,
					"pad_zeros": 3,
					"reference_type": "OnlineOrder",
				}
			).insert()
		)

	def use_series(self, name):
		frappe.db.set_single_value("Books Defaults", "online_order_number_series", name)

	# covers: AC-22
	def test_orders_follow_the_series_the_shop_chose(self):
		self.addCleanup(self.commit)
		used = frappe.db.get_single_value("Books Defaults", "online_order_number_series")
		self.addCleanup(self.use_series, used)
		self.use_series(self.other_series())
		numbers = [self.place(("Hammer", 1), buyer={"phone": f"071200022{n}"})["number"] for n in (1, 2)]
		self.assertEqual(numbers, ["SHOP-007", "SHOP-008"])

	# covers: AC-22
	def test_the_upgrade_gives_a_site_the_series_and_keeps_its_own_choice(self):
		def chosen():
			return frappe.db.get_single_value("Books Defaults", "online_order_number_series")

		# Nothing is committed here, so all of it is undone after the test.
		self.use_series(None)
		frappe.db.delete("Books Number Series", {"name": "WEB-"})
		add_order_series()
		self.assertEqual(chosen(), "WEB-")
		self.assertEqual(frappe.db.get_value("Books Number Series", "WEB-", ["start", "pad_zeros"]), (1, 4))
		self.use_series(self.other_series())
		add_order_series()
		self.assertEqual(chosen(), "SHOP-")

	# covers: AC-22
	def test_the_upgrade_leaves_a_shops_own_web_series_alone(self):
		used = frappe.db.get_single_value("Books Defaults", "online_order_number_series")
		web = frappe.get_doc("Books Number Series", "WEB-").as_dict()

		def restore():
			frappe.db.delete("Books Number Series", {"name": ["in", ["WEB-", "WEB2-"]]})
			frappe.db.delete("Series", {"name": "WEB2-"})
			frappe.get_doc(web).db_insert()
			self.use_series(used)
			self.commit()

		self.addCleanup(restore)
		self.use_series(None)
		frappe.db.set_value("Books Number Series", "WEB-", "reference_type", "SalesInvoice")
		add_order_series()
		self.assertEqual(frappe.db.get_value("Books Number Series", "WEB-", "reference_type"), "SalesInvoice")
		answer = self.place(("Hammer", 1), buyer={"phone": "0712000223"})
		self.assertEqual((answer["state"], answer.get("number")), ("placed", "WEB2-0001"))


class IntegrationTestCheckoutWhileLocked(SubscriptionTestMixin, StoreCheckoutTestCase):
	# covers: AC-1, AC-19
	def test_a_locked_shop_takes_no_orders(self):
		self.item("Hammer")
		body = self.body(("Hammer", 1))
		self.addCleanup(self.commit)
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.commit()
			self.assertEqual(self.send(PLACE, body), {"state": "closed"})
