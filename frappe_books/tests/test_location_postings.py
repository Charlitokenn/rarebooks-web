"""Invoices, returns, stock, journals and payments post at their location (spec 0029 slices 2 and 3)."""

from decimal import Decimal

import frappe
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from frappe_books.accounting import locations
from frappe_books.accounting.returns import map_return
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	make_opening_shift,
)
from frappe_books.frappe_books.doctype.books_shipment.books_shipment import (
	make_sales_invoice as bill_shipment,
)
from frappe_books.inventory.availability import get_stock_location
from frappe_books.tests import test_pos_profiles
from frappe_books.tests.accounting import ensure_user, make_account, make_party
from frappe_books.tests.test_location_tracking import give_location, set_tracking

LEDGER = "Books Ledger Entry"
SALES = "Books Sales Invoice"
CLERK = "books-location-clerk@example.com"


class LocationPostingTestCase(IntegrationTestCase):
	"""Two shops with stock, a POS profile at each, and tracking off unless a test turns it on."""

	make_location = test_pos_profiles.IntegrationTestPosProfiles.make_location
	make_profile = test_pos_profiles.IntegrationTestPosProfiles.make_profile
	new_sale = test_pos_profiles.IntegrationTestPosProfiles.new_sale
	sell = test_pos_profiles.IntegrationTestPosProfiles.sell

	def setUp(self):
		test_pos_profiles.IntegrationTestPosProfiles.setUp(self)
		self.cash = make_account("Location Bank", account_type="Cash").name
		self.rent = make_account("Location Rent", root_type="Expense").name
		self.payable = make_account("Location Payable", root_type="Liability", account_type="Payable").name
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 1)
		frappe.db.set_single_value("Books Defaults", "shipment_location", self.shop_a)
		self.stock_location = frappe.db.get_single_value("Books Inventory Settings", "default_location")
		frappe.db.set_single_value("Books Inventory Settings", "default_location", None)
		set_tracking(False)

	def tearDown(self):
		set_tracking(False)
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.stock_location)

	def invoice(self, submit=True, quantity=1, **values):
		"""A non POS sale of the tracked item, shipped automatically on submit."""
		invoice = frappe.get_doc(
			{
				"doctype": SALES,
				"party": self.party.name,
				"account": self.receivable.name,
				"date": now_datetime(),
				"make_auto_payment": 0,
				"make_auto_stock_transfer": 1,
				"items": [{"item": self.item, "account": self.income, "rate": 10, "quantity": quantity}],
				**values,
			}
		).insert()
		if submit:
			invoice.submit()
		return invoice

	def service_invoice(self, location=None, rate=10):
		"""A submitted sale of a service, which moves no stock."""
		invoice = frappe.get_doc(
			{
				"doctype": SALES,
				"party": self.party.name,
				"account": self.receivable.name,
				"date": now_datetime(),
				"location": location,
				"make_auto_payment": 0,
				"items": [{"item": self.service, "account": self.income, "rate": rate, "quantity": 1}],
			}
		).insert()
		invoice.submit()
		return invoice


