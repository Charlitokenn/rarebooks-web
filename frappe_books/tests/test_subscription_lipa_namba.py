"""Lipa Namba on the customer site (specs 0035 and 0053): the `lipa_namba` block with its prices, the refused
checkout, the cached payment image and the retired report flow.

Every number here is made up: the real ones live only in the control site's settings (spec 0035 AC-5).
"""

import base64
import errno
import glob
import hashlib
import os
import time
from datetime import timedelta
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

import frappe_books.subscription as subscription
from frappe_books.patches import retire_lipa_namba_reports
from frappe_books.subscription import get_subscription, lipa_namba, start_checkout
from frappe_books.subscription.api import pull_state
from frappe_books.subscription.clock import DOCTYPE, utc_now
from frappe_books.subscription.lock import ALLOWED_METHODS
from frappe_books.subscription.state import apply_synced_state
from frappe_books.tests.subscription import (
	PLANS,
	ControlStub,
	SubscriptionTestMixin,
	control_site,
	error_log_count,
	make_user,
	managed_site,
	reset_last_synced,
	store_facts,
	unlock_site,
)

BOOKS_USER = "books-user-lipa@example.com"
BOOKS_MANAGER = "books-manager-lipa@example.com"
PAYPAL_ONLY = [plan for plan in PLANS if plan["provider"] == "PayPal"]
MONTHLY = {"billing_period": "Monthly", "amount": 40000, "amount_text": "TZS 40,000"}
YEARLY = {"billing_period": "Yearly", "amount": 400000, "amount_text": "TZS 400,000"}
NUMBER = "12345678"
ACCOUNT = "LIPA DUKA LA MFANO"
WHATSAPP = "255700000001"
PNG = b"\x89PNG\r\n\x1a\n" + b"made up png body"
JPEG = b"\xff\xd8\xff\xe0" + b"made up jpeg body"
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 made up"
REFUSED = "Books billing: Lipa Namba image refused"
NOT_WRITTEN = "Books billing: Lipa Namba image not written"
EMPTY = dict.fromkeys(
	(
		"lipa_namba_image_hash",
		"lipa_namba_image_url",
		"lipa_namba_number",
		"lipa_namba_account_name",
		"lipa_namba_whatsapp",
		"lipa_namba_refused_hash",
	)
)


def facts():
	return frappe.get_single(DOCTYPE)


def tanzania(stub=None):
	return control_site(stub or ControlStub(), country="Tanzania")


