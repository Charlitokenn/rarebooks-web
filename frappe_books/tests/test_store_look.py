"""Store images, brand colour, tagline and the first time prefill (spec 0040 AC-9 to AC-11, AC-22)."""

import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.store import images
from frappe_books.store.items import set_published
from frappe_books.store.settings import DEFAULT_BRAND_COLOR, default_privacy_policy, public_settings
from frappe_books.tests.accounting import ensure_user, make_account, make_item
from frappe_books.tests.test_store_settings import store_settings

DOCTYPE = "Books Store Settings"
MANAGER = "store-manager@example.com"
BOOKS_USER = "store-user@example.com"
ITEM_CONTROLLER = "frappe_books.frappe_books.doctype.books_item.books_item"

PNG = b"\x89PNG\r\n\x1a\n"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def private_file(content=None, file_name="logo.png"):
	"""A private upload, with content of its own so no other File shares its bytes."""
	content = content if content is not None else PNG + frappe.generate_hash(length=24).encode()
	return frappe.get_doc(
		{"doctype": "File", "file_name": file_name, "content": content, "is_private": 1}
	).insert(ignore_permissions=True)


def public_file(url):
	"""The public File at `url`, and whether its bytes are on disk."""
	row = frappe.db.get_value("File", {"file_url": url}, ["is_private", "attached_to_name"], as_dict=True)
	on_disk = os.path.isfile(frappe.get_site_path("public", url.lstrip("/")))
	return row, on_disk


def public_files_for(name):
	return frappe.get_all("File", filters={"attached_to_name": name, "is_private": 0}, pluck="file_url")


