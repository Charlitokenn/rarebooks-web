# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt

import re
import time
from decimal import Decimal
from threading import Event, Thread
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from frappe_books.inventory import opening_stock, stock_posting
from frappe_books.series import default_series
from frappe_books.tests.accounting import (
	ensure_user,
	ledger_entries,
	make_account,
	make_invoice,
	make_item,
	make_party,
	stock_quantity,
	unique_name,
)

READ_ONLY_USER = "books-movement-preview-reader@example.com"


class IntegrationTestBooksStockMovement(IntegrationTestCase):
	def setUp(self):
		income = make_account("Income", root_type="Income")
		received = make_account("Received", root_type="Liability")
		self.item = make_item(income.name, received.name, track_item=1)
		self.warehouse = frappe.get_doc(
			{"doctype": "Books Location", "name": unique_name("Warehouse")}
		).insert()

	def test_receipt_transfer_availability_and_cancel(self):
		receipt = make_movement(
			"MaterialReceipt",
			[{"item": self.item.name, "to_location": "Stores", "quantity": 5, "rate": 10}],
		)
		receipt.submit()
		self.assertEqual(stock_quantity(self.item.name, "Stores"), 5)

		transfer = make_movement(
			"MaterialTransfer",
			[
				{
					"item": self.item.name,
					"from_location": "Stores",
					"to_location": self.warehouse.name,
					"quantity": 3,
					"rate": 10,
				}
			],
		)
		transfer.submit()
		self.assertEqual(stock_quantity(self.item.name, "Stores"), 2)
		self.assertEqual(stock_quantity(self.item.name, self.warehouse.name), 3)

		issue = make_movement(
			"MaterialIssue",
			[{"item": self.item.name, "from_location": "Stores", "quantity": 3, "rate": 10}],
		)
		self.assertRaises(frappe.ValidationError, issue.submit)

		transfer.cancel()
		self.assertEqual(stock_quantity(self.item.name, "Stores"), 5)
		self.assertEqual(stock_quantity(self.item.name, self.warehouse.name), 0)

	def test_rows_together_cannot_exceed_available_stock(self):
		self._receive(6)
		issue = make_movement(
			"MaterialIssue",
			[{"item": self.item.name, "from_location": "Stores", "quantity": 5, "rate": 10}] * 2,
		)

		message = f"Insufficient stock for {self.item.name} in Stores. Available: 6; required: 10."
		self.assertRaisesRegex(frappe.ValidationError, re.escape(message), issue.submit)
		self.assertEqual(stock_quantity(self.item.name, "Stores"), 6)

	def test_serial_number_cannot_repeat_in_a_row(self):
		item = self._serial_item()
		receipt = frappe.get_doc(
			movement_values(
				"MaterialReceipt",
				[
					{
						"item": item,
						"to_location": "Stores",
						"quantity": 2,
						"rate": 5,
						"serial_number": "S1\nS1",
					}
				],
			)
		)

		self.assertRaisesRegex(frappe.ValidationError, "more than once", receipt.insert)

	def test_serial_numbers_must_match_the_quantity(self):
		item = self._serial_item()
		row = {"item": item, "from_location": "Stores", "quantity": 2, "rate": 5, "serial_number": "S1"}
		issue = frappe.get_doc(movement_values("MaterialIssue", [row]))

		message = f"Need 2 Serial Numbers for Item {item}. You have provided 1"
		self.assertRaisesRegex(frappe.ValidationError, re.escape(message), issue.insert)

	def test_serial_number_cannot_repeat_across_rows(self):
		item = self._serial_item()
		row = {"item": item, "to_location": "Stores", "quantity": 1, "rate": 5, "serial_number": "S1"}
		receipt = frappe.get_doc(movement_values("MaterialReceipt", [row, row]))

		self.assertRaisesRegex(frappe.ValidationError, "more than once", receipt.insert)

	def test_receipt_cannot_be_cancelled_once_its_stock_is_used(self):
		receipt = self._receive(10)
		make_movement(
			"MaterialIssue",
			[{"item": self.item.name, "from_location": "Stores", "quantity": 8, "rate": 10}],
		).submit()

		self.assertRaisesRegex(frappe.ValidationError, "Insufficient stock", receipt.cancel)
		self.assertEqual(stock_quantity(self.item.name, "Stores"), 2)

	def test_receipt_cannot_be_cancelled_once_its_serial_number_left(self):
		item = self._serial_item()
		sold, kept = unique_name("SER"), unique_name("SER")
		receipt = self._receive_serial(item, sold)
		self._receive_serial(item, kept)
		make_movement(
			"MaterialIssue",
			[{"item": item, "from_location": "Stores", "quantity": 1, "rate": 5, "serial_number": sold}],
		).submit()

		self.assertRaisesRegex(frappe.ValidationError, "not available", receipt.cancel)

	def test_batch_is_rejected_for_an_item_without_batches(self):
		batch = frappe.get_doc(
			{"doctype": "Books Batch", "name": unique_name("BATCH"), "item": self.item.name}
		).insert()
		receipt = frappe.get_doc(
			movement_values(
				"MaterialReceipt",
				[
					{
						"item": self.item.name,
						"to_location": "Stores",
						"quantity": 1,
						"rate": 5,
						"batch": batch.name,
					}
				],
			)
		)

		self.assertRaisesRegex(frappe.ValidationError, "does not use batches", receipt.insert)

	def test_serial_numbers_are_rejected_for_an_item_without_them(self):
		row = {"item": self.item.name, "to_location": "Stores", "quantity": 2, "rate": 5}
		receipt = frappe.get_doc(movement_values("MaterialReceipt", [{**row, "serial_number": "S1"}]))

		self.assertRaisesRegex(frappe.ValidationError, "does not use serial numbers", receipt.insert)

	def test_serial_number_of_another_item_is_rejected(self):
		serial_number = unique_name("SER")
		self._receive_serial(self._serial_item(), serial_number)
		row = {"item": self._serial_item(), "to_location": "Stores", "quantity": 1, "rate": 5}
		receipt = frappe.get_doc(
			movement_values("MaterialReceipt", [{**row, "serial_number": serial_number}])
		)

		self.assertRaisesRegex(frappe.ValidationError, "belongs to another item", receipt.insert)

	def test_serial_number_in_stock_cannot_be_received_again(self):
		item, serial_number = self._serial_item(), unique_name("SER")
		self._receive_serial(item, serial_number)

		self.assertRaisesRegex(
			frappe.ValidationError, "already in stock", self._receive_serial, item, serial_number
		)

	def _receive_serial(self, item, serial_number):
		receipt = make_movement(
			"MaterialReceipt",
			[
				{
					"item": item,
					"to_location": "Stores",
					"quantity": 1,
					"rate": 5,
					"serial_number": serial_number,
				}
			],
		)
		receipt.submit()
		return receipt

	def _receive(self, quantity):
		receipt = make_movement(
			"MaterialReceipt",
			[{"item": self.item.name, "to_location": "Stores", "quantity": quantity, "rate": 10}],
		)
		receipt.submit()
		return receipt

	def _serial_item(self):
		return make_item(
			self.item.income_account,
			self.item.expense_account,
			track_item=1,
			has_serial_number=1,
		).name

	def test_batch_and_serial_numbers_follow_stock(self):
		tracked_item = make_item(
			self.item.income_account,
			self.item.expense_account,
			track_item=1,
			has_batch=1,
			has_serial_number=1,
		)
		batch = unique_name("BATCH")
		frappe.get_doc({"doctype": "Books Batch", "name": batch, "item": tracked_item.name}).insert()
		serials = f"{unique_name('SER')}\n{unique_name('SER')}"
		receipt = make_movement(
			"MaterialReceipt",
			[
				{
					"item": tracked_item.name,
					"to_location": "Stores",
					"quantity": 2,
					"rate": 12,
					"batch": batch,
					"serial_number": serials,
				}
			],
		)
		receipt.submit()

		self.assertEqual(frappe.db.get_value("Books Batch", batch, "item"), tracked_item.name)
		for serial_number in serials.splitlines():
			self.assertEqual(frappe.db.get_value("Books Serial Number", serial_number, "status"), "Active")

	def test_receipt_requires_an_existing_batch(self):
		tracked_item = make_item(
			self.item.income_account,
			self.item.expense_account,
			track_item=1,
			has_batch=1,
		)
		receipt = frappe.get_doc(
			movement_values(
				"MaterialReceipt",
				[
					{
						"item": tracked_item.name,
						"to_location": "Stores",
						"quantity": 2,
						"rate": 12,
						"batch": unique_name("NEW-BATCH"),
					}
				],
			)
		)

		self.assertRaises(frappe.LinkValidationError, receipt.insert)

	def test_a_save_returns_the_batch_the_server_named(self):
		prefix = f"B{frappe.generate_hash(length=6)}-"
		item = make_item(
			self.item.income_account,
			self.item.expense_account,
			track_item=1,
			has_batch=1,
			batch_series=prefix,
		).name
		row = {"item": item, "to_location": "Stores", "quantity": 2, "rate": 12}

		movement = frappe.get_doc(movement_values("MaterialReceipt", [row])).insert()

		self.assertEqual(movement.items[0].batch, f"{prefix}1001")

	def test_untracked_item_cannot_move_stock(self):
		expense = make_account("Service Expense", root_type="Expense")
		item = make_item(self.item.income_account, expense.name).name
		receipt = frappe.get_doc(
			movement_values(
				"MaterialReceipt", [{"item": item, "to_location": "Stores", "quantity": 1, "rate": 10}]
			)
		)

		self.assertRaisesRegex(frappe.ValidationError, "does not track stock", receipt.insert)

	def test_rows_default_to_the_inventory_location(self):
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.warehouse.name)
		row = {"item": self.item.name, "quantity": 1, "rate": 10}
		receipt = make_movement("MaterialReceipt", [row])
		issue = make_movement("MaterialIssue", [row])

		self.assertEqual(receipt.items[0].to_location, self.warehouse.name)
		self.assertEqual(issue.items[0].from_location, self.warehouse.name)

	def test_issues_and_receipts_keep_only_the_location_they_use(self):
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.warehouse.name)
		row = {"item": self.item.name, "from_location": "Stores", "to_location": "Stores", "quantity": 1}
		receipt = make_movement("MaterialReceipt", [row])
		issue = frappe.get_doc(movement_values("MaterialIssue", [{**row, "from_location": None}]))
		issue.calculate()

		self.assertEqual((receipt.items[0].from_location, receipt.items[0].to_location), (None, "Stores"))
		self.assertEqual(
			(issue.items[0].from_location, issue.items[0].to_location), (self.warehouse.name, None)
		)

	def test_preview_fills_what_a_save_would_without_saving(self):
		frappe.db.set_single_value("Books Inventory Settings", "default_location", self.warehouse.name)
		self.item.db_set("rate", 15)
		movement = frappe.get_doc(
			movement_values("MaterialReceipt", [{"item": self.item.name, "quantity": 2}])
		)

		movement.preview()

		row = movement.items[0]
		self.assertEqual(movement.number_series, default_series("Books Stock Movement"))
		self.assertEqual(
			(row.to_location, row.rate, row.amount, row.unit), (self.warehouse.name, 15, 30, "Unit")
		)
		self.assertEqual(movement.amount, 30)
		self.assertIsNone(movement.name)

	def test_preview_needs_the_right_to_make_movements(self):
		movement = frappe.get_doc(movement_values("MaterialReceipt", []))
		with self.set_user(ensure_user(READ_ONLY_USER)), self.assertRaises(frappe.PermissionError):
			movement.preview()

	def test_receipt_names_missing_serial_numbers_from_the_item_series(self):
		prefix = f"S{frappe.generate_hash(length=6)}-"
		item = make_item(
			self.item.income_account,
			self.item.expense_account,
			track_item=1,
			has_serial_number=1,
			serial_number_series=prefix,
		).name

		receipt = make_movement("MaterialReceipt", [{"item": item, "to_location": "Stores", "quantity": 2}])

		self.assertEqual(receipt.items[0].serial_number.splitlines(), [f"{prefix}1001", f"{prefix}1002"])

	def test_manufacture_row_cannot_both_consume_and_produce(self):
		row = {"item": self.item.name, "quantity": 1, "rate": 10}
		manufacture = frappe.get_doc(
			movement_values(
				"Manufacture",
				[
					{**row, "from_location": "Stores"},
					{**row, "from_location": "Stores", "to_location": self.warehouse.name},
				],
			)
		)

		self.assertRaisesRegex(frappe.ValidationError, "Only From or To", manufacture.insert)


