"""Two POS profiles selling, counting and closing side by side (spec 0028)."""

import frappe
from frappe.tests import IntegrationTestCase, timeout
from frappe.utils import add_days, now_datetime

from frappe_books.accounting.returns import map_return
from frappe_books.commerce.pos import open_shift_name, profile_index_name, transacted_amounts
from frappe_books.commerce.pos_profiles import (
	CounterChangedError,
	allowed_profiles,
	check_profile,
	clear_allowed_profiles,
	get_pos_profiles,
	lock_counter,
	open_shifts_report,
)
from frappe_books.frappe_books.doctype.books_pos_closing_shift.test_books_pos_closing_shift import (
	cash_amounts,
	close_shift,
	make_closing_shift,
)
from frappe_books.frappe_books.doctype.books_pos_opening_shift.books_pos_opening_shift import get_open_shift
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	debits,
	make_opening_shift,
	set_pos_accounts,
)
from frappe_books.frappe_books.doctype.books_stock_movement.test_books_stock_movement import make_movement
from frappe_books.inventory.availability import get_stock_location
from frappe_books.patches import link_pos_shifts_to_profiles
from frappe_books.tests.accounting import (
	ensure_user,
	make_account,
	make_item,
	make_party,
	set_inventory_accounts,
	stock_quantity,
	unique_name,
)


