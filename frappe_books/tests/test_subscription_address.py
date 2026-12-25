"""The temporary `.frappe.cloud` address and the move to the primary address (spec 0038 AC-6 to AC-11, AC-10a).

Requests run through Frappe's WSGI app in their own thread, which reloads the site config, so these tests patch
module functions (`address.primary_host`, `clock.is_managed`) rather than `frappe.conf`.
"""

import threading
from contextlib import ExitStack
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import frappe
from frappe.tests import IntegrationTestCase
from frappe.tests.test_api import make_request
from frappe.utils import get_test_client

from frappe_books.boot import extend_bootinfo
from frappe_books.subscription import address
from frappe_books.subscription.lock import ALLOWED_METHODS
from frappe_books.tests.subscription import (
	SubscriptionTestMixin,
	lock_site,
	login_sid,
	make_user,
	managed_site,
)

PRIMARY = "https://acme.rarebooks.cc"
PRIMARY_NAME = "acme.rarebooks.cc"
USER = "books-address-move@example.com"
TAKE = "/api/method/frappe_books.subscription.address.take_move"
# A client without a shared cookie jar: each request sends only the session it is given.
CLIENT = get_test_client(use_cookies=False)


def request(method: str, path: str, host: str | None = None, sid: str | None = None, headers=None, **kwargs):
	"""One request on `host` (the site's own name by default), as a browser on that address would send it."""
	host = host or frappe.local.site
	# The test client sends `Host: localhost` for a full URL, so the host goes in the header, as a browser's would.
	all_headers = {"X-Frappe-Site-Name": frappe.local.site, "Host": host, **(headers or {})}
	if sid:
		all_headers["Cookie"] = f"sid={sid}"
	return make_request(
		target=getattr(CLIENT, method),
		args=(path,),
		kwargs={"headers": all_headers, **kwargs},
	)


def token_of(location: str) -> str:
	return parse_qs(urlsplit(location).query)["token"][0]


def session_sid(response) -> str | None:
	for cookie in response.headers.getlist("Set-Cookie"):
		if cookie.startswith("sid="):
			return cookie.split(";")[0].removeprefix("sid=")
	return None


class AddressTestCase(SubscriptionTestMixin, IntegrationTestCase):
	primary = PRIMARY

	def setUp(self):
		super().setUp()
		self.stack = ExitStack()
		self.addCleanup(self.stack.close)
		self.stack.enter_context(managed_site())
		self.stack.enter_context(
			patch("frappe_books.subscription.address.primary_host", lambda: self.primary)
		)
		frappe.cache.delete_keys("rl:")
		make_user(USER, "Books User")
		frappe.db.set_value("User", USER, "enabled", 1)
		frappe.db.commit()


class IntegrationTestAddressValues(IntegrationTestCase):
	def test_the_primary_host_is_the_host_name_only_when_it_is_not_the_pool_name(self):
		# covers: AC-8 (moved from onboarding, spec 0014 AC-23)
		cases = {
			None: None,
			frappe.local.site: None,
			f"https://{frappe.local.site}": None,
			PRIMARY_NAME: PRIMARY,
			PRIMARY: PRIMARY,
		}
		for host_name, expected in cases.items():
			with self.subTest(host_name=host_name), patch.dict(frappe.local.conf, {"host_name": host_name}):
				self.assertEqual(address.primary_host(), expected)
				self.assertEqual(address.current_host(), expected or f"https://{frappe.local.site}")

	def test_only_a_bare_lowercase_host_is_stored_as_the_planned_host(self):
		# covers: AC-6
		self.addCleanup(lambda: frappe.db.set_default(address.PLANNED_HOST_DEFAULT, None))
		for bad in (None, 42, "", "Acme.rarebooks.cc", "https://acme.rarebooks.cc", "acme.rarebooks.cc:443"):
			with self.subTest(bad=bad):
				address.store_planned_host(bad)
				self.assertIsNone(frappe.db.get_default(address.PLANNED_HOST_DEFAULT))
		for bad in ("acme.rarebooks.cc.", "acme", "-acme.rarebooks.cc", "a" * 64 + ".cc"):
			with self.subTest(bad=bad):
				address.store_planned_host(bad)
				self.assertIsNone(frappe.db.get_default(address.PLANNED_HOST_DEFAULT))
		address.store_planned_host(PRIMARY_NAME)
		self.assertEqual(frappe.db.get_default(address.PLANNED_HOST_DEFAULT), PRIMARY_NAME)

	def test_a_move_path_stays_on_this_site(self):
		# covers: AC-10
		keep = ("/books", "/books/sales-invoice/SINV-0001?tab=items", "/app/user")
		for path in keep:
			with self.subTest(path=path):
				self.assertEqual(address._safe_path(path), path)
		for path in (
			None,
			"",
			"books",
			"//evil.example.com/books",
			"/\\evil.example.com",
			"/books?next=https://evil.example.com",
			"https://evil.example.com/books",
			"/books/\r\nSet-Cookie: x=1",
			"/" + "a" * 2000,
		):
			with self.subTest(path=path):
				self.assertEqual(address._safe_path(path), "/books")

	def test_the_move_methods_run_on_a_locked_site(self):
		# covers: AC-10a
		for name in ("take_move", "start_move", "primary_address"):
			self.assertIn(f"frappe_books.subscription.address.{name}", ALLOWED_METHODS)