class IntegrationTestLipaNambaBlock(SubscriptionTestMixin, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(BOOKS_USER, "Books User")
		make_user(BOOKS_MANAGER, "Books Manager")

	def setUp(self):
		super().setUp()
		unlock_site()
		reset_last_synced()
		store_facts(last_monthly_price=0, last_yearly_price=0, **EMPTY)

	def test_a_tanzanian_site_gets_both_prices_and_the_saving(self):
		# covers: spec 0053 AC-5
		with tanzania():
			status = get_subscription()
		self.assertEqual(status["offered_provider"], "Lipa Namba")
		block = status["lipa_namba"]
		self.assertEqual((block["prices"], block["currency"]), ([MONTHLY, YEARLY], "TZS"))
		self.assertEqual(block["yearly_saving_text"], "Save TZS 80,000")

	def test_the_saving_needs_both_prices_and_a_real_saving(self):
		# covers: spec 0053 AC-5
		for monthly, yearly, expected in (
			(40000, 400000, "Save TZS 80,000"),
			(35000, 420000, None),
			(30000, 400000, None),
			(0, 400000, None),
			(40000, 0, None),
		):
			with self.subTest(monthly=monthly, yearly=yearly):
				prices = {"Monthly": monthly, "Yearly": yearly}
				self.assertEqual(lipa_namba.yearly_saving_text(prices), expected)

	def test_every_phase_that_can_pay_gets_the_block(self):
		# covers: spec 0053 AC-5
		today = frappe.utils.getdate()
		paid = {"provider": "Lipa Namba", "billing_period": "Monthly", "auto_renews": 0}
		cases = {
			"trial": {"trial_started_on": utc_now()},
			"prompt": {"trial_started_on": utc_now() - timedelta(days=22)},
			"locked": {"trial_started_on": utc_now() - timedelta(days=40)},
			"renew_soon": {**paid, "paid_until": today + timedelta(days=4)},
			"grace": {**paid, "paid_until": today - timedelta(days=3)},
			"lapsed": {**paid, "paid_until": today - timedelta(days=20)},
		}
		for phase, values in cases.items():
			with self.subTest(phase=phase):
				store_facts(**{"paid_until": None, "provider": None, "billing_period": None, **values})
				with tanzania():
					status = get_subscription()
				self.assertEqual(status["phase"], phase)
				self.assertEqual(status["lipa_namba"]["prices"], [MONTHLY, YEARLY])

	def test_a_paypal_site_never_gets_the_block(self):
		# covers: spec 0035 AC-1
		frappe.set_user(BOOKS_MANAGER)
		with control_site(ControlStub(), country="Kenya"):
			self.assertIsNone(get_subscription()["lipa_namba"])
		with control_site(ControlStub(), country=None):
			self.assertIsNone(get_subscription()["lipa_namba"])

	def test_the_key_is_null_wherever_the_fallback_does_not_apply(self):
		# covers: AC-4
		with tanzania():
			self.assertIsNone(get_subscription(with_plans=False)["lipa_namba"])
			frappe.set_user(BOOKS_USER)
			self.assertIsNone(get_subscription()["lipa_namba"])
			frappe.set_user("Administrator")
			store_facts(exempt=1)
			self.assertIsNone(get_subscription()["lipa_namba"])
			store_facts(
				exempt=0, paid_until=frappe.utils.add_days(frappe.utils.getdate(), 200), auto_renews=1
			)
			self.assertIsNone(get_subscription()["lipa_namba"])
		with managed_site(False):
			self.assertIsNone(get_subscription()["lipa_namba"])

	def test_the_key_is_null_while_a_paypal_first_charge_is_due_or_overdue(self):
		# covers: spec 0035 AC-1 (`subscription_starts_on` or `first_payment_overdue` set)
		paypal_waiting = {"paid_until": None, "provider": "PayPal", "auto_renews": 1}
		cases = (
			("subscription_starts_on", 21),  # day 22, the first charge day
			("first_payment_overdue", 22),  # day 23, that charge still missing
		)
		for flag, days in cases:
			with self.subTest(flag=flag):
				store_facts(**paypal_waiting, trial_started_on=utc_now() - timedelta(days=days))
				with tanzania():
					status = get_subscription()
				self.assertTrue(status[flag])
				self.assertIsNone(status["lipa_namba"])

	def test_a_pull_keeps_both_prices_for_an_outage(self):
		# covers: spec 0053 AC-6
		with tanzania():
			pull_state()
		self.assertEqual((facts().last_monthly_price, facts().last_yearly_price), (40000, 400000))
		with tanzania(ControlStub(error=requests.ConnectionError())):
			status = get_subscription()
		self.assertTrue(status["plans_error"])
		self.assertEqual(status["lipa_namba"]["prices"], [MONTHLY, YEARLY])
		self.assertEqual(status["lipa_namba"]["yearly_saving_text"], "Save TZS 80,000")

	def test_no_known_price_gives_an_empty_list(self):
		# covers: spec 0053 AC-6 (no cache, no saved price)
		with tanzania(ControlStub(error=requests.ConnectionError())):
			status = get_subscription()
		self.assertTrue(status["plans_error"])
		self.assertEqual(status["lipa_namba"]["prices"], [])
		self.assertIsNone(status["lipa_namba"]["yearly_saving_text"])

	def test_a_plan_turned_off_disappears_in_an_outage_too(self):
		# covers: spec 0053 AC-6 (a good pull stores 0 for a plan that isn't offered)
		with tanzania():
			pull_state()
		without_yearly = [plan for plan in PLANS if plan["amount"] != 400000]
		with tanzania(ControlStub(plans=without_yearly)):
			self.assertEqual(get_subscription()["lipa_namba"]["prices"], [MONTHLY])
		self.assertEqual((facts().last_monthly_price, facts().last_yearly_price), (40000, 0))
		with tanzania(ControlStub(error=requests.ConnectionError())):
			block = get_subscription()["lipa_namba"]
		self.assertEqual(block["prices"], [MONTHLY])
		self.assertIsNone(block["yearly_saving_text"])

	def test_a_changed_price_shows_once_the_plans_cache_ends(self):
		# covers: spec 0053 AC-4
		with tanzania():
			get_subscription()
		new_plans = [{**plan, "amount": 35000} if plan["amount"] == 40000 else plan for plan in PLANS]
		with tanzania(ControlStub(plans=new_plans)):
			block = get_subscription()["lipa_namba"]
		self.assertEqual(block["prices"][0]["amount_text"], "TZS 35,000")
		self.assertEqual(block["yearly_saving_text"], "Save TZS 20,000")

	def test_prices_are_saved_without_a_newer_state_and_a_push_leaves_them(self):
		# covers: spec 0053 AC-6
		issued_at = utc_now()
		stored = lambda: (facts().last_monthly_price, facts().last_yearly_price)  # noqa: E731
		self.assertTrue(apply_synced_state({}, issued_at, {"Monthly": 40000, "Yearly": 400000}))
		self.assertFalse(apply_synced_state({}, issued_at, {"Monthly": 35000, "Yearly": 0}))
		self.assertEqual(stored(), (35000, 0))
		self.assertTrue(apply_synced_state({}, issued_at + timedelta(seconds=1)))
		self.assertEqual(stored(), (35000, 0))

	def test_no_plan_offered_still_gives_the_panel(self):
		with tanzania(ControlStub(plans=PAYPAL_ONLY)):
			status = get_subscription()
		self.assertEqual((status["plans"], status["plans_error"]), ([], None))
		self.assertEqual(status["lipa_namba"]["prices"], [])


class IntegrationTestCheckoutRefused(SubscriptionTestMixin, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		unlock_site()
		reset_last_synced()

	def test_checkout_in_tanzania_is_refused_without_calling_billing(self):
		# covers: spec 0053 AC-7 (in every phase, an active one included)
		active = {"paid_until": frappe.utils.add_days(frappe.utils.getdate(), 200), "provider": "Lipa Namba"}
		for values in ({}, active):
			store_facts(**values)
			for period in ("Monthly", "Yearly"):
				stub = ControlStub()
				with self.subTest(values=values, period=period), tanzania(stub):
					with self.assertRaisesRegex(
						frappe.ValidationError, r"^Pay by Lipa Namba on the Subscription page\.$"
					):
						start_checkout(period)
					self.assertEqual(stub.calls, [])


def digest(content: bytes) -> str:
	return hashlib.sha256(content).hexdigest()


def block(content: bytes | None = PNG, *, with_image=True, **values) -> dict:
	"""An enabled `lipa_namba` block as the control site sends it, with the image unless `with_image` is False."""
	sent = {
		"enabled": True,
		"hash": digest(content) if content else None,
		"number": NUMBER,
		"account_name": ACCOUNT,
		"whatsapp_number": WHATSAPP,
	}
	if with_image and content:
		sent["image"] = base64.b64encode(content).decode()
	return {**sent, **values}


def cached_files() -> list[str]:
	return sorted(
		os.path.basename(path)
		for path in glob.glob(os.path.join(lipa_namba.files_folder(), "books-lipa-namba-*"))
	)


def remove_cached_files():
	for path in glob.glob(os.path.join(lipa_namba.files_folder(), "books-lipa-namba-*")):
		os.remove(path)


class LipaNambaCacheTestCase(SubscriptionTestMixin, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		unlock_site()
		reset_last_synced()
		store_facts(last_monthly_price=0, last_yearly_price=0, **EMPTY)
		remove_cached_files()
		self.addCleanup(remove_cached_files)

	def pull(self, sent_block=None, **stub_values) -> ControlStub:
		stub = ControlStub(lipa_namba=sent_block, **stub_values)
		with tanzania(stub):
			pull_state()
		frappe.db.commit()
		return stub

	def facts(self):
		frappe.clear_document_cache(DOCTYPE, DOCTYPE)
		return frappe.get_single(DOCTYPE)


class IntegrationTestImageCache(LipaNambaCacheTestCase):
	def test_a_first_pull_asks_with_null_and_caches_the_image(self):
		# covers: spec 0035 AC-8 (the key with null), AC-9 (checked, written, saved)
		stub = self.pull(block())
		self.assertIn("lipa_namba_hash", stub.calls[0][1])
		self.assertIsNone(stub.calls[0][1]["lipa_namba_hash"])
		name = f"books-lipa-namba-{digest(PNG)[:12]}.png"
		facts = self.facts()
		self.assertEqual(
			(
				facts.lipa_namba_image_hash,
				facts.lipa_namba_image_url,
				facts.lipa_namba_number,
				facts.lipa_namba_account_name,
				facts.lipa_namba_whatsapp,
			),
			(digest(PNG), f"/files/{name}", NUMBER, ACCOUNT, WHATSAPP),
		)
		self.assertEqual(cached_files(), [name])
		with open(lipa_namba.file_path(facts.lipa_namba_image_url), "rb") as file:
			self.assertEqual(file.read(), PNG)
		self.assertFalse(frappe.db.exists("File", {"file_url": f"/files/{name}"}))

	def test_the_next_pull_sends_the_cached_hash(self):
		# covers: spec 0035 AC-8
		self.pull(block())
		stub = self.pull(block(with_image=False))
		self.assertEqual(stub.calls[0][1]["lipa_namba_hash"], digest(PNG))
		self.assertEqual(self.facts().lipa_namba_image_hash, digest(PNG))

	def test_a_paypal_site_never_sends_the_key(self):
		# covers: spec 0035 AC-1, AC-8 (no key, so no block and no bytes)
		stub = ControlStub(lipa_namba=block())
		with control_site(stub, country="Kenya"):
			pull_state()
		self.assertNotIn("lipa_namba_hash", stub.calls[0][1])
		self.assertFalse(self.facts().lipa_namba_image_hash)
		self.assertEqual(cached_files(), [])

	def test_a_swap_writes_the_new_file_and_deletes_the_old_after_commit(self):
		# covers: spec 0035 AC-9 (each signature gives its extension; only the current file stays)
		self.pull(block())
		for content, extension in ((JPEG, "jpg"), (WEBP, "webp")):
			with self.subTest(extension=extension):
				self.pull(block(content))
				name = f"books-lipa-namba-{digest(content)[:12]}.{extension}"
				self.assertEqual(self.facts().lipa_namba_image_url, f"/files/{name}")
				self.assertEqual(cached_files(), [name])

	def test_a_rollback_keeps_the_old_file(self):
		# covers: spec 0035 AC-9 (deleted only after the commit)
		self.pull(block())
		with tanzania(ControlStub(lipa_namba=block(JPEG))):
			pull_state()
		self.assertEqual(len(cached_files()), 2)
		frappe.db.rollback()
		self.assertEqual(len(cached_files()), 2)
		self.assertEqual(self.facts().lipa_namba_image_hash, digest(PNG))

	def test_tampered_or_bad_bytes_are_refused_once(self):
		# covers: spec 0035 AC-9 (the old copy is kept, the hash refused, one error per refused hash)
		self.pull(block())
		cases = (
			("hash mismatch", block(PNG, hash=digest(b"other"))),
			("not a picture", block(b"GIF89a not allowed")),
			("too long", block(JPEG, image="A" * (lipa_namba.MAX_BASE64_LENGTH + 4))),
			("not base64", block(JPEG, image="***")),
		)
		for label, sent in cases:
			with self.subTest(label=label):
				before = error_log_count(REFUSED)
				self.pull(sent)
				facts = self.facts()
				self.assertEqual(
					(facts.lipa_namba_image_hash, facts.lipa_namba_refused_hash), (digest(PNG), sent["hash"])
				)
				self.assertEqual(error_log_count(REFUSED), before + 1)
				stub = self.pull(sent)
				self.assertEqual(stub.calls[0][1]["lipa_namba_hash"], sent["hash"])
				self.assertEqual(error_log_count(REFUSED), before + 1)
				self.assertEqual(cached_files(), [f"books-lipa-namba-{digest(PNG)[:12]}.png"])
				store_facts(lipa_namba_refused_hash=None)

	def test_a_later_good_hash_clears_the_refused_one(self):
		# covers: spec 0035 AC-9
		self.pull(block(b"GIF89a not allowed"))
		self.assertTrue(self.facts().lipa_namba_refused_hash)
		self.pull(block(JPEG))
		facts = self.facts()
		self.assertFalse(facts.lipa_namba_refused_hash)
		self.assertEqual(facts.lipa_namba_image_hash, digest(JPEG))

	def test_new_text_with_the_same_image_is_saved(self):
		# covers: spec 0035 AC-7, AC-9 (the number and WhatsApp follow the settings with no bytes)
		self.pull(block())
		self.pull(block(with_image=False, number="87654321", whatsapp_number="255700000002"))
		facts = self.facts()
		self.assertEqual((facts.lipa_namba_number, facts.lipa_namba_whatsapp), ("87654321", "255700000002"))
		self.assertEqual(facts.lipa_namba_image_hash, digest(PNG))

	def test_a_disk_error_keeps_the_old_image_and_the_pull(self):
		# covers: spec 0035 AC-9 (the pull never fails for the image; a full disk is not a bad image)
		self.pull(block())
		frappe.cache.delete_value(lipa_namba.WRITE_FAILED_KEY)
		before = error_log_count(NOT_WRITTEN)
		full = OSError(errno.ENOSPC, "No space left on device")
		for _attempt in range(2):
			with patch.object(lipa_namba.os, "replace", side_effect=full):
				self.pull(block(JPEG, number="87654321"))
		facts = self.facts()
		self.assertEqual(facts.lipa_namba_number, "87654321")
		self.assertEqual(
			(facts.lipa_namba_image_hash, facts.lipa_namba_refused_hash or None), (digest(PNG), None)
		)
		self.assertEqual(cached_files(), [f"books-lipa-namba-{digest(PNG)[:12]}.png"])
		self.assertEqual(error_log_count(NOT_WRITTEN), before + 1)
		# Not refused, so the next pull asks again and the new image arrives once the disk has room.
		stub = self.pull(block(JPEG))
		self.assertEqual(stub.calls[0][1]["lipa_namba_hash"], digest(PNG))
		self.assertEqual(self.facts().lipa_namba_image_hash, digest(JPEG))

	def test_cleanup_leaves_a_temp_file_another_pull_is_writing(self):
		# covers: spec 0035 AC-9 (only crash leftovers are deleted, not a write in progress)
		self.pull(block())
		folder = lipa_namba.files_folder()
		fresh = os.path.join(folder, f"{lipa_namba.TEMP_PREFIX}fresh")
		stale = os.path.join(folder, f"{lipa_namba.TEMP_PREFIX}stale")
		for path in (fresh, stale):
			with open(path, "wb") as file:
				file.write(b"partial")
		old = time.time() - lipa_namba.TEMP_MAX_AGE_SECONDS - 60
		os.utime(stale, (old, old))
		lipa_namba.remove_old_files()
		self.assertTrue(os.path.exists(fresh))
		self.assertFalse(os.path.exists(stale))

	def test_a_new_hash_with_no_bytes_keeps_the_old_image(self):
		# covers: spec 0035 AC-8 (the control site withheld bytes it couldn't vouch for)
		self.pull(block())
		self.pull(block(JPEG, with_image=False))
		self.assertEqual(self.facts().lipa_namba_image_hash, digest(PNG))

	def test_a_missing_or_malformed_block_changes_nothing(self):
		# covers: spec 0035 AC-9 (an older or rolled back control site)
		self.pull(block())
		for sent in (None, "broken", {"enabled": "yes"}, block(hash="not-a-hash", with_image=False)):
			with self.subTest(sent=sent):
				self.pull(sent)
				self.assertEqual(self.facts().lipa_namba_number, NUMBER)
				self.assertEqual(len(cached_files()), 1)

	def test_a_hash_in_the_wrong_shape_is_ignored_not_refused(self):
		# covers: spec 0035 AC-9 (`hash` must be 64 lowercase hex characters; a bad block changes nothing)
		self.pull(block())
		upper = digest(JPEG).upper()
		cases = (
			("upper case", block(JPEG, hash=upper)),
			("too short", block(JPEG, hash=digest(JPEG)[:63])),
			("no number", block(JPEG, number="  ")),
		)
		for label, sent in cases:
			with self.subTest(label=label):
				before = error_log_count(REFUSED)
				self.pull(sent)
				facts = self.facts()
				self.assertEqual(
					(
						facts.lipa_namba_image_hash,
						facts.lipa_namba_number,
						facts.lipa_namba_refused_hash or None,
					),
					(digest(PNG), NUMBER, None),
				)
				self.assertEqual(cached_files(), [f"books-lipa-namba-{digest(PNG)[:12]}.png"])
				self.assertEqual(error_log_count(REFUSED), before)

	def test_riff_bytes_that_are_not_webp_are_refused(self):
		# covers: spec 0035 AC-9 (WebP is `RIFF` and then `WEBP` at byte 8; a WAV is RIFF too)
		wav = b"RIFF\x10\x00\x00\x00WAVEfmt made up"
		self.pull(block())
		self.pull(block(wav))
		facts = self.facts()
		self.assertEqual(
			(facts.lipa_namba_image_hash, facts.lipa_namba_refused_hash), (digest(PNG), digest(wav))
		)
		self.assertEqual(cached_files(), [f"books-lipa-namba-{digest(PNG)[:12]}.png"])

	def test_disabled_settings_clear_the_fields_and_files(self):
		# covers: spec 0035 AC-3, AC-9
		self.pull(block())
		self.pull(
			{"enabled": False, "hash": None, "number": None, "account_name": None, "whatsapp_number": None}
		)
		facts = self.facts()
		self.assertEqual({field: facts.get(field) or None for field in EMPTY}, EMPTY)
		self.assertEqual(cached_files(), [])

	def test_a_state_that_is_not_newer_still_commits_the_block(self):
		# covers: spec 0035 AC-9 (saved apart from apply_synced_state, and committed)
		store_facts(last_monthly_price=40000, last_yearly_price=400000)
		reset_last_synced(utc_now() + timedelta(days=1))
		frappe.local.flags.commit = False
		with tanzania(ControlStub(lipa_namba=block())):
			pull_state()
		self.assertTrue(frappe.local.flags.commit)
		self.assertEqual(self.facts().lipa_namba_image_hash, digest(PNG))

	def test_a_file_deleted_by_hand_asks_again(self):
		# covers: spec 0035 AC-3 (no image), AC-8 (a null hash downloads it again)
		self.pull(block())
		remove_cached_files()
		self.assertFalse(lipa_namba.has_image(self.facts()))
		stub = self.pull(block())
		self.assertIsNone(stub.calls[0][1]["lipa_namba_hash"])
		self.assertEqual(len(cached_files()), 1)


class IntegrationTestDetails(LipaNambaCacheTestCase):
	def details(self, **conf):
		with tanzania(), patch.dict(frappe.conf, {"host_name": "https://duka.rarebooks.app", **conf}):
			return get_subscription()["lipa_namba"]

	def test_an_image_gives_the_full_panel(self):
		# covers: spec 0035 AC-2, spec 0053 AC-5
		self.pull(block())
		self.assertEqual(
			self.details(),
			{
				"image_url": f"/files/books-lipa-namba-{digest(PNG)[:12]}.png",
				"alt": f"Lipa Namba {NUMBER}, {ACCOUNT}",
				"number": NUMBER,
				"account_name": ACCOUNT,
				"currency": "TZS",
				"prices": [MONTHLY, YEARLY],
				"yearly_saving_text": "Save TZS 80,000",
				"support_email": None,
			},
		)

	def test_an_outage_still_shows_the_cached_panel(self):
		# covers: spec 0035 AC-10 (control site down, site locked), spec 0053 AC-6
		self.pull(block())
		store_facts(trial_started_on=utc_now() - timedelta(days=40))
		with tanzania(ControlStub(error=requests.ConnectionError())):
			status = get_subscription()
		self.assertTrue(status["plans_error"])
		self.assertEqual(status["lipa_namba"]["number"], NUMBER)
		self.assertEqual(status["lipa_namba"]["prices"], [MONTHLY, YEARLY])

	def test_the_saving_follows_the_user_language(self):
		# covers: spec 0053 AC-21
		self.pull(block())
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = "sw"
		self.assertEqual(self.details()["yearly_saving_text"], "Okoa TZS 80,000")

	def test_no_image_gives_the_prices_and_the_support_email(self):
		# covers: spec 0035 AC-3, spec 0053 AC-6 (no payment details, the prices still show)
		details = self.details(books_support_email="help@example.com")
		self.assertEqual((details["image_url"], details["alt"], details["number"]), (None, None, None))
		self.assertEqual(details["prices"], [MONTHLY, YEARLY])
		self.assertEqual(details["support_email"], "help@example.com")


class IntegrationTestRetiredReport(LipaNambaCacheTestCase):
	def test_the_report_method_is_gone(self):
		# covers: spec 0035 AC-11 (method, re-export and lock allowlist entry)
		self.assertFalse(hasattr(subscription, "report_lipa_namba"))
		self.assertNotIn("frappe_books.subscription.report_lipa_namba", ALLOWED_METHODS)
		self.assertFalse(hasattr(lipa_namba, "normalize_reference"))

	def test_the_patch_clears_the_retired_fields(self):
		# covers: spec 0035 AC-11
		store_facts(lipa_namba_reference="QAB12CD34E", lipa_namba_reported_on=utc_now())
		retire_lipa_namba_reports.execute()
		facts = self.facts()
		self.assertFalse(facts.lipa_namba_reference)
		self.assertFalse(facts.lipa_namba_reported_on)
		meta = frappe.get_meta(DOCTYPE)
		self.assertTrue(meta.get_field("lipa_namba_reference").hidden)
		self.assertTrue(meta.get_field("lipa_namba_reported_on").hidden)

	def test_a_newer_paid_until_no_longer_touches_them(self):
		apply_synced_state({"paid_until": str(frappe.utils.add_days(frappe.utils.getdate(), 365))}, utc_now())
		self.assertTrue(self.facts().paid_until)