class IntegrationTestPosProfiles(IntegrationTestCase):
	def setUp(self):
		self.settings_counter = set_pos_accounts()
		frappe.db.set_single_value("Books Inventory Settings", "enable_point_of_sale", 1)
		frappe.db.set_single_value("Books Pos Settings", "pos_profile", None)
		self.receivable = make_account("POS Receivable", account_type="Receivable")
		frappe.db.set_single_value("Books Pos Settings", "default_account", self.receivable.name)
		income = make_account("POS Sales", root_type="Income", account_type="Income Account")
		cogs = make_account("POS COGS", root_type="Expense", account_type="Cost of Goods Sold")
		stock = make_account("POS Stock", account_type="Stock")
		received = make_account("POS Received", root_type="Liability")
		frappe.db.set_single_value("Books Accounting Settings", "discount_account", cogs.name)
		set_inventory_accounts(stock.name, received.name, cogs.name)
		self.party = make_party(self.receivable.name)
		self.income = income.name
		self.item = make_item(income.name, received.name, track_item=1, rate=10).name
		self.counter_a = make_account("Shop A Counter", account_type="Cash").name
		# Rows stay for the class's later tests, so each test lists its own cashiers.
		self.cashier_a = make_cashier()
		self.cashier_b = make_cashier()
		self.service = make_item(income.name, make_account("POS Expense", root_type="Expense").name).name
		self.shop_a = self.make_location("Shop A")
		self.shop_b = self.make_location("Shop B")
		self.profile_a = self.make_profile(self.shop_a, [self.cashier_a], cash_account=self.counter_a)
		self.profile_b = self.make_profile(self.shop_b, [self.cashier_b])

	def test_two_profiles_sell_and_close_side_by_side(self):
		# covers: AC-2, AC-5, AC-6, AC-7, AC-8, AC-9
		with self.set_user(self.cashier_a):
			opening_a = self.open_shift(self.profile_a)
			sale_a = self.sell(self.profile_a, quantity=1)
		with self.set_user(self.cashier_b):
			opening_b = self.open_shift(self.profile_b)
			sale_b = self.sell(self.profile_b, quantity=2)

		self.assertEqual(
			(sale_a.pos_opening_shift, sale_b.pos_opening_shift), (opening_a.name, opening_b.name)
		)
		self.assertEqual(stock_quantity(self.item, self.shop_a), 4)
		self.assertEqual(stock_quantity(self.item, self.shop_b), 3)
		self.assertEqual(opening_a.cash_account, self.counter_a)
		self.assertEqual(opening_b.cash_account, self.settings_counter)

		with self.set_user(self.cashier_a):
			closing_a = close_shift(opening_a, 10)
		self.assertEqual(closing_a.pos_profile, self.profile_a)
		self.assertEqual(cash_amounts(closing_a).expected_amount, 10)
		self.assertEqual(open_shift_name(self.profile_b), opening_b.name)
		with self.set_user(self.cashier_b):
			closing_b = close_shift(opening_b, 20)
		self.assertEqual(cash_amounts(closing_b).expected_amount, 20)
		self.assertEqual(debits(self.journal_entries(closing_a), self.counter_a), 0)
		self.assertEqual(self.credit(closing_a, self.counter_a), 10)
		self.assertEqual(self.credit(closing_b, self.settings_counter), 20)

	def test_a_profile_has_one_open_shift(self):
		# covers: AC-5
		self.open_shift(self.profile_a)
		self.open_shift(self.profile_b)
		second = make_opening_shift(0).update({"pos_profile": self.profile_a}).insert()

		self.assertRaisesRegex(frappe.ValidationError, f"already open for {self.profile_a}", second.submit)

	def test_a_cashier_cannot_use_another_profile(self):
		# covers: AC-2, AC-4, AC-7
		opening_b = self.open_shift(self.profile_b)
		with self.set_user(self.cashier_a):
			self.assertEqual(allowed_profiles(), [self.profile_a])
			self.assertRaises(frappe.PermissionError, self.open_shift, self.profile_b)
			self.assertRaises(frappe.PermissionError, self.sell, self.profile_b, 1)
			self.assertRaises(frappe.PermissionError, close_shift, opening_b, 0)
			self.assertRaises(frappe.PermissionError, get_open_shift, self.profile_b)
			self.assertRaises(
				frappe.PermissionError, get_stock_location, "Books Sales Invoice", True, self.profile_b
			)
		# A manager may use every profile.
		self.assertIsNone(check_profile(self.profile_b))
		self.assertEqual(close_shift(opening_b, 0).docstatus, 1)

	def test_get_pos_profiles_lists_location_and_open_shift(self):
		# covers: AC-2
		opening = self.open_shift(self.profile_a)
		with self.set_user(self.cashier_a):
			profiles = get_pos_profiles()

		self.assertEqual(
			profiles, [{"name": self.profile_a, "inventory": self.shop_a, "open_shift": opening.name}]
		)
		names = [profile["name"] for profile in get_pos_profiles()]
		self.assertEqual(names[0], None)
		self.assertIn(self.profile_a, names)

	def test_an_unlisted_user_keeps_the_pos_settings_profile(self):
		# covers: AC-2, AC-13
		unlisted = make_cashier()
		with self.set_user(unlisted):
			self.assertEqual(allowed_profiles(), [None])
			opening = self.open_shift(None)
			sale = self.sell(None, quantity=0)
		self.assertIsNone(opening.pos_profile)
		self.assertEqual(sale.pos_opening_shift, opening.name)

	def test_no_profile_sent_reads_the_pos_settings_profile(self):
		# covers: AC-2, AC-13
		frappe.db.set_single_value("Books Pos Settings", "pos_profile", self.profile_b)
		opening = self.open_shift(None)
		sale = self.sell(None, quantity=1)

		self.assertEqual(opening.pos_profile, self.profile_b)
		self.assertEqual((sale.pos_profile, sale.pos_opening_shift), (self.profile_b, opening.name))
		self.assertEqual(stock_quantity(self.item, self.shop_b), 4)

	def test_a_sale_needs_its_profiles_open_shift(self):
		# covers: AC-8
		self.open_shift(self.profile_b)
		invoice = self.new_sale(self.profile_a, 1).insert()

		self.assertRaisesRegex(
			frappe.ValidationError, f"Open a POS shift for {self.profile_a}", invoice.submit
		)

	def test_a_late_cash_payment_uses_the_shifts_counter(self):
		# covers: AC-6
		opening = self.open_shift(self.profile_a)
		sale = self.new_sale(self.profile_a, 1).insert()
		sale.submit()
		close_shift(opening, 0)

		from frappe_books.frappe_books.doctype.books_sales_invoice.books_sales_invoice import make_payment

		self.assertEqual(make_payment(sale.name).payment_account, self.counter_a)

	def test_a_return_takes_the_refunding_profile_and_shift(self):
		# covers: AC-10
		frappe.db.set_single_value("Books Accounting Settings", "enable_invoice_returns", 1)
		self.open_shift(self.profile_a)
		sale = self.sell(self.profile_a, quantity=1)
		opening_b = self.open_shift(self.profile_b)

		refund = map_return(sale.doctype, sale.name)
		self.assertIsNone(refund.pos_profile)
		refund.pos_profile = self.profile_b
		refund.append("payments", {"payment_method": "Cash", "amount": 10})
		refund.insert().submit()

		self.assertEqual(refund.pos_opening_shift, opening_b.name)
		self.assertEqual(stock_quantity(self.item, self.shop_b), 6)
		self.assertEqual(cash_amounts(close_shift(opening_b, 0)).expected_amount, -10)

	def test_a_return_needs_an_open_shift(self):
		# covers: AC-10
		frappe.db.set_single_value("Books Accounting Settings", "enable_invoice_returns", 1)
		opening = self.open_shift(self.profile_a)
		sale = self.sell(self.profile_a, quantity=1)
		close_shift(opening, 10)

		refund = map_return(sale.doctype, sale.name)
		refund.pos_profile = self.profile_a
		refund.insert()
		self.assertRaisesRegex(frappe.ValidationError, "before refunding a POS invoice", refund.submit)

	def test_a_held_sale_keeps_its_profile(self):
		# covers: AC-11
		draft = self.new_sale(self.profile_a, 1).insert()
		draft.pos_profile = self.profile_b

		self.assertRaisesRegex(frappe.ValidationError, f"belongs to POS profile {self.profile_a}", draft.save)

	def test_an_amend_gets_a_fresh_shift(self):
		# covers: AC-8
		first = self.open_shift(self.profile_a)
		sale = self.new_sale(self.profile_a, 1).insert()
		sale.submit()
		sale.cancel()
		close_shift(first, 0)
		second = self.open_shift(self.profile_a)

		amended = frappe.copy_doc(sale, ignore_no_copy=False)
		amended.amended_from = sale.name
		amended.docstatus = 0
		amended.back_reference = None
		amended.insert()
		self.assertEqual((amended.pos_profile, amended.pos_opening_shift), (self.profile_a, None))
		amended.submit()
		self.assertEqual(amended.pos_opening_shift, second.name)

	def test_a_user_is_listed_once_per_profile(self):
		# covers: AC-1
		profile = frappe.get_doc("Books Pos Profile", self.profile_a)
		profile.append("users", {"user": self.cashier_a})

		self.assertRaisesRegex(frappe.ValidationError, "listed more than once", profile.save)

	def test_the_profile_counter_must_be_a_cash_account(self):
		# covers: AC-1
		profile = frappe.get_doc("Books Pos Profile", self.profile_a)
		profile.cash_account = self.receivable.name

		self.assertRaises(frappe.ValidationError, profile.save)

	def test_an_open_profile_keeps_its_location_and_cash_account(self):
		# covers: AC-12
		self.open_shift(self.profile_a)
		profile = frappe.get_doc("Books Pos Profile", self.profile_a)
		profile.inventory = self.shop_b
		self.assertRaisesRegex(frappe.ValidationError, "before changing its location", profile.save)

		profile.reload()
		profile.cash_account = None
		self.assertRaisesRegex(frappe.ValidationError, "before changing its location", profile.save)

		# Users can change at any time.
		profile.reload()
		profile.append("users", {"user": make_cashier()})
		profile.save()

	def test_an_open_default_counter_keeps_the_settings_location_and_profile(self):
		# covers: AC-12
		self.open_shift(None)
		settings = frappe.get_single("Books Pos Settings")
		settings.inventory = self.shop_b
		self.assertRaisesRegex(frappe.ValidationError, "the default counter before changing", settings.save)

		settings.reload()
		settings.pos_profile = self.profile_a
		self.assertRaisesRegex(frappe.ValidationError, "the default counter before changing", settings.save)

	def test_the_settings_profile_stays_while_its_shift_is_open(self):
		# covers: AC-12
		frappe.db.set_single_value("Books Pos Settings", "pos_profile", self.profile_a)
		self.open_shift(self.profile_a)
		settings = frappe.get_single("Books Pos Settings")
		settings.pos_profile = self.profile_b

		self.assertRaisesRegex(frappe.ValidationError, f"for {self.profile_a} before changing", settings.save)

	def test_a_shift_with_sales_is_closed_not_cancelled(self):
		# covers: AC-12
		opening = self.open_shift(self.profile_a)
		self.sell(self.profile_a, quantity=1)

		self.assertRaises(frappe.LinkExistsError, frappe.get_doc(opening.doctype, opening.name).cancel)

	def test_pos_cannot_turn_off_with_shifts_open(self):
		# covers: AC-15
		self.open_shift(self.profile_a)
		self.open_shift(None)
		settings = frappe.get_single("Books Inventory Settings")
		settings.enable_point_of_sale = 0

		self.assertRaisesRegex(
			frappe.ValidationError,
			f"open POS shifts for the default counter, {self.profile_a}",
			settings.save,
		)

	def test_the_upgrade_patch_links_old_shifts_and_sales(self):
		# covers: AC-14
		frappe.db.set_single_value("Books Pos Settings", "pos_profile", self.profile_b)
		first = self.open_and_sell()
		close_shift(first[0], 0)
		second = self.open_and_sell()
		close_shift(second[0], 0)
		still_open = self.open_and_sell()
		gap = self.sell(None, quantity=0)
		self.make_old(first, "2041-01-01 08:00", "2041-01-01 18:00", "2041-01-01 18:00")
		self.make_old(second, "2041-01-02 08:00", "2041-01-03 10:00", "2041-01-02 08:00")
		self.make_old(still_open, "2041-01-03 08:00", None, "2041-01-03 09:00")
		self.make_old((None, gap), None, None, "2041-01-01 20:00")

		link_pos_shifts_to_profiles.execute()

		for opening, sale in (first, second, still_open):
			self.assertEqual(self.links(sale), (opening.name, self.profile_b))
			self.assertEqual(
				frappe.db.get_value(opening.doctype, opening.name, ["pos_profile", "cash_account"]),
				(self.profile_b, self.settings_counter),
			)
		closing = frappe.db.get_value(
			"Books Pos Closing Shift", {"opening_shift": first[0].name}, "pos_profile"
		)
		self.assertEqual(closing, self.profile_b)
		# Ends are included, a sale between shifts stays unlinked, and the later shift wins an overlap.
		self.assertEqual(self.links(gap), (None, None))
		self.assertEqual(transacted_amounts(still_open[0].name), {"Cash": 10})

		frappe.db.set_single_value("Books Pos Settings", "pos_profile", self.profile_a)
		frappe.db.set_single_value("Books Pos Settings", "cash_account", None)
		link_pos_shifts_to_profiles.execute()

		self.assertEqual(self.links(first[1]), (first[0].name, self.profile_b))
		self.assertEqual(frappe.db.get_value(first[0].doctype, first[0].name, "pos_profile"), self.profile_b)

	def test_the_open_shifts_report_lists_each_open_profile(self):
		# covers: AC-14
		opening = self.open_shift(self.profile_a)

		rows = {row["pos_profile"]: row for row in open_shifts_report()}

		self.assertEqual(rows[self.profile_a]["opening_shift"], opening.name)
		self.assertNotIn(self.profile_b, rows)

	def test_the_open_shifts_report_is_empty_with_every_shift_closed(self):
		# covers: AC-14
		self.assertEqual(open_shifts_report(), [])

	def test_the_upgrade_patch_skips_cancelled_shifts_and_needs_no_counter(self):
		# covers: AC-14
		cancelled = self.open_shift(None)
		frappe.get_doc(cancelled.doctype, cancelled.name).cancel()
		closed = self.open_and_sell()
		inside_cancelled = self.sell(None, quantity=0)
		close_shift(closed[0], 0)
		frappe.db.set_value(
			cancelled.doctype, cancelled.name, "opening_date", "2042-01-01 08:00", update_modified=False
		)
		self.make_old(closed, "2042-01-02 08:00", "2042-01-02 18:00", "2042-01-02 12:00")
		self.make_old((None, inside_cancelled), None, None, "2042-01-01 12:00")
		frappe.db.set_single_value("Books Pos Settings", "cash_account", None)

		link_pos_shifts_to_profiles.execute()

		# A cancelled shift has no range, so a sale only inside it stays unlinked.
		self.assertEqual(self.links(inside_cancelled), (None, None))
		self.assertEqual(self.links(closed[1]), (closed[0].name, None))
		self.assertIsNone(frappe.db.get_value(closed[0].doctype, closed[0].name, "cash_account"))

	def test_the_shift_lists_show_and_filter_by_profile(self):
		# covers: AC-15
		for doctype in ("Books Pos Opening Shift", "Books Pos Closing Shift"):
			field = frappe.get_meta(doctype).get_field("pos_profile")
			with self.subTest(doctype=doctype):
				self.assertTrue(field.in_list_view)
				self.assertTrue(field.in_standard_filter)

	def test_only_a_manager_edits_a_profiles_users(self):
		# covers: AC-1
		with self.set_user(self.cashier_a):
			self.assertFalse(frappe.has_permission("Books Pos Profile", "write"))
			self.assertTrue(frappe.has_permission("Books Pos Profile", "read"))

	def open_and_sell(self):
		opening = self.open_shift(None)
		return opening, self.sell(None, quantity=0)

	def make_old(self, shift_and_sale, opened, closed, sold):
		"""Turn records into ones from before spec 0028: no profile, counter or shift link."""
		opening, sale = shift_and_sale
		if opening:
			frappe.db.set_value(
				opening.doctype,
				opening.name,
				{"opening_date": opened, "pos_profile": None, "cash_account": None},
				update_modified=False,
			)
			for closing in frappe.get_all(
				"Books Pos Closing Shift", {"opening_shift": opening.name}, pluck="name"
			):
				frappe.db.set_value(
					"Books Pos Closing Shift",
					closing,
					{"closing_date": closed, "pos_profile": None},
					update_modified=False,
				)
		frappe.db.set_value(
			sale.doctype,
			sale.name,
			{"date": sold, "pos_profile": None, "pos_opening_shift": None},
			update_modified=False,
		)

	def links(self, sale):
		return frappe.db.get_value(sale.doctype, sale.name, ["pos_opening_shift", "pos_profile"])

	def make_location(self, label):
		location = frappe.get_doc({"doctype": "Books Location", "name": unique_name(label)}).insert().name
		make_movement(
			"MaterialReceipt",
			[{"item": self.item, "to_location": location, "quantity": 5, "rate": 10}],
		).submit()
		return location

	def make_profile(self, location, users, **values):
		return (
			frappe.get_doc(
				{
					"doctype": "Books Pos Profile",
					"name": unique_name("POS Profile"),
					"inventory": location,
					"can_change_rate": 1,
					"can_edit_discount": 1,
					"users": [{"user": user} for user in users],
					**values,
				}
			)
			.insert()
			.name
		)

	def open_shift(self, profile):
		shift = make_opening_shift(0).update({"pos_profile": profile}).insert()
		shift.submit()
		return shift

	def new_sale(self, profile, quantity):
		return frappe.get_doc(
			{
				"doctype": "Books Sales Invoice",
				"party": self.party.name,
				"account": self.receivable.name,
				"is_pos": 1,
				"pos_profile": profile,
				"items": [{"item": self.item, "account": self.income, "rate": 10, "quantity": quantity or 1}],
			}
		)

	def sell(self, profile, quantity):
		"""Sell `quantity` of the tracked item (a service row when 0) and pay it in cash."""
		invoice = self.new_sale(profile, quantity)
		if not quantity:
			invoice.items[0].item = self.service
		invoice.insert()
		invoice.append("payments", {"payment_method": "Cash", "amount": invoice.grand_total})
		invoice.save()
		invoice.submit()
		return invoice

	def journal_entries(self, shift):
		return frappe.get_all(
			"Books Ledger Entry",
			filters={"voucher_no": shift.journal_entry, "reverted": 0},
			fields=["account", "debit", "credit"],
		)

	def credit(self, shift, account):
		return sum(row.credit for row in self.journal_entries(shift) if row.account == account)


