"""The Lipa Namba fallback on the customer site (specs 0034 and 0035): the `lipa_namba` block, `PaymentUnavailable`,
the cached payment image and the retired report flow.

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
from urllib.parse import quote

import frappe
import requests
from frappe.tests import IntegrationTestCase

import frappe_books.subscription as subscription
from frappe_books.patches import retire_lipa_namba_reports
from frappe_books.subscription import get_subscription, lipa_namba, start_checkout
from frappe_books.subscription.api import PaymentUnavailable, pull_state
from frappe_books.subscription.clock import DOCTYPE, current_clock, utc_now
from frappe_books.subscription.control import ControlSiteUnreachable
from frappe_books.subscription.lock import ALLOWED_METHODS
from frappe_books.subscription.state import apply_synced_state, syncing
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
		store_facts(last_yearly_price=0, **EMPTY)

	def test_a_tanzanian_site_gets_the_block_with_the_yearly_amount(self):
		# covers: spec 0035 AC-1, AC-6 (the plans cache amount)
		with tanzania():
			block = get_subscription()["lipa_namba"]
		self.assertEqual(
			(block["amount"], block["amount_text"], block["currency"]), (200000, "TZS 200,000", "TZS")
		)
		self.assertNotIn("pending", block)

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

	def test_a_pull_keeps_the_yearly_price_for_an_outage(self):
		# covers: AC-6 (`last_yearly_price` saved on a good pull, read when the plans are gone)
		with tanzania():
			pull_state()
		self.assertEqual(facts().last_yearly_price, 200000)
		with tanzania(ControlStub(error=requests.ConnectionError())):
			status = get_subscription()
		self.assertTrue(status["plans_error"])
		self.assertEqual(status["lipa_namba"]["amount"], 200000)

	def test_no_known_amount_gives_null(self):
		# covers: AC-6 (no cache, no saved price)
		with tanzania(ControlStub(error=requests.ConnectionError())):
			block = get_subscription()["lipa_namba"]
		self.assertIsNone(block["amount"])
		self.assertIsNone(block["amount_text"])

	def test_a_price_change_alone_is_saved_once(self):
		issued_at = utc_now()
		self.assertTrue(apply_synced_state({}, issued_at, 150000))
		self.assertFalse(apply_synced_state({}, issued_at, 180000))
		self.assertEqual(facts().last_yearly_price, 180000)

	def test_clickpesa_not_set_up_still_offers_the_block(self):
		# covers: AC-1 (no ClickPesa Yearly plan, no plans_error)
		with tanzania(ControlStub(plans=PAYPAL_ONLY)):
			status = get_subscription()
		self.assertEqual(status["plans"], [])
		self.assertIsNone(status["plans_error"])
		self.assertIsNotNone(status["lipa_namba"])


class IntegrationTestPaymentUnavailable(SubscriptionTestMixin, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		unlock_site()
		reset_last_synced()

	def test_clickpesa_outages_raise_payment_unavailable(self):
		# covers: AC-1 (unreachable, bad signature, a 503, no link, plan_not_offered, an unknown code)
		for stub in (
			ControlStub(error=requests.Timeout()),
			ControlStub(sign_with=b"wrong-secret-0123456789abcdef0123456"),
			ControlStub(status=503),
			ControlStub(checkout_url=None),
			ControlStub(refusal="plan_not_offered"),
			ControlStub(refusal="something_new"),
		):
			with self.subTest(stub=vars(stub)), tanzania(stub):
				self.assertRaises(PaymentUnavailable, start_checkout, "Yearly")

	def test_known_refusals_keep_their_message_and_no_fallback(self):
		# covers: AC-4
		for code, message in (
			("being_removed", "being removed"),
			("already_subscribed", "already have an active PayPal subscription"),
		):
			with self.subTest(code=code), tanzania(ControlStub(refusal=code)):
				with self.assertRaisesRegex(frappe.ValidationError, message) as raised:
					start_checkout("Yearly")
				self.assertNotIsInstance(raised.exception, ControlSiteUnreachable)

	def test_a_paypal_outage_is_the_plain_outage(self):
		with control_site(ControlStub(error=requests.Timeout()), country="Kenya"):
			with self.assertRaises(ControlSiteUnreachable) as raised:
				start_checkout("Yearly")
		self.assertNotIsInstance(raised.exception, PaymentUnavailable)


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
		store_facts(last_yearly_price=0, **EMPTY)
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
		store_facts(last_yearly_price=200000)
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

	def test_an_image_gives_the_full_panel_and_the_whatsapp_text(self):
		# covers: spec 0035 AC-2, AC-4 (exact template, public host, encoded), AC-6, AC-10
		self.pull(block())
		details = self.details()
		self.assertEqual(details["image_url"], f"/files/books-lipa-namba-{digest(PNG)[:12]}.png")
		self.assertEqual(details["alt"], f"Lipa Namba {NUMBER}, {ACCOUNT}")
		self.assertEqual((details["number"], details["account_name"]), (NUMBER, ACCOUNT))
		self.assertEqual((details["amount"], details["amount_text"]), (200000, "TZS 200,000"))
		message = "I paid TZS 200,000 by Lipa Namba for duka.rarebooks.app. My confirmation message:"
		self.assertEqual(details["whatsapp_url"], f"https://wa.me/{WHATSAPP}?text={quote(message, safe='')}")
		self.assertIsNone(details["support_email"])

	def test_an_outage_still_shows_the_cached_panel(self):
		# covers: spec 0035 AC-10 (control site down, site locked)
		self.pull(block())
		store_facts(trial_started_on=utc_now() - timedelta(days=40))
		with (
			tanzania(ControlStub(error=requests.ConnectionError())),
			patch.dict(frappe.conf, {"host_name": "https://duka.rarebooks.app"}),
		):
			status = get_subscription()
		self.assertTrue(status["plans_error"])
		self.assertEqual(status["lipa_namba"]["number"], NUMBER)
		self.assertEqual(status["lipa_namba"]["amount"], 200000)
		self.assertTrue(status["lipa_namba"]["whatsapp_url"])

	def test_the_whatsapp_link_keeps_only_digits(self):
		# covers: spec 0035 AC-4 (the number can never change the link's path or query)
		with patch.dict(frappe.conf, {"host_name": "https://duka.rarebooks.app"}):
			url = lipa_namba.whatsapp_url("+255 700/000?001#x", None)
			self.assertTrue(url.startswith("https://wa.me/255700000001?text="))
			self.assertIsNone(lipa_namba.whatsapp_url("not a number", None))

	def test_no_amount_drops_it_from_the_message(self):
		# covers: spec 0035 AC-4, AC-6
		self.pull(block())
		frappe.cache.delete_value("books_subscription_plans")
		store_facts(last_yearly_price=0)
		with tanzania():
			details = lipa_namba.details(current_clock(), "ClickPesa", [])
		self.assertIsNone(details["amount"])
		with patch.dict(frappe.conf, {"host_name": "https://duka.rarebooks.app"}):
			url = lipa_namba.whatsapp_url(WHATSAPP, None)
		message = "I paid by Lipa Namba for duka.rarebooks.app. My confirmation message:"
		self.assertEqual(url, f"https://wa.me/{WHATSAPP}?text={quote(message, safe='')}")

	def test_the_site_name_falls_back_to_the_frappe_site(self):
		# covers: spec 0035 AC-4 (never the request host)
		with patch.dict(frappe.conf, {"host_name": None}):
			self.assertEqual(lipa_namba.site_host(), frappe.local.site)

	def test_the_whatsapp_text_follows_the_user_language(self):
		# covers: spec 0035 AC-4 (translated with `_()` in the user's language), AC-14 (Swahili)
		self.pull(block())
		english = self.details()["whatsapp_url"]
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = "sw"
		swahili = self.details()["whatsapp_url"]
		message = "Nimelipa TZS 200,000 kwa Lipa Namba kwa ajili ya duka.rarebooks.app. Ujumbe wangu wa uthibitisho:"
		self.assertEqual(swahili, f"https://wa.me/{WHATSAPP}?text={quote(message, safe='')}")
		self.assertNotEqual(english, swahili)
		with patch.dict(frappe.conf, {"host_name": "https://duka.rarebooks.app"}):
			url = lipa_namba.whatsapp_url(WHATSAPP, None)
		message = "Nimelipa kwa Lipa Namba kwa ajili ya duka.rarebooks.app. Ujumbe wangu wa uthibitisho:"
		self.assertEqual(url, f"https://wa.me/{WHATSAPP}?text={quote(message, safe='')}")

	def test_no_image_gives_only_the_contact_buttons(self):
		# covers: spec 0035 AC-3 (no payment details; WhatsApp alone still shows), AC-4 (email line)
		with syncing():
			facts = self.facts()
			facts.lipa_namba_whatsapp = WHATSAPP
			facts.save(ignore_permissions=True)
		frappe.db.commit()
		details = self.details(books_support_email="help@example.com")
		self.assertEqual((details["image_url"], details["alt"], details["number"]), (None, None, None))
		self.assertTrue(details["whatsapp_url"].startswith(f"https://wa.me/{WHATSAPP}?text="))
		self.assertEqual(details["support_email"], "help@example.com")
		store_facts(lipa_namba_whatsapp=None)
		self.assertIsNone(self.details()["whatsapp_url"])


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
