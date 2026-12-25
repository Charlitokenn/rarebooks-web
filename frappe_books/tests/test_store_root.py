"""Who the root address belongs to: Frappe, the open store or its closed page (spec 0041)."""

from unittest.mock import patch

import frappe

from frappe_books.store.pages import root_state
from frappe_books.tests.store_site import SETTINGS, StoreSiteTestCase, fetch
from frappe_books.tests.subscription import (
	SubscriptionTestMixin,
	lock_site,
	login_sid,
	make_user,
	managed_site,
	unlock_site,
)

MANAGER = "books-store-root@example.com"
STORE_PATHS = (
	"/group/x",
	"/group/_more",
	"/item",
	"/item/x",
	"/item/x/y",
	"/search",
	"/search?q=ab",
	"/policies/privacy",
	"/cart",
	"/cart/x",
	"/checkout",
)
CLOSED_LINE = "This store is closed right now."


class IntegrationTestStoreRoot(SubscriptionTestMixin, StoreSiteTestCase):
	def setUp(self):
		super().setUp()
		make_user(MANAGER, "Books Manager")
		self.commit()

	def assert_frappes_own_answers(self):
		"""Recorded on the test site before the store pages existed: status, `Location` and Frappe's page."""
		for sid, page in ((None, "login"), (login_sid(MANAGER), "desk")):
			with self.subTest(page):
				response = fetch("/", sid)
				self.assertEqual(
					(response.status_code, response.headers.get("Location"), response.headers["X-Page-Name"]),
					(200, None, page),
				)
				for path in STORE_PATHS:
					response = fetch(path, sid)
					self.assertEqual((response.status_code, response.headers["X-Page-Name"]), (404, "404"))

	# covers: AC-1, AC-2
	def test_a_site_that_never_opened_a_store_answers_as_before(self):
		self.never_opened()
		self.assertEqual(root_state(), "default")
		self.assert_frappes_own_answers()

	# covers: AC-1
	def test_a_store_never_saved_is_default_and_no_error(self):
		frappe.db.delete("Singles", {"doctype": SETTINGS})
		self.commit()
		self.assertEqual(root_state(), "default")
		self.assertEqual(fetch("/").headers["X-Page-Name"], "login")

	# covers: spec 0045 AC-20
	def test_the_old_flag_does_nothing(self):
		for value in (None, 0, 1):
			with self.subTest(value), patch.dict(frappe.local.conf, {"books_store_preview": value}):
				self.assertEqual(root_state(), "open")
		self.never_opened()
		with patch.dict(frappe.local.conf, {"books_store_preview": 1}):
			self.assertEqual(root_state(), "default")

	# covers: spec 0045 AC-20
	def test_the_first_opening_clears_the_cache_once_saved(self):
		self.never_opened()
		with patch("frappe.clear_cache") as clear:
			settings = frappe.get_single(SETTINGS)
			settings.store_enabled = 1
			settings.save()
			self.assertFalse(clear.called)
			self.commit()
			self.assertEqual(clear.call_count, 1)
			settings.reload()
			settings.store_tagline = "Open"
			settings.save()
			self.commit()
		self.assertEqual(clear.call_count, 1)

	# covers: AC-2
	def test_a_page_missing_before_the_store_opened_shows_once_it_opens(self):
		self.item("Loose Nail")
		self.never_opened()
		for _ in range(2):
			self.assertEqual(fetch("/group/_more").status_code, 404)
		self.save_store()
		self.assertEqual(fetch("/group/_more").status_code, 200)

	# covers: AC-3
	def test_a_store_once_opened_stays_marked_whatever_a_client_sends(self):
		self.never_opened()
		settings = frappe.get_single(SETTINGS)
		settings.store_ever_opened = 1
		settings.save()
		self.assertEqual(settings.store_ever_opened, 0)
		settings.store_enabled = 1
		settings.save()
		self.assertEqual(settings.store_ever_opened, 1)
		settings.update({"store_enabled": 0, "store_ever_opened": 0})
		settings.save()
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "store_ever_opened"), 1)

	# covers: AC-4, AC-21
	def test_off_and_locked_show_the_same_closed_page_everywhere(self):
		self.item("Hidden Hammer")
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			locked = fetch("/")
			self.assertEqual({fetch(path).get_data() for path in STORE_PATHS}, {locked.get_data()})
			unlock_site()
			self.assertNotIn(CLOSED_LINE, fetch("/").get_data(as_text=True))
		frappe.db.set_single_value(SETTINGS, "store_enabled", 0)
		self.commit()
		off = fetch("/")
		self.assertEqual({fetch(path).get_data() for path in STORE_PATHS}, {off.get_data()})
		self.assertEqual(locked.get_data(), off.get_data())
		self.assertEqual((locked.status_code, off.status_code), (200, 200))

		html = off.get_data(as_text=True)
		self.assertIn(CLOSED_LINE, html)
		self.assertIn("Kilima Hardware", html)
		self.assertIn('<meta name="robots" content="noindex">', html)
		self.assertIn('href="https://wa.me/255712345678"', html)
		self.assertNotIn("Hidden Hammer", html)
		self.assertNotIn("<script", html)

	# covers: AC-4
	def test_a_closed_store_with_no_name_or_number_shows_the_company(self):
		frappe.db.set_single_value(
			SETTINGS, {"store_enabled": 0, "store_name": None, "whatsapp_number": None}
		)
		self.commit()
		company = frappe.db.get_single_value("Books Print Settings", "company_name")
		html = fetch("/").get_data(as_text=True)
		self.assertIn(f"<h1>{frappe.utils.escape_html(company or 'Online Store')}</h1>", html)
		self.assertNotIn("wa.me", html)

	# covers: AC-2
	def test_only_reads_of_store_paths_are_claimed(self):
		for path in (
			"/login",
			"/books",
			"/api/method/ping",
			"/groups/x",
			"/items/x",
			"/searching",
			"/policy",
		):
			with self.subTest(path):
				self.assertNotIn("Kilima Hardware", fetch(path).get_data(as_text=True))
		self.assertNotIn("Kilima Hardware", fetch("/", method="post").get_data(as_text=True))
		head = fetch("/", method="head")
		self.assertEqual((head.status_code, head.get_data()), (200, b""))

	# covers: AC-1
	def test_frappes_own_message_page_is_never_replaced_by_the_store(self):
		self.assertEqual(fetch("/").headers.get("X-Page-Name"), None)
		conf = {"maintenance_mode": 1, "allow_reads_during_maintenance": 0}
		get_conf = frappe.get_site_config

		def in_maintenance(*args, **kwargs):
			return frappe._dict(get_conf(*args, **kwargs), **conf)

		with patch("frappe.get_site_config", in_maintenance):
			for path in ("/", *STORE_PATHS):
				with self.subTest(path):
					response = fetch(path)
					self.assertEqual(response.status_code, 503)
					self.assertIn("The system is being updated", response.get_data(as_text=True))

	# covers: AC-4, AC-15
	def test_a_closed_store_looks_the_same_to_staff(self):
		frappe.db.set_single_value(SETTINGS, "store_enabled", 0)
		self.commit()
		guest = fetch("/").get_data(as_text=True)
		self.assertIn(CLOSED_LINE, guest)
		self.assertEqual(fetch("/", login_sid(MANAGER)).get_data(as_text=True), guest)

	# covers: AC-4
	def test_a_store_turned_on_again_opens(self):
		self.item("Loose Nail")
		self.save_store(store_enabled=0)
		self.assertEqual(root_state(), "closed")
		self.save_store()
		self.assertEqual(root_state(), "open")
		self.assertIn("Loose Nail", fetch("/").get_data(as_text=True))
