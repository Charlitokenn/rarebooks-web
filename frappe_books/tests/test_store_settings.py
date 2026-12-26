"""Online store settings: the turn on rules, the open check, the guest view and the publish check (spec 0040)."""

from unittest.mock import patch

import frappe
import frappe.client
from frappe.tests import IntegrationTestCase

from frappe_books.store.settings import DEFAULT_BRAND_COLOR, public_settings, store_is_open
from frappe_books.tests.accounting import ensure_user, make_account, make_item, unique_name

DOCTYPE = "Books Store Settings"
MANAGER = "store-manager@example.com"
BOOKS_USER = "store-user@example.com"
CASHIER = "store-cashier@example.com"

PUBLIC_KEYS = {
	"store_name",
	"logo",
	"banner",
	"brand_color",
	"whatsapp_number",
	"phone",
	"email",
	"contact_address",
	"instagram_url",
	"tiktok_url",
	"facebook_url",
	"offer_delivery",
	"delivery_fee",
	"offer_pickup",
	"pickup_points",
	"pay_on_delivery",
	"payment_options",
	"delivery_policy",
	"return_policy",
	"privacy_policy",
	"store_tagline",
	"store_url",
	"currency",
	"tiktok_pixel_id",
	"meta_pixel_id",
	"share_image",
	"logo_small",
	"banner_copies",
}


INVENTORY = "Books Accounting Settings"
CONTROLLER = "frappe_books.frappe_books.doctype.books_store_settings.books_store_settings"


def make_location(label="Store Shelf"):
	return frappe.get_doc({"doctype": "Books Location", "name": unique_name(label)}).insert().name


def store_settings(**values):
	"""The single cleared of rows, then given `values`, unsaved. The stored store is off first, so saving
	this never counts as turning it off, which skips some checks."""
	frappe.db.set_single_value(DOCTYPE, "store_enabled", 0, update_modified=False)
	settings = frappe.get_single(DOCTYPE)
	settings.store_enabled = 0
	settings.payment_options = []
	settings.pickup_points = []
	settings.pay_on_delivery = 0
	settings.pay_on_delivery_method = None
	settings.offer_delivery = 0
	settings.offer_pickup = 0
	settings.delivery_location = None
	settings.delivery_fee = 0
	settings.delivery_fee_item = None
	settings.price_list = None
	settings.hold_hours = 48
	settings.tiktok_pixel_id = settings.meta_pixel_id = None
	settings.usd_rate = 0
	settings.update(values)
	return settings


def ready_settings(**values):
	"""Everything a store needs to turn on: a name, WhatsApp, one way to pay and one pickup point."""
	ready = {
		"store_name": "Kilima Hardware",
		"whatsapp_number": "255712345678",
		"offer_pickup": 1,
		"pickup_points": [{"label": "Town shop", "address": "Mkwepu Street", "location": make_location()}],
		"payment_options": [
			{"label": "Lipa Namba", "instructions": "Lipa Namba 123456, Kilima", "payment_method": "Cash"}
		],
		"store_enabled": 1,
	}
	return store_settings(**{**ready, **values})


