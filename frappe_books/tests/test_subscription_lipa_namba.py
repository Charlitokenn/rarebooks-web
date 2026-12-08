"""The Lipa Namba fallback on the customer site (spec 0034): the `lipa_namba` block, `PaymentUnavailable` and
`report_lipa_namba`."""

from datetime import timedelta
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from frappe_books.subscription import get_subscription, report_lipa_namba, start_checkout
from frappe_books.subscription.api import PaymentUnavailable, pull_state
from frappe_books.subscription.clock import DOCTYPE, utc_now
from frappe_books.subscription.control import ControlSiteUnreachable
from frappe_books.subscription.lipa_namba import ACCOUNT_NAME, NETWORK, NUMBER
from frappe_books.subscription.state import apply_synced_state
from frappe_books.tests.subscription import (
	PLANS,
	ControlStub,
	SubscriptionTestMixin,
	call,
	control_site,
	exc_type,
	lock_site,
	login_sid,
	make_user,
	managed_site,
	reset_last_synced,
	store_facts,
	unlock_site,
)

BOOKS_USER = "books-user-lipa@example.com"
BOOKS_MANAGER = "books-manager-lipa@example.com"
UNSENT = "We couldn't send your transaction ID. Send it to us in the support chat."
NOT_OFFERED = "Lipa Namba isn't offered for this site."
BAD_ID = "Enter the transaction ID from your M-Pesa message"
PAYPAL_ONLY = [plan for plan in PLANS if plan["provider"] == "PayPal"]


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
		store_facts(last_yearly_price=0, lipa_namba_reference=None, lipa_namba_reported_on=None)

	def test_a_tanzanian_site_gets_the_details_and_the_yearly_amount(self):
		# covers: AC-1 (the details the panel shows), AC-5 (from the server), AC-6 (the plans cache amount)
		with tanzania():
			block = get_subscription()["lipa_namba"]
		self.assertEqual(
			(block["network"], block["number"], block["account_name"]), (NETWORK, NUMBER, ACCOUNT_NAME)
		)
		self.assertEqual((block["amount"], block["currency"]), (200000, "TZS"))
		self.assertFalse(block["pending"])
		self.assertIsNone(block["reported_reference"])

	def test_a_paypal_site_never_gets_the_block_and_cannot_report(self):
		# covers: AC-3
		frappe.set_user(BOOKS_MANAGER)
		stub = ControlStub()
		with control_site(stub, country="Kenya"):
			self.assertIsNone(get_subscription()["lipa_namba"])
			self.assertRaisesRegex(frappe.ValidationError, NOT_OFFERED, report_lipa_namba, "QAB12CD34E")
		with control_site(ControlStub(), country=None):
			self.assertIsNone(get_subscription()["lipa_namba"])
		self.assertNotIn("rarebooks_control.api.report_lipa_namba", [method for method, _ in stub.calls])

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
			self.assertIsNone(get_subscription()["lipa_namba"]["amount"])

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


