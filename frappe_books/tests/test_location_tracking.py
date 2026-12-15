from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.core.doctype.data_import.data_import import get_import_status
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase

from frappe_books.accounting import locations
from frappe_books.accounting.ledger import LedgerPosting
from frappe_books.frappe_books.doctype.books_journal_entry.books_journal_entry import JournalPosting
from frappe_books.inventory.stock_posting import StockPosting
from frappe_books.tests.accounting import ensure_user, make_account, unique_name
from frappe_books.tests.test_data_import import _run_import

EXPENSE = "Books Expense"
LEDGER = "Books Ledger Entry"
SETTINGS = "Books Accounting Settings"
MANAGER = "books-location-manager@example.com"
SHOP_A_MANAGER = "books-location-shop-a@example.com"
# Each P&L test keeps its expenses in its own year, since rows stay visible to later tests in the class.
PERIOD = "period_2062_12_31"
ONE_YEAR = {"based_on": "Until Date", "periodicity": "Yearly", "count": 1}


def make_location(label):
	return frappe.get_doc({"doctype": "Books Location", "name": unique_name(label)}).insert().name


def give_location(user, location, is_default=0):
	frappe.get_doc(
		{
			"doctype": "User Permission",
			"user": user,
			"allow": "Books Location",
			"for_value": location,
			"is_default": is_default,
			"apply_to_all_doctypes": 1,
		}
	).insert(ignore_permissions=True)


def set_tracking(on):
	frappe.db.set_single_value(SETTINGS, "enable_location_tracking", int(on))


class LocationTrackingTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(MANAGER, "Books Manager")
		ensure_user(SHOP_A_MANAGER, "Books Manager")
		cls.shop_a = make_location("Shop A")
		cls.shop_b = make_location("Shop B")
		cls.cash = make_account("Location Cash", account_type="Cash").name
		cls.rent = make_account("Location Rent", root_type="Expense").name
		cls.fuel = make_account("Location Fuel", root_type="Expense").name
		give_location(SHOP_A_MANAGER, cls.shop_a, is_default=1)

	def setUp(self):
		self.stock_location = frappe.db.get_single_value("Books Inventory Settings", "default_location")
		frappe.db.set_single_value("Books Inventory Settings", "default_location", None)
		set_tracking(True)

	def tearDown(self):
		set_tracking(False)
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.stock_location)

	def make_expense(self, date="2061-01-10", submit=True, **values):
		expense = frappe.get_doc(
			{
				"doctype": EXPENSE,
				"date": date,
				"paid_from": self.cash,
				"accounts": [
					{"account": values.pop("account", self.rent), "amount": values.pop("amount", 100)}
				],
				**values,
			}
		).insert()
		if submit:
			expense.submit()
		return expense


class IntegrationTestLocationSwitch(LocationTrackingTestCase):
	def test_turning_tracking_on_needs_two_locations(self):
		# covers: AC-1
		set_tracking(False)
		with patch.object(locations.frappe.db, "count", return_value=1):
			self.assertRaisesRegex(frappe.ValidationError, "Add a second location", _turn_tracking_on)

		_turn_tracking_on()
		self.assertTrue(locations.tracking_enabled())

	def test_deleting_a_location_that_leaves_one_is_refused_while_tracking(self):
		# covers: AC-1
		spare = make_location("Spare")
		with patch.object(locations.frappe.db, "count", return_value=1):
			self.assertRaisesRegex(
				frappe.ValidationError, "Add a second location", frappe.delete_doc, "Books Location", spare
			)
		set_tracking(False)
		with patch.object(locations.frappe.db, "count", return_value=1):
			frappe.delete_doc("Books Location", spare)
		self.assertFalse(frappe.db.exists("Books Location", spare))