class IntegrationTestStockMovementPostings(IntegrationTestCase):
	"""A movement moves its net stock value between Stock In Hand and Stock Adjustment."""

	def setUp(self):
		income = make_account("Income", root_type="Income")
		received = make_account("Received", root_type="Liability")
		self.item = make_item(income.name, received.name, track_item=1).name
		self.product = make_item(income.name, received.name, track_item=1).name
		self.stock = make_account("Stock", account_type="Stock").name
		self.adjustment = make_account(
			"Adjustment", root_type="Expense", account_type="Stock Adjustment"
		).name
		frappe.db.set_single_value(
			"Books Inventory Settings", {"stock_in_hand": self.stock, "stock_adjustment": self.adjustment}
		)
		self.shop = frappe.get_doc({"doctype": "Books Location", "name": unique_name("Shop")}).insert().name

	def test_each_movement_type_posts_its_net_stock_value(self):
		receipt = self.submit("MaterialReceipt", [self.row(4, 10, to_location="Stores")])
		issue = self.submit("MaterialIssue", [self.row(1, 99, from_location="Stores")])
		transfer = self.submit(
			"MaterialTransfer", [self.row(1, 99, from_location="Stores", to_location=self.shop)]
		)
		consumed = self.row(2, 99, from_location="Stores")
		manufacture = self.submit(
			"Manufacture", [consumed, {**self.row(1, 30, to_location="Stores"), "item": self.product}]
		)

		self.assertEqual(self.balances(receipt), {self.stock: Decimal(40), self.adjustment: Decimal(-40)})
		self.assertEqual(self.balances(issue), {self.stock: Decimal(-10), self.adjustment: Decimal(10)})
		self.assertEqual(ledger_entries(transfer.doctype, transfer.name), [])
		self.assertEqual(self.balances(manufacture), {self.stock: Decimal(10), self.adjustment: Decimal(-10)})

	def test_cancelling_a_movement_reverses_its_entries(self):
		receipt = self.submit("MaterialReceipt", [self.row(4, 10, to_location="Stores")])

		receipt.cancel()

		self.assertEqual(self.balances(receipt), {self.stock: Decimal(0), self.adjustment: Decimal(0)})
		self.assertTrue(all(entry.reverted for entry in ledger_entries(receipt.doctype, receipt.name)))

	def test_a_restated_movement_posts_its_new_value(self):
		now = now_datetime()
		self.submit("MaterialReceipt", [self.row(5, 10, to_location="Stores")], add_to_date(now, hours=-2))
		issue = self.submit(
			"MaterialIssue", [self.row(3, 10, from_location="Stores")], add_to_date(now, hours=-1)
		)

		self.submit("MaterialReceipt", [self.row(2, 20, to_location="Stores")], add_to_date(now, hours=-3))

		self.assertEqual(self.balances(issue), {self.stock: Decimal(-50), self.adjustment: Decimal(50)})

	def test_a_restated_transfer_passes_its_new_cost_on(self):
		now = now_datetime()
		warehouse = frappe.get_doc({"doctype": "Books Location", "name": unique_name("Warehouse")}).insert()
		self.submit("MaterialReceipt", [self.row(5, 10, to_location="Stores")], add_to_date(now, hours=-4))
		first = self.submit(
			"MaterialTransfer",
			[self.row(3, 99, from_location="Stores", to_location=self.shop)],
			add_to_date(now, hours=-3),
		)
		second = self.submit(
			"MaterialTransfer",
			[self.row(3, 99, from_location=self.shop, to_location=warehouse.name)],
			add_to_date(now, hours=-2),
		)
		issue = self.submit(
			"MaterialIssue", [self.row(3, 99, from_location=warehouse.name)], add_to_date(now, hours=-1)
		)

		self.submit("MaterialReceipt", [self.row(2, 20, to_location="Stores")], add_to_date(now, hours=-5))

		self.assertEqual(ledger_entries(first.doctype, first.name), [])
		self.assertEqual(ledger_entries(second.doctype, second.name), [])
		self.assertEqual(self.balances(issue), {self.stock: Decimal(-50), self.adjustment: Decimal(50)})

	def row(self, quantity, rate, **locations):
		return {"item": self.item, "quantity": quantity, "rate": rate, **locations}

	def submit(self, movement_type, items, date=None):
		movement = frappe.get_doc({**movement_values(movement_type, items), "date": date or now_datetime()})
		movement.insert().submit()
		return movement

	def balances(self, movement):
		balances = {}
		for entry in ledger_entries(movement.doctype, movement.name):
			balance = balances.get(entry.account, Decimal(0))
			balances[entry.account] = balance + Decimal(str(entry.debit)) - Decimal(str(entry.credit))
		return balances


