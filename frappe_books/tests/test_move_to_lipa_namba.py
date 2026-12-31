"""The spec 0053 patch on a customer site (AC-18): the old provider and its yearly price go, once."""

import frappe
from frappe.tests import IntegrationTestCase

from frappe_books.patches import move_to_lipa_namba
from frappe_books.subscription.api import PLANS_CACHE_KEY
from frappe_books.subscription.clock import DOCTYPE
from frappe_books.tests.subscription import SubscriptionTestMixin, store_facts


class IntegrationTestMoveToLipaNamba(SubscriptionTestMixin, IntegrationTestCase):
	def stored(self) -> tuple:
		frappe.clear_document_cache(DOCTYPE, DOCTYPE)
		facts = frappe.get_single(DOCTYPE)
		return facts.provider or None, facts.last_monthly_price, facts.last_yearly_price

	def store(self, provider, monthly, yearly):
		store_facts(last_monthly_price=monthly, last_yearly_price=yearly, provider=None)
		# Straight to the database: the old provider is no longer an option a save would take.
		frappe.db.set_single_value(DOCTYPE, "provider", provider)

	def test_the_provider_moves_and_the_old_price_goes(self):
		# covers: spec 0053 AC-18
		self.store("ClickPesa", 0, 300000)
		frappe.cache.set_value(PLANS_CACHE_KEY, [{"provider": "ClickPesa"}])
		move_to_lipa_namba.execute()
		self.assertEqual(self.stored(), ("Lipa Namba", 0, 0))
		self.assertIsNone(frappe.cache.get_value(PLANS_CACHE_KEY))

	def test_a_second_run_keeps_the_new_prices(self):
		# covers: spec 0053 AC-18 (a second run changes no price)
		self.store("ClickPesa", 0, 300000)
		move_to_lipa_namba.execute()
		self.store("Lipa Namba", 40000, 400000)
		move_to_lipa_namba.execute()
		self.assertEqual(self.stored(), ("Lipa Namba", 40000, 400000))

	def test_a_trial_site_only_loses_the_old_price(self):
		self.store(None, 0, 300000)
		move_to_lipa_namba.execute()
		self.assertEqual(self.stored(), (None, 0, 0))

	def test_a_paypal_site_is_left_alone(self):
		self.store("PayPal", 0, 0)
		before = frappe.db.get_single_value(DOCTYPE, "modified")
		move_to_lipa_namba.execute()
		self.assertEqual(self.stored(), ("PayPal", 0, 0))
		self.assertEqual(frappe.db.get_single_value(DOCTYPE, "modified"), before)
