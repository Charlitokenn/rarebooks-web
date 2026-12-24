"""Store images, brand colour, tagline and the first time prefill (spec 0040 AC-9 to AC-11, AC-22)."""

import io
import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from PIL import Image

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


def picture(kind):
	"""A real image of `kind`, in a colour of its own so no other File shares its bytes."""
	buffer = io.BytesIO()
	color = tuple(os.urandom(3))
	Image.new("RGB", (8, 8), color).save(buffer, kind)
	return buffer.getvalue()


def private_file(content=None, file_name="logo.png", **values):
	"""A private upload, with content of its own so no other File shares its bytes."""
	content = content if content is not None else PNG + frappe.generate_hash(length=24).encode()
	return frappe.get_doc(
		{"doctype": "File", "file_name": file_name, "content": content, "is_private": 1, **values}
	).insert(ignore_permissions=True)


def public_file(url):
	"""The public File at `url`, and whether its bytes are on disk."""
	row = frappe.db.get_value("File", {"file_url": url}, ["is_private", "attached_to_name"], as_dict=True)
	on_disk = os.path.isfile(frappe.get_site_path("public", url.lstrip("/")))
	return row, on_disk


def delete_file(url, attached_to_name):
	"""Delete the public File at `url` on one record, and run what waits for the commit."""
	name = frappe.db.get_value("File", {"file_url": url, "attached_to_name": attached_to_name})
	frappe.delete_doc("File", name, force=True)
	frappe.db.after_commit.run()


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
	def test_a_refused_image_names_its_field(self):
		for fieldname, label in (("logo", "Logo"), ("banner", "Banner")):
			url = private_file(SVG, "bad.svg").file_url
			with self.subTest(fieldname), self.assertRaisesRegex(frappe.ValidationError, f"^{label}: "):
				store_settings(**{fieldname: url}).save()

	# covers: AC-9
	def test_jpeg_png_and_webp_are_accepted_by_their_content_and_nothing_else_is(self):
		for kind, extension in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
			with self.subTest(kind):
				# Named wrongly on purpose: the content decides.
				settings = store_settings(banner=private_file(picture(kind), "banner.bin").file_url)
				settings.save()
				self.assertTrue(settings.banner.endswith(f".{extension}"), settings.banner)
				self.assertTrue(public_file(settings.banner)[1])
		for content, name in ((picture("GIF"), "banner.gif"), (picture("GIF"), "banner.png"), (SVG, "b.png")):
			with (
				self.subTest(name),
				self.assertRaisesRegex(frappe.ValidationError, "could not be prepared for the online store"),
			):
				store_settings(banner=private_file(content, name).file_url).save()

	# covers: AC-9
	def test_an_image_of_exactly_5_mb_is_accepted(self):
		content = PNG + b"1" * (images.MAX_BYTES - len(PNG))
		settings = store_settings(banner=private_file(content, "large.png").file_url)
		settings.save()
		self.assertTrue(settings.banner.startswith("/files/"))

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
	def test_saving_a_published_item_with_the_same_image_makes_no_second_copy(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		first, copies = item.store_image, public_files_for(item.name)
		item.reload()
		item.rate = 250
		item.save()
		self.assertEqual(item.store_image, first)
		self.assertEqual(public_files_for(item.name), copies)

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

	# covers: AC-6
	def test_a_copy_of_a_published_item_starts_unpublished(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		copy = frappe.copy_doc(item, ignore_no_copy=False)
		self.assertEqual((copy.show_in_store or 0, copy.store_image), (0, None))

	# covers: AC-6, AC-9
	def test_a_published_check_sent_as_text_publishes_nothing(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store="0")
		self.assertEqual(item.show_in_store, 0)
		self.assertIsNone(item.store_image)

	# covers: AC-9
	def test_an_item_never_takes_a_private_image_its_user_cannot_read(self):
		"""Else a Manager publishing it later would make another user's picture public."""
		secret = private_file()
		item = make_item(self.income, self.expense)
		with self.set_user(BOOKS_USER):
			doc = frappe.get_doc("Books Item", item.name)
			doc.image = secret.file_url
			with self.assertRaises(frappe.PermissionError):
				doc.save()
		self.assertFalse(frappe.db.get_value("Books Item", item.name, "image"))

		# One already on the item, or on an item they can read, is theirs to keep.
		shown = make_item(self.income, self.expense)
		upload = private_file(attached_to_doctype="Books Item", attached_to_name=shown.name)
		shown.image = upload.file_url
		shown.save()
		with self.set_user(BOOKS_USER):
			kept = frappe.get_doc("Books Item", shown.name)
			kept.rate = 75
			kept.save()
			make_item(self.income, self.expense, image=upload.file_url)

	# covers: AC-9
	def test_deleting_a_public_copy_takes_its_picture_offline(self):
		"""Frappe keeps the bytes, since the private original shares them."""
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		url = item.store_image
		self.assertTrue(public_file(url)[1])
		frappe.delete_doc("File", frappe.db.get_value("File", {"file_url": url}), force=True)
		self.assertTrue(public_file(url)[1], "kept until the delete is committed")
		frappe.db.after_commit.run()
		self.assertFalse(public_file(url)[1])

	# covers: AC-9
	def test_deleting_one_copy_keeps_a_picture_another_record_shows(self):
		"""Frappe gives equal content one URL, so two items may share the bytes."""
		content = picture("PNG")
		first, second = (
			make_item(self.income, self.expense, image=private_file(content).file_url, show_in_store=1)
			for _ in range(2)
		)
		url = first.store_image
		self.assertEqual(second.store_image, url)

		delete_file(url, first.name)
		self.assertTrue(public_file(url)[1])
		self.assertIsNone(first.reload().store_image)
		self.assertEqual(second.reload().store_image, url)

		delete_file(url, second.name)
		self.assertFalse(public_file(url)[1])

	# covers: AC-9
	def test_deleting_other_files_is_left_to_frappe(self):
		content = picture("PNG")
		elsewhere = {"attached_to_doctype": "Books Party", "attached_to_name": "Someone"}
		private_file(content)
		other = private_file(content, is_private=0, **elsewhere)
		item = make_item(self.income, self.expense)
		private = private_file(picture("PNG"), attached_to_doctype="Books Item", attached_to_name=item.name)
		with patch("frappe_books.store.images._delete_public") as delete_public:
			frappe.delete_doc("File", other.name, force=True)
			frappe.delete_doc("File", private.name, force=True)
			frappe.db.after_commit.run()
		delete_public.assert_not_called()

	# covers: AC-9
	def test_deleting_a_logo_or_banner_copy_takes_it_offline_and_clears_the_field(self):
		"""Frappe adds a second File for an image field, and deleting either one is enough."""
		for fieldname in ("logo", "banner"):
			for row in (0, 1):
				with self.subTest(fieldname, row=row):
					settings = store_settings(**{fieldname: private_file(picture("PNG")).file_url})
					settings.save()
					url = settings.get(fieldname)
					rows = frappe.get_all("File", {"file_url": url}, pluck="name", order_by="creation, name")
					self.assertEqual(len(rows), 2)
					frappe.delete_doc("File", rows[row], force=True)
					frappe.db.after_commit.run()
					self.assertFalse(public_file(url)[1])
					self.assertFalse(frappe.db.exists("File", {"file_url": url}))
					self.assertFalse(public_settings()[fieldname])

	# covers: AC-9
	def test_a_deleted_copy_comes_back_only_when_the_item_is_published_again(self):
		item = make_item(self.income, self.expense, image=private_file().file_url, show_in_store=1)
		delete_file(item.store_image, item.name)
		item.reload()
		self.assertIsNone(item.store_image)

		# An unrelated save must not put a picture the shop took down back online.
		item.rate = 75
		item.save()
		self.assertIsNone(item.store_image)

		item.show_in_store = 0
		item.save()
		item.show_in_store = 1
		item.save()
		self.assertTrue(public_file(item.store_image)[1])

	# covers: AC-9
	def test_a_failed_file_insert_leaves_no_public_bytes_behind(self):
		item = make_item(self.income, self.expense, image=private_file().file_url)
		folder = frappe.get_site_path("public", "files")
		before = set(os.listdir(folder))
		with patch("frappe.core.doctype.file.file.File.after_insert", side_effect=RuntimeError("No")):
			result = set_published([item.name], True)
		self.assertEqual(len(result["skipped"]), 1)
		self.assertEqual(set(os.listdir(folder)), before)

	# covers: AC-7, AC-9
	def test_messages_of_the_same_save_survive_the_image_copy(self):
		original = private_file()
		doc = frappe.new_doc("Books Item", name="Not Saved Yet", image=original.file_url)
		frappe.clear_messages()
		frappe.msgprint("Earlier message")
		images.public_url(doc, original.file_url)
		self.assertEqual(
			[frappe.parse_json(message).get("message") for message in frappe.message_log], ["Earlier message"]
		)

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

	# covers: AC-8, AC-9
	def test_a_failed_item_never_deletes_the_picture_another_published_item_uses(self):
		content = PNG + frappe.generate_hash(length=24).encode()
		shown = make_item(self.income, self.expense, image=private_file(content).file_url, show_in_store=1)
		failing = make_item(self.income, self.expense, image=private_file(content).file_url)
		with patch(f"{ITEM_CONTROLLER}.notifications.item_saved", side_effect=frappe.ValidationError("No")):
			result = set_published([failing.name], True)

		self.assertEqual(result["changed"], 0)
		row, on_disk = public_file(shown.store_image)
		self.assertEqual((row.is_private, on_disk), (0, True))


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
	def test_the_contrast_limit_is_4_5_to_1(self):
		# White on #767676 is 4.54 to 1, on #777777 it is 4.48 to 1.
		self.assertEqual(store_settings(brand_color="#767676").save().brand_color, "#767676")
		with self.assertRaisesRegex(frappe.ValidationError, "Pick a darker colour"):
			store_settings(brand_color="#777777").save()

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
		self.assertEqual(len(store_settings(store_tagline="x" * 140).save().store_tagline), 140)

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

	# covers: AC-11
	def test_a_print_logo_the_store_cannot_show_is_not_filled_in(self):
		frappe.db.set_single_value(DOCTYPE, "prefilled", 0)
		for content, name in ((SVG, "logo.svg"), (PNG + b"2" * images.MAX_BYTES, "huge.png")):
			with (
				self.subTest(name),
				self.change_settings("Books Print Settings", {"logo": private_file(content, name).file_url}),
			):
				settings = store_settings(store_name="Kilima", logo=None)
				settings.preview()
				self.assertFalse(settings.logo)
				settings.save()
				frappe.db.set_single_value(DOCTYPE, "prefilled", 0)

	# covers: AC-11, AC-18
	def test_the_privacy_text_is_at_most_5000_characters(self):
		with self.assertRaisesRegex(frappe.ValidationError, "at most 5000 characters"):
			store_settings(privacy_policy="x" * 5001).save()