class IntegrationTestAddressBoot(AddressTestCase):
	def boot(self) -> dict:
		bootinfo = frappe._dict()
		extend_bootinfo(bootinfo)
		return bootinfo.books

	def test_a_hosted_site_boots_with_its_addresses(self):
		# covers: AC-11
		self.addCleanup(lambda: frappe.db.set_default(address.PLANNED_HOST_DEFAULT, None))
		frappe.db.set_default(address.PLANNED_HOST_DEFAULT, PRIMARY_NAME)
		self.assertEqual(self.boot()["address"], {"primary_host": PRIMARY, "planned_host": PRIMARY_NAME})
		self.primary = None
		frappe.db.set_default(address.PLANNED_HOST_DEFAULT, None)
		self.assertEqual(self.boot()["address"], {"primary_host": None, "planned_host": None})

	def test_a_site_that_is_not_hosted_gets_no_address_block(self):
		# covers: AC-11
		with managed_site(False):
			self.assertIsNone(self.boot()["address"])


class IntegrationTestRedirect(AddressTestCase):
	def assert_moved(self, response, location: str):
		self.assertEqual(response.status_code, 302, response.get_data()[:300])
		self.assertEqual(response.headers["Location"], location)
		self.assertIn("no-store", response.headers["Cache-Control"])
		self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")

	def test_a_guest_page_on_the_temporary_address_moves_with_its_path_and_query(self):
		# covers: AC-9 (a plain redirect with no token for a Guest)
		for path in (
			"/",
			"/login",
			"/books",
			"/app",
			"/books/sales-invoice?tab=items",
			"/app/user/x",
			"/checkout",
			"/checkout/",
			"/order/" + "0" * 32,
		):
			with self.subTest(path=path):
				self.assert_moved(request("get", path), PRIMARY + path)

	def test_a_password_link_made_before_the_move_keeps_its_key(self):
		# covers: AC-7, AC-9 (the query is kept, and both addresses share one database)
		self.assert_moved(
			request("get", "/update-password?key=abc123"), f"{PRIMARY}/update-password?key=abc123"
		)

	def test_the_checkout_return_on_the_old_name_keeps_its_query(self):
		# covers: AC-9 (spec 0012 AC-9: the control site sends the buyer back to `get_url(RETURN_PATH)`)
		path = "/books/subscription?checkout=returned"
		self.assert_moved(request("get", path), PRIMARY + path)

	def test_a_head_and_a_prefetch_get_a_plain_redirect_even_when_signed_in(self):
		# covers: AC-9
		sid = login_sid(USER)
		self.assert_moved(request("head", "/books", sid=sid), f"{PRIMARY}/books")
		for header in ({"Sec-Purpose": "prefetch;prerender"}, {"Purpose": "prefetch"}):
			with self.subTest(header=header):
				self.assert_moved(request("get", "/books", sid=sid, headers=header), f"{PRIMARY}/books")

	def test_api_assets_files_and_the_service_worker_are_served_on_the_old_name(self):
		# covers: AC-9 (the control site's calls and the PWA files never move)
		for method, path in (
			("get", "/api/method/ping"),
			("post", "/api/method/ping"),
			("get", "/api/v2/method/ping"),
			("get", "/assets/frappe_books/books-icon.png"),
			("get", "/files/nothing-here.png"),
			("get", "/private/files/nothing-here.png"),
			("get", "/books/sw.js"),
			("get", "/books/manifest.webmanifest"),
			("post", "/login"),
		):
			with self.subTest(method=method, path=path):
				response = request(method, path)
				self.assertNotEqual(response.status_code, 302, response.headers.get("Location"))

	def test_nothing_moves_without_a_primary_address_on_another_host_or_off_hosting(self):
		# covers: AC-8, AC-9
		self.assertNotEqual(request("get", "/login", host=PRIMARY_NAME).status_code, 302, "already there")
		self.assertNotEqual(request("get", "/login", host=f"www.{frappe.local.site}").status_code, 302)
		with managed_site(False):
			self.assertNotEqual(request("get", "/login").status_code, 302, "not hosted")
		self.primary = None
		self.assertNotEqual(request("get", "/login").status_code, 302, "no primary address yet")

	def test_a_port_on_the_temporary_host_is_dropped(self):
		# covers: AC-8
		self.assert_moved(request("get", "/login", host=f"{frappe.local.site}:8000"), f"{PRIMARY}/login")