class IntegrationTestExpenseLocation(LocationTrackingTestCase):
	def test_expense_takes_the_users_default_location(self):
		# covers: AC-3
		with self.set_user(SHOP_A_MANAGER):
			expense = self.make_expense(submit=False)
		self.assertEqual(expense.location, self.shop_a)

	def test_expense_falls_back_to_the_stock_location(self):
		# covers: AC-3
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		self.assertEqual(self.make_expense(submit=False).location, self.shop_b)

	def test_a_users_only_location_is_their_default_without_the_tick(self):
		# covers: AC-3
		user = _user_with_locations("only", [(self.shop_b, 0)])
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_a)
		with self.set_user(user):
			self.assertEqual(self.make_expense(submit=False).location, self.shop_b)

	def test_two_locations_without_a_default_fall_back_to_the_stock_location(self):
		# covers: AC-3
		user = _user_with_locations("two", [(self.shop_a, 0), (self.shop_b, 0)])
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		self.assertIsNone(locations.user_default_location(user))
		with self.set_user(user):
			self.assertEqual(self.make_expense(submit=False).location, self.shop_b)

	def test_one_location_granted_twice_still_counts_as_their_only_one(self):
		# covers: AC-3
		user = _user_with_locations("twice", [(self.shop_a, 0)])
		# A desk row for some doctypes only, on top of the /books one for the same location.
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Books Location",
				"for_value": self.shop_a,
				"apply_to_all_doctypes": 0,
				"applicable_for": EXPENSE,
			}
		).insert(ignore_permissions=True)
		frappe.cache.hdel("user_permissions", user)
		self.assertEqual(locations.user_default_location(user), self.shop_a)

	def test_a_picked_location_is_kept(self):
		# covers: AC-3
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		self.assertEqual(self.make_expense(submit=False, location=self.shop_a).location, self.shop_a)

	def test_expense_with_no_location_from_the_chain_is_refused(self):
		# covers: AC-3
		self.assertRaisesRegex(frappe.ValidationError, "Pick a location", self.make_expense, submit=False)

	def test_tracking_off_saves_an_expense_with_no_location(self):
		# covers: AC-3, AC-20
		set_tracking(False)
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		expense = self.make_expense()
		self.assertIsNone(expense.location)
		self.assertEqual(_ledger_locations(expense), {None})

	def test_preview_shows_the_default_location(self):
		# covers: AC-3
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.shop_b)
		expense = frappe.get_doc({"doctype": EXPENSE, "paid_from": self.cash})
		expense.preview()
		self.assertEqual(expense.location, self.shop_b)

	def test_ledger_rows_and_their_reversal_carry_the_location(self):
		# covers: AC-2
		expense = self.make_expense(location=self.shop_a)
		self.assertEqual(_ledger_locations(expense), {self.shop_a})

		expense.cancel()
		rows = frappe.get_all(
			LEDGER,
			filters={"voucher_type": EXPENSE, "voucher_no": expense.name},
			fields=["location", "reverts"],
		)
		self.assertEqual(len(rows), 4)
		self.assertEqual({row.location for row in rows if row.reverts}, {self.shop_a})

	def test_a_submitted_location_cannot_be_changed(self):
		# covers: AC-10
		expense = self.make_expense(location=self.shop_a)
		expense.location = self.shop_b
		self.assertRaises(frappe.UpdateAfterSubmitError, expense.save)

	def test_import_wizard_takes_the_importing_users_default(self):
		# covers: AC-3
		with self.set_user(SHOP_A_MANAGER):
			ref = unique_name("LOC").replace(" ", "")
			rows = [
				"docstatus,paid_from,date,reference_number,accounts.account,accounts.amount",
				f"0,{self.cash},2061-02-05,{ref},{self.rent},40",
			]
			data_import = _run_import(EXPENSE, "\r\n".join(rows), submit=False)
		self.assertEqual(get_import_status(data_import)["status"], "Success")
		expense = frappe.get_last_doc(EXPENSE, filters={"reference_number": ref})
		self.assertEqual(expense.location, self.shop_a)