class IntegrationTestInvoiceLocation(LocationPostingTestCase):
	def test_pos_sale_is_at_its_profile_location_whether_tracked_or_not(self):
		# covers: AC-2, AC-4, AC-8
		with self.set_user(self.cashier_b):
			shift = make_opening_shift(0).update({"pos_profile": self.profile_b}).insert()
			shift.submit()
			sale = self.new_sale(self.profile_b, 1).update({"location": self.shop_a}).insert()
			sale.append("payments", {"payment_method": "Cash", "amount": sale.grand_total})
			sale.submit()

		self.assertEqual(sale.location, self.shop_b)
		self.assertEqual(ledger_locations(sale), {self.shop_b})
		shipment = frappe.db.get_value("Books Shipment", {"back_reference": sale.name}, "name")
		# The cost of the goods lands where they left (AC-8).
		self.assertEqual(
			ledger_locations(frappe._dict(doctype="Books Shipment", name=shipment)), {self.shop_b}
		)

	def test_pos_return_takes_the_refunding_profiles_location(self):
		# covers: AC-5
		with self.set_user(self.cashier_a):
			shift = make_opening_shift(0).update({"pos_profile": self.profile_a}).insert()
			shift.submit()
			sale = self.sell(self.profile_a, quantity=0)
		refund = map_return(SALES, sale.name)
		refund.pos_profile = self.profile_b
		refund.location = self.shop_a
		refund.calculate()
		self.assertEqual(refund.location, self.shop_b)

	def test_non_pos_return_keeps_the_original_location(self):
		# covers: AC-5
		set_tracking(True)
		original = self.service_invoice(location=self.shop_b)
		credit_note = map_return(SALES, original.name)
		credit_note.location = self.shop_a
		credit_note.insert()
		self.assertEqual(credit_note.location, self.shop_b)

	def test_return_of_an_invoice_from_before_tracking_takes_the_default_chain(self):
		# covers: AC-3, AC-5
		original = self.service_invoice()
		self.assertIsNone(original.location)
		set_tracking(True)
		credit_note = map_return(SALES, original.name)
		credit_note.insert()
		# Books Defaults ships from Shop A, the sales fallback of the default chain.
		self.assertEqual(credit_note.location, self.shop_a)

	def test_invoice_takes_the_users_default_then_the_shipment_location(self):
		# covers: AC-3
		set_tracking(True)
		self.assertEqual(self.invoice(submit=False).location, self.shop_a)
		ensure_user(CLERK, "Books Manager")
		give_location(CLERK, self.shop_b, is_default=1)
		with self.set_user(CLERK):
			self.assertEqual(self.invoice(submit=False).location, self.shop_b)

	def test_invoice_with_no_location_from_the_chain_is_refused(self):
		# covers: AC-3
		set_tracking(True)
		frappe.db.set_single_value("Books Defaults", "shipment_location", None)
		self.assertRaisesRegex(frappe.ValidationError, "Pick a location", self.invoice, submit=False)

	def test_tracking_off_leaves_the_location_empty(self):
		# covers: AC-3, AC-20
		invoice = self.invoice()
		self.assertIsNone(invoice.location)
		self.assertEqual(ledger_locations(invoice), {None})

	def test_automatic_shipment_moves_stock_at_the_invoice_location(self):
		# covers: AC-6, AC-8
		set_tracking(True)
		invoice = self.invoice(location=self.shop_b)
		shipment = frappe.get_doc("Books Shipment", {"back_reference": invoice.name})
		self.assertEqual({row.location for row in shipment.items}, {self.shop_b})
		self.assertEqual(ledger_locations(shipment), {self.shop_b})
		self.assertEqual(ledger_locations(invoice), {self.shop_b})
		self.assertEqual(
			get_stock_location(SALES, location=self.shop_b), self.shop_b, "the client looks up the same place"
		)

	def test_invoice_with_no_location_ships_from_books_defaults(self):
		# covers: AC-6
		invoice = self.invoice()
		shipment = frappe.get_doc("Books Shipment", {"back_reference": invoice.name})
		self.assertEqual({row.location for row in shipment.items}, {self.shop_a})

	def test_billing_a_shipment_takes_its_location(self):
		# covers: AC-6
		set_tracking(True)
		shipment = self.shipment([self.shop_b])
		self.assertEqual(bill_shipment(shipment.name).location, self.shop_b)

	def test_billing_a_shipment_from_two_locations_is_refused(self):
		# covers: AC-6
		set_tracking(True)
		shipment = self.shipment([self.shop_a, self.shop_b])
		self.assertRaisesRegex(frappe.ValidationError, "more than one location", bill_shipment, shipment.name)

	def shipment(self, shops):
		shipment = frappe.get_doc(
			{
				"doctype": "Books Shipment",
				"party": self.party.name,
				"date": now_datetime(),
				"items": [{"item": self.item, "location": shop, "quantity": 1, "rate": 10} for shop in shops],
			}
		).insert()
		shipment.submit()
		return shipment


