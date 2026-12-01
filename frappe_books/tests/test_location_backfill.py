"""History gets a location once tracking is turned on (spec 0029 AC-18, AC-19)."""

from unittest.mock import patch

import frappe
from frappe.utils import now_datetime

from frappe_books.accounting import locations
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	make_opening_shift,
)
from frappe_books.inventory import stock_posting
from frappe_books.tests import test_location_postings
from frappe_books.tests.test_location_postings import (
	LEDGER,
	SALES,
	LocationPostingTestCase,
	ledger_locations,
)
from frappe_books.tests.test_location_tracking import SETTINGS, set_tracking

SHIPMENT = "Books Shipment"
JOURNAL_ROW = "Books Journal Entry Account"


class IntegrationTestLocationBackfill(LocationPostingTestCase):
	shipment = test_location_postings.IntegrationTestInvoiceLocation.shipment

	def setUp(self):
		super().setUp()
		# Each chunk commits on a real site; a test keeps its rollback.
		commit = patch.object(locations, "_commit")
		commit.start()
		self.addCleanup(commit.stop)

	def make_history(self):
		"""Documents made before this change: no document or ledger row has a location."""
		with self.set_user(self.cashier_b):
			shift = make_opening_shift(25).update({"pos_profile": self.profile_b}).insert()
			shift.submit()
			pos_sale = self.new_sale(self.profile_b, 1).insert()
			pos_sale.append("payments", {"payment_method": "Cash", "amount": pos_sale.grand_total})
			pos_sale.submit()
		invoice = self.invoice()
		other = self.service_invoice()
		payment = frappe.get_doc(
			{
				"doctype": "Books Payment",
				"party": self.party.name,
				"date": now_datetime(),
				"payment_method": "Cash",
				"payment_account": self.cash,
				"payment_references": [{"reference_type": SALES, "reference_name": invoice.name}],
			}
		).insert()
		payment.submit()
		split = self.shipment([self.shop_a, self.shop_b])
		cancelled = self.shipment([self.shop_a])
		cancelled.cancel()
		history = frappe._dict(
			shift=shift,
			journal=frappe.get_doc("Books Journal Entry", shift.journal_entry),
			pos_sale=pos_sale,
			pos_shipment=_shipment_of(pos_sale),
			invoice=invoice,
			shipment=_shipment_of(invoice),
			payment=payment,
			other=other,
			split=split,
			cancelled=cancelled,
		)
		for doc in (pos_sale, invoice, payment, other):
			frappe.db.set_value(doc.doctype, doc.name, "location", None)
		frappe.db.set_value(JOURNAL_ROW, {"parent": shift.journal_entry}, "location", None)
		for doc in history.values():
			frappe.db.set_value(
				LEDGER, {"voucher_type": doc.doctype, "voucher_no": doc.name}, "location", None
			)
		# A split shipment posted before the split had one pair for its whole value.
		frappe.db.delete(LEDGER, {"voucher_type": SHIPMENT, "voucher_no": split.name})
		_post_unsplit(split)
		return history

	def test_backfill_fills_what_history_can_tell(self):
		# covers: AC-18
		history = self.make_history()
		set_tracking(True)
		locations.backfill_locations()

		self.assertEqual(_location(history.pos_sale), self.shop_b)
		self.assertEqual(ledger_locations(history.pos_sale), {self.shop_b})
		self.assertEqual(ledger_locations(history.pos_shipment), {self.shop_b})
		self.assertEqual(
			set(frappe.get_all(JOURNAL_ROW, {"parent": history.journal.name}, pluck="location")),
			{self.shop_b},
		)
		self.assertEqual(ledger_locations(history.journal), {self.shop_b})
		# The invoice ships from Books Defaults' Shop A, so it and the payment settling it are at Shop A.
		self.assertEqual(_location(history.invoice), self.shop_a)
		self.assertEqual(ledger_locations(history.invoice), {self.shop_a})
		self.assertEqual(ledger_locations(history.shipment), {self.shop_a})
		self.assertEqual(_location(history.payment), self.shop_a)
		self.assertEqual(ledger_locations(history.payment), {self.shop_a})
		# A shipment from two shops is posted again, one pair per shop.
		self.assertEqual(_debits(history.split), {self.shop_a: 10, self.shop_b: 10})
		# A cancelled shipment takes its rows' location, on its reverted rows too.
		self.assertEqual(_all_ledger_locations(history.cancelled), {self.shop_a})
		# A service invoice moved no stock, so nothing tells its location.
		self.assertIsNone(_location(history.other))
		self.assertEqual(ledger_locations(history.other), {None})

	def test_backfill_leaves_balances_alone_and_running_it_twice_changes_nothing(self):
		# covers: AC-18, AC-19
		self.make_history()
		before = _balances()
		set_tracking(True)
		locations.backfill_locations()
		filled = _snapshot()
		self.assertEqual(_balances(), before)

		locations.backfill_locations()
		self.assertEqual(_snapshot(), filled)
		self.assertEqual(_balances(), before)

	def test_backfill_does_nothing_while_tracking_is_off(self):
		# covers: AC-18
		history = self.make_history()
		locations.backfill_locations()
		self.assertIsNone(_location(history.pos_sale))
		self.assertEqual(ledger_locations(history.pos_sale), {None})

	def test_a_location_already_set_is_kept(self):
		# covers: AC-18
		history = self.make_history()
		frappe.db.set_value(SALES, history.invoice.name, "location", self.shop_b)
		set_tracking(True)
		locations.backfill_locations()
		self.assertEqual(_location(history.invoice), self.shop_b)
		self.assertEqual(ledger_locations(history.invoice), {self.shop_b})

	def test_one_document_that_fails_is_logged_and_the_rest_still_backfill(self):
		# covers: AC-18
		history = self.make_history()
		unsplit = _debits(history.split)
		set_tracking(True)
		with (
			patch.object(
				stock_posting, "_post_stock_value", side_effect=frappe.ValidationError("no accounts")
			),
			patch.object(locations.frappe, "log_error") as log_error,
		):
			locations.backfill_locations()

		# The failed shipment is left as it was, its old rows not deleted.
		self.assertEqual(_debits(history.split), unsplit)
		log_error.assert_called_once()
		# Every later document and step still ran.
		self.assertEqual(_all_ledger_locations(history.cancelled), {self.shop_a})
		self.assertEqual(_location(history.payment), self.shop_a)
		self.assertEqual(ledger_locations(history.journal), {self.shop_b})

	def test_a_payment_settling_a_located_and_an_unlocated_invoice_stays_empty(self):
		# covers: AC-18
		located = self.service_invoice()
		unlocated = self.service_invoice()
		frappe.db.set_value(SALES, located.name, "location", self.shop_a)
		payment = frappe.get_doc(
			{
				"doctype": "Books Payment",
				"party": self.party.name,
				"date": now_datetime(),
				"payment_method": "Cash",
				"payment_account": self.cash,
				"payment_references": [
					{"reference_type": SALES, "reference_name": located.name},
					{"reference_type": SALES, "reference_name": unlocated.name},
				],
			}
		).insert()
		payment.submit()
		set_tracking(True)
		locations.backfill_locations()

		self.assertIsNone(_location(payment))
		self.assertEqual(ledger_locations(payment), {None})
		self.assertEqual(ledger_locations(located), {self.shop_a})

	def test_backfill_does_nothing_with_fewer_than_two_locations(self):
		# covers: AC-1, AC-18
		history = self.make_history()
		set_tracking(True)
		with patch.object(locations.frappe.db, "count", return_value=1):
			locations.backfill_locations()
		self.assertIsNone(_location(history.pos_sale))
		self.assertEqual(ledger_locations(history.pos_sale), {None})

	def test_turning_tracking_on_queues_the_backfill(self):
		# covers: AC-1, AC-18
		settings = frappe.get_single(SETTINGS)
		settings.flags.ignore_mandatory = True
		with patch.object(locations.frappe, "enqueue") as enqueue:
			settings.enable_location_tracking = 1
			settings.save()
			settings.save()
			settings.enable_location_tracking = 0
			settings.save()
		self.assertEqual(enqueue.call_count, 1)
		self.assertEqual(enqueue.call_args.args, (locations.BACKFILL_JOB,))
		self.assertTrue(enqueue.call_args.kwargs["enqueue_after_commit"])