class IntegrationTestReportLipaNamba(SubscriptionTestMixin, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(BOOKS_USER, "Books User")
		make_user(BOOKS_MANAGER, "Books Manager")

	def setUp(self):
		super().setUp()
		lock_site()
		reset_last_synced()
		store_facts(lipa_namba_reference=None, lipa_namba_reported_on=None)

	def test_a_trimmed_lowercase_id_is_sent_and_kept(self):
		# covers: AC-7 (normalized), AC-9 (saved and shown as pending)
		frappe.set_user(BOOKS_MANAGER)
		stub = ControlStub()
		with tanzania(stub):
			result = report_lipa_namba(" qab12cd34e ")
			block = get_subscription()["lipa_namba"]
		method, body = stub.calls[0]
		self.assertEqual(method, "rarebooks_control.api.report_lipa_namba")
		self.assertEqual(body["transaction_id"], "QAB12CD34E")
		self.assertIn("company_name", body)
		self.assertEqual(result["reference"], "QAB12CD34E")
		self.assertEqual(facts().lipa_namba_reference, "QAB12CD34E")
		self.assertEqual((block["reported_reference"], block["pending"]), ("QAB12CD34E", True))
		self.assertTrue(facts().trial_started_on)
		self.assertFalse(facts().paid_until)

	def test_a_bad_id_is_refused_before_any_call(self):
		# covers: AC-7
		stub = ControlStub()
		with tanzania(stub):
			for value in ("abc", "QAB12CD34E1X2", "Confirmed. QAB12CD34E sent", "QAB-12CD34", ""):
				with self.subTest(value=value):
					self.assertRaisesRegex(frappe.ValidationError, BAD_ID, report_lipa_namba, value)
		self.assertEqual(stub.calls, [])

	def test_an_unreachable_control_site_saves_nothing(self):
		# covers: AC-8
		for stub in (ControlStub(error=requests.ConnectionError()), ControlStub(status=404)):
			with self.subTest(stub=vars(stub)), tanzania(stub):
				with self.assertRaisesRegex(ControlSiteUnreachable, UNSENT):
					report_lipa_namba("QAB12CD34E")
			self.assertFalse(facts().lipa_namba_reference)

	def test_each_refusal_has_its_message(self):
		# covers: AC-7 (`reference_used`, `too_many_reports`), AC-8 (the chat cases are ControlSiteUnreachable)
		for code, message, chat in (
			("reference_used", "already used", False),
			("too_many_reports", "several transaction IDs", False),
			("being_removed", "being removed", False),
			("plan_not_offered", "isn't set up yet", True),
			("config_pending", UNSENT, True),
			("something_new", UNSENT, True),
		):
			with self.subTest(code=code), tanzania(ControlStub(refusal=code)):
				with self.assertRaisesRegex(frappe.ValidationError, message) as raised:
					report_lipa_namba("QAB12CD34E")
				self.assertEqual(isinstance(raised.exception, ControlSiteUnreachable), chat)
				self.assertFalse(facts().lipa_namba_reference)

	def test_only_a_subscriber_can_report(self):
		# covers: AC-14 (role checked on the server)
		frappe.set_user(BOOKS_USER)
		stub = ControlStub()
		with tanzania(stub):
			self.assertRaises(frappe.PermissionError, report_lipa_namba, "QAB12CD34E")
		self.assertEqual(stub.calls, [])

	def test_a_locked_site_runs_the_report_over_http(self):
		# covers: AC-14 (on the lock allowlist: the request is not refused as read only)
		sid = login_sid(BOOKS_MANAGER)
		with (
			managed_site(),
			patch("frappe_books.subscription.clock.company_country", return_value="Tanzania"),
		):
			response = call(
				"post",
				"/api/method/frappe_books.subscription.report_lipa_namba",
				sid,
				{"transaction_id": "x"},
			)
		self.assertEqual(response.status_code, 417, response.json)
		self.assertNotIn(exc_type(response), ("SiteLockedError", "InReadOnlyMode", "PermissionError"))

	def test_the_note_ends_with_a_newer_paid_until_or_after_seven_days(self):
		# covers: AC-9
		with tanzania():
			report_lipa_namba("QAB12CD34E")
			store_facts(lipa_namba_reported_on=utc_now() - timedelta(days=8))
			self.assertFalse(get_subscription()["lipa_namba"]["pending"])
			store_facts(lipa_namba_reported_on=utc_now())
			apply_synced_state(
				{
					"paid_until": str(frappe.utils.add_days(frappe.utils.getdate(), 365)),
					"provider": "Lipa Namba",
				},
				utc_now(),
			)
		self.assertFalse(facts().lipa_namba_reference)
		self.assertFalse(facts().lipa_namba_reported_on)
		self.assertEqual(facts().provider, "Lipa Namba")