class IntegrationTestStoreSettings(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(MANAGER, "Books Manager")
		ensure_user(BOOKS_USER, "Books User")
		ensure_user(CASHIER, "Books Cashier")
		frappe.db.commit()

	def tearDown(self):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		super().tearDown()

	# covers: AC-1, AC-3, AC-4, AC-5, AC-13
	def test_a_manager_turns_the_store_on_and_guests_see_only_public_values(self):
		with self.set_user(MANAGER):
			ready_settings(
				payment_options=[
					{"label": "Lipa Namba", "instructions": "Lipa Namba 123456", "payment_method": "Cash"},
					{"label": "Old bank", "instructions": "Closed", "payment_method": "Bank", "enabled": 0},
				]
			).save()
			self.assertTrue(store_is_open())

		settings = public_settings()
		self.assertEqual(set(settings), PUBLIC_KEYS)
		self.assertEqual(settings["store_name"], "Kilima Hardware")
		key = frappe.get_doc("Books Store Settings").payment_options[0].name
		self.assertEqual(
			settings["payment_options"],
			[{"key": key, "label": "Lipa Namba", "instructions": "Lipa Namba 123456"}],
		)
		self.assertTrue(settings["offer_pickup"])
		self.assertFalse(settings["offer_delivery"])

	# covers: AC-4
	def test_a_locked_site_is_closed_whatever_the_switch_says(self):
		ready_settings().save()
		with patch("frappe_books.subscription.clock.is_locked", return_value=True):
			self.assertFalse(store_is_open())
		self.assertTrue(store_is_open())

	# covers: AC-4
	def test_a_never_saved_store_is_closed(self):
		frappe.db.delete("Singles", {"doctype": DOCTYPE})
		for table in ("Books Store Payment Option", "Books Store Pickup Point"):
			frappe.db.delete(table, {"parent": DOCTYPE})
		self.assertFalse(store_is_open())
		settings = public_settings()
		self.assertEqual(set(settings), PUBLIC_KEYS)
		self.assertEqual((settings["payment_options"], settings["pickup_points"]), ([], []))
		self.assertEqual(settings["brand_color"], DEFAULT_BRAND_COLOR)
		self.assertEqual(settings["delivery_fee"], 0)
		self.assertIsNone(settings["store_name"])

	# covers: AC-4, AC-5
	def test_a_guest_reads_the_open_check_and_public_settings(self):
		ready_settings().save()
		with self.set_user("Guest"):
			self.assertTrue(store_is_open())
			self.assertEqual(set(public_settings()), PUBLIC_KEYS)

	# covers: AC-5, AC-23
	def test_pickup_points_show_their_label_address_and_hours_but_never_the_location(self):
		ready_settings(
			pickup_points=[
				{
					"label": "Town",
					"address": "Mkwepu St",
					"opening_hours": "8 to 6",
					"location": make_location(),
				},
				{"label": "Port", "address": "Bandari Rd", "location": make_location()},
				{"label": "Closed", "address": "Old Rd", "location": make_location(), "enabled": 0},
			]
		).save()
		points = public_settings()["pickup_points"]
		self.assertEqual([point["label"] for point in points], ["Town", "Port"])
		self.assertEqual(set(points[0]), {"key", "label", "address", "opening_hours"})
		self.assertEqual(points[0]["opening_hours"], "8 to 6")
		rows = frappe.get_single(DOCTYPE).pickup_points
		self.assertEqual([point["key"] for point in points], [row.name for row in rows if row.enabled])

	# covers: AC-3
	def test_turning_on_needs_what_a_buyer_needs(self):
		cases = {
			"Store Name": {"store_name": ""},
			"WhatsApp Number": {"whatsapp_number": None},
			"payment option": {"payment_options": []},
			"Offer delivery": {"offer_pickup": 0, "pickup_points": []},
			"pickup point": {"pickup_points": []},
			"Deliver From": {"offer_delivery": 1},
		}
		with self.change_settings(INVENTORY, {"enable_inventory": 1}):
			for words, values in cases.items():
				with self.subTest(words), self.assertRaisesRegex(frappe.ValidationError, words):
					ready_settings(**values).save()

	# covers: AC-3
	def test_disabled_rows_do_not_count_as_a_way_to_pay_or_a_pickup_point(self):
		off_option = {"label": "Bank", "instructions": "Closed", "payment_method": "Bank", "enabled": 0}
		off_point = {"label": "Old shop", "address": "Old Rd", "location": make_location(), "enabled": 0}
		with self.assertRaisesRegex(frappe.ValidationError, "Add a payment option"):
			ready_settings(payment_options=[off_option]).save()
		with self.assertRaisesRegex(frappe.ValidationError, "Add an enabled pickup point"):
			ready_settings(pickup_points=[off_point]).save()

	# covers: AC-3, AC-17
	def test_a_delivery_only_store_opens_once_it_knows_where_it_delivers_from(self):
		with self.change_settings(INVENTORY, {"enable_inventory": 1}):
			ready_settings(
				offer_pickup=0, pickup_points=[], offer_delivery=1, delivery_location=make_location()
			).save()
		self.assertTrue(store_is_open())

	# covers: AC-3
	def test_pay_on_delivery_alone_is_a_way_to_pay(self):
		ready_settings(payment_options=[], pay_on_delivery=1, pay_on_delivery_method="Cash").save()
		self.assertTrue(store_is_open())

	# covers: AC-3
	def test_turning_off_is_always_allowed_and_keeps_the_values(self):
		ready_settings().save()
		settings = frappe.get_single(DOCTYPE)
		settings.store_enabled = 0
		settings.payment_options = []
		settings.save()
		self.assertFalse(store_is_open())
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "store_name"), "Kilima Hardware")

	# covers: AC-3
	def test_turning_off_is_allowed_after_a_linked_record_changed(self):
		"""Inventory, the fee item or the price list may change long after the store was set up."""
		with patch(f"{CONTROLLER}.inventory_on", return_value=False):
			ready_settings(pickup_points=[{"label": "Town shop", "address": "Mkwepu Street"}]).save()
		income = make_account("Store Income", root_type="Income").name
		expense = make_account("Store Expense", root_type="Expense").name
		fee_item = make_item(income, expense, item_type="Service", item_usage="Sales").name
		price_list = frappe.get_doc(
			{"doctype": "Books Price List", "name": unique_name("Store List"), "is_enabled": 1, "is_sales": 1}
		).insert()
		frappe.db.set_single_value(
			DOCTYPE,
			{
				"offer_delivery": 1,
				"delivery_fee": 2000,
				"delivery_fee_item": fee_item,
				"price_list": price_list.name,
			},
		)
		frappe.db.set_value("Books Item", fee_item, "item_usage", "Purchases")
		frappe.db.set_value("Books Price List", price_list.name, "is_sales", 0)

		with self.change_settings(INVENTORY, {"enable_inventory": 1, "enable_price_list": 1}):
			settings = frappe.get_single(DOCTYPE)
			settings.store_enabled = 0
			settings.save()
			self.assertFalse(store_is_open())
			self.assertEqual(settings.delivery_fee_item, fee_item)
			self.assertEqual(settings.price_list, price_list.name)
			# The next save still asks for each fix.
			for expected, fix in (
				("needs a location", {"offer_pickup": 0}),
				("must be a service item that is sold", {"offer_delivery": 0}),
				("is not for Sales", {"price_list": None}),
			):
				settings = frappe.get_single(DOCTYPE)
				with self.assertRaisesRegex(frappe.ValidationError, expected):
					settings.save()
				frappe.db.set_single_value(DOCTYPE, fix)
			frappe.get_single(DOCTYPE).save()

	# covers: AC-3, AC-12, AC-16, AC-23
	def test_turning_off_still_refuses_a_value_picked_in_the_same_save(self):
		income = make_account("Store Income", root_type="Income").name
		expense = make_account("Store Expense", root_type="Expense").name
		bought = make_item(income, expense, item_type="Service", item_usage="Purchases").name
		disabled = frappe.get_doc(
			{"doctype": "Books Price List", "name": unique_name("Old List"), "is_enabled": 0, "is_sales": 1}
		).insert()
		point = {"label": "New shop", "address": "Sokoine Road"}
		with self.change_settings(INVENTORY, {"enable_inventory": 1, "enable_price_list": 1}):
			for expected, values in (
				("is disabled", {"price_list": disabled.name}),
				(
					"must be a service item that is sold",
					{"offer_delivery": 1, "delivery_fee": 2000, "delivery_fee_item": bought},
				),
				("New shop needs a location", {"pickup_points": [point]}),
			):
				ready_settings().save()
				settings = frappe.get_single(DOCTYPE)
				settings.update({"store_enabled": 0, **values})
				with self.subTest(expected), self.assertRaisesRegex(frappe.ValidationError, expected):
					settings.save()

	# covers: AC-3, AC-12, AC-13, AC-15
	def test_values_sent_as_text_are_read_as_numbers_and_checks(self):
		settings = store_settings(
			hold_hours="24",
			offer_delivery="0",
			pay_on_delivery="0",
			store_enabled="0",
			delivery_fee="1500",
			whatsapp_number=255712345678,
			store_name=1234,
			payment_options=[
				{"label": 1, "instructions": 2, "payment_method": "Cash", "enabled": "0"},
			],
		)
		settings.save()
		self.assertEqual(settings.whatsapp_number, "255712345678")
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "hold_hours"), 24)
		self.assertFalse(public_settings()["offer_delivery"])
		self.assertFalse(public_settings()["pay_on_delivery"])
		self.assertEqual(public_settings()["payment_options"], [])

		# An option switched off as text is no way to pay.
		with self.assertRaisesRegex(frappe.ValidationError, "Add a payment option"):
			ready_settings(
				payment_options=[
					{"label": "Bank", "instructions": "1", "payment_method": "Bank", "enabled": "0"}
				]
			).save()

	# covers: AC-13
	def test_payment_options_are_named_once_and_pay_on_delivery_needs_a_method(self):
		twice = [
			{"label": "Lipa Namba", "instructions": "One", "payment_method": "Cash"},
			{"label": " lipa namba ", "instructions": "Two", "payment_method": "Bank"},
		]
		with self.assertRaisesRegex(frappe.ValidationError, "listed more than once"):
			store_settings(payment_options=twice).save()
		with self.assertRaisesRegex(frappe.ValidationError, "is needed while Pay on delivery") as refused:
			store_settings(pay_on_delivery=1).save()
		self.assertNotIn("turn the store on", str(refused.exception))
		long_text = [{"label": "Bank", "instructions": "x" * 501, "payment_method": "Bank"}]
		with self.assertRaisesRegex(frappe.ValidationError, "at most 500"):
			store_settings(payment_options=long_text).save()

	# covers: AC-13
	def test_a_payment_option_needs_its_label_instructions_and_an_existing_method(self):
		row = {"label": "Bank", "instructions": "Account 1", "payment_method": "Bank"}
		for fieldname in row:
			with self.subTest(fieldname), self.assertRaises(frappe.MandatoryError):
				store_settings(payment_options=[{**row, fieldname: None}]).save()
		with self.assertRaisesRegex(frappe.LinkValidationError, "No Such Method"):
			store_settings(payment_options=[{**row, "payment_method": "No Such Method"}]).save()
		with self.assertRaisesRegex(frappe.LinkValidationError, "No Such Method"):
			store_settings(pay_on_delivery=1, pay_on_delivery_method="No Such Method").save()

	# covers: AC-13, AC-23
	def test_two_rows_with_no_label_are_refused_as_missing_a_label(self):
		options = [{"instructions": text, "payment_method": "Cash"} for text in ("One", "Two")]
		points = [{"address": text, "location": make_location()} for text in ("One", "Two")]
		for rows in ({"payment_options": options}, {"pickup_points": points}):
			with self.subTest(next(iter(rows))), self.assertRaises(frappe.MandatoryError):
				store_settings(**rows).save()

	# covers: AC-13, AC-23
	def test_labels_of_only_spaces_are_missing_labels(self):
		options = [{"label": " ", "instructions": text, "payment_method": "Cash"} for text in ("One", "Two")]
		with self.assertRaises(frappe.MandatoryError):
			store_settings(payment_options=options).save()

	# covers: AC-23
	def test_a_pickup_point_with_no_label_or_location_is_refused_for_its_label_first(self):
		with (
			self.change_settings(INVENTORY, {"enable_inventory": 1}),
			self.assertRaises(frappe.MandatoryError),
		):
			store_settings(pickup_points=[{"address": "Mkwepu Street"}]).save()

	# covers: AC-3, AC-13, AC-23
	def test_text_longer_than_its_limit_is_refused_and_text_at_the_limit_is_kept(self):
		def option(**values):
			row = {"label": "Bank", "instructions": "Account 1", "payment_method": "Bank"}
			return {"payment_options": [{**row, **values}]}

		location = make_location()

		def point(**values):
			row = {"label": "Town shop", "address": "Mkwepu Street", "location": location}
			return {"pickup_points": [{**row, **values}]}

		cases = {
			"option label": (60, lambda text: option(label=text)),
			"option instructions": (500, lambda text: option(instructions=text)),
			"pickup label": (60, lambda text: point(label=text)),
			"pickup address": (500, lambda text: point(address=text)),
			"pickup opening hours": (200, lambda text: point(opening_hours=text)),
			"store name": (140, lambda text: {"store_name": text}),
		}
		for name, (limit, values) in cases.items():
			with self.subTest(name):
				store_settings(**values("x" * limit)).save()
				with self.assertRaisesRegex(frappe.ValidationError, str(limit)):
					store_settings(**values("x" * (limit + 1))).save()

	# covers: AC-15
	def test_hold_hours_run_from_1_to_336(self):
		for hours in (0, 337):
			with self.subTest(hours), self.assertRaisesRegex(frappe.ValidationError, "from 1 to 336"):
				store_settings(hold_hours=hours).save()
		for hours in (1, 336):
			with self.subTest(hours):
				store_settings(hold_hours=hours).save()
				self.assertEqual(frappe.db.get_single_value(DOCTYPE, "hold_hours"), hours)

	# covers: AC-23
	def test_each_location_serves_one_pickup_point(self):
		location = make_location()
		points = [
			{"label": "Front", "address": "A", "location": location},
			{"label": "Back", "address": "B", "location": location},
		]
		with self.assertRaisesRegex(frappe.ValidationError, "more than one pickup point"):
			store_settings(pickup_points=points).save()
		with (
			self.change_settings(INVENTORY, {"enable_inventory": 1}),
			self.assertRaisesRegex(frappe.ValidationError, "needs a location"),
		):
			store_settings(offer_pickup=1, pickup_points=[{"label": "Front", "address": "A"}]).save()

	# covers: AC-23
	def test_a_pickup_point_buyers_cannot_pick_needs_no_location(self):
		"""One switched off, or hidden because pickup is off, never holds an order's stock."""
		row = {"label": "Front", "address": "A"}
		with self.change_settings(INVENTORY, {"enable_inventory": 1}):
			store_settings(offer_pickup=0, pickup_points=[row]).save()
			store_settings(offer_pickup=1, pickup_points=[{**row, "enabled": 0}]).save()
			settings = frappe.get_single(DOCTYPE)
			settings.pickup_points[0].enabled = 1
			with self.assertRaisesRegex(frappe.ValidationError, "needs a location"):
				settings.save()

	# covers: AC-23
	def test_pickup_points_are_named_once_ignoring_case_and_outer_spaces(self):
		points = [
			{"label": "Town shop", "address": "A", "location": make_location()},
			{"label": " TOWN SHOP ", "address": "B", "location": make_location()},
		]
		with self.assertRaisesRegex(
			frappe.ValidationError, "Pickup point TOWN SHOP is listed more than once"
		):
			store_settings(pickup_points=points).save()

	# covers: AC-3, AC-17, AC-23
	def test_with_inventory_off_no_location_is_needed(self):
		# Inventory can't be turned off once on, so the switch is read as off here.
		with patch(f"{CONTROLLER}.inventory_on", return_value=False):
			ready_settings(
				offer_delivery=1,
				pickup_points=[{"label": "Town shop", "address": "Mkwepu Street"}],
			).save()
			self.assertTrue(store_is_open())

	# covers: AC-1
	def test_only_managers_read_or_write_the_store_settings(self):
		for user in (BOOKS_USER, CASHIER):
			with self.subTest(user), self.set_user(user):
				self.assertRaises(frappe.PermissionError, frappe.client.get, DOCTYPE)
				self.assertRaises(frappe.PermissionError, store_settings(store_name="Mine").save)

	# covers: AC-1, AC-11
	def test_only_managers_preview_the_store_settings(self):
		for user in (BOOKS_USER, CASHIER):
			with self.subTest(user), self.set_user(user):
				self.assertRaises(frappe.PermissionError, store_settings().preview)