class IntegrationTestStockPostingLocation(LocationPostingTestCase):
	def test_each_location_posts_its_own_share(self):
		# covers: AC-8
		shipment = frappe.get_doc(
			{
				"doctype": "Books Shipment",
				"party": self.party.name,
				"date": now_datetime(),
				"items": [
					{"item": self.item, "location": self.shop_a, "quantity": 1, "rate": 10},
					{"item": self.item, "location": self.shop_b, "quantity": 2, "rate": 10},
				],
			}
		).insert()
		shipment.submit()

		rows = frappe.get_all(
			LEDGER,
			filters={"voucher_no": shipment.name, "reverted": 0, "debit": [">", 0]},
			fields=["location", "debit"],
		)
		self.assertEqual({row.location: row.debit for row in rows}, {self.shop_a: 10, self.shop_b: 20})

	def test_transfer_between_locations_posts_nothing(self):
		# covers: AC-8
		movement = frappe.get_doc(
			{
				"doctype": "Books Stock Movement",
				"movement_type": "MaterialTransfer",
				"date": now_datetime(),
				"items": [
					{
						"item": self.item,
						"from_location": self.shop_a,
						"to_location": self.shop_b,
						"quantity": 1,
					}
				],
			}
		).insert()
		movement.submit()
		self.assertFalse(frappe.get_all(LEDGER, filters={"voucher_no": movement.name}))


class IntegrationTestJournalLocation(LocationPostingTestCase):
	def journal(self, rows, submit=True):
		journal = frappe.get_doc(
			{
				"doctype": "Books Journal Entry",
				"entry_type": "Journal Entry",
				"posting_date": "2063-01-10",
				"accounts": rows,
			}
		).insert()
		if submit:
			journal.submit()
		return journal

	def test_split_rent_lands_in_each_locations_profit_and_loss(self):
		# covers: AC-2, AC-7, AC-11
		set_tracking(True)
		self.journal(
			[
				{"account": self.rent, "debit": 600, "location": self.shop_a},
				{"account": self.rent, "debit": 400, "location": self.shop_b},
				{"account": self.cash, "credit": 1000, "location": self.shop_a},
			]
		)
		self.assertEqual(self.rent_in(self.shop_a), Decimal(600))
		self.assertEqual(self.rent_in(self.shop_b), Decimal(400))

	def test_row_without_a_location_is_refused(self):
		# covers: AC-7
		set_tracking(True)
		rows = [
			{"account": self.rent, "debit": 10, "location": self.shop_a},
			{"account": self.cash, "credit": 10},
		]
		self.assertRaisesRegex(
			frappe.ValidationError, f"Row 2: pick a location for {self.cash}", self.journal, rows
		)

	def test_empty_rows_take_the_default_chain(self):
		# covers: AC-7
		set_tracking(True)
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		journal = self.journal([{"account": self.rent, "debit": 5}, {"account": self.cash, "credit": 5}])
		self.assertEqual({row.location for row in journal.accounts}, {self.shop_b})

	def test_pos_cash_journal_is_at_the_profiles_location(self):
		# covers: AC-7
		with self.set_user(self.cashier_a):
			shift = make_opening_shift(50).update({"pos_profile": self.profile_a}).insert()
			shift.submit()
		journal = frappe.get_doc("Books Journal Entry", shift.journal_entry)
		self.assertEqual({row.location for row in journal.accounts}, {self.shop_a})
		self.assertEqual(ledger_locations(journal), {self.shop_a})

	def rent_in(self, location):
		filters = {"based_on": "Until Date", "periodicity": "Yearly", "count": 1, "to_date": "2063-12-31"}
		rows = run("Books Profit and Loss", {**filters, "location": location})["result"]
		return next(row["period_2063_12_31"] for row in rows if row and row.get("account") == self.rent)


