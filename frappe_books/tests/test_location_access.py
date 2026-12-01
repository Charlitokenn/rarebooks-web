"""Which locations a user may see, and what a limited user is kept from (spec 0029 slice 4, AC-15 to AC-17)."""

import frappe
from frappe.desk.query_report import run

from frappe_books.accounting import locations
from frappe_books.commerce.pos_profiles import allowed_profiles, clear_allowed_profiles
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	make_opening_shift,
)
from frappe_books.frappe_books.doctype.books_stock_movement.test_books_stock_movement import make_movement
from frappe_books.permissions import search_users
from frappe_books.reports.dashboard import get_cash_balances
from frappe_books.reports.financial_statements import get_account_balances
from frappe_books.tests.accounting import ensure_user
from frappe_books.tests.test_location_postings import LocationPostingTestCase
from frappe_books.tests.test_location_tracking import make_location, set_tracking

LOCATION = "Books Location"
EXPENSE = "Books Expense"
JOURNAL = "Books Journal Entry"
LEDGER = "Books Ledger Entry"
PERMISSION = "User Permission"
SHOP_MANAGER = "books-access-shop-manager@example.com"
OTHER_MANAGER = "books-access-other-manager@example.com"
CLERK = "books-access-clerk@example.com"


class LocationAccessTestCase(LocationPostingTestCase):
	def setUp(self):
		super().setUp()
		ensure_user(SHOP_MANAGER, "Books Manager")
		ensure_user(OTHER_MANAGER, "Books Manager")
		ensure_user(CLERK, "Books User")
		# Rows stay visible to the later tests in a class, so each test starts its users with no location.
		users = [SHOP_MANAGER, OTHER_MANAGER, CLERK]
		frappe.db.delete("Books Location User", {"user": ["in", users]})
		frappe.db.delete(PERMISSION, {"user": ["in", users], "allow": LOCATION})
		for user in users:
			frappe.cache.hdel("user_permissions", user)

	def set_users(self, location, rows):
		"""Save the location's Users table as a Books Manager would."""
		doc = frappe.get_doc(LOCATION, location)
		doc.set("users", [{"user": user, "is_default": is_default} for user, is_default in rows])
		doc.save()
		clear_allowed_profiles()
		return doc

	def expense(self, location=None, date="2064-01-10"):
		expense = frappe.get_doc(
			{
				"doctype": EXPENSE,
				"date": date,
				"paid_from": self.cash,
				"location": location,
				"accounts": [{"account": self.rent, "amount": 100}],
			}
		).insert()
		expense.submit()
		return expense

	def journal(self, rows):
		journal = frappe.get_doc(
			{
				"doctype": JOURNAL,
				"entry_type": "Journal Entry",
				"posting_date": "2064-02-10",
				"accounts": rows,
			}
		).insert()
		journal.submit()
		return journal


