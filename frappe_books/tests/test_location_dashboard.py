from decimal import Decimal

import frappe

from frappe_books.accounting.locations import NO_LOCATION
from frappe_books.reports.dashboard import (
	get_best_sellers,
	get_cashflow,
	get_invoice_summary,
	get_profit_and_loss,
	get_top_expenses,
)
from frappe_books.tests.accounting import insert_sales_invoice, make_account, unique_name
from frappe_books.tests.test_location_tracking import SHOP_A_MANAGER, LocationTrackingTestCase, set_tracking

# Every entry of this file sits in June 2064, so the month's totals are only its own.
TODAY = "2064-06-20"
DATE = "2064-06-10"
MONTH = "This Month"


class IntegrationTestDashboardLocation(LocationTrackingTestCase):
	"""The dashboard follows the location picker (spec 0029 AC-14)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.sales = make_account("Location Sales", root_type="Income").name
		cls.bank = make_account("Location Bank", account_type="Bank").name
		# Shop A earns 500 and spends 100 on rent, Shop B spends 70 on fuel, and 30 of rent has no location.
		_post(cls.bank, 500, 0, cls.shop_a)
		_post(cls.sales, 0, 500, cls.shop_a)
		_post(cls.rent, 100, 0, cls.shop_a)
		_post(cls.bank, 0, 100, cls.shop_a)
		_post(cls.fuel, 70, 0, cls.shop_b)
		_post(cls.bank, 0, 70, cls.shop_b)
		_post(cls.rent, 30, 0, None)
		_post(cls.bank, 0, 30, None)
		cls.item_a, cls.item_b, cls.item_none = (unique_name("Location Item") for _index in range(3))
		insert_sales_invoice(DATE, [{"item": cls.item_a, "amount": 40}], location=cls.shop_a)
		insert_sales_invoice(DATE, [{"item": cls.item_b, "amount": 25}], location=cls.shop_b)
		insert_sales_invoice(DATE, [{"item": cls.item_none, "amount": 10}])
		for location, total in ((cls.shop_a, 40), (cls.shop_b, 25)):
			_invoice(total, total, location=location)
		_invoice(15, 0)

	def test_profit_and_loss_and_cashflow_of_one_location(self):
		# covers: AC-14
		self.assertEqual(self.profit(self.shop_a), 400)
		self.assertEqual(self.profit(self.shop_b), -70)
		self.assertEqual(self.profit(NO_LOCATION), -30)
		self.assertEqual(self.cashflow(self.shop_a), (Decimal(500), Decimal(100)))
		self.assertEqual(self.cashflow(self.shop_b), (Decimal(0), Decimal(70)))

	def test_all_locations_gives_the_combined_totals(self):
		# covers: AC-14, AC-19
		self.assertEqual(self.profit(None), 300)
		self.assertEqual(self.profit(""), 300)
		self.assertEqual(self.cashflow(None), (Decimal(500), Decimal(200)))

	def test_top_expenses_of_one_location(self):
		# covers: AC-14
		self.assertEqual(self.expenses(self.shop_a), {self.rent: 100})
		self.assertEqual(self.expenses(self.shop_b), {self.fuel: 70})
		self.assertEqual(self.expenses(NO_LOCATION), {self.rent: 30})
		self.assertEqual(self.expenses(None), {self.rent: 130, self.fuel: 70})

	def test_best_sellers_and_invoice_cards_take_the_invoice_location(self):
		# covers: AC-14
		self.assertEqual(self.sellers(self.shop_a), {self.item_a})
		self.assertEqual(self.sellers(NO_LOCATION), {self.item_none})
		self.assertEqual(self.sellers(None), {self.item_a, self.item_b, self.item_none})
		with self.freeze_time(TODAY):
			at_b = get_invoice_summary("Books Sales Invoice", MONTH, self.shop_b)
			unlocated = get_invoice_summary("Books Sales Invoice", MONTH, NO_LOCATION)
		self.assertEqual((at_b["unpaid"], at_b["unpaid_count"], at_b["paid"]), (25, 1, 0))
		self.assertEqual((unlocated["paid"], unlocated["unpaid"]), (15, 0))

	def test_the_location_is_ignored_while_tracking_is_off(self):
		# covers: AC-1, AC-20
		set_tracking(False)
		self.assertEqual(self.profit(self.shop_a), 300)
		self.assertEqual(self.sellers(self.shop_a), {self.item_a, self.item_b, self.item_none})

	def test_a_limited_user_sees_only_their_locations(self):
		# covers: AC-14, AC-16
		with self.set_user(SHOP_A_MANAGER):
			self.assertEqual(self.profit(self.shop_a), 400)
			self.assertEqual(self.profit(self.shop_b), 0)
			self.assertEqual(self.profit(None), 400)
			self.assertRaises(frappe.PermissionError, self.profit, NO_LOCATION)
			self.assertRaises(frappe.PermissionError, self.sellers, NO_LOCATION)

	def profit(self, location):
		with self.freeze_time(TODAY):
			return get_profit_and_loss(MONTH, location)["months"][0]["balance"]

	def cashflow(self, location):
		with self.freeze_time(TODAY):
			month = get_cashflow(MONTH, location)["months"][0]
		return month["inflow"], month["outflow"]

	def expenses(self, location):
		with self.freeze_time(TODAY):
			rows = get_top_expenses(MONTH, location)
		return {row["account"]: row["total"] for row in rows if row["account"] in (self.rent, self.fuel)}

	def sellers(self, location):
		with self.freeze_time(TODAY):
			items = get_best_sellers(MONTH, location)["items"]
		return {row["item"] for row in items} & {self.item_a, self.item_b, self.item_none}


def _post(account, debit, credit, location):
	frappe.get_doc(
		{
			"doctype": "Books Ledger Entry",
			"posting_date": DATE,
			"account": account,
			"debit": debit,
			"credit": credit,
			"location": location,
		}
	).insert()


def _invoice(total, outstanding, **values):
	frappe.get_doc(
		{
			"doctype": "Books Sales Invoice",
			"name": frappe.generate_hash(),
			"date": DATE,
			"docstatus": 1,
			"base_grand_total": total,
			"outstanding_amount": outstanding,
			**values,
		}
	).db_insert()