class IntegrationTestLedgerLocation(LocationTrackingTestCase):
	def test_round_off_row_takes_the_header_location(self):
		# covers: AC-2
		round_off = make_account("Location Round Off", root_type="Expense").name
		frappe.db.set_single_value(SETTINGS, "round_off_account", round_off)
		voucher = frappe._dict(doctype=EXPENSE, name="EXP-ROUND", date="2061-03-01", location=self.shop_b)
		inserted = []
		posting = LedgerPosting(voucher)
		posting.debit(self.rent, "10.005")
		posting.debit(self.fuel, "10.005")
		posting.credit(self.cash, "20.01")
		with patch.object(LedgerPosting, "_insert_entry", lambda _, key, *args: inserted.append(key)):
			posting.post()

		self.assertIn(round_off, {key.account for key in inserted})
		self.assertEqual({key.location for key in inserted}, {self.shop_b})

	def test_a_row_location_overrides_the_header(self):
		# covers: AC-2
		posting = LedgerPosting(frappe._dict(doctype=EXPENSE, name="EXP-ROW", location=self.shop_a))
		posting.debit(self.rent, 10, location=self.shop_b)
		posting.credit(self.cash, 10)
		self.assertEqual([key.location for key in posting.debits], [self.shop_b])
		self.assertEqual([key.location for key in posting.credits], [self.shop_a])

	def test_journal_round_off_lands_at_the_largest_income_or_expense_row(self):
		# covers: AC-2, AC-7
		journal = frappe._dict(
			doctype="Books Journal Entry",
			name="JE-ROUND",
			accounts=[
				frappe._dict(account=self.rent, debit=600, credit=0, location=self.shop_a),
				frappe._dict(account=self.rent, debit=400, credit=0, location=self.shop_b),
				# The cash row is larger, but it is not income or expense.
				frappe._dict(account=self.cash, debit=0, credit=1000, location=self.shop_b),
			],
		)
		self.assertEqual(JournalPosting(journal).round_off_location(), self.shop_a)

	def test_journal_round_off_has_no_location_without_a_located_profit_and_loss_row(self):
		# covers: AC-2, AC-7
		only_cash = frappe._dict(
			doctype="Books Journal Entry",
			name="JE-CASH",
			accounts=[
				frappe._dict(account=self.rent, debit=10, credit=0, location=None),
				frappe._dict(account=self.cash, debit=0, credit=10, location=self.shop_a),
			],
		)
		self.assertIsNone(JournalPosting(only_cash).round_off_location())
		unlocated = frappe._dict(
			doctype="Books Journal Entry",
			name="JE-NONE",
			accounts=[frappe._dict(account=self.rent, debit=10, credit=0, location=None)],
		)
		self.assertIsNone(JournalPosting(unlocated).round_off_location())

	def test_stock_round_off_lands_at_the_largest_share_by_size(self):
		# covers: AC-2, AC-8
		shipment = frappe._dict(doctype="Books Shipment", name="SHP-ROUND")
		shares = {self.shop_a: Decimal(-30), self.shop_b: Decimal(25)}
		self.assertEqual(StockPosting(shipment, shares).round_off_location(), self.shop_a)
		self.assertIsNone(StockPosting(shipment, {}).round_off_location())