class IntegrationTestLocationUsersSync(LocationAccessTestCase):
	def test_users_table_makes_matching_user_permissions(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(SHOP_MANAGER, 1), (CLERK, 0)])
		self.assertEqual(owned_permissions(self.shop_a), {SHOP_MANAGER: 1, CLERK: 0})
		self.assertEqual(locations.allowed_location_names(SHOP_MANAGER), [self.shop_a])
		self.assertEqual(locations.user_default_location(SHOP_MANAGER), self.shop_a)

		self.set_users(self.shop_a, [(SHOP_MANAGER, 0), (CLERK, 1)])
		self.assertEqual(owned_permissions(self.shop_a), {SHOP_MANAGER: 0, CLERK: 1})

	def test_removing_a_users_last_location_warns_and_unlimits_them(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(CLERK, 0)])
		frappe.clear_messages()
		self.set_users(self.shop_a, [])

		self.assertEqual(owned_permissions(self.shop_a), {})
		self.assertFalse(locations.is_limited(CLERK))
		self.assertIn(f"{CLERK} can now see every location.", message_texts())

	def test_removing_a_user_still_on_another_location_does_not_warn(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(CLERK, 0)])
		self.set_users(self.shop_b, [(CLERK, 0)])
		frappe.clear_messages()
		self.set_users(self.shop_a, [])

		self.assertEqual(locations.allowed_location_names(CLERK), [self.shop_b])
		self.assertNotIn(f"{CLERK} can now see every location.", message_texts())

	def test_a_desk_permission_for_some_doctypes_is_left_alone(self):
		# covers: AC-15
		desk = frappe.get_doc(
			{
				"doctype": PERMISSION,
				"user": CLERK,
				"allow": LOCATION,
				"for_value": self.shop_a,
				"apply_to_all_doctypes": 0,
				"applicable_for": EXPENSE,
			}
		).insert(ignore_permissions=True)
		self.set_users(self.shop_a, [(SHOP_MANAGER, 0)])
		self.set_users(self.shop_a, [])

		self.assertTrue(frappe.db.exists(PERMISSION, desk.name))

	def test_a_books_permission_deleted_in_desk_comes_back_on_save(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(CLERK, 1)])
		frappe.db.delete(PERMISSION, {"user": CLERK, "allow": LOCATION, "for_value": self.shop_a})
		self.set_users(self.shop_a, [(CLERK, 1)])

		self.assertEqual(owned_permissions(self.shop_a), {CLERK: 1})
		self.assertEqual(locations.user_default_location(CLERK), self.shop_a)

	def test_a_desk_permission_for_every_doctype_on_an_unlisted_user_is_removed(self):
		# covers: AC-15
		frappe.get_doc(
			{
				"doctype": PERMISSION,
				"user": CLERK,
				"allow": LOCATION,
				"for_value": self.shop_a,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
		self.set_users(self.shop_a, [(SHOP_MANAGER, 0)])

		self.assertEqual(owned_permissions(self.shop_a), {SHOP_MANAGER: 0})
		self.assertFalse(locations.is_limited(CLERK))

	def test_a_second_default_location_is_refused(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(CLERK, 1)])
		self.assertRaisesRegex(
			frappe.ValidationError,
			f"{CLERK} already has {self.shop_a} as their default location",
			self.set_users,
			self.shop_b,
			[(CLERK, 1)],
		)

	def test_a_user_listed_twice_is_refused(self):
		# covers: AC-15
		self.assertRaisesRegex(
			frappe.ValidationError,
			"listed more than once",
			self.set_users,
			self.shop_a,
			[(CLERK, 0), (CLERK, 1)],
		)

	def test_removing_a_user_with_an_open_shift_here_is_refused(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(self.cashier_a, 0)])
		with self.set_user(self.cashier_a):
			shift = make_opening_shift(0).update({"pos_profile": self.profile_a}).insert()
			shift.submit()

		self.assertRaisesRegex(
			frappe.ValidationError, "Close the open POS shift for", self.set_users, self.shop_a, []
		)
		# Another location's table is not held up by that shift.
		self.set_users(self.shop_b, [(self.cashier_a, 0)])
		self.set_users(self.shop_b, [])

	def test_deleting_a_location_deletes_its_user_permissions(self):
		# covers: AC-15
		spare = make_location("Spare")
		self.set_users(spare, [(CLERK, 0)])
		frappe.delete_doc(LOCATION, spare)

		self.assertFalse(frappe.db.exists(PERMISSION, {"allow": LOCATION, "for_value": spare}))
		self.assertFalse(locations.is_limited(CLERK))

	def test_only_managers_read_and_write_the_users_table(self):
		# covers: AC-15
		self.set_users(self.shop_a, [(SHOP_MANAGER, 0)])
		with self.set_user(CLERK):
			doc = frappe.get_doc(LOCATION, self.shop_a)
			doc.apply_fieldlevel_read_permissions()
			self.assertFalse(doc.get("users"))
			self.assertFalse(frappe.has_permission(LOCATION, "write"))
		with self.set_user(OTHER_MANAGER):
			self.assertIn(1, frappe.get_meta(LOCATION).get_permlevel_access("write"))

	def test_a_user_on_no_table_and_administrator_see_every_location(self):
		# covers: AC-15
		self.assertFalse(locations.is_limited(OTHER_MANAGER))
		self.assertFalse(locations.is_limited("Administrator"))

	def test_a_books_manager_picks_other_staff_users(self):
		# covers: AC-15
		with self.set_user(SHOP_MANAGER):
			found = search_users("User", "books-access", "name", 0, 20)
		self.assertTrue({CLERK, OTHER_MANAGER} <= {row.name for row in found})
		with self.set_user(CLERK):
			self.assertRaises(frappe.PermissionError, search_users, "User", "books", "name", 0, 20)


