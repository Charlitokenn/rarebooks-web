"""TikTok and Meta pixels on the store: the settings, which pages may load one, and what each network is told
(spec 0046). What the script does with them is in `frontend/tests/ui/online-store-ads.spec.ts`."""

import json
import re
from decimal import Decimal
from hashlib import sha256
from html import unescape
from unittest.mock import patch
from urllib.parse import quote

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_to_date, now_datetime

from frappe_books.store import ads
from frappe_books.store.settings import public_settings
from frappe_books.tests.accounting import ensure_user
from frappe_books.tests.store_site import SETTINGS, fetch, without_facts
from frappe_books.tests.subscription import login_sid, make_user
from frappe_books.tests.test_store_checkout import ORDER, PLACE, PRIVATE, REVIEW, StoreCheckoutTestCase
from frappe_books.tests.test_store_settings import BOOKS_USER, CASHIER, MANAGER, ready_settings

TIKTOK = "CABCDEFGHIJ123456789"
META = "123456789012345"
BOTH = {"tiktok_pixel_id": TIKTOK, "meta_pixel_id": META}
TIKTOK_CODE = f"""<!-- TikTok Pixel Code Start --><script>!function (w, d, t) {{ttq.load=function(e,n){{}};
ttq.load('{TIKTOK}'); ttq.page();}}(window, document, 'ttq');</script>"""
META_CODE = f"""<script>fbq('init', '{META}'); fbq('track', 'PageView');</script><noscript>
<img src="https://www.facebook.com/tr?id={META}&ev=PageView&noscript=1"/></noscript>"""
# Its quotes would end an attribute that was not escaped.
CUSTOM = 'Custom "A" & B'
NOT_FOUND = "We couldn't find a pixel ID in"


def set_currency(currency):
	frappe.db.set_single_value("System Settings", "currency", currency)
	frappe.clear_document_cache("System Settings", "System Settings")


class UnitTestReadId(UnitTestCase):
	# covers: AC-2
	def test_an_id_is_read_from_what_was_pasted(self):
		for network, pasted, wanted in (
			("tiktok", f" {TIKTOK}\n", TIKTOK),
			("tiktok", TIKTOK_CODE, TIKTOK),
			("tiktok", f'ttq . load ( "{TIKTOK}" )', TIKTOK),
			("tiktok", None, ""),
			("tiktok", "  ", ""),
			("meta", META, META),
			("meta", META_CODE, META),
			("meta", f'fbq("init","{META}")', META),
			("meta", f"https://www.facebook.com/tr?id={META}&ev=PageView", META),
		):
			with self.subTest(network, pasted=pasted):
				self.assertEqual(ads.read_id(network, pasted), wanted)

	# covers: AC-2
	def test_anything_else_is_refused(self):
		other = "999999999999999"
		for network, pasted in (
			("tiktok", META),
			("tiktok", META_CODE),
			("tiktok", "SHORT1"),
			("tiktok", "<script>"),
			("tiktok", f"{TIKTOK}\n{TIKTOK}"),
			("tiktok", TIKTOK_CODE + TIKTOK_CODE.replace("CABC", "CXYZ")),
			("meta", TIKTOK),
			("meta", META_CODE + f"fbq('init', '{other}')"),
			("meta", "fbq('init', 'YOUR_PIXEL_ID')"),
			("meta", "١٢٣٤٥٦٧٨٩٠١٢"),
			("meta", "1" * 21),
		):
			with self.subTest(network, pasted=pasted):
				self.assertIsNone(ads.read_id(network, pasted))