BOOKS_USER = "books-opening-stock-user@example.com"
SYSTEM_MANAGER = "books-opening-stock-admin@example.com"
IMPORT_MANAGER = "books-opening-stock-import@example.com"


class OpeningStockMixin:
	"""Accounts and a fresh item and location for each opening stock test (spec 0031)."""

	def setUp(self):
		income = make_account("Income", root_type="Income")
		self.received = make_account("Received", root_type="Liability").name
		self.income = income.name
		self.item = make_item(income.name, self.received, track_item=1).name
		self.stock = make_account("Stock", account_type="Stock").name
		self.adjustment = make_account(
			"Adjustment", root_type="Expense", account_type="Stock Adjustment"
		).name
		self.equity = make_account("Opening Equity", root_type="Equity").name
		frappe.db.set_single_value(
			"Books Inventory Settings",
			{
				"stock_in_hand": self.stock,
				"stock_adjustment": self.adjustment,
				"opening_stock_equity": self.equity,
			},
		)
		self.shop = frappe.get_doc({"doctype": "Books Location", "name": unique_name("Shop")}).insert().name

	def row(self, quantity=4, rate=10, item=None, **values):
		return {
			"item": item or self.item,
			"to_location": "Stores",
			"quantity": quantity,
			"rate": rate,
			**values,
		}

	def opening(self, rows=None, date=None, insert=True):
		movement = frappe.get_doc(
			{
				**movement_values("MaterialReceipt", rows or [self.row()]),
				"is_opening_stock": 1,
				"date": date or now_datetime(),
			}
		)
		return movement.insert() if insert else movement

	def plain(self, movement_type, rows, date=None):
		return frappe.get_doc(
			{**movement_values(movement_type, rows), "date": date or now_datetime()}
		).insert()

	def balances(self, document):
		balances = {}
		for entry in ledger_entries(document.doctype, document.name):
			if entry.reverted:
				continue
			balance = balances.get(entry.account, Decimal(0))
			balances[entry.account] = balance + Decimal(str(entry.debit)) - Decimal(str(entry.credit))
		return balances