class IntegrationTestStoreImages(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(MANAGER, "Books Manager")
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

	# covers: AC-9
	def test_a_private_logo_is_stored_as_a_public_copy_and_the_original_is_kept(self):
		original = private_file()
		settings = store_settings(logo=original.file_url, banner=None)
		settings.save()

		self.assertTrue(settings.logo.startswith("/files/"))
		row, on_disk = public_file(settings.logo)
		self.assertEqual(row.is_private, 0)
		self.assertEqual(row.attached_to_name, DOCTYPE)
		self.assertTrue(on_disk)
		self.assertEqual(frappe.db.get_value("File", original.name, "is_private"), 1)
		self.assertEqual(public_settings()["logo"], settings.logo)

		# Saving again with the same logo makes no second copy.
		copies = public_files_for(DOCTYPE)
		frappe.get_single(DOCTYPE).save()
		self.assertEqual(public_files_for(DOCTYPE), copies)

	# covers: AC-9
	def test_an_svg_or_a_too_large_image_refuses_the_save_and_leaves_no_copy(self):
		for content, name in ((SVG, "logo.svg"), (PNG + b"0" * images.MAX_BYTES, "huge.png")):
			before = public_files_for(DOCTYPE)
			original = private_file(content, name)
			with self.assertRaisesRegex(frappe.ValidationError, "could not be prepared for the online store"):
				store_settings(banner=original.file_url).save()
			self.assertEqual(public_files_for(DOCTYPE), before)

	# covers: AC-9
	def test_a_url_with_no_readable_file_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "could not be prepared"):
			store_settings(logo="/private/files/someone-elses.png").save()
		original = private_file()
		with self.set_user(MANAGER), self.assertRaisesRegex(frappe.ValidationError, "could not be prepared"):
			# Another user's upload, attached to nothing the manager can read.
			store_settings(logo=original.file_url).save()

	# covers: AC-9
	def test_a_rolled_back_save_deletes_the_copy_s_bytes(self):
		settings = store_settings(logo=private_file().file_url)
		settings.save()
		_, on_disk = public_file(settings.logo)
		self.assertTrue(on_disk)

		frappe.db.rollback()
		self.assertFalse(frappe.db.exists("File", {"file_url": settings.logo}))
		_, on_disk = public_file(settings.logo)
		self.assertFalse(on_disk)

	# covers: AC-9
	def test_a_public_image_is_kept_as_it_is_and_clearing_clears_the_field(self):
		public = frappe.get_doc(
			{"doctype": "File", "file_name": "open.png", "content": PNG + b"open", "is_private": 0}
		).insert(ignore_permissions=True)
		settings = store_settings(logo=public.file_url)
		settings.save()
		self.assertEqual(settings.logo, public.file_url)

		settings.logo = None
		settings.save()
		self.assertIsNone(settings.logo)
		self.assertIsNone(public_settings()["logo"])

	# covers: AC-9
	def test_publishing_an_item_makes_a_public_store_image(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		self.assertTrue(item.store_image.startswith("/files/"))
		row, on_disk = public_file(item.store_image)
		self.assertEqual((row.is_private, row.attached_to_name, on_disk), (0, item.name, True))

		unpublished = make_item(self.income, self.expense, image=private_file().file_url)
		self.assertIsNone(unpublished.store_image)
		self.assertIsNone(make_item(self.income, self.expense, show_in_store=1).store_image)

	# covers: AC-9
	def test_a_new_image_while_unpublished_is_copied_again_on_the_next_publish(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		first = item.store_image

		item.show_in_store = 0
		item.save()
		item.image = private_file().file_url
		item.save()
		self.assertIsNone(item.store_image)

		item.show_in_store = 1
		item.save()
		self.assertTrue(item.store_image.startswith("/files/"))
		self.assertNotEqual(item.store_image, first)

		item.image = None
		item.save()
		self.assertIsNone(item.store_image)

	# covers: AC-9
	def test_a_store_image_sent_by_the_client_is_ignored(self):
		item = make_item(self.income, self.expense, store_image="/private/files/secret.png")
		self.assertIsNone(item.store_image)
		item.store_image = "/files/anything.png"
		item.save()
		self.assertIsNone(item.reload().store_image)

	# covers: AC-6, AC-9
	def test_a_books_user_changing_a_published_item_s_image_gets_a_new_copy(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		first = item.store_image
		with self.set_user(BOOKS_USER):
			upload = private_file()
			doc = frappe.get_doc("Books Item", item.name)
			doc.image = upload.file_url
			doc.save()
		self.assertNotIn(doc.store_image, (None, first))
		self.assertEqual(public_file(doc.store_image)[0].is_private, 0)

	# covers: AC-8, AC-9
	def test_a_bulk_skipped_item_leaves_no_public_bytes_behind(self):
		item = make_item(self.income, self.expense, image=private_file().file_url)
		made = []
		real_public_url = images.public_url

		def remember(doc, url):
			made.append(real_public_url(doc, url))
			return made[-1]

		# A failure after `validate`, once the copy is written, rolls the item back to its savepoint.
		with (
			patch(f"{ITEM_CONTROLLER}.images.public_url", side_effect=remember),
			patch(f"{ITEM_CONTROLLER}.notifications.item_saved", side_effect=frappe.ValidationError("No")),
		):
			result = set_published([item.name], True)

		self.assertEqual(result["changed"], 0)
		self.assertEqual(len(made), 1)
		self.assertFalse(frappe.db.exists("File", {"file_url": made[0]}))
		self.assertFalse(public_file(made[0])[1])


class IntegrationTestStoreLook(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(MANAGER, "Books Manager")
		frappe.db.commit()

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	# covers: AC-10
	def test_brand_colour_is_stored_lowercase_and_dark_enough_for_white_text(self):
		self.assertEqual(store_settings(brand_color="#1F2937").save().brand_color, "#1f2937")
		self.assertEqual(store_settings(brand_color="#12A").save().brand_color, "#1122aa")
		for refused in ("#FFD400", "#abc"):
			with self.assertRaisesRegex(frappe.ValidationError, "Pick a darker colour"):
				store_settings(brand_color=refused).save()
		for malformed in ("rgba(0, 0, 0, 1)", "1f2937", "#12345", "#gggggg"):
			with self.assertRaisesRegex(frappe.ValidationError, "must be a colour like"):
				store_settings(brand_color=malformed).save()

	# covers: AC-10
	def test_an_empty_colour_means_the_default(self):
		self.assertIsNone(store_settings(brand_color="").save().brand_color)
		self.assertEqual(public_settings()["brand_color"], DEFAULT_BRAND_COLOR)

	# covers: AC-22
	def test_the_tagline_is_public_and_at_most_140_characters(self):
		store_settings(store_tagline="Tools and building supplies in Arusha").save()
		self.assertEqual(public_settings()["store_tagline"], "Tools and building supplies in Arusha")
		with self.assertRaisesRegex(frappe.ValidationError, "at most 140 characters"):
			store_settings(store_tagline="x" * 141).save()

	# covers: AC-11
	def test_the_preview_fills_empty_fields_once_from_print_settings(self):
		logo = private_file()
		frappe.db.set_single_value(DOCTYPE, "prefilled", 0)
		with self.change_settings(
			"Books Print Settings", {"company_name": "Kilima Ltd", "logo": logo.file_url}
		):
			settings = store_settings(store_name="", logo=None, privacy_policy=None)
			settings.preview()
			self.assertEqual(settings.store_name, "Kilima Ltd")
			self.assertEqual(settings.logo, logo.file_url)
			self.assertEqual(settings.privacy_policy, default_privacy_policy())

			# A value the Manager typed stays theirs.
			typed = store_settings(store_name="Mine", logo=None, privacy_policy="Our own words")
			typed.preview()
			self.assertEqual((typed.store_name, typed.privacy_policy), ("Mine", "Our own words"))

			settings.save()
			self.assertEqual(frappe.db.get_single_value(DOCTYPE, "prefilled"), 1)
			self.assertTrue(settings.logo.startswith("/files/"))
			self.assertEqual(frappe.db.get_single_value(DOCTYPE, "privacy_policy"), default_privacy_policy())

			# Once saved, nothing is filled again, even an emptied field.
			again = store_settings(store_name="", privacy_policy="")
			again.preview()
			self.assertEqual((again.store_name, again.privacy_policy), ("", ""))

	# covers: AC-11, AC-18
	def test_the_privacy_text_is_at_most_5000_characters(self):
		with self.assertRaisesRegex(frappe.ValidationError, "at most 5000 characters"):
			store_settings(privacy_policy="x" * 5001).save()
