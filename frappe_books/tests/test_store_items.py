"""Bulk publish from the Item list (spec 0040 AC-8)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.store.items import MAX_ITEMS, set_published
from frappe_books.subscription.lock import SiteLockedError
from frappe_books.tests.accounting import ensure_user, make_account, make_item
from frappe_books.tests.test_store_look import private_file

MANAGER = "store-manager@example.com"
BOOKS_USER = "store-user@example.com"
CASHIER = "store-cashier@example.com"
ITEM_CONTROLLER = "frappe_books.frappe_books.doctype.books_item.books_item"


def published(name):
	return frappe.db.get_value("Books Item", name, "show_in_store")


class IntegrationTestBulkPublish(IntegrationTestCase):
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
		frappe.db.rollback()
		frappe.set_user("Administrator")
		super().tearDown()

	def item(self, **values):
		return make_item(self.income, self.expense, **values).name

	# covers: AC-7, AC-8
	def test_one_item_that_is_not_sold_is_skipped_and_the_rest_are_published(self):
		sold, service = self.item(), self.item(item_type="Service", item_usage="Sales")
		bought = self.item(item_usage="Purchases")
		with self.set_user(MANAGER):
			result = set_published([sold, bought, service], True)
		self.assertEqual(result["changed"], 2)
		self.assertEqual(
			result["skipped"],
			[{"item": bought, "reason": "Only items that are sold can be shown on the online store."}],
		)
		self.assertEqual([published(sold), published(service), published(bought)], [1, 1, 0])

	# covers: AC-8
	def test_duplicates_count_once_missing_items_are_skipped_and_items_already_there_are_left_alone(self):
		new, already = self.item(), self.item(show_in_store=1)
		modified = frappe.db.get_value("Books Item", already, "modified")
		with self.set_user(MANAGER):
			result = set_published([new, new, "No Such Item", already], True)
		self.assertEqual(result, {"changed": 1, "skipped": [{"item": "No Such Item", "reason": "Not found"}]})
		self.assertEqual(frappe.db.get_value("Books Item", already, "modified"), modified)

	# covers: AC-8
	def test_remove_from_store_takes_items_off(self):
		first, second = self.item(show_in_store=1), self.item(show_in_store=1)
		with self.set_user(MANAGER):
			result = set_published([first, second], False)
		self.assertEqual(result, {"changed": 2, "skipped": []})
		self.assertEqual([published(first), published(second)], [0, 0])
		# Asking again changes nothing and skips nothing.
		with self.set_user(MANAGER):
			self.assertEqual(set_published([first, second], False), {"changed": 0, "skipped": []})

	# covers: AC-8
	def test_a_skip_reason_has_no_html_and_no_message_box_is_sent(self):
		name = self.item()
		with (
			self.set_user(MANAGER),
			patch(f"{ITEM_CONTROLLER}.store_refusal", return_value="<b>Not</b> for <i>sale</i>"),
		):
			frappe.clear_messages()
			result = set_published([name], True)
		self.assertEqual(result["skipped"], [{"item": name, "reason": "Not for sale"}])
		self.assertEqual(frappe.message_log, [])

	# covers: AC-8
	def test_a_missing_required_field_is_skipped_with_its_readable_message(self):
		name = self.item()
		frappe.db.set_value("Books Item", name, "expense_account", None)
		with (
			self.set_user(MANAGER),
			patch(f"{ITEM_CONTROLLER}.latest_ledger_account", return_value=None),
		):
			result = set_published([name], True)
		self.assertEqual(result["changed"], 0)
		[skipped] = result["skipped"]
		self.assertIn("Value missing for Books Item: Purchase Acc.", skipped["reason"])
		self.assertNotIn("[Books Item", skipped["reason"])

	# covers: AC-8
	def test_more_than_500_items_are_refused(self):
		with self.set_user(MANAGER), self.assertRaisesRegex(frappe.ValidationError, "at most 500"):
			set_published([f"Item {index}" for index in range(MAX_ITEMS + 1)], True)

	# covers: AC-8
	def test_500_items_are_accepted(self):
		with self.set_user(MANAGER):
			result = set_published([f"No Such Item {index}" for index in range(MAX_ITEMS)], True)
		self.assertEqual((result["changed"], len(result["skipped"])), (0, MAX_ITEMS))

	# covers: AC-6, AC-8
	def test_the_role_is_checked_before_anything_else(self):
		too_many = [f"Item {index}" for index in range(MAX_ITEMS + 1)]
		with self.set_user(BOOKS_USER), self.assertRaises(frappe.PermissionError):
			set_published(too_many, True)

	# covers: AC-8, AC-9
	def test_a_manager_publishes_an_item_whose_photo_a_books_user_uploaded(self):
		with self.set_user(BOOKS_USER):
			name = self.item()
			upload = private_file(attached_to_doctype="Books Item", attached_to_name=name)
			doc = frappe.get_doc("Books Item", name)
			doc.image = upload.file_url
			doc.save()
		with self.set_user(MANAGER):
			result = set_published([name], True)
		self.assertEqual(result, {"changed": 1, "skipped": []})
		store_image = frappe.db.get_value("Books Item", name, "store_image")
		self.assertTrue(store_image.startswith("/files/"))

	# covers: AC-8, AC-9
	def test_an_item_whose_image_cannot_be_shown_is_skipped_and_the_rest_are_published(self):
		good = self.item()
		bad = self.item(image=private_file(b"%PDF-1.4 not an image", "price-list.png").file_url)
		with self.set_user("Administrator"):
			frappe.clear_messages()
			result = set_published([bad, good], True)
		self.assertEqual(
			result,
			{
				"changed": 1,
				"skipped": [{"item": bad, "reason": "The image could not be prepared for the online store."}],
			},
		)
		self.assertEqual([published(good), published(bad)], [1, 0])
		self.assertEqual(frappe.message_log, [])

	# covers: AC-6, AC-8
	def test_only_managers_publish_in_bulk(self):
		name = self.item()
		for user in (BOOKS_USER, CASHIER):
			with self.subTest(user), self.set_user(user), self.assertRaises(frappe.PermissionError):
				set_published([name], True)
		self.assertEqual(published(name), 0)

	# covers: AC-8
	def test_a_locked_site_aborts_the_whole_call(self):
		first, second = self.item(), self.item()
		with (
			self.set_user(MANAGER),
			patch.dict(frappe.flags, {"books_site_locked": True}),
			self.assertRaises(SiteLockedError),
		):
			set_published([first, second], True)
		self.assertEqual([published(first), published(second)], [0, 0])
