"""One item's page on the online store, and the description shops write for it (spec 0042)."""

import html as html_parser
import re
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlsplit

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.store.pages import item_limit, item_path
from frappe_books.tests.accounting import ensure_user, make_account, make_item
from frappe_books.tests.store_site import SETTINGS, StoreSiteTestCase, fetch, without_facts

ATTACK = "<script>alert(1)</script>"
ACCOUNTING = "Books Accounting Settings"
NOT_AVAILABLE = "This item is not available."
BUY_BOX = "data-buy-box"
MANAGER = "store-manager@example.com"
BOOKS_USER = "store-user@example.com"
CASHIER = "store-cashier@example.com"


def attribute(html, name):
	"""The value of the first `name="…"` in the page, as a browser reads it."""
	# A space first, so `max` is never read from `data-max`.
	found = re.search(rf'\s{name}="([^"]*)"', html)
	return html_parser.unescape(found[1]) if found else None


def link(html, label):
	"""The address of the first link holding `label`."""
	found = re.search(rf'<a [^>]*href="([^"]*)"[^>]*>(?:(?!</a>).)*{re.escape(label)}', html, re.S)
	return html_parser.unescape(found[1]) if found else None


def message(url):
	return parse_qs(urlsplit(url).query)["text"][0]


def main(html):
	return html.split("<main")[1].split("</main>")[0]


