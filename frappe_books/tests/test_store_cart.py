"""The online store's cart: the page, the live quote, the rules for each line and the totals (spec 0043)."""

import html as html_parser
import json
import re
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests.test_api import make_request

from frappe_books.store import cart as store_cart
from frappe_books.store.catalogue import available_quantities
from frappe_books.store.pages import whole_units
from frappe_books.tests.accounting import make_account, make_invoice, make_party, make_tax
from frappe_books.tests.store_site import CLIENT, SETTINGS, StoreSiteTestCase, fetch
from frappe_books.tests.subscription import SubscriptionTestMixin, lock_site, managed_site, unlock_site
from frappe_books.tests.test_store_settings import make_location

ACCOUNTING = "Books Accounting Settings"
QUOTE = "/api/method/frappe_books.store.cart.quote"
ATTACK = "<script>alert(1)</script>"
DELIVERY = {"v": 1, "mode": "delivery", "point": None}


def text_of(html):
	"""What a buyer reads, on one line."""
	return " ".join(html_parser.unescape(re.sub(r"<[^>]*>", " ", html)).split())


class StoreCartTestCase(StoreSiteTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 1)
		# One test's calls must not use up the next one's.
		frappe.cache.delete_keys("rl:frappe_books.store.cart.quote")
		self.commit()

	def post(self, data, headers=None):
		return make_request(
			target=CLIENT.post,
			args=(QUOTE,),
			kwargs={
				"data": data if isinstance(data, str) else json.dumps(data),
				"content_type": "application/json",
				"headers": {"X-Frappe-Site-Name": frappe.local.site, **(headers or {})},
			},
		)

	def quote(self, *lines, fulfil=None, seen=None, status=200, **kwargs):
		"""The answer for `lines`, each an item name and a quantity."""
		data = {"lines": [{"item": item, "qty": qty} for item, qty in lines], "fulfil": fulfil, "seen": seen}
		response = self.post(data, **kwargs)
		self.assertEqual(response.status_code, status, response.get_data(as_text=True)[:500])
		return response.json["message"] if status == 200 else response.json

	def fee_item(self, **values):
		return self.item("Fee secret", rate=1, show_in_store=0, item_type="Service", **values).name

	def two_points(self, fee_tax=None, **values):
		"""Delivery for 5,000 and a pickup point at each of two locations; returns the two choices."""
		self.shelf, other = make_location(), make_location()
		self.made += [("Books Location", self.shelf), ("Books Location", other)]
		settings = self.save_store(
			**{
				"offer_delivery": 1,
				"delivery_fee": 5000,
				"delivery_fee_item": self.fee_item(tax=fee_tax),
				"delivery_location": self.shelf,
				"pickup_points": [
					{"label": "Alpha", "address": "Mkwepu Street", "location": self.shelf},
					{
						"label": "Beta",
						"address": "Uhuru Street",
						"opening_hours": "9 to 5",
						"location": other,
					},
				],
				**values,
			}
		)
		self.locations = [self.shelf, other]
		return [{"v": 1, "mode": "pickup", "point": row.name} for row in settings.pickup_points]

	def tax(self, *rates):
		if not hasattr(self, "vat"):
			self.vat = self.keep(make_account("Store Cart VAT", root_type="Liability", account_type="Tax"))
		doc = make_tax(self.vat, rates[0])
		for rate in rates[1:]:
			doc.append("details", {"account": self.vat, "rate": rate})
		doc.save()
		self.addCleanup(frappe.db.delete, "Books Tax Detail", {"parent": doc.name})
		return self.keep(doc)