def make_cashier():
	return ensure_user(f"books-pos-{frappe.generate_hash(length=8)}@example.com", "Books Cashier")


class IntegrationTestPosCounterLock(IntegrationTestCase):
	"""Two connections race on one counter; the lock lets only one through (spec 0028 AC-5, AC-8).

	The second connection must see the profile, so its records are committed and removed afterwards.
	"""

	def setUp(self):
		self.created = []
		self.addCleanup(self.remove_created)
		for root_type in ("Asset", "Income", "Expense"):
			if not frappe.db.exists("Books Account", f"Test {root_type}"):
				self.created.append(("Books Account", f"Test {root_type}"))
		self.receivable = self.keep(make_account("POS Lock Receivable", account_type="Receivable")).name
		income = self.keep(make_account("POS Lock Income", root_type="Income", account_type="Income Account"))
		expense = self.keep(
			make_account("POS Lock Expense", root_type="Expense", account_type="Expense Account")
		)
		counter = self.keep(make_account("POS Lock Counter", account_type="Cash"))
		self.income = income.name
		self.item = self.keep(make_item(income.name, expense.name)).name
		self.party = self.keep(make_party(self.receivable)).name
		location = self.keep(
			frappe.get_doc({"doctype": "Books Location", "name": unique_name("Lock Shop")}).insert()
		)
		profile = {
			"doctype": "Books Pos Profile",
			"name": unique_name("Lock Profile"),
			"inventory": location.name,
			"cash_account": counter.name,
		}
		self.profile = self.keep(frappe.get_doc(profile).insert()).name
		frappe.db.commit()

	def keep(self, doc):
		self.created.append((doc.doctype, doc.name))
		return doc

	def remove_created(self):
		"""Remove every committed record, carrying on past one that fails so the rest still go."""
		frappe.db.rollback()
		failures = []
		for doctype, name in reversed(self.created):
			try:
				if frappe.db.get_value(doctype, name, "docstatus") == 1:
					frappe.get_doc(doctype, name).cancel()
				frappe.db.delete("Books Ledger Entry", {"voucher_no": name})
				frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
			except Exception as error:
				failures.append(f"{doctype} {name}: {error}")
		frappe.db.commit()
		if failures:
			self.fail("Records left behind: " + "; ".join(failures))

	@timeout(20, "The second connection never stopped waiting for the counter lock")
	def test_two_opens_of_one_profile_give_one_open_shift(self):
		# covers: AC-5
		first, second = (
			self.keep(make_opening_shift(0).update({"pos_profile": self.profile}).insert()) for _ in range(2)
		)
		frappe.db.commit()

		with self.primary_connection():
			frappe.get_doc(first.doctype, first.name).submit()

		with self.secondary_connection():
			short_lock_wait()
			self.assertRaises(frappe.QueryTimeoutError, frappe.get_doc(second.doctype, second.name).submit)

	@timeout(20, "The sale never stopped waiting for the counter lock")
	def test_a_sale_waits_while_its_counter_is_being_closed(self):
		# covers: AC-8
		with self.primary_connection():
			# The close takes this lock before it reads the shift's sales.
			lock_counter(self.profile)

		with self.secondary_connection():
			short_lock_wait()
			clear_allowed_profiles()
			sale = self.new_sale().insert()
			self.assertRaises(frappe.QueryTimeoutError, sale.submit)

	@timeout(20, "The second open never got the counter lock")
	def test_an_open_after_the_wait_sees_the_shift_just_opened(self):
		# covers: AC-5
		first, second = (
			self.keep(make_opening_shift(0).update({"pos_profile": self.profile}).insert()) for _ in range(2)
		)
		frappe.db.commit()
		with self.secondary_connection():
			# The request reads first, so its snapshot is older than the other open.
			second = frappe.get_doc(second.doctype, second.name)
			self.assertIsNone(open_shift_name(self.profile))

		with self.primary_connection():
			frappe.get_doc(first.doctype, first.name).submit()
			frappe.db.commit()

		with self.secondary_connection():
			self.assertRaisesRegex(*after_the_wait("already open"), second.submit)

	@timeout(20, "The sale never got the counter lock")
	def test_a_sale_after_the_wait_sees_its_shift_closed(self):
		# covers: AC-8
		opening = self.keep(make_opening_shift(0).update({"pos_profile": self.profile}).insert())
		opening.submit()
		closing = self.keep(make_closing_shift(opening, 0).insert())
		frappe.db.commit()
		with self.secondary_connection():
			clear_allowed_profiles()
			sale = self.new_sale().insert()
			self.assertEqual(open_shift_name(self.profile), opening.name)

		with self.primary_connection():
			frappe.get_doc(closing.doctype, closing.name).submit()
			frappe.db.commit()

		with self.secondary_connection():
			self.assertRaisesRegex(*after_the_wait("Open a POS shift for"), sale.submit)

	@timeout(20, "The close never got the counter lock")
	def test_a_close_after_the_wait_counts_the_sale_just_made(self):
		# covers: AC-7, AC-8
		opening = self.keep(make_opening_shift(0).update({"pos_profile": self.profile}).insert())
		opening.submit()
		closing = self.keep(make_closing_shift(opening, 0).insert())
		frappe.db.commit()
		with self.secondary_connection():
			closing = frappe.get_doc(closing.doctype, closing.name)

		with self.primary_connection():
			sale = self.keep(self.new_sale().insert())
			sale.append("payments", {"payment_method": "Cash", "amount": sale.grand_total})
			sale.save()
			sale.submit()
			for payment in frappe.get_all("Books Payment For", {"reference_name": sale.name}, pluck="parent"):
				self.keep(frappe.get_doc("Books Payment", payment))
			frappe.db.commit()

		with self.secondary_connection():
			if snapshot_isolation():
				self.assertRaisesRegex(*after_the_wait(""), closing.submit)
			else:
				closing.submit()
				self.assertEqual(cash_amounts(closing).expected_amount, 10)

	@timeout(20, "The second sale never got its number")
	def test_two_counters_saving_at_once_both_get_a_number(self):
		with self.secondary_connection():
			require_snapshot_isolation(self)
			# The request reads first, so its snapshot is older than the other counter's sale.
			second = self.new_sale()
			self.assertIsNone(frappe.db.exists("Books Sales Invoice", {"party": self.party}))

		with self.primary_connection():
			first = self.keep(self.new_sale().insert())
			frappe.db.commit()

		with self.secondary_connection():
			self.keep(second.insert())
			frappe.db.commit()

		self.assertEqual(series_count(second.name), series_count(first.name) + 1)

	@timeout(20, "One profile's counter lock held up another profile")
	def test_a_counter_lock_leaves_other_profiles_free(self):
		# covers: AC-5
		other = self.keep(
			frappe.get_doc(
				{
					"doctype": "Books Pos Profile",
					"name": unique_name("Lock Profile"),
					"inventory": frappe.db.get_value("Books Pos Profile", self.profile, "inventory"),
				}
			).insert()
		).name
		# The other profile's shift is the newer one, which a scan by date would reach first.
		for profile, opened in ((self.profile, add_days(now_datetime(), -1)), (other, now_datetime())):
			shift = make_opening_shift(0).update({"pos_profile": profile, "opening_date": opened})
			self.keep(shift.insert()).submit()
		frappe.db.commit()

		with self.primary_connection():
			lock_counter(self.profile)
			open_shift_name(self.profile, lock=True)

		with self.secondary_connection():
			short_lock_wait()
			lock_counter(other)
			self.assertTrue(open_shift_name(other, lock=True))

	def new_sale(self):
		return frappe.get_doc(
			{
				"doctype": "Books Sales Invoice",
				"party": self.party,
				"account": self.receivable,
				"is_pos": 1,
				"pos_profile": self.profile,
				"items": [{"item": self.item, "account": self.income, "rate": 10, "quantity": 1}],
			}
		)