class IntegrationTestPublishedItems(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(BOOKS_USER, "Books User")
		frappe.db.commit()

	def setUp(self):
		super().setUp()
		self.income = make_account("Store Income", root_type="Income").name
		self.expense = make_account("Store Expense", root_type="Expense").name

	def tearDown(self):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		super().tearDown()

	# covers: AC-7
	def test_only_sold_items_are_published(self):
		self.assertEqual(make_item(self.income, self.expense, show_in_store=1).show_in_store, 1)
		service = make_item(
			self.income, self.expense, item_type="Service", item_usage="Sales", show_in_store=1
		)
		self.assertEqual(service.show_in_store, 1)
		with self.assertRaisesRegex(frappe.ValidationError, "Only items that are sold"):
			make_item(self.income, self.expense, item_usage="Purchases", show_in_store=1)

	# covers: AC-7
	def test_batch_and_serial_items_are_not_published_yet(self):
		received = make_account("Store Received", root_type="Liability").name
		with (
			self.change_settings(INVENTORY, {"enable_inventory": 1}),
			self.change_settings("Books Inventory Settings", {"enable_batches": 1}),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "batches or serial numbers"):
				make_item(self.income, received, track_item=1, has_batch=1, show_in_store=1)

	# covers: AC-7
	def test_a_serial_number_item_is_not_published_yet(self):
		received = make_account("Store Received", root_type="Liability").name
		with (
			self.change_settings(INVENTORY, {"enable_inventory": 1}),
			self.change_settings("Books Inventory Settings", {"enable_serial_number": 1}),
			self.assertRaisesRegex(frappe.ValidationError, "batches or serial numbers"),
		):
			make_item(self.income, received, track_item=1, has_serial_number=1, show_in_store=1)

	# covers: AC-7
	def test_a_published_item_that_can_no_longer_be_sold_online_saves_with_an_orange_message(self):
		received = make_account("Store Received", root_type="Liability").name
		with (
			self.change_settings(INVENTORY, {"enable_inventory": 1}),
			self.change_settings("Books Inventory Settings", {"enable_batches": 1}),
		):
			bought = make_item(self.income, self.expense, show_in_store=1)
			bought.item_usage = "Purchases"
			batched = make_item(self.income, received, track_item=1, show_in_store=1)
			# The form sets batches only on a new item, so an import is what reaches this.
			frappe.db.set_value("Books Item", batched.name, "has_batch", 1)
			batched.reload()
			for item in (bought, batched):
				with self.subTest(item.name):
					frappe.clear_messages()
					item.save()
					self.assertEqual(frappe.db.get_value("Books Item", item.name, "show_in_store"), 0)
					messages = [frappe.parse_json(message) for message in frappe.message_log]
					self.assertIn(
						(
							f"{item.name} was taken off the online store because it is no longer sold.",
							"orange",
						),
						[(message.get("message"), message.get("indicator")) for message in messages],
					)

	# covers: AC-6, AC-7
	def test_an_item_that_stops_selling_leaves_the_store_even_when_a_books_user_saves_it(self):
		item = make_item(self.income, self.expense, show_in_store=1)
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.item_usage = "Purchases"
			doc.save()
		self.assertEqual(frappe.db.get_value("Books Item", item.name, "show_in_store"), 0)

	# covers: AC-6
	def test_a_books_user_cannot_publish(self):
		item = make_item(self.income, self.expense)
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.show_in_store = 1
			doc.save()
		self.assertEqual(frappe.db.get_value("Books Item", item.name, "show_in_store"), 0)

	# covers: AC-6
	def test_a_books_user_neither_publishes_a_new_item_nor_reads_whether_one_is_published(self):
		published = make_item(self.income, self.expense, show_in_store=1)
		with self.set_user(BOOKS_USER):
			created = make_item(self.income, self.expense, show_in_store=1)
			# Frappe drops the value, and a check with none reads as 0.
			self.assertEqual(frappe.client.get("Books Item", published.name)["show_in_store"], 0)
		self.assertEqual(frappe.db.get_value("Books Item", created.name, "show_in_store"), 0)

	# covers: AC-6
	def test_publishing_works_while_the_store_is_off(self):
		frappe.db.set_single_value(DOCTYPE, "store_enabled", 0)
		item = make_item(self.income, self.expense, show_in_store=1)
		self.assertEqual(frappe.db.get_value("Books Item", item.name, "show_in_store"), 1)

	# covers: AC-20
	def test_the_history_shows_who_turned_the_store_on_and_off(self):
		ready_settings(store_enabled=0).save()
		frappe.db.delete("Version", {"ref_doctype": DOCTYPE})
		with self.set_user(MANAGER):
			for enabled in (1, 0):
				settings = frappe.get_single(DOCTYPE)
				settings.store_enabled = enabled
				# Frappe skips Versions while tests run, unless asked.
				settings.save(ignore_version=False)

		versions = frappe.get_all("Version", {"ref_doctype": DOCTYPE}, ["owner", "data"])
		self.assertEqual({version.owner for version in versions}, {MANAGER})
		changes = [change for version in versions for change in frappe.parse_json(version.data)["changed"]]
		switched = sorted(
			(int(old), int(new)) for fieldname, old, new in changes if fieldname == "store_enabled"
		)
		self.assertEqual(switched, [(0, 1), (1, 0)])

	def _starting_privacy_text(self, site_language: str, user_language: str) -> str:
		"""The text the screen's preview fills on a store never saved."""
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.db.set_single_value(DOCTYPE, "prefilled", 0)
		with self.change_settings("System Settings", {"language": site_language}):
			frappe.local.lang = user_language
			settings = frappe.get_single(DOCTYPE)
			settings.privacy_policy = None
			settings.preview()
		return settings.privacy_policy

	# covers: AC-11
	def test_a_kiswahili_manager_on_an_english_site_gets_the_english_privacy_text(self):
		self.assertIn("We collect your name", self._starting_privacy_text("en", "sw"))

	# covers: AC-11, AC-21
	def test_a_kiswahili_site_starts_with_the_kiswahili_privacy_text_whoever_opens_it(self):
		for user_language in ("en", "sw"):
			with self.subTest(user_language=user_language):
				self.assertIn("Tunakusanya jina lako", self._starting_privacy_text("sw", user_language))