class IntegrationTestStoreCartPage(StoreCartTestCase):
	# covers: AC-1, AC-2, AC-15, AC-17
	def test_the_page_waits_for_the_browser_to_name_the_lines(self):
		for path in ("/cart", "/cart/"):
			html = self.html(path)
			self.assertIn("<title>Cart · Kilima Hardware</title>", html)
			self.assertIn('<meta name="robots" content="noindex">', html)
			self.assertIn(">Your cart</h1>", html)
		self.assertRegex(html, r'<div data-cart data-msg-[^>]*data-msg-order-lines="[^"]*"></div>')
		self.assertEqual(html.count('role="status"'), 1)
		self.assertRegex(html, r'<a class="cart" href="/cart">.*?<span class="unseen">Cart</span>')
		fallback = html.split("<noscript>")[1].split("</noscript>")[0]
		self.assertIn("Turn on JavaScript to see your cart.", fallback)
		self.assertIn('href="https://wa.me/255712345678"', fallback)
		self.assertNotIn("csrf", html.lower())
		head = fetch("/cart", method="head")
		self.assertEqual((head.status_code, head.mimetype), (200, "text/html"))
		self.assertEqual(head.headers["Cache-Control"], "private, no-cache")

	# covers: AC-1, AC-14
	def test_nothing_is_under_the_cart_and_checkout_is_the_stores_own_404(self):
		for path in ("/cart/x", "/cart/x/y", "/checkout", "/checkout/"):
			with self.subTest(path):
				self.assertIn("<h1>Page not found</h1>", self.html(path, status=404))

	# covers: AC-1, AC-17
	def test_a_closed_store_has_no_cart(self):
		self.save_store(store_enabled=0)
		html = self.html("/cart")
		self.assertIn("This store is closed right now.", html)
		self.assertNotIn('href="/cart"', html)

	# covers: AC-15, AC-16
	def test_a_shop_with_no_number_offers_no_whatsapp(self):
		frappe.db.set_single_value(SETTINGS, "whatsapp_number", "")
		self.commit()
		html = self.html("/cart")
		self.assertNotIn("data-order-link", html)
		self.assertNotIn("wa.me", html)

	# covers: AC-10
	def test_the_item_page_names_the_price_it_shows(self):
		self.item("Hammer", rate=12500)
		price = re.search(r'data-price="([^"]*)"', self.html("/item/Hammer"))[1]
		self.assertEqual(Decimal(price), 12500)
		self.assertRegex(price, store_cart.SEEN_PRICE_PATTERN)


