"""Delivery fee, store price, contact, policies and the store address (spec 0040 AC-12, AC-14, AC-16,
AC-18, AC-19)."""

from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.store.settings import public_settings, store_price
from frappe_books.tests.accounting import make_account, make_item, unique_name
from frappe_books.tests.test_store_settings import ready_settings, store_settings

DOCTYPE = "Books Store Settings"
SETTINGS = "frappe_books.store.settings"


def set_price_lists(on):
	frappe.db.set_single_value("Books Accounting Settings", "enable_price_list", 1 if on else 0)


class IntegrationTestStoreDeliveryAndPrice(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.income = make_account("Store Income", root_type="Income").name
		self.expense = make_account("Store Expense", root_type="Expense").name

	def tearDown(self):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		super().tearDown()

	def item(self, **values):
		return make_item(self.income, self.expense, **values)

	def fee_item(self, **values):
		return self.item(item_type="Service", item_usage="Sales", **values).name

	def price_list(self, rows, **values):
		return (
			frappe.get_doc(
				{
					"doctype": "Books Price List",
					"name": unique_name("Store Prices"),
					"is_enabled": 1,
					"is_sales": 1,
					"price_list_item": rows,
					**values,
				}
			)
			.insert()
			.name
		)

	# covers: AC-12
	def test_a_delivery_fee_is_billed_as_a_sold_service_item_without_stock(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Pick the item the Delivery Fee is billed as"):
			store_settings(offer_delivery=1, delivery_fee=5000).save()

		for refused in (
			self.item(item_type="Product", item_usage="Sales").name,
			self.item(item_type="Service", item_usage="Purchases").name,
		):
			with self.assertRaisesRegex(frappe.ValidationError, "must be a service item that is sold"):
				store_settings(offer_delivery=1, delivery_fee=5000, delivery_fee_item=refused).save()

		# The item form refuses this too, so only an older or imported item can reach the check.
		tracked = self.fee_item()
		frappe.db.set_value("Books Item", tracked, "track_item", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "must not track stock"):
			store_settings(offer_delivery=1, delivery_fee=5000, delivery_fee_item=tracked).save()

		fee_item = self.fee_item()
		store_settings(offer_delivery=1, delivery_fee=5000, delivery_fee_item=fee_item).save()
		self.assertEqual(public_settings()["delivery_fee"], Decimal(5000))

	# covers: AC-12
	def test_free_delivery_needs_no_fee_item_and_a_fee_is_never_below_zero(self):
		store_settings(offer_delivery=1, delivery_fee=0).save()
		self.assertEqual(public_settings()["delivery_fee"], Decimal(0))
		self.assertFalse(public_settings()["delivery_fee"])

		with self.assertRaisesRegex(frappe.ValidationError, "Delivery Fee"):
			store_settings(offer_delivery=1, delivery_fee=-1).save()

	# covers: AC-12
	def test_a_fee_kept_while_delivery_is_off_needs_no_item(self):
		store_settings(offer_delivery=0, delivery_fee=5000).save()
		self.assertFalse(public_settings()["offer_delivery"])

	# covers: AC-12
	def test_a_fee_item_that_stops_selling_is_caught_at_the_next_save_store_off_or_on(self):
		fee_item = self.fee_item()
		store_settings(offer_delivery=1, delivery_fee=2000, delivery_fee_item=fee_item).save()
		frappe.db.set_value("Books Item", fee_item, "item_usage", "Purchases")

		for enabled in (0, 1):
			with (
				self.subTest(enabled=enabled),
				self.assertRaisesRegex(frappe.ValidationError, "must be a service item that is sold"),
			):
				settings = (
					ready_settings(offer_delivery=1, delivery_fee=2000, delivery_fee_item=fee_item)
					if enabled
					else frappe.get_single(DOCTYPE)
				)
				settings.save()

	# covers: AC-16
	def test_the_store_price_comes_from_the_list_row_for_the_stock_unit(self):
		set_price_lists(True)
		box = frappe.get_doc({"doctype": "Books Uom", "name": unique_name("Box")}).insert().name
		listed = self.item(rate=100)
		unlisted = self.item(rate=40)
		price_list = self.price_list(
			[
				{"item": listed.name, "unit": box, "rate": 900},
				{"item": listed.name, "unit": "Unit", "rate": 80},
			]
		)
		store_settings(price_list=price_list).save()

		self.assertEqual(store_price(listed.name), Decimal(80))
		self.assertIsInstance(store_price(listed.name), Decimal)
		self.assertEqual(store_price(unlisted.name), Decimal(40))

		frappe.set_user("Guest")
		self.assertEqual(store_price(listed.name), Decimal(80))

	# covers: AC-16
	def test_an_item_listed_only_in_another_unit_keeps_its_rate_and_a_row_with_no_unit_sets_it(self):
		set_price_lists(True)
		box = frappe.get_doc({"doctype": "Books Uom", "name": unique_name("Box")}).insert().name
		boxed, any_unit = self.item(rate=100), self.item(rate=100)
		price_list = self.price_list(
			[{"item": boxed.name, "unit": box, "rate": 900}, {"item": any_unit.name, "rate": 70}]
		)
		store_settings(price_list=price_list).save()
		self.assertEqual(store_price(boxed.name), Decimal(100))
		self.assertEqual(store_price(any_unit.name), Decimal(70))

	# covers: AC-16
	def test_the_item_rate_counts_while_price_lists_are_off_or_the_list_is_no_longer_usable(self):
		set_price_lists(True)
		item = self.item(rate=100)
		price_list = self.price_list([{"item": item.name, "unit": "Unit", "rate": 80}])
		store_settings(price_list=price_list).save()

		set_price_lists(False)
		self.assertEqual(store_price(item.name), Decimal(100))

		set_price_lists(True)
		frappe.db.set_value("Books Price List", price_list, "is_sales", 0)
		self.assertEqual(store_price(item.name), Decimal(100))

		frappe.db.set_value("Books Price List", price_list, {"is_sales": 1, "is_enabled": 0})
		self.assertEqual(store_price(item.name), Decimal(100))

	# covers: AC-16
	def test_a_list_must_be_enabled_and_for_sales_when_picked_and_only_warns_once_disabled(self):
		set_price_lists(True)
		disabled = self.price_list([], is_enabled=0)
		with self.assertRaisesRegex(frappe.ValidationError, "is disabled"):
			store_settings(price_list=disabled).save()

		purchases = self.price_list([], is_sales=0, is_purchase=1)
		with self.assertRaisesRegex(frappe.ValidationError, "is not for Sales"):
			store_settings(price_list=purchases).save()

		price_list = self.price_list([])
		store_settings(price_list=price_list).save()
		frappe.db.set_value("Books Price List", price_list, "is_enabled", 0)
		frappe.clear_messages()
		frappe.get_single(DOCTYPE).save()

		messages = [frappe.parse_json(message) for message in frappe.message_log]
		self.assertIn(
			f"Price list {price_list} is disabled, so the store shows item rates.",
			[message.get("message") for message in messages],
		)
		self.assertEqual(messages[-1].get("indicator"), "orange")
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "price_list"), price_list)