class IntegrationTestOpeningStock(OpeningStockMixin, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_user(BOOKS_USER, "Books User")
		ensure_user(SYSTEM_MANAGER, "System Manager")

	def test_opening_receipt_credits_equity_and_posts_no_stock_adjustment(self):
		# covers: AC-2
		other = make_item(self.income, self.received, track_item=1).name
		receipt = self.opening([self.row(4, 10), self.row(2, 5, item=other)])
		receipt.submit()

		self.assertEqual(self.balances(receipt), {self.stock: Decimal(50), self.equity: Decimal(-50)})
		self.assertEqual(stock_quantity(self.item, "Stores"), 4)

	def test_a_plain_receipt_still_posts_to_stock_adjustment(self):
		# covers: AC-3
		receipt = self.plain("MaterialReceipt", [self.row(4, 10)])
		receipt.submit()

		self.assertEqual(receipt.is_opening_stock, 0)
		self.assertEqual(self.balances(receipt), {self.stock: Decimal(40), self.adjustment: Decimal(-40)})

	def test_only_a_receipt_keeps_the_opening_flag(self):
		# covers: AC-1
		self.plain("MaterialReceipt", [self.row(4, 10)]).submit()
		issue = frappe.get_doc(
			{
				**movement_values(
					"MaterialIssue", [{"item": self.item, "from_location": "Stores", "quantity": 1}]
				),
				"is_opening_stock": 1,
			}
		).insert()
		self.assertEqual(issue.is_opening_stock, 0)

		receipt = self.opening(insert=False)
		receipt.movement_type = "MaterialTransfer"
		receipt.preview()
		self.assertEqual(receipt.is_opening_stock, 0)

	def test_a_books_user_saves_opening_stock_but_only_a_manager_submits_it(self):
		# covers: AC-4
		with self.set_user(BOOKS_USER):
			receipt = self.opening()
			self.assertRaisesRegex(frappe.PermissionError, "Only a Books Manager", receipt.submit)
		self.assertEqual(frappe.db.get_value(receipt.doctype, receipt.name, "docstatus"), 0)

		with self.set_user(SYSTEM_MANAGER):
			frappe.get_doc(receipt.doctype, receipt.name).submit()
		self.assertEqual(frappe.db.get_value(receipt.doctype, receipt.name, "docstatus"), 1)

	def test_opening_rows_need_a_rate_above_zero_after_the_default_fills(self):
		# covers: AC-5
		free = make_item(self.income, self.received, track_item=1, rate=0).name
		priced = make_item(self.income, self.received, track_item=1, rate=50).name

		receipt = self.opening([self.row(1, 0, item=free)], insert=False)
		self.assertRaisesRegex(frappe.ValidationError, "row 1 needs a rate above zero", receipt.insert)
		self.assertTrue(self.plain("MaterialReceipt", [self.row(1, 0, item=free)]).name)
		self.assertEqual(self.opening([self.row(1, 0, item=priced)]).items[0].rate, 50)

	def test_opening_stock_is_refused_where_the_item_already_has_history(self):
		# covers: AC-6
		self.plain("MaterialReceipt", [self.row(1, 10)], add_to_date(now_datetime(), days=-5)).submit()

		receipt = self.opening()
		self.assertRaisesRegex(
			frappe.ValidationError,
			re.escape(f"{self.item} already has stock history at Stores"),
			receipt.submit,
		)
		elsewhere = self.opening([self.row(to_location=self.shop)])
		elsewhere.submit()
		self.assertEqual(elsewhere.docstatus, 1)

	def test_history_is_checked_at_each_row_pair_only(self):
		# covers: AC-6. History of one row's item at another row's location is not this receipt's history.
		other = make_item(self.income, self.received, track_item=1).name
		self.plain("MaterialReceipt", [self.row(1, 10, item=other)], self.days_ago(5)).submit()

		receipt = self.opening([self.row(), self.row(item=other, to_location=self.shop)])
		receipt.submit()
		self.assertEqual(receipt.docstatus, 1)

	def test_history_counts_every_batch_of_the_item(self):
		# covers: AC-6
		item = make_item(self.income, self.received, track_item=1, has_batch=1).name
		first, second = (self.batch(item), self.batch(item))
		self.plain("MaterialReceipt", [self.row(1, 10, item=item, batch=first)], self.days_ago(5)).submit()

		receipt = self.opening([self.row(1, 10, item=item, batch=second)])
		self.assertRaisesRegex(frappe.ValidationError, "already has stock history", receipt.submit)

	def test_a_serial_number_with_history_anywhere_is_refused(self):
		# covers: AC-6
		item = make_item(self.income, self.received, track_item=1, has_serial_number=1).name
		serial = unique_name("SER")
		moved = self.plain(
			"MaterialReceipt", [self.row(1, 10, item=item, serial_number=serial, to_location=self.shop)]
		)
		moved.submit()
		self.plain(
			"MaterialIssue",
			[{"item": item, "from_location": self.shop, "quantity": 1, "serial_number": serial}],
		).submit()

		receipt = self.opening([self.row(1, 10, item=item, serial_number=serial)])
		self.assertRaisesRegex(frappe.ValidationError, f"Serial number {serial} already has", receipt.submit)
		fresh = self.opening([self.row(1, 10, item=item, serial_number=unique_name("SER"))])
		fresh.submit()
		self.assertEqual(fresh.docstatus, 1)

	def test_two_rows_of_one_receipt_for_the_same_item_and_location_pass(self):
		# covers: AC-6
		receipt = self.opening([self.row(2, 10), self.row(3, 10)])
		receipt.submit()
		self.assertEqual(stock_quantity(self.item, "Stores"), 5)

	def test_no_stock_document_may_be_dated_at_or_before_an_opening(self):
		# covers: AC-8
		opened = self.days_ago(1)
		self.opening(date=opened).submit()
		self.plain("MaterialReceipt", [self.row(5, 10, to_location=self.shop)], self.days_ago(3)).submit()
		message = f"{self.item} at Stores has opening stock from"

		for date in (self.days_ago(2), opened):
			with self.subTest(date=date):
				receipt = self.plain("MaterialReceipt", [self.row(1, 10)], date)
				self.assertRaisesRegex(frappe.ValidationError, message, receipt.submit)
		transfer = self.plain(
			"MaterialTransfer",
			[{"item": self.item, "from_location": self.shop, "to_location": "Stores", "quantity": 1}],
			self.days_ago(2),
		)
		self.assertRaisesRegex(frappe.ValidationError, message, transfer.submit)
		purchase = frappe.get_doc(
			{
				"doctype": "Books Purchase Receipt",
				"party": self.supplier(),
				"date": self.days_ago(2),
				"items": [{"item": self.item, "location": "Stores", "quantity": 1, "rate": 10}],
			}
		).insert()
		self.assertRaisesRegex(frappe.ValidationError, message, purchase.submit)

		later = self.plain("MaterialReceipt", [self.row(1, 10)])
		later.submit()
		self.assertEqual(later.docstatus, 1)

	def test_an_invoice_transfer_before_an_opening_names_the_invoice(self):
		# covers: AC-8
		self.opening(date=self.days_ago(1)).submit()
		frappe.db.set_single_value("Books Defaults", "purchase_receipt_location", "Stores")
		payable = make_account("Opening Payable", root_type="Liability", account_type="Payable").name
		invoice = make_invoice(
			"Books Purchase Invoice",
			self.supplier(payable),
			payable,
			self.item,
			self.received,
			date=self.days_ago(2),
			make_auto_stock_transfer=1,
		)

		self.assertRaisesRegex(
			frappe.ValidationError,
			re.escape(f"Invoice {invoice.name}: {self.item} at Stores"),
			invoice.submit,
		)

	def test_opening_stock_needs_the_equity_account_but_a_plain_receipt_does_not(self):
		# covers: AC-9
		frappe.db.set_single_value("Books Inventory Settings", "opening_stock_equity", None)

		receipt = self.opening()
		self.assertRaisesRegex(frappe.ValidationError, "Set Opening Stock Equity", receipt.submit)
		plain = self.plain("MaterialReceipt", [self.row()])
		plain.submit()
		self.assertEqual(plain.docstatus, 1)

	def test_cancelling_an_opening_reverses_equity_and_it_can_be_entered_again(self):
		# covers: AC-10, AC-6
		item = make_item(self.income, self.received, track_item=1, has_serial_number=1).name
		serial = unique_name("SER")
		receipt = self.opening([self.row(1, 10, item=item, serial_number=serial)])
		receipt.submit()

		receipt.cancel()
		self.assertEqual(self.balances(receipt), {})
		self.assertTrue(all(entry.reverted for entry in ledger_entries(receipt.doctype, receipt.name)))

		amended = frappe.copy_doc(receipt)
		amended.update({"amended_from": receipt.name, "docstatus": 0})
		amended.insert().submit()
		self.assertEqual(amended.is_opening_stock, 1)
		self.assertEqual(self.balances(amended), {self.stock: Decimal(10), self.equity: Decimal(-10)})

	def test_an_opening_cannot_be_cancelled_once_other_stock_moved_there(self):
		# covers: AC-10
		receipt = self.opening(date=self.days_ago(1))
		receipt.submit()
		self.plain("MaterialReceipt", [self.row(1, 10)]).submit()

		message = f"Cancel the later stock entries for {self.item} at Stores first."
		self.assertRaisesRegex(frappe.ValidationError, re.escape(message), receipt.cancel)

	def test_an_opening_cancels_when_later_stock_sits_only_at_another_rows_location(self):
		# covers: AC-10. Stock of one row's item at another row's location does not block the cancel.
		other = make_item(self.income, self.received, track_item=1).name
		receipt = self.opening([self.row(), self.row(item=other, to_location=self.shop)], self.days_ago(1))
		receipt.submit()
		self.plain("MaterialReceipt", [self.row(1, 10, to_location=self.shop)]).submit()

		receipt.cancel()

		self.assertEqual(receipt.docstatus, 2)

	def test_a_repost_keeps_crediting_equity(self):
		# covers: AC-11
		receipt = self.opening()
		receipt.submit()

		stock_posting._repost({(receipt.doctype, receipt.name)})

		self.assertEqual(self.balances(receipt), {self.stock: Decimal(40), self.equity: Decimal(-40)})

	def test_a_changed_snapshot_asks_the_user_to_try_again(self):
		# covers: AC-7. MariaDB 11.8 answers such a locking read with error 1020; 10.11 never does.
		receipt = self.opening()
		with patch(
			"frappe_books.inventory.opening_stock._other_entries_at",
			side_effect=frappe.QueryDeadlockError("1020"),
		):
			self.assertRaisesRegex(opening_stock.StockChangedError, "Try again", receipt.submit)

	def test_an_imported_opening_draft_still_needs_a_manager_to_submit(self):
		# covers: AC-4. Books User has no import right on Stock Movement, so a manager imports the
		# draft; the flag survives the import and the server check still refuses a Books User's submit.
		from frappe_books.tests.test_data_import import _run_import

		ensure_user(IMPORT_MANAGER, "Books Manager")
		date = "2031-01-05 10:00:00"
		rows = [
			"docstatus,movement_type,is_opening_stock,date,items.item,items.to_location,items.quantity,items.rate",
			f"0,MaterialReceipt,1,{date},{self.item},Stores,3,10",
		]
		with self.set_user(IMPORT_MANAGER):
			_run_import("Books Stock Movement", "\r\n".join(rows), submit=False)
		name = frappe.db.get_value(
			"Books Stock Movement", {"date": date, "is_opening_stock": 1, "docstatus": 0}
		)
		self.assertTrue(name)

		with self.set_user(BOOKS_USER):
			receipt = frappe.get_doc("Books Stock Movement", name)
			self.assertRaisesRegex(frappe.PermissionError, "Only a Books Manager", receipt.submit)

	def test_a_changed_equity_account_credits_new_openings_only(self):
		# covers: Value sourcing (post, credit account). The account is read when the opening posts.
		earlier = self.opening()
		earlier.submit()
		changed = make_account("Second Opening Equity", root_type="Equity").name
		frappe.db.set_single_value("Books Inventory Settings", "opening_stock_equity", changed)

		later = self.opening([self.row(2, 5, to_location=self.shop)])
		later.submit()

		self.assertEqual(self.balances(later), {self.stock: Decimal(10), changed: Decimal(-10)})
		self.assertEqual(self.balances(earlier), {self.stock: Decimal(40), self.equity: Decimal(-40)})

	def test_each_location_gets_its_own_equity_pair(self):
		# covers: Value sourcing (amount, row location)
		receipt = self.opening([self.row(4, 10), self.row(3, 5, to_location=self.shop)])
		receipt.submit()

		self.assertEqual(
			located_balances(receipt),
			{
				(self.stock, "Stores"): Decimal(40),
				(self.equity, "Stores"): Decimal(-40),
				(self.stock, self.shop): Decimal(15),
				(self.equity, self.shop): Decimal(-15),
			},
		)

	def test_a_backdated_entry_names_the_latest_opening(self):
		# covers: Value sourcing (backdating check). Two openings of the item, each at its own location.
		self.opening(date=self.days_ago(2)).submit()
		latest = self.opening([self.row(to_location=self.shop)], date=self.days_ago(1))
		latest.submit()

		# A receipt touches both locations without needing stock there, unlike a transfer.
		receipt = self.plain(
			"MaterialReceipt", [self.row(1, 10), self.row(1, 10, to_location=self.shop)], self.days_ago(3)
		)
		self.assertRaisesRegex(
			frappe.ValidationError,
			re.escape(f"{self.item} at {self.shop} has opening stock from {latest.name} on"),
			receipt.submit,
		)

	def test_a_backdated_entry_at_another_rows_location_is_not_refused(self):
		# covers: AC-8. The opening is at (item, Stores) and (other, shop); this entry touches the
		# swapped pairs, which have no opening, so only the exact pairs may match.
		other = make_item(self.income, self.received, track_item=1).name
		self.opening([self.row(), self.row(item=other, to_location=self.shop)], self.days_ago(1)).submit()

		receipt = self.plain(
			"MaterialReceipt",
			[self.row(1, 10, to_location=self.shop), self.row(1, 10, item=other)],
			self.days_ago(3),
		)
		receipt.submit()

		self.assertEqual(receipt.docstatus, 1)

	def test_a_receipt_made_by_hand_from_an_invoice_does_not_name_the_invoice(self):
		# covers: Value sourcing (invoice name). Only an automatic transfer carries the invoice's name.
		from frappe_books.inventory.invoice_transfer import map_invoice_transfer

		self.opening(date=self.days_ago(1)).submit()
		frappe.db.set_single_value("Books Defaults", "purchase_receipt_location", "Stores")
		payable = make_account("Opening Payable", root_type="Liability", account_type="Payable").name
		invoice = make_invoice(
			"Books Purchase Invoice",
			self.supplier(payable),
			payable,
			self.item,
			self.received,
			make_auto_stock_transfer=0,
		)
		invoice.submit()

		purchase = map_invoice_transfer(invoice.doctype, invoice.name)
		purchase.date = self.days_ago(2)
		purchase.insert()
		with self.assertRaises(frappe.ValidationError) as refused:
			purchase.submit()
		self.assertRegex(str(refused.exception), f"^{re.escape(self.item)} at Stores has opening stock")
		self.assertNotIn("Invoice", str(refused.exception))

	def batch(self, item):
		return (
			frappe.get_doc({"doctype": "Books Batch", "name": unique_name("BATCH"), "item": item})
			.insert()
			.name
		)

	def supplier(self, payable=None):
		payable = (
			payable or make_account("Opening Payable", root_type="Liability", account_type="Payable").name
		)
		return make_party(payable, role="Supplier").name

	def days_ago(self, days):
		return add_to_date(now_datetime(), days=-days)


class IntegrationTestOpeningStockSettings(OpeningStockMixin, IntegrationTestCase):
	"""In its own class, since another class's opening receipts would block clearing the account."""

	def test_the_account_must_be_an_equity_ledger(self):
		# covers: AC-12
		settings = frappe.get_single("Books Inventory Settings")
		for account in (make_account("Not Equity", root_type="Asset").name, opening_equity_group()):
			with self.subTest(account=account):
				settings.opening_stock_equity = account
				self.assertRaises(frappe.ValidationError, settings.save)
				settings.reload()

	def test_the_account_can_be_cleared_only_while_no_opening_receipt_exists(self):
		# covers: AC-12. A browser test run leaves committed opening receipts on the site, so this
		# test unmarks them first; the class rolls that back.
		frappe.db.set_value("Books Stock Movement", {"is_opening_stock": 1}, "is_opening_stock", 0)
		settings = frappe.get_single("Books Inventory Settings")
		settings.opening_stock_equity = None
		settings.save()
		settings.opening_stock_equity = self.equity
		settings.save()

		self.opening().submit()
		settings.opening_stock_equity = None
		self.assertRaisesRegex(frappe.ValidationError, "cannot be cleared", settings.save)

		changed = make_account("New Opening Equity", root_type="Equity").name
		settings.reload()
		settings.opening_stock_equity = changed
		settings.save()
		self.assertEqual(
			frappe.db.get_single_value("Books Inventory Settings", "opening_stock_equity"), changed
		)

	def test_a_draft_or_cancelled_opening_does_not_keep_the_account_set(self):
		# covers: Value sourcing (settings clear check). Only a submitted opening can be reposted.
		frappe.db.set_value("Books Stock Movement", {"is_opening_stock": 1}, "is_opening_stock", 0)
		self.opening()
		cancelled = self.opening([self.row(to_location=self.shop)])
		cancelled.submit()
		cancelled.cancel()

		settings = frappe.get_single("Books Inventory Settings")
		settings.opening_stock_equity = None
		settings.save()
		self.assertFalse(frappe.db.get_single_value("Books Inventory Settings", "opening_stock_equity"))


class ConcurrentSubmitMixin(OpeningStockMixin):
	"""Two connections submit two receipts of one item and location at once.

	The second connection reads only what is committed, so the fixtures are committed and deleted again.
	"""

	def setUp(self):
		self.saved_settings = frappe.db.get_value(
			"Books Inventory Settings",
			None,
			["stock_in_hand", "stock_adjustment", "opening_stock_equity"],
			as_dict=True,
		)
		super().setUp()
		self.receipts = self.make_receipts()
		frappe.db.commit()

	def make_receipts(self):
		raise NotImplementedError

	def tearDown(self):
		frappe.db.rollback()
		for receipt in self.receipts:
			receipt.reload()
			if receipt.docstatus == 1:
				receipt.cancel()
			frappe.delete_doc(receipt.doctype, receipt.name, force=True)
		frappe.delete_doc("Books Item", self.item, force=True)
		frappe.delete_doc("Books Location", self.shop, force=True)
		for account in (self.stock, self.adjustment, self.equity, self.income, self.received):
			frappe.delete_doc("Books Account", account, force=True)
		frappe.db.set_single_value("Books Inventory Settings", self.saved_settings)
		frappe.db.commit()

	def submit_at_once(self):
		"""Submit the first receipt here and the second on a connection that waits for it; return its errors."""
		first, second = self.receipts
		site, sites_path = frappe.local.site, frappe.local.sites_path
		started, errors, finished = Event(), [], []

		def submit_second():
			frappe.init(site, sites_path=sites_path)
			frappe.connect()
			try:
				started.set()
				# This waits on the item lock the first submit holds, then reads what it committed.
				frappe.get_doc(second.doctype, second.name).submit()
				frappe.db.commit()
			except Exception as error:
				# A raw 1020 counts too, so a test sees every way the second submit can end.
				errors.append(error)
				frappe.db.rollback()
			finally:
				finished.append(time.monotonic())
				frappe.destroy()

		first.reload().submit()
		thread = Thread(target=submit_second)
		thread.start()
		try:
			self.assertTrue(started.wait(10))
			time.sleep(1)
			committed = time.monotonic()
			frappe.db.commit()
		finally:
			thread.join(60)

		# It started before the commit and ended after it, so its locking reads ran after the wait.
		self.assertGreater(finished[0], committed, "The second submit did not wait on the item lock.")
		return errors


class IntegrationTestOpeningStockConcurrency(ConcurrentSubmitMixin, IntegrationTestCase):
	def make_receipts(self):
		return [self.opening(), self.opening()]

	def test_the_second_of_two_openings_at_once_is_refused(self):
		# covers: AC-7
		errors = self.submit_at_once()

		self.assertEqual(len(errors), 1)
		self.assertRegex(str(errors[0]), "already has stock history|Try again")
		submitted = [receipt.name for receipt in self.receipts if receipt.reload().docstatus == 1]
		self.assertEqual(submitted, [self.receipts[0].name])


class IntegrationTestPlainStockConcurrency(ConcurrentSubmitMixin, IntegrationTestCase):
	"""Plain receipts with no opening stock (AC-3, AC-8).

	With `innodb_snapshot_isolation` (on from MariaDB 11.8) the second submit can still fail, on the
	stock ledger entry's name counter in `tabSeries`, whatever this spec does. So these tests only
	check that the backdating check never refuses it and that a failed submit writes nothing.
	"""

	def make_receipts(self):
		first = self.plain("MaterialReceipt", [self.row()])
		# Dated before the first, so the backdating check reads the entries the first receipt commits.
		second = self.plain("MaterialReceipt", [self.row()], add_to_date(first.date, hours=-1))
		return [first, second]

	def test_a_backdated_plain_receipt_is_never_refused_for_opening_stock(self):
		# covers: AC-3, AC-8
		errors = self.submit_at_once()

		self.assertNotRegex(" ".join(map(str, errors)), "has opening stock from")
		second = self.receipts[1].reload()
		if errors:
			self.assertEqual(second.docstatus, 0)
			self.assertFalse(
				frappe.db.exists(
					"Books Stock Ledger Entry",
					{"reference_type": second.doctype, "reference_name": second.name},
				)
			)
		else:
			self.assertEqual(second.docstatus, 1)


def located_balances(document):
	"""Return each (account, location) balance of a document's live ledger entries."""
	balances = {}
	for entry in frappe.get_all(
		"Books Ledger Entry",
		filters={"voucher_type": document.doctype, "voucher_no": document.name, "reverted": 0},
		fields=["account", "location", "debit", "credit"],
	):
		key = (entry.account, entry.location)
		balances[key] = balances.get(key, Decimal(0)) + Decimal(str(entry.debit)) - Decimal(str(entry.credit))
	return balances


def opening_equity_group():
	return make_account("Equity Group", root_type="Equity", is_group=1).name


def make_movement(movement_type, items):
	return frappe.get_doc(movement_values(movement_type, items)).insert()


def movement_values(movement_type, items):
	return {
		"doctype": "Books Stock Movement",
		"movement_type": movement_type,
		"date": now_datetime(),
		"items": items,
	}