class IntegrationTestPaymentLocation(LocationPostingTestCase):
	def payment(self, invoices, **values):
		payment = frappe.get_doc(
			{
				"doctype": "Books Payment",
				"party": self.party.name,
				"date": now_datetime(),
				"payment_method": "Cash",
				"payment_account": self.cash,
				"payment_references": [
					{"reference_type": SALES, "reference_name": invoice.name} for invoice in invoices
				],
				**values,
			}
		)
		return payment

	def test_payment_takes_the_location_its_invoices_share(self):
		# covers: AC-9
		set_tracking(True)
		payment = self.payment([self.service_invoice(self.shop_a), self.service_invoice(self.shop_a)])
		payment.location = self.shop_b
		payment.insert()
		self.assertEqual(payment.location, self.shop_a)
		self.assertTrue(payment.location_from_invoices)
		payment.submit()
		self.assertEqual(ledger_locations(payment), {self.shop_a})

	def test_mixed_invoices_need_a_pick_that_takes_the_write_off_too(self):
		# covers: AC-9
		set_tracking(True)
		write_off = make_account("Location Write Off", root_type="Expense").name
		frappe.db.set_single_value("Books Accounting Settings", "write_off_account", write_off)
		invoices = [self.service_invoice(self.shop_a), self.service_invoice(self.shop_b)]
		self.assertRaisesRegex(frappe.ValidationError, "Pick a location", self.payment(invoices).insert)

		payment = self.payment(invoices, location=self.shop_b, amount=20, writeoff=2).insert()
		self.assertFalse(payment.location_from_invoices)
		payment.submit()
		rows = frappe.get_all(
			LEDGER, filters={"voucher_no": payment.name, "account": write_off}, pluck="location"
		)
		self.assertEqual(rows, [self.shop_b])

	def test_changing_the_allocation_changes_the_location(self):
		# covers: AC-9
		set_tracking(True)
		payment = self.payment(
			[self.service_invoice(self.shop_a), self.service_invoice(self.shop_b)], location=self.shop_a
		).insert()
		payment.set("payment_references", [])
		for invoice in (self.service_invoice(self.shop_b), self.service_invoice(self.shop_b)):
			payment.append("payment_references", {"reference_type": SALES, "reference_name": invoice.name})
		payment.amount = None
		payment.save()
		self.assertEqual(payment.location, self.shop_b)

	def test_preview_shows_the_invoices_location(self):
		# covers: AC-9
		set_tracking(True)
		payment = self.payment([self.service_invoice(self.shop_b)])
		payment.preview()
		self.assertEqual(payment.location, self.shop_b)


class IntegrationTestGeneralLedgerLocation(LocationPostingTestCase):
	def test_general_ledger_filters_and_shows_the_location(self):
		# covers: AC-12
		set_tracking(True)
		invoice_a = self.service_invoice(self.shop_a)
		invoice_b = self.service_invoice(self.shop_b)
		report = run("Books General Ledger", {"party": self.party.name, "location": self.shop_b})
		vouchers = {row.get("reference_name") for row in report["result"] if row.get("type") == "entry"}
		self.assertIn(invoice_b.name, vouchers)
		self.assertNotIn(invoice_a.name, vouchers)
		self.assertIn("location", [column["fieldname"] for column in report["columns"]])
		entries = [row for row in report["result"] if row.get("type") == "entry"]
		self.assertEqual({row["location"] for row in entries}, {self.shop_b})

	def test_general_ledger_has_no_location_column_while_tracking_is_off(self):
		# covers: AC-12, AC-20
		report = run("Books General Ledger", {"party": self.party.name, "location": self.shop_b})
		self.assertNotIn("location", [column["fieldname"] for column in report["columns"]])

	def test_no_location_is_refused_to_a_limited_user(self):
		# covers: AC-12
		set_tracking(True)
		ensure_user(CLERK, "Books Manager")
		give_location(CLERK, self.shop_b, is_default=1)
		with self.set_user(CLERK):
			self.assertRaises(
				frappe.PermissionError,
				run,
				"Books General Ledger",
				{"party": make_party(self.receivable.name).name, "location": locations.NO_LOCATION},
			)


def ledger_locations(voucher):
	return set(
		frappe.get_all(
			LEDGER,
			filters={"voucher_type": voucher.doctype, "voucher_no": voucher.name, "reverted": 0},
			pluck="location",
		)
	)