class IntegrationTestHandover(AddressTestCase):
	def move(self, path: str = "/books/item?x=1") -> str:
		"""A signed in page on the old name: the redirect's move URL."""
		response = request("get", path, sid=login_sid(USER))
		self.assertEqual(response.status_code, 302, response.get_data()[:300])
		location = response.headers["Location"]
		self.assertTrue(location.startswith(f"{PRIMARY}{TAKE}?token="), location)
		return location

	def take(self, location: str, host: str = PRIMARY_NAME):
		return request("get", f"{TAKE}?token={token_of(location)}", host=host)

	def logged_user(self, sid: str | None) -> str:
		answer = request("get", "/api/method/frappe.auth.get_logged_user", host=PRIMARY_NAME, sid=sid)
		return (answer.json or {}).get("message") or "Guest"

	def test_a_signed_in_page_lands_signed_in_on_the_stored_path(self):
		# covers: AC-9, AC-10 (the session is checked from a second request, so an uncommitted one fails)
		taken = self.take(self.move("/books/item?x=1"))
		self.assertEqual(taken.status_code, 302)
		self.assertEqual(taken.headers["Location"], f"{PRIMARY}/books/item?x=1")
		self.assertIn("no-store", taken.headers["Cache-Control"])
		self.assertEqual(taken.headers["Referrer-Policy"], "no-referrer")
		self.assertEqual(self.logged_user(session_sid(taken)), USER)

	def test_a_token_is_used_once(self):
		# covers: AC-10
		location = self.move()
		self.assertEqual(self.take(location).headers["Location"], f"{PRIMARY}/books/item?x=1")
		again = self.take(location)
		self.assertEqual(again.headers["Location"], f"{PRIMARY}/login")
		self.assertEqual(self.logged_user(session_sid(again)), "Guest")

	def test_refused_tokens_land_on_login_signed_out(self):
		# covers: AC-10 (expired, unknown, taken on the old name, disabled user)
		expired = self.move()
		frappe.cache.delete(address._move_key(token_of(expired)))
		on_old_name = self.move()
		cases = {
			"expired": self.take(expired),
			"unknown": request("get", f"{TAKE}?token=not-a-token", host=PRIMARY_NAME),
			"missing": request("get", TAKE, host=PRIMARY_NAME),
			"old name": self.take(on_old_name, host=frappe.local.site),
		}
		disabled = self.move()
		frappe.db.set_value("User", USER, "enabled", 0)
		frappe.db.commit()
		cases["disabled"] = self.take(disabled)
		for case, response in cases.items():
			with self.subTest(case=case):
				self.assertEqual(response.status_code, 302)
				self.assertEqual(response.headers["Location"], f"{PRIMARY}/login")
				self.assertEqual(self.logged_user(session_sid(response)), "Guest")

	def test_two_concurrent_takes_sign_in_once(self):
		# covers: AC-10 (GETDEL: only one request ever reads the token)
		location = self.move()
		results = []
		# Built here: the two threads below have no Frappe site of their own, only the WSGI call.
		path = f"{TAKE}?token={token_of(location)}"
		headers = {"X-Frappe-Site-Name": frappe.local.site, "Host": PRIMARY_NAME}

		def take():
			response = CLIENT.get(path, headers=headers)
			response.get_data()
			results.append(response)

		threads = [threading.Thread(target=take) for _ in range(2)]
		for thread in threads:
			thread.start()
		for thread in threads:
			thread.join()
		landed = sorted(response.headers["Location"] for response in results)
		self.assertEqual(landed, [f"{PRIMARY}/books/item?x=1", f"{PRIMARY}/login"])

	def test_the_move_works_on_a_locked_site(self):
		# covers: AC-10a
		lock_site()
		taken = self.take(self.move())
		self.assertEqual(taken.headers["Location"], f"{PRIMARY}/books/item?x=1")
		self.assertEqual(self.logged_user(session_sid(taken)), USER)

	def test_start_move_makes_a_move_url_for_the_caller(self):
		# covers: AC-10, AC-12
		sid = login_sid(USER)
		answer = request(
			"post",
			"/api/method/frappe_books.subscription.address.start_move",
			sid=sid,
			json={"path": "/books/customer?q=1"},
		)
		self.assertEqual(answer.status_code, 200, answer.get_data()[:300])
		taken = self.take(answer.json["message"]["url"])
		self.assertEqual(taken.headers["Location"], f"{PRIMARY}/books/customer?q=1")
		self.assertEqual(self.logged_user(session_sid(taken)), USER)

	def test_start_move_refuses_a_guest_and_a_site_with_no_primary_address(self):
		# covers: AC-10
		frappe.set_user(USER)
		self.addCleanup(frappe.set_user, "Administrator")
		self.primary = None
		with self.assertRaises(address.NoPrimaryAddress):
			address.start_move("/books")
		self.primary = PRIMARY
		with managed_site(False), self.assertRaises(address.NoPrimaryAddress):
			address.start_move("/books")
		self.assertEqual(urlsplit(address.start_move("//evil.example.com")["url"]).hostname, PRIMARY_NAME)
		guest = request("post", "/api/method/frappe_books.subscription.address.start_move", json={})
		self.assertEqual(guest.status_code, 403)

	def test_primary_address_answers_signed_in_users_only(self):
		# covers: AC-12
		path = "/api/method/frappe_books.subscription.address.primary_address"
		answer = request("get", path, sid=login_sid(USER))
		self.assertEqual(answer.json["message"], {"primary_host": PRIMARY})
		self.assertEqual(request("get", path).status_code, 403)