class IntegrationTestStoreContact(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	# covers: AC-14
	def test_a_whatsapp_number_is_stored_as_digits_with_its_country_code(self):
		settings = ready_settings(whatsapp_number="+255 (712) 345-678")
		settings.save()
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "whatsapp_number"), "255712345678")

		for refused in ("0712 345 678", "2557123", "2557123456789012", "25571234567x"):
			with self.subTest(refused):
				with self.assertRaisesRegex(frappe.ValidationError, "with its country code"):
					ready_settings(whatsapp_number=refused).save()

	# covers: AC-14
	def test_a_whatsapp_number_has_8_to_15_digits(self):
		for number in ("25571234", "255712345678901"):
			with self.subTest(number):
				self.assertEqual(store_settings(whatsapp_number=number).save().whatsapp_number, number)

	# covers: AC-14
	def test_the_email_is_one_valid_address(self):
		store_settings(email=" shop@example.com ").save()
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "email"), "shop@example.com")
		for refused in ("not an email", "a@example.com, b@example.com", "Jo <jo@example.com>"):
			with self.subTest(refused):
				with self.assertRaises(frappe.ValidationError):
					store_settings(email=refused).save()

	# covers: AC-14
	def test_social_links_point_at_their_own_site_over_https(self):
		store_settings(
			instagram_url="http://WWW.Instagram.com/KilimaShop",
			tiktok_url="tiktok.com/@kilima",
			facebook_url="https://facebook.com/kilima?ref=bio",
		).save()
		stored = frappe.db.get_singles_dict(DOCTYPE)
		self.assertEqual(stored.instagram_url, "https://www.instagram.com/KilimaShop")
		self.assertEqual(stored.tiktok_url, "https://tiktok.com/@kilima")
		self.assertEqual(stored.facebook_url, "https://facebook.com/kilima?ref=bio")

		for refused in (
			"https://instagram.com",
			"https://instagram.com/",
			"https://evil.com/instagram.com/x",
			"https://instagram.com.evil.com/x",
			"https://instagram.com@evil.com/x",
			"https://instagram.com:8080/x",
			"https://m.instagram.com/x",
			"ftp://instagram.com/x",
			"javascript:alert(1)",
		):
			with self.subTest(refused):
				with self.assertRaisesRegex(frappe.ValidationError, "must be a link to your page on"):
					store_settings(instagram_url=refused).save()

	# covers: AC-14
	def test_each_social_link_refuses_another_site_and_an_empty_one_is_stored_empty(self):
		for fieldname, link in (
			("tiktok_url", "https://facebook.com/kilima"),
			("facebook_url", "https://tiktok.com/@kilima"),
			("facebook_url", "https://facebook.com.evil.com/kilima"),
		):
			with (
				self.subTest(link),
				self.assertRaisesRegex(frappe.ValidationError, "must be a link to your page on"),
			):
				store_settings(**{fieldname: link}).save()
		self.assertIsNone(store_settings(tiktok_url="  ").save().tiktok_url)

	# covers: AC-14
	def test_contact_text_has_a_limit(self):
		for fieldname, start in (
			("contact_address", ""),
			("instagram_url", "https://instagram.com/"),
			("tiktok_url", "https://tiktok.com/"),
			("facebook_url", "https://facebook.com/"),
		):
			with self.subTest(fieldname):
				store_settings(**{fieldname: start.ljust(500, "a")}).save()
				with self.assertRaisesRegex(frappe.ValidationError, "at most 500 characters"):
					store_settings(**{fieldname: start.ljust(501, "a")}).save()

	# covers: AC-18
	def test_policies_hold_at_most_5000_characters_of_plain_text(self):
		store_settings(delivery_policy="a" * 5000, return_policy="Returns within 7 days.\n<b>no</b>").save()
		self.assertEqual(public_settings()["return_policy"], "Returns within 7 days.\n<b>no</b>")
		for fieldname in ("delivery_policy", "return_policy", "privacy_policy"):
			with self.subTest(fieldname):
				with self.assertRaisesRegex(frappe.ValidationError, "at most 5000 characters"):
					store_settings(**{fieldname: "a" * 5001}).save()