class IntegrationTestProfitAndLossLocation(LocationTrackingTestCase):
	def setUp(self):
		super().setUp()
		self.year = {**ONE_YEAR, "to_date": "2062-12-31"}
		if not getattr(type(self), "posted", False):
			self.make_expense(date="2062-01-10", amount=60, location=self.shop_a)
			self.make_expense(date="2062-01-11", amount=40, location=self.shop_b)
			set_tracking(False)
			self.make_expense(date="2062-01-12", amount=7, account=self.fuel)
			set_tracking(True)
			type(self).posted = True

	def test_profit_and_loss_of_one_location(self):
		# covers: AC-11
		self.assertEqual(self.rent_total(location=self.shop_a), Decimal(60))
		self.assertEqual(self.rent_total(location=self.shop_b), Decimal(40))
		self.assertNotIn(self.fuel, _accounts(self.run_report(location=self.shop_a)))

	def test_all_locations_gives_the_combined_totals(self):
		# covers: AC-11, AC-19
		rows = _accounts(self.run_report())
		self.assertEqual(rows[self.rent][PERIOD], Decimal(100))
		self.assertEqual(rows[self.fuel][PERIOD], Decimal(7))

	def test_no_location_shows_entries_without_one(self):
		# covers: AC-11
		rows = _accounts(self.run_report(location=locations.NO_LOCATION))
		self.assertEqual(rows[self.fuel][PERIOD], Decimal(7))
		self.assertNotIn(self.rent, rows)

	def test_no_location_is_refused_to_a_limited_user(self):
		# covers: AC-11
		with self.set_user(SHOP_A_MANAGER):
			self.assertRaises(frappe.PermissionError, self.run_report, location=locations.NO_LOCATION)

	def test_the_filter_is_ignored_while_tracking_is_off(self):
		# covers: AC-1
		set_tracking(False)
		self.assertEqual(self.rent_total(location=self.shop_a), Decimal(100))

	def run_report(self, **filters):
		return run("Books Profit and Loss", {**self.year, **filters})["result"]

	def rent_total(self, **filters):
		return _accounts(self.run_report(**filters))[self.rent][PERIOD]


class IntegrationTestLocationsBoot(LocationTrackingTestCase):
	def test_boot_block_names_the_limit_and_default(self):
		# covers: AC-1, AC-14
		self.assertEqual(locations.boot_block(), {"enabled": True, "limited": False, "default": None})
		with self.set_user(SHOP_A_MANAGER):
			self.assertEqual(
				locations.boot_block(), {"enabled": True, "limited": True, "default": self.shop_a}
			)

	def test_administrator_is_never_limited(self):
		# covers: AC-15
		self.assertFalse(locations.is_limited("Administrator"))

	def test_administrator_with_a_location_row_is_still_unlimited(self):
		# covers: AC-15
		give_location("Administrator", self.shop_a)
		frappe.cache.hdel("user_permissions", "Administrator")
		self.addCleanup(frappe.cache.hdel, "user_permissions", "Administrator")
		self.addCleanup(
			frappe.db.delete, "User Permission", {"user": "Administrator", "allow": "Books Location"}
		)
		self.assertFalse(locations.is_limited("Administrator"))

	def test_a_failing_boot_block_reads_as_tracking_off(self):
		# covers: AC-1
		with (
			patch.object(locations, "tracking_enabled", side_effect=RuntimeError("settings unreadable")),
			patch.object(locations.frappe, "log_error") as log_error,
		):
			self.assertEqual(locations.boot_block(), {"enabled": False, "limited": False, "default": None})
		log_error.assert_called_once()


def _turn_tracking_on():
	settings = frappe.get_single(SETTINGS)
	settings.enable_location_tracking = 1
	# A test site skips the setup wizard that fills the company details.
	settings.flags.ignore_mandatory = True
	settings.save()


def _user_with_locations(label, rows):
	"""A new Books Manager with the given (location, is_default) rows; each test makes its own user."""
	user = f"books-location-{label}-{frappe.generate_hash(length=6)}@example.com"
	ensure_user(user, "Books Manager")
	for location, is_default in rows:
		give_location(user, location, is_default)
	frappe.cache.hdel("user_permissions", user)
	return user


def _ledger_locations(voucher):
	return set(
		frappe.get_all(
			LEDGER,
			filters={"voucher_type": voucher.doctype, "voucher_no": voucher.name, "reverted": 0},
			pluck="location",
		)
	)


def _accounts(rows):
	return {row["account"]: row for row in rows if row}