class IntegrationTestStoreItemPage(StoreSiteTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 1)
		self.commit()

	def page(self, name, **kwargs):
		return self.html(item_path(name), **kwargs)

	# covers: AC-1, AC-3, AC-4, AC-5, AC-6, AC-14
	def test_a_page_shows_the_item_and_its_neighbours(self):
		tools = self.group("Tools")
		self.item(
			"Hammer",
			stock=12,
			unit="Kg",
			rate=12000,
			item_group=tools,
			store_description="Steel head.\nWooden handle.",
		)
		for name in ("Saw", "Axe", "Drill", "Chisel", "Pliers"):
			self.item(name, item_group=tools)
		self.item("Elsewhere")
		html = self.page("Hammer")
		self.assertIn("<title>Hammer · Kilima Hardware</title>", html)
		self.assertEqual(re.findall(r"<h1[^>]*>([^<]*)</h1>", html), ["Hammer"])
		self.assertRegex(html, r'<p class="price">[^<]*12,000 / Kg</p>')
		self.assertIn(">In stock<", html)
		self.assertEqual(attribute(html, "max"), "20")
		self.assertEqual((attribute(html, "data-item"), attribute(html, "data-max")), ("Hammer", "20"))
		self.assertIn("Steel head.\nWooden handle.", html)
		self.assertIn("<h2>More from Tools</h2>", html)
		cards = re.findall(r'<a class="item" href="[^"]*">([^<]*)</a>', html)
		self.assertEqual(cards, ["Axe", "Chisel", "Drill", "Pliers"])

	# covers: AC-3
	def test_the_picture_loads_at_once_and_the_cards_below_wait(self):
		for name in ("Hammer", "Saw"):
			self.item(name).db_set("store_image", f"/files/{name}.png")
		self.commit()
		self.drop_catalogue()
		pictures = re.findall(r"<img [^>]*>", main(self.page("Hammer")))
		self.assertEqual(
			pictures,
			[
				'<img src="/files/Hammer.png" alt="Hammer" width="400" height="400" fetchpriority="high">',
				'<img src="/files/Saw.png" alt="Saw" width="400" height="400" loading="lazy">',
			],
		)

	# covers: AC-3
	def test_an_item_with_no_picture_shows_the_drawing(self):
		self.item("Hammer")
		picture = main(self.page("Hammer")).split('<div class="picture">')[1].split("</div>")[0]
		self.assertIn("<svg", picture)
		self.assertNotIn("<img", picture)

	# covers: AC-1
	def test_any_item_name_survives_its_address(self):
		for name in ("a/b", "100%", "x?y", "x.png", "Spec 2.pdf", "50%2F", "Msumari wa ñ"):
			with self.subTest(name):
				self.item(name)
				self.assertEqual(attribute(self.page(name), "data-item"), name)
		self.assertIn(">x.png</h1>", self.html("/item/x.png/"))
		head = fetch("/item/x.png", method="head")
		self.assertEqual((head.status_code, head.mimetype, head.get_data()), (200, "text/html", b""))

	# covers: AC-1, AC-2
	def test_what_the_store_does_not_list_is_not_available(self):
		self.item("Hammer")
		self.item("Unpublished", show_in_store=0)
		self.item("Bought").db_set("item_usage", "Purchases")
		self.item("Batched", stock=3).db_set("has_batch", 1)
		frappe.delete_doc("Books Item", self.item("Deleted").name, force=True)
		self.commit()
		self.drop_catalogue()
		names = ("Unpublished", "Bought", "Batched", "Deleted", "hammer", "Hammer ", "Never")
		for path in ("/item", "/item/", "/item//", "/item/Hammer/x", *map(item_path, names)):
			with self.subTest(path):
				html = self.html(path, status=404)
				self.assertIn(f"<h1>{NOT_AVAILABLE}</h1>", html)
				self.assertIn("<title>Not available · Kilima Hardware</title>", html)
				self.assertIn('<meta name="robots" content="noindex">', html)
				self.assertEqual(link(html, "Back to the store"), "/")
		self.assertNotIn(NOT_AVAILABLE, self.html("/group/None", status=404))

	# covers: AC-1, AC-2
	def test_an_empty_segment_or_bad_bytes_name_no_item(self):
		self.item("Hammer")
		for path in ("/item//Hammer", "/item/Hammer//", "/item/%FF"):
			with self.subTest(path):
				self.assertIn(NOT_AVAILABLE, self.html(path, status=404))

	# covers: AC-1, AC-15
	def test_what_an_app_adds_to_a_shared_link_changes_nothing(self):
		self.item("Hammer")
		html = self.html("/item/Hammer?fbclid=abc/1&page=9")
		self.assertEqual(attribute(html, "data-item"), "Hammer")
		for label in ("Ask about this item", "Order on WhatsApp"):
			self.assertTrue(message(link(html, label)).endswith("/item/Hammer"))

	# covers: AC-2
	def test_an_item_shows_as_soon_as_it_is_published(self):
		item = self.item("Hammer", show_in_store=0)
		self.page("Hammer", status=404)
		item.show_in_store = 1
		item.save()
		self.commit()
		self.page("Hammer")

	# covers: AC-5
	def test_the_limit_and_the_stock_line(self):
		tracked, plain = {"track_item": True}, {"track_item": False}
		for row, whole, inventory_on, expected in (
			(plain, None, True, (None, 20)),
			(tracked, None, False, (None, 20)),
			(tracked, -3, True, ("Sold out", 0)),
			(tracked, 0, True, ("Sold out", 0)),
			(tracked, 1, True, ("Only 1 left", 1)),
			(tracked, 5, True, ("Only 5 left", 5)),
			(tracked, 6, True, ("In stock", 20)),
		):
			with self.subTest(row=row, whole=whole, inventory_on=inventory_on):
				self.assertEqual(item_limit(row, whole, inventory_on), expected)

	# covers: AC-5
	def test_stock_is_read_live_and_a_part_of_a_unit_is_sold_out(self):
		self.item("Hammer", stock=8)
		self.assertIn(">In stock<", self.page("Hammer"))
		# The kept list still says it can be bought.
		self.move_stock("Hammer", -4.5)
		html = self.page("Hammer")
		self.assertIn(">Only 3 left<", html)
		self.assertEqual(attribute(html, "max"), "3")
		self.move_stock("Hammer", -3)
		html = self.page("Hammer")
		self.assertIn(">Sold out<", html)
		for part in (BUY_BOX, "Order on WhatsApp"):
			self.assertNotIn(part, html)
		self.assertIn("Ask about this item", html)

	# covers: AC-5
	def test_stock_that_arrives_can_be_bought_at_once(self):
		self.item("Hammer", stock=0)
		self.assertIn(">Sold out<", self.page("Hammer"))
		# The kept list still says it is sold out.
		self.move_stock("Hammer", 2)
		html = self.page("Hammer")
		self.assertIn(">Only 2 left<", html)
		self.assertNotIn(">Sold out<", html)
		self.assertEqual(attribute(html, "data-max"), "2")

	# covers: AC-5
	def test_an_item_whose_stock_is_not_counted_has_no_stock_line(self):
		self.item("Delivery")
		html = self.page("Delivery")
		self.assertNotIn('class="stock"', html)
		self.assertEqual(attribute(html, "data-max"), "20")

	# covers: AC-5
	def test_an_item_never_stocked_is_sold_out_until_inventory_is_off(self):
		self.item("Hammer", stock=0)
		self.assertIn(">Sold out<", self.page("Hammer"))
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 0)
		self.commit()
		with patch("frappe_books.store.pages.available_quantities") as read:
			html = self.page("Hammer")
		read.assert_not_called()
		self.assertNotIn('class="stock"', html)
		self.assertEqual(attribute(html, "max"), "20")

	# covers: AC-3, AC-5
	def test_nothing_internal_reaches_a_guest(self):
		item = self.item(
			"Hammer", stock=8642, description="secret description", barcode="123456789012", item_code="CODE-9"
		)
		html = self.page("Hammer")
		for secret in ("8642", "secret description", "123456789012", "CODE-9", self.shelf, self.income):
			self.assertNotIn(secret, html)
		self.assertNotIn(item.expense_account, html)

	# covers: AC-4
	def test_a_blank_description_leaves_no_section(self):
		self.item("Hammer", store_description=" \n ")
		self.assertNotIn('class="prose"', main(self.page("Hammer")))

	# covers: AC-8, AC-10, AC-12, AC-15
	def test_whatsapp_links_name_the_item_and_its_page(self):
		self.item("Nut & bolt 5/8")
		path = "/item/Nut%20%26%20bolt%205%2F8"
		page_url = f"https://shop.example.com{path}"
		with patch("frappe_books.store.settings.store_url", return_value="https://shop.example.com/"):
			html = self.page("Nut & bolt 5/8")
		ask, order = link(html, "Ask about this item"), link(html, "Order on WhatsApp")
		self.assertTrue(ask.startswith("https://wa.me/255712345678?text="))
		self.assertEqual(message(ask), f"Hello, I have a question about Nut & bolt 5/8: {page_url}")
		self.assertEqual(message(order), f"Hello, I would like to order Nut & bolt 5/8: {page_url}")
		self.assertEqual(html.count("Order on WhatsApp"), 2)
		self.assertRegex(html, r"<noscript><p><a [^>]*>.*Order on WhatsApp</a></p></noscript>")
		self.assertIn("<p data-order-link hidden>", html)

		with patch("frappe_books.store.settings.store_url", return_value=""):
			ask = link(self.page("Nut & bolt 5/8"), "Ask about this item")
		# With no address of its own, the store uses the one the buyer asked.
		self.assertRegex(message(ask), rf"bolt 5/8: http://localhost{path}$")

		frappe.db.set_single_value(SETTINGS, "whatsapp_number", None)
		self.commit()
		html = self.page("Nut & bolt 5/8")
		self.assertNotIn("wa.me", html)
		self.assertNotIn("Ask about this item", html)
		self.assertIn(BUY_BOX, html)

	# covers: AC-10
	def test_an_item_with_no_price_is_asked_for(self):
		self.item("Hammer", rate=0, stock=3)
		html = self.page("Hammer")
		self.assertEqual(message(link(html, "Ask for price")), "Hello, what is the price of Hammer?")
		self.assertIn(">Only 3 left<", html)
		for part in (BUY_BOX, "Order on WhatsApp"):
			self.assertNotIn(part, html)
		frappe.db.set_single_value(SETTINGS, "whatsapp_number", None)
		self.commit()
		self.assertIn('<p class="price">Ask for price</p>', self.page("Hammer"))

	# covers: AC-11, AC-14
	def test_the_back_link_leads_to_the_items_group(self):
		for name, group, url, heading in (
			("In a/b", "a/b", "/group/a%2Fb", "← a/b"),
			("In _more", "_more", "/group/%5Fmore", "← _more"),
			("Loose", None, "/group/_more", "← More items"),
		):
			with self.subTest(name):
				self.item(name, item_group=self.group(group) if group else None)
				html = self.page(name)
				self.assertEqual(link(html, heading), url)
				# The only item of its group has no neighbours to show.
				self.assertNotIn("<h2>More", main(html))
				self.html(url)
		self.item("Loose too")
		self.assertIn("<h2>More items</h2>", main(self.page("Loose")))

	# covers: AC-14
	def test_sold_out_neighbours_come_last(self):
		tools = self.group("Tools")
		self.item("Anvil", stock=0, item_group=tools)
		for name in ("Hammer", "Pliers", "Saw"):
			self.item(name, item_group=tools)
		cards = re.findall(r'<a class="item" href="[^"]*">([^<]*)</a>', self.page("Hammer"))
		self.assertEqual(cards, ["Pliers", "Saw", "Anvil"])

	# covers: AC-11, AC-14, AC-16
	def test_a_group_name_is_drawn_as_text(self):
		# Straight to the database, since a save refuses or cleans it.
		group = f'G "{ATTACK}'
		self.made.append(("Books Item Group", group))
		self.group("Attack Group")
		for name in ("Hammer", "Saw"):
			self.item(name, item_group="Attack Group")
		frappe.db.sql("update `tabBooks Item Group` set name=%s where name='Attack Group'", group)
		frappe.db.sql("update `tabBooks Item` set item_group=%s where item_group='Attack Group'", group)
		self.commit()
		self.drop_catalogue()
		html = self.page("Hammer")
		self.assertNotIn("<script", html)
		self.assertEqual(attribute(main(html), "href"), f"/group/{quote(group, safe='')}")
		self.assertEqual(html.count("&lt;script&gt;alert(1)&lt;/script&gt;"), 2)

	# covers: AC-16
	def test_every_value_is_drawn_as_text(self):
		# Straight to the database, since a save refuses or cleans these.
		name = f'I "{ATTACK}'
		self.made.append(("Books Item", name))
		self.item("Attack")
		frappe.db.sql(
			"update `tabBooks Item` set name=%s, store_description=%s where name='Attack'", (name, ATTACK)
		)
		self.commit()
		self.drop_catalogue()
		html = self.page(name)
		self.assertNotIn("<script", html)
		self.assertEqual((attribute(html, "data-item"), attribute(html, "data-name")), (name, name))
		self.assertIn(">&lt;script&gt;alert(1)&lt;/script&gt;</p>", html)

	# covers: AC-9, AC-16, AC-17, and spec 0043 AC-19
	def test_every_open_page_carries_the_one_script_and_a_place_for_the_count(self):
		self.item("Hammer")
		self.save_store(privacy_policy="We keep it.")
		paths = ("/", "/group/_more", "/search", "/policies/privacy", "/item/Hammer", "/item/None", "/cart")
		scripts = set()
		for path in paths:
			with self.subTest(path):
				response = fetch(path)
				self.assertEqual(response.headers["Cache-Control"], "private, no-cache")
				self.assertEqual(response.headers["Vary"], "Cookie")
				html = response.get_data(as_text=True)
				found = re.findall(r"<script.*?</script>", without_facts(html), re.S)
				self.assertEqual(len(found), 1)
				scripts.update(found)
				self.assertEqual(html.count("<span data-cart-count hidden></span>"), 1)
				self.assertIn("[hidden] { display: none !important; }", html)
		self.assertEqual(len(scripts), 1, "a page wrote a value of its own into the script")
		script = scripts.pop()
		for part in (" src=", "XMLHttpRequest", "sendBeacon", "posthog"):
			self.assertNotIn(part, script)
		self.assertEqual(
			re.findall(r"fetch\(\S*", script), ["fetch(`/api/method/frappe_books.store.${method}`,"]
		)