class IntegrationTestLimitedUserSees(LocationAccessTestCase):
	def setUp(self):
		super().setUp()
		set_tracking(True)
		self.set_users(self.shop_a, [(SHOP_MANAGER, 1)])
		self.at_a = self.expense(self.shop_a)
		self.at_b = self.expense(self.shop_b)
		set_tracking(False)
		self.unlocated = self.expense()
		set_tracking(True)

	def visible(self, doctype=EXPENSE, user=SHOP_MANAGER):
		with self.set_user(user):
			return set(frappe.get_list(doctype, pluck="name", limit_page_length=0))

	def test_limited_user_lists_only_their_locations_documents(self):
		# covers: AC-16
		visible = self.visible()
		self.assertIn(self.at_a.name, visible)
		self.assertNotIn(self.at_b.name, visible)
		self.assertNotIn(self.unlocated.name, visible)
		# An unlimited user sees all three.
		self.assertTrue(
			{self.at_a.name, self.at_b.name, self.unlocated.name} <= self.visible(user=OTHER_MANAGER)
		)

	def test_limited_user_cannot_open_an_unlocated_or_other_document(self):
		# covers: AC-16
		with self.set_user(SHOP_MANAGER):
			self.assertTrue(frappe.has_permission(EXPENSE, "read", doc=self.at_a.name))
			self.assertFalse(frappe.has_permission(EXPENSE, "read", doc=self.at_b.name))
			self.assertFalse(frappe.has_permission(EXPENSE, "read", doc=self.unlocated.name))

	def test_limited_user_ledger_has_only_their_located_rows(self):
		# covers: AC-16
		with self.set_user(SHOP_MANAGER):
			rows = frappe.get_list(
				LEDGER,
				filters={"voucher_no": ["in", [self.at_a.name, self.at_b.name, self.unlocated.name]]},
				fields=["voucher_no", "location"],
				limit_page_length=0,
			)
		self.assertEqual({row.voucher_no for row in rows}, {self.at_a.name})

	def test_limited_user_cannot_save_at_another_location(self):
		# covers: AC-16
		with self.set_user(SHOP_MANAGER):
			self.assertRaises(frappe.PermissionError, self.expense, self.shop_b)

	def test_a_journal_split_across_locations_is_hidden_from_a_limited_user(self):
		# covers: AC-16
		split = self.journal(
			[
				{"account": self.rent, "debit": 600, "location": self.shop_a},
				{"account": self.rent, "debit": 400, "location": self.shop_b},
				{"account": self.cash, "credit": 1000, "location": self.shop_a},
			]
		)
		own = self.journal(
			[
				{"account": self.rent, "debit": 50, "location": self.shop_a},
				{"account": self.cash, "credit": 50, "location": self.shop_a},
			]
		)
		visible = self.visible(JOURNAL)
		self.assertIn(own.name, visible)
		self.assertNotIn(split.name, visible)
		with self.set_user(SHOP_MANAGER):
			self.assertFalse(frappe.has_permission(JOURNAL, "read", doc=split.name))
		# Its rows still count in the limited user's P&L.
		self.assertEqual(self.ledger_debit_at_a(split.name), 600)

	def test_a_stock_move_between_locations_is_hidden_from_a_limited_user(self):
		# covers: AC-16
		move = make_movement(
			"MaterialTransfer",
			[{"item": self.item, "from_location": self.shop_a, "to_location": self.shop_b, "quantity": 1}],
		)
		move.submit()
		self.assertNotIn(move.name, self.visible("Books Stock Movement"))
		self.assertIn(move.name, self.visible("Books Stock Movement", user=OTHER_MANAGER))

	def test_tracking_off_hides_nothing_new(self):
		# covers: AC-16, AC-20
		set_tracking(False)
		visible = self.visible()
		self.assertIn(self.unlocated.name, visible)
		with self.set_user(SHOP_MANAGER):
			self.assertTrue(frappe.has_permission(EXPENSE, "read", doc=self.unlocated.name))
		self.assertEqual(locations.location_query_conditions(SHOP_MANAGER, EXPENSE), "")

	def test_settings_with_another_location_stay_readable(self):
		# covers: AC-16
		frappe.db.set_single_value("Books Defaults", "shipment_location", self.shop_b)
		frappe.db.set_single_value("Books Pos Settings", "inventory", self.shop_b)
		with self.set_user(SHOP_MANAGER):
			for doctype in ("Books Defaults", "Books Pos Settings", "Books Inventory Settings"):
				self.assertTrue(frappe.has_permission(doctype, "read", doc=frappe.get_doc(doctype)), doctype)

	def test_pos_profiles_at_other_locations_are_dropped(self):
		# covers: AC-16
		profile = frappe.get_doc("Books Pos Profile", self.profile_b)
		profile.append("users", {"user": self.cashier_a})
		profile.save()
		self.set_users(self.shop_a, [(self.cashier_a, 0)])
		with self.set_user(self.cashier_a):
			self.assertEqual(allowed_profiles(), [self.profile_a])

	def ledger_debit_at_a(self, journal):
		with self.set_user(SHOP_MANAGER):
			rows = frappe.get_list(
				LEDGER,
				filters={"voucher_no": journal, "account": self.rent, "reverted": 0},
				fields=[{"SUM": "debit", "as": "debit"}],
			)
		return rows[0].debit