def series_count(name):
	"""The number at the end of a document's name, e.g. 1024 for SINV-1024."""
	return int(name.rsplit("-", 1)[1])


def require_snapshot_isolation(test):
	"""Work as MariaDB 11.8 does by default, on this connection only."""
	if not frappe.db.sql("show variables like 'innodb_snapshot_isolation'"):
		test.skipTest("This MariaDB has no innodb_snapshot_isolation")
	frappe.db.sql("set session innodb_snapshot_isolation = on")
	frappe.db.commit()


def snapshot_isolation():
	"""MariaDB 11.8 turns this on by default; 10.11 has it off (`--innodb-snapshot-isolation=ON` to match)."""
	row = frappe.db.sql("show variables like 'innodb_snapshot_isolation'")
	return bool(row) and row[0][1] == "ON"


class IntegrationTestPosProfileIndex(IntegrationTestCase):
	"""Frappe names the opening shift `pos_profile` index `pos_profile` on a new site and
	`pos_profile_index` on a migrated one; the locked read must work with either (spec 0028 AC-5).

	Renaming an index commits, so this test writes no records before it does.
	"""

	def test_a_locked_read_works_with_either_index_name(self):
		# covers: AC-5
		profile_index_name.clear_cache()
		current = profile_index_name()
		self.assertIsNotNone(current)
		other = "pos_profile" if current == "pos_profile_index" else "pos_profile_index"
		rename_profile_index(current, other)
		self.addCleanup(rename_profile_index, other, current)

		self.assertEqual(profile_index_name(), other)
		self.assertIsNone(open_shift_name(unique_name("No Such Profile"), lock=True))
		open_shift_name(None, lock=True)


def rename_profile_index(old, new):
	frappe.db.sql_ddl(f"ALTER TABLE `tabBooks Pos Opening Shift` RENAME INDEX `{old}` TO `{new}`")
	profile_index_name.clear_cache()


def after_the_wait(message):
	"""What a request sees after waiting on the counter lock (spec 0028 AC-5, AC-8).

	Without snapshot isolation its locking read sees the latest rows, so it fails with the exact
	message; with it, the database refuses that read and the request is asked to try again.
	"""
	if snapshot_isolation():
		return CounterChangedError, "changed while this request waited"
	return frappe.ValidationError, message


def short_lock_wait():
	frappe.db.sql("set session innodb_lock_wait_timeout = 1")