class IntegrationTestStoreDescription(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(MANAGER, "Books Manager")
		ensure_user(BOOKS_USER, "Books User")
		ensure_user(CASHIER, "Books Cashier")
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		self.income = make_account("Store Income", root_type="Income").name
		self.expense = make_account("Store Expense", root_type="Expense").name

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()

	def stored(self, name):
		return frappe.db.get_value("Books Item", name, "store_description")

	# covers: AC-4
	def test_only_managers_write_it(self):
		with self.set_user(MANAGER):
			item = make_item(self.income, self.expense, store_description="For buyers")
		self.assertEqual(self.stored(item.name), "For buyers")
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.update({"store_description": "Changed", "description": "For staff"})
			doc.save()
			read = frappe.get_doc("Books Item", item.name)
			read.apply_fieldlevel_read_permissions()
		self.assertEqual(self.stored(item.name), "For buyers")
		self.assertIsNone(read.get("store_description"))
		self.assertEqual(read.description, "For staff")

	# covers: AC-4
	def test_a_cashier_never_reads_it(self):
		item = make_item(self.income, self.expense, store_description="For buyers")
		with self.set_user(CASHIER):
			read = frappe.get_doc("Books Item", item.name)
			read.apply_fieldlevel_read_permissions()
		self.assertIsNone(read.get("store_description"))

	# covers: AC-4
	def test_it_is_at_most_2000_characters(self):
		with self.set_user(MANAGER):
			item = make_item(self.income, self.expense, store_description="x" * 2000)
			item.store_description = "x" * 2001
			with self.assertRaisesRegex(
				frappe.ValidationError, "Store description can't be longer than 2000 characters."
			):
				item.save()

	# covers: AC-4
	def test_a_tag_is_refused_so_buyers_read_what_was_typed(self):
		# Frappe's cleaner would drop the unknown tag and turn every & into &amp; without a word.
		with self.set_user(MANAGER):
			item = make_item(self.income, self.expense)
			for text in ("A & B <new> edition", "Pack of 3 <br> & more", ATTACK):
				with self.subTest(text):
					item.store_description = text
					with self.assertRaisesRegex(
						frappe.ValidationError, "Store description can't contain HTML tags."
					):
						item.save()
				item.reload()
			for text in ("A & B edition", "Fits < 10 mm and > 5 mm", "<3 years & up"):
				with self.subTest(text):
					item.store_description = text
					item.save()
					self.assertEqual(self.stored(item.name), text)

	# covers: AC-4
	def test_an_older_text_with_a_tag_never_stops_a_books_user(self):
		item = make_item(self.income, self.expense)
		item.db_set("store_description", "Pack of 3 <br> more")
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.description = "For staff"
			doc.save()
		self.assertEqual(self.stored(item.name), "Pack of 3 <br> more")

	# covers: AC-4
	def test_an_older_long_text_never_stops_a_books_user(self):
		item = make_item(self.income, self.expense)
		item.db_set("store_description", "x" * 2001)
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.description = "For staff"
			doc.save()
		self.assertEqual(len(self.stored(item.name)), 2001)