class IntegrationTestCombinedReportsGuard(LocationAccessTestCase):
	def setUp(self):
		super().setUp()
		self.set_users(self.shop_a, [(SHOP_MANAGER, 0)])
		set_tracking(True)

	def test_limited_user_is_refused_the_combined_reports(self):
		# covers: AC-17
		message = "Only users who can see every location can view this report"
		with self.set_user(SHOP_MANAGER):
			for report in ("Books Balance Sheet", "Books Trial Balance"):
				self.assertRaisesRegex(frappe.PermissionError, message, run, report, filters={})
			self.assertRaisesRegex(frappe.PermissionError, message, get_cash_balances)
			self.assertRaisesRegex(frappe.PermissionError, message, get_account_balances)

	def test_unlimited_user_and_tracking_off_still_see_them(self):
		# covers: AC-17, AC-20
		with self.set_user(OTHER_MANAGER):
			run("Books Trial Balance", filters={})
			get_account_balances()
		set_tracking(False)
		with self.set_user(SHOP_MANAGER):
			run("Books Trial Balance", filters={})
			get_cash_balances()


def owned_permissions(location):
	rows = frappe.get_all(
		PERMISSION,
		filters={"allow": LOCATION, "for_value": location, "apply_to_all_doctypes": 1},
		fields=["user", "is_default"],
	)
	return {row.user: row.is_default for row in rows}


def message_texts():
	return [frappe.parse_json(message).get("message") for message in frappe.local.message_log]
