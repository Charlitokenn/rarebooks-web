"""What buyers see on the store's home, group, search and policy pages (spec 0041)."""

import re
import threading
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import quote

import frappe

from frappe_books.store import catalogue, pages
from frappe_books.store.settings import store_price, store_prices
from frappe_books.tests.store_site import SETTINGS, StoreSiteTestCase, fetch
from frappe_books.tests.subscription import login_sid, make_user, managed_site

ATTACK = "<script>alert(1)</script>"
STAFF_LINE = "You are viewing your online store"


def cards(html):
	"""Item names in the order the page shows them."""
	return re.findall(r'<a class="item" href="[^"]*">([^<]*)</a>', html)


def headings(html):
	return re.findall(r"<h2>([^<]*)</h2>", html.split("<footer")[0])


class IntegrationTestStorePages(StoreSiteTestCase):
	def html(self, path="/", sid=None, status=200):
		response = fetch(path, sid)
		self.assertEqual(response.status_code, status, path)
		self.assertEqual(response.mimetype, "text/html")
		text = response.get_data(as_text=True)
		# Frappe's Jinja prints an undefined value as its own tag instead of failing.
		self.assertNotIn("{{", text)
		return text

	def card(self, name, path="/"):
		return next(
			part.split("</li>")[0]
			for part in self.html(path).split('<li class="card')
			if f">{name}</a>" in part
		)

	# covers: AC-5, AC-7, AC-9, AC-10
	def test_home_lists_groups_by_name_with_sold_out_last_and_more_items_after(self):
		tools, bolts = self.group("Tools"), self.group("bolts")
		self.group("Empty group")
		self.item("Anvil", stock=0, item_group=tools)
		self.item("zip Saw", stock=3, item_group=tools)
		self.item("Chisel", item_group=tools)
		self.item("M8 Bolt", item_group=bolts)
		self.item("Loose Nail")
		html = self.html()
		self.assertEqual(headings(html), ["bolts", "Tools", "More items"])
		self.assertEqual(cards(html), ["M8 Bolt", "Chisel", "zip Saw", "Anvil", "Loose Nail"])
		self.assertEqual(html.count("Sold out"), 1)
		self.assertIn("Sold out", self.card("Anvil"))
		self.assertNotIn("See all", html)

	# covers: AC-5, AC-7
	def test_a_section_shows_eight_items_and_links_to_the_rest(self):
		tools = self.group("Tools")
		for n in range(9):
			self.item(f"Tool {n}", item_group=tools)
			self.item(f"Loose {n}")
		html = self.html()
		self.assertEqual(cards(html), [f"Tool {n}" for n in range(8)] + [f"Loose {n}" for n in range(8)])
		self.assertIn('href="/group/Tools"', html)
		self.assertIn('href="/group/_more"', html)
		self.assertEqual(len(cards(self.html("/group/Tools"))), 9)
		self.assertEqual(len(cards(self.html("/group/_more"))), 9)

	# covers: AC-5
	def test_an_empty_store_says_so(self):
		self.assertIn("No items yet.", self.html())

	# covers: AC-6, AC-7, AC-20
	def test_nothing_unpublished_or_internal_reaches_a_guest(self):
		self.item(
			"Shown", stock=8642, description="secret description", barcode="123456789012", item_code="CODE-9"
		)
		self.item("Draft", show_in_store=0)
		for name, values in {
			"Bought only": {"item_usage": "Purchases"},
			"Batched": {"has_batch": 1},
			"Serial": {"has_serial_number": 1},
		}.items():
			self.item(name).db_set(values)
		self.commit()
		self.drop_catalogue()
		with (
			patch("frappe.get_list", wraps=frappe.get_list) as lists,
			patch("frappe.get_doc", wraps=frappe.get_doc) as docs,
		):
			html = self.html()
		# `get_all` is `get_list` told to skip permissions.
		self.assertTrue(lists.called)
		self.assertTrue(all(call.kwargs.get("ignore_permissions") for call in lists.call_args_list))
		self.assertFalse([call for call in docs.call_args_list if str(call.args[:1]).startswith("('Books")])
		self.assertEqual(cards(html), ["Shown"])
		for hidden in (
			"secret description",
			"123456789012",
			"CODE-9",
			"8642",
			self.income,
			self.stock_account,
		):
			self.assertNotIn(hidden, html)
		self.assertEqual(
			set(catalogue.build_catalogue()[0]),
			{"name", "item_group", "unit", "store_image", "price", "sold_out"},
		)

	# covers: AC-7
	def test_a_card_links_its_item_and_shows_a_drawing_or_its_picture(self):
		self.item("Paint 50% a/b?")
		self.item("Pictured").db_set("store_image", "/files/red paint #1.png")
		self.item("Elsewhere").db_set("store_image", "javascript:alert(1)")
		self.commit()
		self.drop_catalogue()
		self.assertIn(f'href="/item/{quote("Paint 50% a/b?", safe="")}"', self.html())
		self.assertIn("<svg", self.card("Paint 50% a/b?"))
		self.assertIn(
			'<img src="/files/red%20paint%20%231.png" alt="Pictured" width="400" height="400">',
			self.card("Pictured"),
		)
		self.assertNotIn("<img", self.card("Elsewhere"))

	# covers: AC-7
	def test_only_the_first_row_of_pictures_loads_at_once(self):
		for n in range(6):
			self.item(f"Item {n}").db_set("store_image", f"/files/{n}.png")
		self.commit()
		self.drop_catalogue()
		self.assertEqual(self.html().count('loading="lazy"'), 2)

	# covers: AC-8
	def test_price_lines(self):
		self.assertEqual(pages.price_text(Decimal("12000.00"), "Unit", "TZS"), self.money("12,000"))
		self.assertEqual(pages.price_text(Decimal("12.50"), "Kg", "TZS"), self.money("12.50") + " / Kg")
		self.assertIsNone(pages.price_text(Decimal(0), "Kg", "TZS"))

		self.item("Free & Co", rate=0)
		url = f"https://wa.me/255712345678?text={quote('Hello, what is the price of Free & Co?', safe='')}"
		card = self.card("Free &amp; Co")
		self.assertIn(f'href="{url}"', card)
		self.assertIn("Ask for price", card)
		frappe.db.set_single_value(SETTINGS, "whatsapp_number", None)
		self.commit()
		card = self.card("Free &amp; Co")
		self.assertIn("Ask for price", card)
		self.assertNotIn("wa.me", card)

	def money(self, number):
		symbol = frappe.db.get_value("Currency", "TZS", "symbol") or "TZS"
		return f"{symbol} {number}"

	# covers: AC-8
	def test_many_prices_follow_the_one_price_rule_in_two_item_reads(self):
		names = [self.item(f"Priced {n}", rate=100 + n).name for n in range(3)]
		price_list = frappe.get_doc(
			{
				"doctype": "Books Price List",
				"name": "Store Page List",
				"is_enabled": 1,
				"is_sales": 1,
				"price_list_item": [{"item": names[0], "rate": 70}],
			}
		).insert()
		self.keep(price_list)
		self.addCleanup(
			frappe.db.set_single_value,
			"Books Accounting Settings",
			"enable_price_list",
			frappe.db.get_single_value("Books Accounting Settings", "enable_price_list"),
		)
		frappe.db.set_single_value("Books Accounting Settings", "enable_price_list", 1)
		frappe.db.set_single_value(SETTINGS, "price_list", price_list.name)
		prices = store_prices(names)
		self.assertEqual(prices, {names[0]: 70, names[1]: 101, names[2]: 102})
		self.assertEqual(prices, {name: store_price(name) for name in names})
		with patch("frappe.get_all", wraps=frappe.get_all) as read:
			store_prices(names)
		self.assertEqual(read.call_count, 2)
		self.assertEqual(store_prices([]), {})
		frappe.db.delete("Books Price List Item", {"parent": price_list.name})

	# covers: AC-9
	def test_sold_out_counts_every_location_and_only_tracked_items(self):
		item = self.item("Counted", stock=2)
		first_shelf = self.shelf
		del self.shelf
		self.move_stock(item.name, -2)
		self.assertNotEqual(first_shelf, self.shelf)
		self.item("Untracked")
		self.assertEqual(catalogue.available_quantities(["Counted", "Untracked"]), {"Counted": Decimal(0)})

		def sold_out():
			return {row["name"]: row["sold_out"] for row in catalogue.build_catalogue()}

		self.assertEqual(sold_out(), {"Counted": True, "Untracked": False})
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 0)
		self.assertEqual(sold_out(), {"Counted": False, "Untracked": False})

	# covers: AC-11
	def test_group_pages_turn_and_refuse_pages_that_do_not_exist(self):
		tools = self.group("Tools")
		for n in range(30):
			self.item(f"Tool {n:02}", item_group=tools)
		first, second = self.html("/group/Tools"), self.html("/group/Tools?page=2")
		self.assertEqual(cards(first) + cards(second), [f"Tool {n:02}" for n in range(30)])
		self.assertEqual(len(cards(first)), 24)
		self.assertIn('href="/group/Tools?page=2"', first)
		self.assertNotIn("Previous", first)
		self.assertIn('rel="prev" href="/group/Tools"', second)
		self.assertNotIn(">Next<", second)
		self.assertEqual(self.html("/group/Tools?page=1"), first)
		self.assertEqual(self.html("/group/Tools/"), first)
		for page in ("3", "0", "x", "%2B2", "-1", "", "1.0", "%D9%A2", "%201", "9" * 5000):
			with self.subTest(page[:10]):
				self.html(f"/group/Tools?page={page}", status=404)

	# covers: AC-11
	def test_group_names_survive_the_address(self):
		for name in ("a/b?c", "50% off", "x.png", "Vifaa vya é", "_more", "a+b & c"):
			with self.subTest(name):
				self.item(f"In {name}", item_group=self.group(name))
				self.assertEqual(
					cards(self.html(pages.group_path(name))), [frappe.utils.escape_html(f"In {name}")]
				)
		self.item("Ungrouped")
		self.assertEqual(cards(self.html("/group/_more")), ["Ungrouped"])
		self.assertEqual(cards(self.html("/group/%5Fmore")), ["In _more"])

	# covers: AC-11
	def test_missing_pages_are_the_stores_own_and_never_remembered(self):
		self.group("Empty")
		for path in (
			"/group/Empty",
			"/group/None",
			"/group",
			"/group/_more",
			"/group/a/b",
			"/search/x",
			"/policies/x",
		):
			with self.subTest(path):
				html = self.html(path, status=404)
				self.assertIn("Kilima Hardware", html)
				self.assertIn('content="noindex"', html)
		self.item("Now here", item_group="Empty")
		self.assertEqual(cards(self.html("/group/Empty")), ["Now here"])

	# covers: AC-10, AC-11
	def test_search(self):
		self.item("Hammer", stock=0)
		self.item("sledgeHAMMER")
		self.item("Nail")
		self.assertEqual(cards(self.html("/search?q=%20hammer%20")), ["sledgeHAMMER", "Hammer"])
		for path in ("/search", "/search?q=", "/search?q=h", "/search?q=%20%20h%20"):
			with self.subTest(path):
				html = self.html(path)
				self.assertIn("Type at least 2 letters to search.", html)
				self.assertEqual(cards(html), [])
		self.assertIn(f"No items match {'z' * 60}.", self.html(f"/search?q={'z' * 70}"))
		self.html("/search?q=zz&page=1")
		self.html("/search?q=zz&page=2", status=404)
		self.assertIn("No items match &lt;script&gt;", self.html(f"/search?q={quote(ATTACK)}"))
		for n in range(25):
			self.item(f"A&B {n:02}")
		self.assertIn('href="/search?q=a%26b&amp;page=2"', self.html("/search?q=a%26b"))
		self.assertEqual(cards(self.html("/search?q=a%26b&page=2")), ["A&amp;B 24"])

	# covers: AC-12, AC-13
	def test_the_footer_and_policies_show_only_what_is_set(self):
		self.save_store(
			phone="+255 712 345 678",
			email="shop@example.com",
			contact_address="Mkwepu Street\nDar es Salaam",
			instagram_url="https://instagram.com/kilima",
			delivery_policy="Two days.\nBy boda.",
			return_policy=None,
			privacy_policy="We keep it.",
		)
		html = self.html()
		for part in (
			'href="tel:+255712345678">+255 712 345 678<',
			'href="mailto:shop@example.com"',
			"Mkwepu Street\nDar es Salaam",
			'href="https://instagram.com/kilima" rel="noopener"',
			'href="/policies/delivery"',
			'href="/policies/privacy"',
		):
			self.assertIn(part, html)
		for part in ("TikTok", "Facebook", "/policies/returns"):
			self.assertNotIn(part, html)
		self.assertIn("Two days.\nBy boda.", self.html("/policies/delivery/"))
		self.assertIn("We keep it.", self.html("/policies/privacy"))
		self.html("/policies/returns", status=404)
		self.html("/policies", status=404)

	# covers: AC-15
	def test_only_people_who_use_books_see_the_staff_bar(self):
		make_user("books-store-user@example.com", "Books User")
		make_user("books-store-cashier@example.com", "Books Cashier")
		visitor = "books-store-visitor@example.com"
		if not frappe.db.exists("User", visitor):
			frappe.get_doc(
				{"doctype": "User", "email": visitor, "first_name": "Visitor", "user_type": "Website User"}
			).insert(ignore_permissions=True)
		self.commit()
		for user in ("books-store-user@example.com", "books-store-cashier@example.com", "Administrator"):
			with self.subTest(user):
				html = self.html(sid=login_sid(user))
				self.assertIn(STAFF_LINE, html)
				self.assertIn('href="/books"', html)
		self.assertNotIn(STAFF_LINE, self.html(sid=login_sid(visitor)))
		self.assertNotIn(STAFF_LINE, self.html())

	# covers: AC-16
	def test_store_pages_move_to_the_primary_address_with_their_names_intact(self):
		primary = "https://acme.rarebooks.cc"
		with managed_site(), patch("frappe_books.subscription.address.primary_host", return_value=primary):
			for path in (
				"/group/a%2Fb%3Fc?page=2",
				"/group/%5Fmore",
				"/search?q=a%26b",
				"/policies/privacy",
				"/",
			):
				with self.subTest(path):
					response = fetch(path, host=frappe.local.site)
					self.assertEqual(
						(response.status_code, response.headers["Location"]), (302, primary + path)
					)

	# covers: AC-17, AC-19, AC-21
	def test_a_page_is_plain_english_html_no_cache_may_share(self):
		self.item("Hammer")
		response = fetch("/", headers={"Accept-Language": "sw"})
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache")
		self.assertEqual(response.headers["Vary"], "Cookie")
		html = response.get_data(as_text=True)
		self.assertIn('<html lang="en">', html)
		self.assertIn("More items", html)
		for part in ("<script", "/assets/", "csrf", "posthog", "frappe."):
			self.assertNotIn(part, html.lower())

	# covers: AC-18
	def test_every_value_is_drawn_as_text_and_bad_ones_are_dropped(self):
		# Written straight to the database, since a save refuses or cleans most of these.
		group, item = f"G {ATTACK}", self.item("Attack").name
		self.made += [("Books Item", f"I {ATTACK}"), ("Books Item Group", group)]
		self.group("Attack")
		frappe.db.sql("update `tabBooks Item Group` set name=%s where name='Attack'", group)
		frappe.db.sql(
			"update `tabBooks Item` set name=%s, item_group=%s, unit='<b>kg</b>' where name=%s",
			(f"I {ATTACK}", group, item),
		)
		frappe.db.set_single_value(
			SETTINGS,
			{
				"store_name": f"S {ATTACK}",
				"store_tagline": ATTACK,
				"contact_address": ATTACK,
				"email": f'"{ATTACK}@example.com',
				"phone": ATTACK,
				"brand_color": "red;}body{display:none",
				"logo": '"><script>alert(1)</script>',
				"banner": "https://evil.example.com/a.png",
				"instagram_url": "javascript:alert(1)",
				"tiktok_url": 'https://tiktok.com/"><script>',
				"whatsapp_number": "255712345678&x=<script>",
				"delivery_policy": ATTACK,
			},
		)
		self.commit()
		self.drop_catalogue()
		paths = ("/", pages.group_path(group), f"/search?q={quote(ATTACK)}", "/policies/delivery")
		for path in paths:
			with self.subTest(path):
				html = self.html(path)
				self.assertNotIn("<script", html)
				self.assertNotIn("javascript:", html)
				self.assertNotIn("evil.example.com", html)
				self.assertNotIn("display:none", html)
				self.assertIn("--brand: #1f2937;", html)
				self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
		self.assertIn("/ &lt;b&gt;kg&lt;/b&gt;", self.html())
		self.assertEqual(pages._brand_color("#1f2937\n"), "#1f2937")
		frappe.db.set_single_value(SETTINGS, "store_enabled", 0)
		self.commit()
		self.assertNotIn("<script", self.html())

	# covers: AC-19
	def test_changes_to_what_is_listed_show_on_the_next_request(self):
		item = self.item("Fresh")
		self.assertEqual(cards(self.html()), ["Fresh"])
		item.rate = 777
		item.save()
		self.assertNotIn("777", self.html())
		self.commit()
		self.assertIn("777", self.html())

		self.item("Tracked", stock=1)
		self.assertNotIn("Sold out", self.html())
		self.move_stock("Tracked", -1)
		self.assertNotIn("Sold out", self.html())
		self.drop_catalogue()
		self.assertIn("Sold out", self.html())

		group = self.group("Old name")
		item.item_group = group
		item.save()
		self.commit()
		self.assertIn("Old name", self.html())
		frappe.rename_doc("Books Item Group", "Old name", "New name")
		self.made.append(("Books Item Group", "New name"))
		self.commit()
		self.assertIn("New name", self.html())
		frappe.rename_doc("Books Item", "Fresh", "Fresher")
		self.commit()
		self.assertIn("Fresher", cards(self.html()))
		frappe.delete_doc("Books Item", "Fresher")
		self.commit()
		self.assertEqual(cards(self.html()), ["Tracked"])

	# covers: AC-19
	def test_one_request_rebuilds_while_the_others_wait(self):
		self.item("Hammer")
		builds, started, release = [], threading.Event(), threading.Event()
		build = catalogue.build_catalogue

		def slow_build():
			builds.append(1)
			started.set()
			release.wait(5)
			return build()

		site, results = frappe.local.site, []

		def read():
			frappe.init(site)
			frappe.connect()
			try:
				results.append([row["name"] for row in catalogue.get_catalogue()])
			finally:
				frappe.destroy()

		with patch("frappe_books.store.catalogue.build_catalogue", slow_build):
			threads = [threading.Thread(target=read) for _ in range(3)]
			threads[0].start()
			self.assertTrue(started.wait(10))
			for thread in threads[1:]:
				thread.start()
			release.set()
			for thread in threads:
				thread.join(20)
		self.assertEqual(results, [["Hammer"]] * 3)
		self.assertEqual(len(builds), 1)

	# covers: AC-19
	def test_a_list_read_before_a_change_is_not_kept(self):
		self.item("Hammer")
		build = catalogue.build_catalogue

		def change_meanwhile():
			rows = build()
			catalogue._clear()
			return rows

		with patch("frappe_books.store.catalogue.build_catalogue", change_meanwhile):
			catalogue.get_catalogue()
		self.assertIsNone(catalogue._cached())
		catalogue.get_catalogue()
		self.assertEqual([row["price"] for row in catalogue._cached()], [Decimal(1000)])