def _shipment_of(invoice):
	return frappe._dict(
		doctype=SHIPMENT, name=frappe.db.get_value(SHIPMENT, {"back_reference": invoice.name}, "name")
	)


def _post_unsplit(shipment):
	from frappe_books.inventory.stock_posting import STOCK_COUNTER_ACCOUNTS

	settings = frappe.get_single("Books Inventory Settings")
	value = sum(row.quantity * row.rate for row in shipment.items)
	for account, debit, credit in (
		(settings.get(STOCK_COUNTER_ACCOUNTS[SHIPMENT]), value, 0),
		(settings.stock_in_hand, 0, value),
	):
		frappe.get_doc(
			{
				"doctype": LEDGER,
				"posting_date": shipment.date,
				"account": account,
				"debit": debit,
				"credit": credit,
				"voucher_type": SHIPMENT,
				"voucher_no": shipment.name,
			}
		).insert()


def _location(doc):
	return frappe.db.get_value(doc.doctype, doc.name, "location")


def _debits(voucher):
	rows = frappe.get_all(
		LEDGER,
		filters={"voucher_no": voucher.name, "reverted": 0, "debit": [">", 0]},
		fields=["location", "debit"],
	)
	return {row.location: row.debit for row in rows}


def _all_ledger_locations(voucher):
	return set(
		frappe.get_all(
			LEDGER, filters={"voucher_type": voucher.doctype, "voucher_no": voucher.name}, pluck="location"
		)
	)


def _balances():
	"""Every account's balance, as the Balance Sheet and Trial Balance sum it (AC-19)."""
	rows = frappe.get_all(
		LEDGER,
		filters={"reverted": 0},
		fields=["account", {"SUB": [{"SUM": "debit"}, {"SUM": "credit"}], "as": "balance"}],
		group_by="account",
		order_by="account",
	)
	return {row.account: row.balance for row in rows}


def _snapshot():
	return frappe.get_all(
		LEDGER, fields=["voucher_no", "account", "debit", "credit", "location"], order_by="name"
	) + frappe.get_all(JOURNAL_ROW, fields=["name", "location"], order_by="name")