class IntegrationTestAdSettings(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for user, role in (
			(MANAGER, "Books Manager"),
			(BOOKS_USER, "Books User"),
			(CASHIER, "Books Cashier"),
		):
			ensure_user(user, role)
		frappe.db.commit()

	def tearDown(self):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		frappe.clear_document_cache("System Settings", "System Settings")
		super().tearDown()

	def warned(self, currency, **values):
		set_currency(currency)
		frappe.clear_messages()
		ready_settings(**values).save()
		return [
			message["message"] for message in frappe.get_message_log() if "ad reports" in message["message"]
		]

	# covers: AC-1, AC-2, AC-17
	def test_a_manager_pastes_code_and_only_the_id_is_kept(self):
		with self.set_user(MANAGER):
			ready_settings(tiktok_pixel_id=TIKTOK_CODE, meta_pixel_id=META_CODE, usd_rate="2600").save()
		stored = frappe.db.get_singles_dict(SETTINGS)
		self.assertEqual((stored.tiktok_pixel_id, stored.meta_pixel_id), (TIKTOK, META))
		self.assertEqual(ads.checked_ids(public_settings()), {"tiktok": TIKTOK, "meta": META})
		self.assertNotIn("usd_rate", public_settings())

		ready_settings(meta_pixel_id=META).save()
		self.assertEqual(ads.checked_ids(public_settings()), {"meta": META})

	# covers: AC-2, AC-3
	def test_a_value_that_can_not_be_used_is_refused_at_its_field(self):
		for values, message in (
			({"tiktok_pixel_id": META}, f"{NOT_FOUND} TikTok Pixel ID"),
			({"meta_pixel_id": "my pixel"}, f"{NOT_FOUND} Meta Pixel ID"),
			({"usd_rate": -1}, "Rate for 1 US Dollar can't be below 0."),
		):
			with self.subTest(values):
				with self.assertRaisesRegex(frappe.ValidationError, re.escape(message)):
					ready_settings(**values).save()

	# covers: AC-1
	def test_only_managers_read_or_save_the_settings(self):
		ready_settings(**BOTH, usd_rate=2600).save()
		for user in (BOOKS_USER, CASHIER):
			with self.subTest(user), self.set_user(user):
				settings = frappe.get_single(SETTINGS)
				self.assertFalse(settings.has_permission("read"))
				settings.tiktok_pixel_id = None
				self.assertRaises(frappe.PermissionError, settings.save)

	# covers: AC-3, AC-9
	def test_a_missing_rate_warns_only_for_a_network_that_needs_it(self):
		meta, both = "Meta (Facebook and Instagram)", "TikTok and Meta (Facebook and Instagram)"
		for currency, values, networks in (
			("TZS", BOTH, both),
			("TZS", {"tiktok_pixel_id": TIKTOK}, "TikTok"),
			("KES", BOTH, meta),
			("TZS", {**BOTH, "usd_rate": 2600}, None),
			("INR", BOTH, None),
			("USD", BOTH, None),
			("TZS", {}, None),
		):
			with self.subTest(currency, values=values):
				said = self.warned(currency, **values)
				wanted = f"{networks} may not take {currency}. Fill in Rate for 1 US Dollar so your ad reports show amounts."
				self.assertEqual(said, [wanted] if networks else [])

	# covers: AC-17
	def test_a_bad_id_written_to_the_database_is_left_out(self):
		ready_settings(**BOTH).save()
		for bad in ('"><script>alert(1)</script>', TIKTOK + "\n", META):
			frappe.db.set_single_value(SETTINGS, "tiktok_pixel_id", bad)
			self.assertEqual(ads.checked_ids(public_settings()), {"meta": META})


class IntegrationTestAdEvents(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_document_cache("System Settings", "System Settings")
		super().tearDown()

	def store(self, rate=0, **ids):
		frappe.db.set_single_value(
			SETTINGS,
			{"tiktok_pixel_id": None, "meta_pixel_id": None, **(ids or BOTH), "usd_rate": rate},
		)

	# covers: AC-8, AC-9
	def test_a_currency_no_network_lists_goes_out_in_dollars(self):
		self.store(rate=2600)
		events = ads.cart_events(
			[("Saw", 2, Decimal(22000)), ("Nail", 1, Decimal(100))], Decimal(57938), "TZS"
		)
		self.assertEqual(
			events["tiktok"],
			{
				"contents": [
					{
						"content_id": "Saw",
						"content_name": "Saw",
						"content_type": "product",
						"quantity": 2,
						"price": 8.4615,
					},
					{
						"content_id": "Nail",
						"content_name": "Nail",
						"content_type": "product",
						"quantity": 1,
						"price": 0.0385,
					},
				],
				"value": 22.28,
				"currency": "USD",
			},
		)
		self.assertEqual(
			events["meta"],
			{
				"contents": [
					{"id": "Saw", "quantity": 2, "item_price": 8.4615},
					{"id": "Nail", "quantity": 1, "item_price": 0.0385},
				],
				"content_ids": ["Saw", "Nail"],
				"content_type": "product",
				"num_items": 3,
				"value": 22.28,
				"currency": "USD",
			},
		)

	# covers: AC-9
	def test_each_network_is_decided_on_its_own(self):
		for currency, rate, tiktok, meta in (
			("KES", 130, (260.0, "KES"), (2.0, "USD")),
			("KES", 0, (260.0, "KES"), (None, None)),
			("INR", 0, (260.0, "INR"), (260.0, "INR")),
			("USD", 2600, (260.0, "USD"), (260.0, "USD")),
			("TZS", 0, (None, None), (None, None)),
			("TZS", -5, (None, None), (None, None)),
		):
			with self.subTest(currency, rate=rate):
				self.store(rate=rate)
				events = ads.item_events("Saw", Decimal(260), currency)
				found = [
					(events[key].get("value"), events[key].get("currency")) for key in ("tiktok", "meta")
				]
				self.assertEqual(found, [tiktok, meta])
				self.assertEqual("price" in events["tiktok"]["contents"][0], tiktok[0] is not None)
				self.assertEqual("item_price" in events["meta"]["contents"][0], meta[0] is not None)

	# covers: AC-9
	def test_amounts_round_half_up_at_the_last_step(self):
		self.store()
		event = ads.item_events("Saw", Decimal("1.005"), "USD")["tiktok"]
		self.assertEqual((event["value"], event["contents"][0]["price"]), (1.01, 1.005))
		self.store(rate=8)
		# 0.12345 dollars.
		event = ads.item_events("Saw", Decimal("0.9876"), "TZS")["tiktok"]
		self.assertEqual((event["value"], event["contents"][0]["price"]), (0.12, 0.1235))

	# covers: AC-8
	def test_an_item_with_no_price_has_no_amount(self):
		self.store(rate=2600)
		events = ads.item_events("Custom", Decimal(0), "TZS")
		self.assertEqual(
			events["meta"],
			{
				"contents": [{"id": "Custom", "quantity": 1}],
				"content_ids": ["Custom"],
				"content_type": "product",
			},
		)
		self.assertNotIn("value", events["tiktok"])

	# covers: AC-8
	def test_nothing_to_order_or_no_network_sends_nothing(self):
		self.store(rate=2600)
		self.assertIsNone(ads.cart_events([], Decimal(0), "TZS"))
		self.store(tiktok_pixel_id="bad")
		self.assertIsNone(ads.cart_events([("Saw", 1, Decimal(5))], Decimal(5), "TZS"))


class IntegrationTestAdPages(StoreCheckoutTestCase):
	def setUp(self):
		super().setUp()
		self.item("Hammer", rate=22000)
		self.item(CUSTOM, rate=0)

	def pixels(self, **values):
		return self.save_store(**{**BOTH, "usd_rate": 2600, **values})

	def page(self, path, sid=None):
		return fetch(path, sid).get_data(as_text=True)

	def kind(self, html):
		found = re.findall(
			r'<div hidden data-ads="(\w+)" data-ads-tiktok="(\w+)" data-ads-meta="(\w+)"', html
		)
		self.assertLessEqual(len(found), 1)
		return found[0] if found else None

	# covers: AC-4, AC-18
	def test_only_the_listed_pages_carry_a_pixel(self):
		self.pixels()
		order = self.place(("Hammer", 1))["url"]
		for path, kind in (
			("/", "shop"),
			("/group/_more", "shop"),
			("/item/Hammer", "shop"),
			("/cart", "shop"),
			("/checkout", "checkout"),
			("/search?q=hammer", None),
			("/policies/privacy", None),
			("/item/None", None),
			("/group/None", None),
			(order, None),
		):
			with self.subTest(path):
				html = self.page(path)
				self.assertEqual(self.kind(html), (kind, TIKTOK, META) if kind else None)
				scripts = re.findall(r"<script.*?</script>", without_facts(html), re.S)
				self.assertEqual(len(scripts), 1)
				self.assertNotIn("<script src", html)
				self.assertNotIn(TIKTOK, scripts[0])
				self.assertEqual("function setUpAds" in scripts[0], bool(kind) or "privacy" in path)

	# covers: AC-4, AC-13, AC-14, AC-18
	def test_with_no_id_nothing_about_ads_is_there(self):
		self.save_store(privacy_policy=None)
		for path in ("/", "/item/Hammer", "/cart", "/checkout"):
			html = self.page(path)
			for part in (
				"data-ads",
				"tiktok.com/i18n",
				"connect.facebook.net",
				"ad pixels",
				"/policies/privacy",
			):
				self.assertNotIn(part, html, path)
		self.assertEqual(fetch("/policies/privacy").status_code, 404)
		self.assertIsNone(self.quote(("Hammer", 1))["ads"])
		self.assertIsNone(self.place(("Hammer", 1))["ads"])

	# covers: AC-4
	def test_a_closed_store_carries_nothing(self):
		self.pixels()
		frappe.db.set_single_value(SETTINGS, "store_enabled", 0)
		self.commit()
		html = self.page("/")
		self.assertIn("This store is closed right now.", html)
		self.assertNotIn("ads", html)

	# covers: AC-4, AC-13
	def test_staff_get_the_notice_and_no_pixel(self):
		self.pixels()
		sid = login_sid(make_user(MANAGER, "Books Manager"))
		for path in ("/", "/item/Hammer", "/cart", "/checkout"):
			html = self.page(path, sid)
			self.assertIn("This store uses ad pixels.", html)
			self.assertNotIn("data-ads", html, path)
		self.assertIn("data-ad-notice", self.page("/policies/privacy", sid))

	# covers: AC-4
	def test_search_never_tells_the_next_page_what_was_typed(self):
		for path, policy in (("/search?q=hammer", "origin"), ("/search?q=x&page=9", "origin"), ("/", None)):
			self.assertEqual(fetch(path).headers.get("Referrer-Policy"), policy, path)

	# covers: AC-13, AC-14, AC-15
	def test_the_notice_names_the_networks_that_are_set(self):
		tiktok, meta = {"meta_pixel_id": None}, {"tiktok_pixel_id": None}
		for values, names in (
			({}, "TikTok and Meta (Facebook and Instagram)"),
			(tiktok, "TikTok"),
			(meta, "Meta (Facebook and Instagram)"),
		):
			with self.subTest(names):
				self.pixels(privacy_policy=None, **values)
				html = self.page("/policies/privacy")
				self.assertIn(f"This store uses ad pixels from {names}. They record", html)
				self.assertIn("the buttons and links you press", html)
				self.assertNotIn('<p class="prose"></p>', html)
				self.assertRegex(html, r"<button[^>]*data-ad-switch hidden></button>")
				self.assertRegex(self.page("/checkout"), r'order\. <a [^>]*href="/policies/privacy"')
		self.pixels(privacy_policy="We keep it.")
		self.assertIn('<p class="prose">We keep it.</p>', self.page("/policies/privacy"))
		self.assertNotIn("data-ad-notice", self.page("/policies/returns"))

	# covers: AC-7, AC-8, AC-17
	def test_an_item_page_carries_its_event_as_escaped_data(self):
		self.pixels()
		for item, value in (("Hammer", 8.46), (CUSTOM, None)):
			html = self.page("/item/" + quote(item))
			events = json.loads(unescape(re.search(r'data-ads-item="([^"]*)"', html)[1]))
			self.assertEqual(events["meta"]["content_ids"], [item])
			self.assertEqual((events["tiktok"].get("value"), events["meta"].get("value")), (value, value))
			self.assertNotIn(f'"{CUSTOM}', html)

	# covers: AC-7, AC-8
	def test_the_quote_has_only_what_can_be_ordered(self):
		self.pixels()
		events = self.quote(("Hammer", 2), (CUSTOM, 1))["ads"]
		self.assertEqual(events["meta"]["content_ids"], ["Hammer"])
		self.assertEqual((events["meta"]["num_items"], events["meta"]["value"]), (2, 16.92))
		self.assertIsNone(self.quote((CUSTOM, 1))["ads"])


class IntegrationTestAdPurchase(StoreCheckoutTestCase):
	def setUp(self):
		super().setUp()
		self.save_store(**BOTH, usd_rate=2600)
		self.item("Hammer", rate=22000, tax=self.tax(18))
		self.commit()

	# covers: AC-8, AC-10
	def test_a_placed_order_says_what_was_ordered_and_not_who_by(self):
		body = self.body(("Hammer", 2))
		answer = self.send(PLACE, body)
		order = self.order(answer)
		purchase = answer["ads"]
		self.assertEqual(set(purchase), {"id", "events"})
		self.assertEqual(purchase["id"], sha256(f"ads:{order.token}".encode()).hexdigest()[:32])
		event = purchase["events"]["meta"]
		self.assertEqual((event["num_items"], event["currency"]), (2, "USD"))
		self.assertEqual(event["value"], round(float(order.grand_total) / 2600, 2))
		sent = json.dumps(purchase)
		for private in (*PRIVATE, order.name, order.token, order.request_key):
			self.assertNotIn(private, sent)

		# The answer was lost: the same key gives the same purchase, now and at the next look at the checkout.
		again = self.send(PLACE, body)
		self.assertEqual((again["existing"], again["ads"]), (True, purchase))
		looked = self.send(REVIEW, {"lines": body["lines"], "request_key": body["request_key"]})
		self.assertEqual((looked["state"], looked["ads"]), ("exists", purchase))

	# covers: AC-10
	def test_an_old_or_cancelled_order_sends_nothing(self):
		number = self.place(("Hammer", 1))["number"]
		self.assertTrue(ads.purchase(number))
		for values in ({"status": "Cancelled"}, {"date": add_to_date(now_datetime(), hours=-25)}):
			frappe.db.set_value(ORDER, number, values)
			self.assertIsNone(ads.purchase(number))
			frappe.db.rollback()

	# covers: AC-16
	def test_an_error_about_ads_never_undoes_an_order(self):
		before = self.orders()
		body = self.body(("Hammer", 1))
		with patch.object(ads, "purchase", side_effect=ValueError(f"about {PRIVATE[0]}")):
			answer = self.send(PLACE, body)
			looked = self.send(REVIEW, {"lines": body["lines"], "request_key": body["request_key"]})
		self.assertEqual((answer["state"], answer["ads"]), ("placed", None))
		self.assertEqual((looked["state"], looked["ads"]), ("exists", None))
		self.assertEqual(self.orders(), before + 1)
		logs = self.logged()
		self.assertEqual(logs.count('"method": "Books store ads"'), 2)
		for private in (*PRIVATE, body["request_key"], self.order(answer).token):
			self.assertNotIn(private, logs)

	# covers: AC-16
	def test_an_error_about_ads_leaves_the_cart_and_the_pages(self):
		with patch.object(ads, "_events", side_effect=ValueError):
			answer = self.quote(("Hammer", 1))
			self.assertEqual((answer["can_checkout"], answer["ads"]), (True, None))
			html = fetch("/item/Hammer").get_data(as_text=True)
		self.assertIn("data-buy-box", html)
		self.assertNotIn("data-ads-item", html)