class IntegrationTestStoreCartQuote(StoreCartTestCase):
	# covers: AC-3, AC-4, AC-18
	def test_the_answer_has_exactly_its_keys_and_live_prices(self):
		item = self.item("Hammer", rate=1000)
		self.html("/")
		item.db_set("rate", 1500)
		self.commit()
		answer = self.quote(("Hammer", 2))
		self.assertEqual(
			set(answer), {"state", "html", "notices", "dropped", "fulfil", "seen", "count", "can_checkout"}
		)
		self.assertEqual((answer["state"], answer["count"], answer["notices"]), ("open", 2, []))
		self.assertEqual(Decimal(answer["seen"]["Hammer"]), 1500)
		self.assertRegex(text_of(answer["html"]), r"Subtotal \S+ 3,000")

	# covers: AC-18
	def test_what_can_not_be_read_is_ignored(self):
		self.item("Hammer")
		bad = [
			"Hammer",
			None,
			[],
			{},
			{"item": "Hammer"},
			{"item": "", "qty": 1},
			{"item": 5, "qty": 1},
			{"item": "x" * 141, "qty": 1},
			*({"item": "Hammer", "qty": qty} for qty in (True, 0, -1, 21, 25, "3", 1.5, None, [])),
		]
		for fulfil in (
			None,
			{},
			{"v": 2, "mode": "delivery"},
			{"v": 1, "mode": "pickup", "point": ["a"]},
			{"v": 1, "mode": ["delivery"]},
		):
			with self.subTest(fulfil):
				response = self.post(
					{"lines": [*bad, {"item": "Hammer", "qty": 2}], "fulfil": fulfil, "seen": {"Hammer": []}}
				)
				answer = response.json["message"]
				self.assertEqual((answer["count"], answer["dropped"], answer["notices"]), (2, [], []))
		self.assertEqual(self.post({"lines": bad}).json["message"]["html"], "")

	# covers: AC-18
	def test_an_argument_of_another_type_is_refused(self):
		self.item("Hammer")
		line = {"item": "Hammer", "qty": 1}
		for body in (
			{"lines": [line], "fulfil": "delivery"},
			{"lines": [line], "fulfil": [1]},
			{"lines": [line], "seen": [1]},
			{"lines": line},
			{"lines": None},
		):
			with self.subTest(body):
				self.assertEqual(self.post(body).status_code, 417)

	# covers: AC-18
	def test_lines_for_one_item_are_added_up_to_twenty(self):
		self.item("Hammer")
		answer = self.quote(("Hammer", 2), ("Hammer", 3))
		self.assertEqual((answer["count"], answer["html"].count("data-item=")), (5, 1))
		self.assertEqual(self.quote(("Hammer", 15), ("Hammer", 15))["count"], 20)

	# covers: AC-18
	def test_too_many_lines_or_calls_are_refused(self):
		answer = self.quote(*((f"Item {n}", 1) for n in range(51)), status=417)
		self.assertIn("Your cart has too many lines.", json.dumps(answer))
		self.assertEqual(len(self.quote(*((f"Item {n}", 1) for n in range(50)))["dropped"]), 50)
		cache_key = frappe.cache.make_key("rl:frappe_books.store.cart.quote:203.0.113.9:60")
		self.addCleanup(frappe.cache.delete, cache_key)
		caller = {"X-Forwarded-For": "203.0.113.9"}
		self.quote(headers=caller)
		self.assertEqual(int(frappe.cache.get(cache_key)), 1)
		frappe.cache.set(cache_key, 299, ex=60)
		self.quote(headers=caller)
		self.quote(headers=caller, status=429)

	# covers: AC-1, AC-18
	def test_a_store_that_is_not_open_quotes_nothing(self):
		self.item("Hammer")
		self.save_store(store_enabled=0)
		self.assertEqual(self.quote(("Hammer", 1)), {"state": "closed"})
		self.preview = False
		self.quote(("Hammer", 1), status=404)

	# covers: AC-4
	def test_the_stores_price_list_sets_the_price_until_it_is_disabled(self):
		self.item("Hammer", rate=1000)
		self.item("Off the list", rate=50)
		price_list = self.keep(
			frappe.get_doc(
				{
					"doctype": "Books Price List",
					"name": "Store Cart List",
					"is_enabled": 1,
					"is_sales": 1,
					"price_list_item": [{"item": "Hammer", "rate": 700}],
				}
			).insert()
		)
		self.addCleanup(
			self.forget_price_list, price_list, frappe.db.get_single_value(ACCOUNTING, "enable_price_list")
		)
		frappe.db.set_single_value(ACCOUNTING, "enable_price_list", 1)
		frappe.db.set_single_value(SETTINGS, "price_list", price_list)
		self.commit()
		cart = (("Hammer", 2), ("Off the list", 1))
		self.assertRegex(text_of(self.quote(*cart)["html"]), r"Subtotal \S+ 1,450")

		frappe.db.set_value("Books Price List", price_list, "is_enabled", 0)
		self.commit()
		answer = self.quote(*cart, seen={"Hammer": "700"})
		self.assertRegex(text_of(answer["html"]), r"Subtotal \S+ 2,050")
		self.assertRegex(answer["notices"][0], r"^Price changed from \S+ 700 to \S+ 1,000\.$")

	def forget_price_list(self, name, was_on):
		frappe.db.delete("Books Price List Item", {"parent": name})
		frappe.db.set_single_value(ACCOUNTING, "enable_price_list", was_on)
		frappe.db.commit()

	# covers: AC-18
	def test_only_a_post_is_answered(self):
		self.assertEqual(fetch(QUOTE).status_code, 403)

	# covers: AC-2
	def test_the_answer_is_english_whatever_the_browser_asks_for(self):
		self.item("Hammer")
		answer = self.quote(("Hammer", 1), ("Gone", 1), headers={"Accept-Language": "sw"})
		self.assertIn("Subtotal", answer["html"])
		self.assertEqual(answer["notices"], ["Gone is no longer available and was removed from your cart."])

	# covers: AC-5
	def test_what_is_not_listed_is_dropped_and_said_once(self):
		self.item("Hammer")
		self.item("Unpublished", show_in_store=0)
		self.item("Batched", stock=3).db_set("has_batch", 1)
		self.commit()
		answer = self.quote(
			("Unpublished", 1), ("hammer", 1), ("Hammer ", 1), ("Hammer", 2), ("Batched", 1), ("Never", 1)
		)
		self.assertEqual(answer["dropped"], ["Unpublished", "hammer", "Hammer ", "Batched", "Never"])
		self.assertEqual(len(answer["notices"]), 5)
		self.assertEqual((answer["count"], list(answer["seen"])), (2, ["Hammer"]))

	# covers: AC-5
	def test_an_item_no_longer_for_sale_or_with_serial_numbers_is_dropped(self):
		for name, field, value in (
			("Bought only", "item_usage", "Purchases"),
			("Numbered", "has_serial_number", 1),
		):
			self.item(name).db_set(field, value)
		self.commit()
		answer = self.quote(("Bought only", 1), ("Numbered", 1))
		self.assertEqual(answer["dropped"], ["Bought only", "Numbered"])
		self.assertEqual((answer["html"], answer["count"], answer["can_checkout"]), ("", 0, False))

	# covers: AC-6
	def test_the_buyer_picks_between_delivery_and_each_point(self):
		_alpha, beta = self.two_points()
		self.item("Hammer")
		answer = self.quote(("Hammer", 1))
		html, text = answer["html"], text_of(answer["html"])
		self.assertEqual((answer["fulfil"], answer["can_checkout"], answer["notices"]), (None, False, []))
		self.assertEqual(html.count('type="radio"'), 3)
		self.assertNotIn(" checked", html)
		self.assertRegex(
			text, r"Delivery \S+ 5,000 Pickup at Alpha Mkwepu Street Pickup at Beta Uhuru Street 9 to 5"
		)
		self.assertRegex(text, r"Delivery Choose delivery or pickup Total before delivery \S+ 1,000")
		self.assertTrue(text.endswith("Choose delivery or pickup. Continue shopping"), text[-90:])
		self.assertNotIn('href="/checkout"', html)

		answer = self.quote(("Hammer", 1), fulfil=beta)
		self.assertEqual((answer["fulfil"], answer["can_checkout"]), (beta, True))
		self.assertRegex(answer["html"], rf'data-point="{beta["point"]}" checked')
		self.assertRegex(text_of(answer["html"]), r"Delivery Pickup, free Total \S+ 1,000")
		self.assertIn('href="/checkout"', answer["html"])

	# covers: AC-6
	def test_a_choice_no_longer_offered_is_dropped_and_said(self):
		_alpha, beta = self.two_points()
		self.item("Hammer")
		frappe.db.set_value("Books Store Pickup Point", beta["point"], "enabled", 0)
		self.commit()
		answer = self.quote(("Hammer", 1), fulfil=beta)
		said = ["Your earlier choice is no longer offered. Choose delivery or pickup again."]
		self.assertEqual((answer["fulfil"], answer["notices"], answer["can_checkout"]), (None, said, False))
		# One way left is picked for the buyer, who is still told.
		frappe.db.set_single_value(SETTINGS, "offer_pickup", 0)
		self.commit()
		answer = self.quote(("Hammer", 1), fulfil=beta)
		self.assertEqual(
			(answer["fulfil"], answer["notices"], answer["can_checkout"]), (DELIVERY, said, True)
		)
		self.assertEqual(self.quote(("Hammer", 1))["notices"], [])
		# Only a direct database write leaves an open store with no way at all.
		frappe.db.set_single_value(SETTINGS, "offer_delivery", 0)
		self.commit()
		answer = self.quote(("Hammer", 1))
		self.assertEqual((answer["fulfil"], answer["can_checkout"]), (None, False))
		self.assertNotIn("<fieldset", answer["html"])
		self.assertIn("This store isn&#39;t taking orders right now.", answer["html"])

	# covers: AC-6, AC-12
	def test_free_delivery_says_so(self):
		self.two_points(delivery_fee=0, offer_pickup=0)
		self.item("Hammer")
		text = text_of(self.quote(("Hammer", 1))["html"])
		self.assertIn("Free delivery", text)
		self.assertRegex(text, r"Delivery Free Total \S+ 1,000")

	# covers: AC-7, AC-8, AC-9
	def test_stock_follows_the_choice_and_the_buyers_quantity_is_kept(self):
		alpha, beta = self.two_points()
		self.item("Hammer", stock=4)
		self.shelf = self.locations[1]
		self.item("Nail", stock=1)
		cart = (("Hammer", 7), ("Nail", 1))
		answer = self.quote(*cart, fulfil=alpha)
		text = text_of(answer["html"])
		self.assertIn("Only 4 left at Alpha", text)
		self.assertIn("Not available at Alpha", text)
		self.assertIn("Items that can't be ordered are left out of your total.", text)
		self.assertRegex(text, r"Subtotal \S+ 4,000")
		self.assertEqual(answer["notices"], ["Only 4 left, so we lowered your quantity of Hammer to 4."])
		self.assertIn('max="4" step="1" value="4"', answer["html"])
		self.assertEqual((answer["count"], answer["can_checkout"]), (8, True))

		text = text_of(self.quote(*cart, fulfil=beta)["html"])
		self.assertIn("Not available at Beta", text)
		self.assertIn("Only 1 left at Beta", text)
		self.assertRegex(text, r"Subtotal \S+ 1,000")

		self.shelf = self.locations[1]
		self.move_stock("Hammer", 6)
		answer = self.quote(("Hammer", 7), fulfil=DELIVERY)
		self.assertIn('max="20" step="1" value="7"', answer["html"])
		self.assertEqual(answer["notices"], [])

	# covers: AC-8, AC-20
	def test_too_many_of_a_stock_above_five_never_says_how_many(self):
		self.two_points()
		self.item("Hammer", stock=8)
		self.item("Saw")
		answer = self.quote(("Hammer", 10), ("Saw", 1))
		text = text_of(answer["html"])
		self.assertIn("There isn't enough stock for this quantity. Try fewer.", text)
		self.assertIn('max="20" step="1" value="10"', answer["html"])
		self.assertRegex(text, r"Subtotal \S+ 1,000")
		drawings = re.compile(r"<svg.*?</svg>", re.S)
		sent = json.dumps({**answer, "html": drawings.sub("", answer["html"])})
		self.assertNotRegex(sent, r"\b8\b")
		self.assertEqual(text_of(self.quote(("Hammer", 8))["html"]).count("enough stock"), 0)

	# covers: AC-7, AC-8
	def test_the_count_is_said_up_to_five_and_never_above(self):
		self.two_points(offer_pickup=0)
		self.item("Five", stock=5)
		self.item("Six", stock=6)
		self.item("Owed", stock=-2)

		answer = self.quote(("Five", 5))
		self.assertEqual(answer["notices"], [])
		self.assertIn("Only 5 left", answer["html"])
		answer = self.quote(("Five", 6))
		self.assertEqual(answer["notices"], ["Only 5 left, so we lowered your quantity of Five to 5."])
		self.assertRegex(text_of(answer["html"]), r"Subtotal \S+ 5,000")

		answer = self.quote(("Six", 6))
		self.assertEqual((answer["notices"], answer["can_checkout"]), ([], True))
		self.assertNotIn("left", text_of(answer["html"]))
		answer = self.quote(("Six", 7))
		self.assertIn("There isn't enough stock", text_of(answer["html"]))
		self.assertIn('max="20" step="1" value="7"', answer["html"])
		self.assertEqual((answer["notices"], answer["can_checkout"]), ([], False))

		self.assertIn("Sold out", self.quote(("Owed", 1))["html"])

	# covers: AC-7
	def test_stock_that_is_not_counted_never_limits(self):
		self.two_points(offer_pickup=0)
		self.item("Plain")
		self.item("Hammer", stock=0)
		self.assertNotIn("Sold out", self.quote(("Plain", 20))["html"])
		self.assertIn("Sold out", self.quote(("Hammer", 1))["html"])
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 0)
		self.commit()
		self.assertTrue(self.quote(("Hammer", 20))["can_checkout"])

	# covers: AC-7
	def test_whole_units_and_stock_by_location(self):
		for quantity, whole in (("4.9999999", 5), ("4.99", 4), ("0.5", 0), ("-0.5", -1), ("6", 6)):
			self.assertEqual(whole_units(Decimal(quantity)), whole, quantity)
		self.two_points()
		self.item("Hammer", stock=4)
		first, self.shelf = self.locations
		self.move_stock("Hammer", 3)
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 7})
		self.assertEqual(available_quantities(["Hammer"], first), {"Hammer": 4})
		self.assertEqual(available_quantities(["Hammer"], "Nowhere"), {})

	# covers: AC-7
	def test_a_point_with_no_location_has_no_stock(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=4)
		frappe.db.set_value("Books Store Pickup Point", alpha["point"], "location", None)
		self.commit()
		self.assertIn("Not available at Alpha", self.quote(("Hammer", 1), fulfil=alpha)["html"])

	# covers: AC-9, AC-11, AC-14
	def test_what_can_not_be_ordered_stays_and_can_be_removed(self):
		self.item("Hammer", stock=0)
		self.item("Custom", rate=0)
		answer = self.quote(("Hammer", 3), ("Custom", 2))
		html, text = answer["html"], text_of(answer["html"])
		self.assertEqual((answer["count"], answer["can_checkout"], answer["dropped"]), (5, False, []))
		self.assertEqual((html.count("is-left-out"), html.count("data-remove")), (2, 2))
		# Nothing to change on a line that is sold out.
		self.assertEqual(html.count('type="number"'), 1)
		self.assertRegex(html, r'href="https://wa\.me/255712345678\?text=[^"]*Custom[^"]*"')
		self.assertIn("Nothing in your cart can be ordered right now.", text)
		self.assertRegex(text, r"Total \S+ 0 ")

	# covers: AC-9
	def test_a_line_with_no_price_is_never_lowered(self):
		self.two_points()
		self.item("Custom", stock=3, rate=0)
		answer = self.quote(("Custom", 7))
		# A box holding more than its own max would be cut to it, and saved, as soon as the buyer leaves it.
		self.assertRegex(answer["html"], r'max="7"[^>]* value="7"')
		self.assertIn("is-left-out", answer["html"])
		self.assertIn("Ask for price", answer["html"])
		self.assertEqual(answer["notices"], [])

	# covers: AC-10
	def test_a_changed_price_is_said(self):
		self.item("Hammer", rate=12000)
		self.item("Gone", stock=0, rate=500)
		answer = self.quote(("Hammer", 1), ("Gone", 1), seen={"Hammer": "10000", "Gone": "400"})
		(said,) = answer["notices"]
		self.assertRegex(said, r"^Price changed from \S+ 10,000 to \S+ 12,000\.$")
		self.assertIn(said, answer["html"])
		self.assertEqual(Decimal(answer["seen"]["Hammer"]), 12000)
		for same in (
			"12000",
			"12000.00",
			"NaN",
			"Infinity",
			"-1",
			"0",
			"0.00",
			"1e4",
			"",
			"10000\n",
			"\u0661\u0660",
			10000,
			None,
		):
			with self.subTest(same):
				self.assertEqual(self.quote(("Hammer", 1), seen={"Hammer": same})["notices"], [])

	# covers: AC-10
	def test_a_price_that_changed_while_a_line_could_not_be_ordered_is_said_later(self):
		self.two_points()
		self.item("Gone", stock=0, rate=500)
		self.item("Custom", rate=0)
		self.item("New", stock=0, rate=700)
		self.item("Many", stock=8, rate=900)
		cart = (("Gone", 1), ("Custom", 1), ("New", 1), ("Many", 10))
		seen = {"Gone": "400", "Custom": "300", "New": "bad", "Many": "800"}
		answer = self.quote(*cart, seen=seen)
		self.assertEqual(answer["notices"], [])
		# What the buyer was told last stays, and a price they were never told of is the one shown now.
		kept = {name: Decimal(price) for name, price in answer["seen"].items()}
		self.assertEqual(kept, {"Gone": 400, "Custom": 300, "New": 700, "Many": 800})
		# A line with no price has none to remember.
		self.assertEqual(self.quote(("Custom", 1), seen={"Custom": "0"})["seen"], {})

		self.move_stock("Gone", 9)
		frappe.db.set_value("Books Item", "Custom", "rate", 350)
		self.commit()
		later = self.quote(("Gone", 1), ("Custom", 1), ("Many", 2), seen=answer["seen"])
		self.assertEqual(len(later["notices"]), 3)
		self.assertRegex(later["notices"][0], r"^Price changed from \S+ 400 to \S+ 500\.$")
		self.assertRegex(later["notices"][1], r"^Price changed from \S+ 300 to \S+ 350\.$")
		self.assertEqual(
			{k: Decimal(v) for k, v in later["seen"].items()}, {"Gone": 500, "Custom": 350, "Many": 900}
		)

	# covers: AC-11
	def test_lines_keep_their_order_and_link_their_item(self):
		for name in ("b/1 50%", "Axe", "Zed"):
			self.item(name).db_set("store_image", "/files/a.png")
		self.commit()
		html = self.quote(("Zed", 1), ("b/1 50%", 1), ("Axe", 1))["html"]
		self.assertEqual(
			re.findall(r'class="cart-name" href="([^"]*)"', html),
			["/item/Zed", "/item/b%2F1%2050%25", "/item/Axe"],
		)
		self.assertEqual(html.count('loading="lazy"'), 1)

	# covers: AC-20
	def test_every_name_is_drawn_as_text(self):
		alpha, _beta = self.two_points()
		name, label = f"A & B {ATTACK}", f"P {ATTACK}"
		self.item("Attack", stock=2)
		self.made.append(("Books Item", name))
		frappe.db.sql("update `tabBooks Item` set name=%s, unit='<b>kg</b>' where name='Attack'", name)
		frappe.db.sql("update `tabBooks Stock Ledger Entry` set item=%s where item='Attack'", name)
		frappe.db.sql(
			"update `tabBooks Store Pickup Point` set label=%s, address=%s, opening_hours=%s where name=%s",
			(label, ATTACK, ATTACK, alpha["point"]),
		)
		self.commit()
		answer = self.quote((name, 5), (f"Gone {ATTACK}", 1), fulfil=alpha)
		everything = "".join([answer["html"], *answer["notices"]])
		self.assertNotIn("<script", everything)
		self.assertNotIn("<b>kg", everything)
		self.assertIn(
			f"Only 2 left, so we lowered your quantity of {name} to 2.",
			map(text_of_notice, answer["notices"]),
		)
		self.assertIn("A &amp; B &lt;script&gt;", answer["html"])

	# covers: AC-4, AC-20
	def test_a_guest_reads_nothing_private_and_no_whole_document(self):
		alpha, _beta = self.two_points(fee_tax=self.tax(18))
		self.item("Hammer", stock=8642, description="secret description", tax=self.tax(7))
		with (
			patch("frappe.get_doc", wraps=frappe.get_doc) as docs,
			patch("frappe.get_cached_doc", wraps=frappe.get_cached_doc) as cached,
		):
			answers = [self.quote(("Hammer", 1), fulfil=fulfil) for fulfil in (DELIVERY, alpha)]
		calls = [*docs.call_args_list, *cached.call_args_list]
		self.assertFalse([call for call in calls if str(call.args[:1]).startswith("('Books")])
		sent = json.dumps(answers)
		for hidden in (*self.locations, "Fee secret", "Store Cart VAT", "Test Tax", "18%", "8642", "secret"):
			self.assertNotIn(hidden, sent)

	# covers: AC-12
	def test_the_total_is_a_draft_invoices_total(self):
		"""The cart works tax out by its own copy of the invoice's rule, so the two are held together here."""
		income = self.income
		group = self.group("Taxed")
		frappe.db.set_value("Books Item Group", group, "tax", self.tax(18))
		self.two_points(fee_tax=self.tax(18), delivery_fee=4999)
		rows = [("Two taxes", 3, 333.33), ("Of the group", 7, 19.99), ("Untaxed", 2, 1000)]
		self.item("Two taxes", rate=333.33, tax=self.tax(12.5, 7.25), item_group=group)
		self.item("Of the group", rate=19.99, item_group=group)
		self.item("Untaxed", rate=1000)
		lines = [{"item": item, "qty": qty} for item, qty, _rate in rows]
		totals = store_cart.build_cart(lines, DELIVERY)["totals"]
		self.assertEqual(totals["delivery_fee"], 4999)
		self.assertEqual(totals["total"], totals["subtotal"] + totals["delivery_fee"] + totals["tax"])

		receivable = make_account("Store Cart Debtors", account_type="Receivable")
		customer = make_party(receivable.name)
		invoice = make_invoice(
			"Books Sales Invoice",
			customer.name,
			receivable.name,
			"Untaxed",
			income,
			items=[
				{"item": item, "account": income, "rate": rate, "quantity": qty}
				for item, qty, rate in (*rows, ("Fee secret", 1, 4999))
			],
		)
		self.assertEqual(totals["total"], Decimal(str(invoice.grand_total)))
		self.assertEqual(totals["tax"], sum(Decimal(str(row.amount)) for row in invoice.taxes))
		frappe.db.rollback()

		undecided = store_cart.build_cart(lines, None)["totals"]
		self.assertEqual(undecided["delivery_fee"], 0)
		self.assertLess(undecided["tax"], totals["tax"])

	# covers: AC-9, AC-12
	def test_a_line_left_out_adds_no_tax(self):
		self.two_points()
		self.item("Hammer", rate=1000)
		self.item("Saw", stock=0, rate=1000, tax=self.tax(18))
		text = text_of(self.quote(("Hammer", 1), ("Saw", 1), fulfil=DELIVERY)["html"])
		self.assertRegex(text, r"Subtotal \S+ 1,000 Delivery \S+ 5,000 Total \S+ 6,000")

	# covers: AC-12
	def test_the_fee_is_taxed_by_the_group_of_its_item(self):
		self.two_points()
		group = self.group("Taxed fees")
		frappe.db.set_value("Books Item Group", group, "tax", self.tax(18))
		frappe.db.set_value("Books Item", "Fee secret", "item_group", group)
		self.item("Hammer", rate=1000)
		totals = store_cart.build_cart([{"item": "Hammer", "qty": 1}], DELIVERY)["totals"]
		self.assertEqual((totals["tax"], totals["total"]), (900, 6900))

	# covers: AC-12
	def test_no_fee_is_counted_when_nothing_can_be_ordered(self):
		self.two_points()
		self.item("Hammer", stock=0)
		cart = store_cart.build_cart([{"item": "Hammer", "qty": 1}], DELIVERY)
		self.assertEqual((cart["totals"]["total"], cart["can_checkout"]), (0, False))
		self.assertNotIn("<dt>Delivery</dt>", self.quote(("Hammer", 1), fulfil=DELIVERY)["html"])


class IntegrationTestStoreCartOnALockedSite(SubscriptionTestMixin, StoreCartTestCase):
	# covers: AC-1, AC-18
	def test_a_locked_site_answers_that_the_store_is_closed(self):
		self.item("Hammer")
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.assertEqual(self.quote(("Hammer", 1)), {"state": "closed"})
			unlock_site()
			self.assertEqual(self.quote(("Hammer", 1))["state"], "open")


def text_of_notice(notice):
	return html_parser.unescape(notice)