class IntegrationTestStoreAddress(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	# covers: AC-19
	def test_the_store_address_follows_the_hosting(self):
		with patch(f"{SETTINGS}.clock.is_managed", return_value=True):
			with patch(f"{SETTINGS}.address.primary_host", return_value="https://kilima.rarebooks.cc"):
				self.assertEqual(frappe.get_single(DOCTYPE).store_url, "https://kilima.rarebooks.cc")
				self.assertEqual(public_settings()["store_url"], "https://kilima.rarebooks.cc")
			with patch(f"{SETTINGS}.address.primary_host", return_value=None):
				self.assertEqual(frappe.get_single(DOCTYPE).store_url, "")
		with patch(f"{SETTINGS}.clock.is_managed", return_value=False):
			self.assertEqual(frappe.get_single(DOCTYPE).store_url, frappe.utils.get_url())

	# covers: AC-19
	def test_a_hosted_store_uses_the_site_s_own_host_name(self):
		with (
			patch(f"{SETTINGS}.clock.is_managed", return_value=True),
			patch.dict(frappe.local.conf, {"host_name": "https://kilima.rarebooks.cc"}),
		):
			self.assertEqual(public_settings()["store_url"], "https://kilima.rarebooks.cc")

	# covers: AC-19
	def test_the_store_address_is_never_stored_and_a_sent_value_is_ignored(self):
		for sent in ("https://phish.example", "garbage"):
			settings = store_settings(store_tagline=unique_name("Tagline"))
			settings.update({"store_url": sent})
			settings.save(ignore_version=False)
			self.assertEqual(settings.store_url, frappe.utils.get_url())

		self.assertNotIn("store_url", frappe.db.get_singles_dict(DOCTYPE))
		self.assertEqual(settings.as_dict()["store_url"], frappe.get_single(DOCTYPE).store_url)
		self.assertNotEqual(settings.as_dict()["store_url"], "https://phish.example")
		versions = frappe.get_all("Version", filters={"ref_doctype": DOCTYPE}, pluck="data")
		self.assertTrue(any("store_tagline" in version for version in versions))
		for version in versions:
			self.assertNotIn("store_url", version)
