# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_books.accounting.ledger import (
	LedgerPosting,
	delete_entries,
	reverse_entries,
	validate_leaf_accounts,
)
from frappe_books.accounting.locations import STOCK_FALLBACK, default_location, tracking_enabled
from frappe_books.accounting.money import as_decimal
from frappe_books.permissions import check_preview_permission
from frappe_books.series import SeriesNamingMixin
from frappe_books.status import StatusMixin


class BooksJournalEntry(StatusMixin, SeriesNamingMixin, Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from frappe_books.frappe_books.doctype.books_journal_entry_account.books_journal_entry_account import (
			BooksJournalEntryAccount,
		)

		accounts: DF.Table[BooksJournalEntryAccount]
		amended_from: DF.Link | None
		attachment: DF.Attach | None
		entry_type: DF.Literal[
			"Journal Entry",
			"Bank Entry",
			"Cash Entry",
			"Credit Card Entry",
			"Debit Note",
			"Credit Note",
			"Contra Entry",
			"Excise Entry",
			"Write Off Entry",
			"Opening Entry",
			"Depreciation Entry",
		]
		number_series: DF.Link
		posting_date: DF.Date
		reference_date: DF.Date | None
		reference_number: DF.Data | None
		status: DF.Literal["Saved", "Submitted", "Cancelled"]
		total_credit: DF.Currency
		total_debit: DF.Currency
		user_remark: DF.Text | None
	# end: auto-generated types

	_DOCTYPE_NAME = "Books Journal Entry"

	@frappe.whitelist()
	def preview(self):
		"""Fill the values a save would fill, without saving, for the form to show them."""
		check_preview_permission(self)
		self.set_number_series()
		self.fill_row_locations()

	def before_validate(self):
		self.fill_row_locations()

	def fill_row_locations(self):
		"""With tracking on, empty rows take the default chain's location, on every save path (spec 0029 AC-7)."""
		if not tracking_enabled():
			return
		location = None
		for row in self.accounts:
			if not row.location:
				location = location or default_location(STOCK_FALLBACK)
				row.location = location

	def validate(self):
		if len(self.accounts) < 2:
			frappe.throw(_("Journal entry requires at least two account rows."))
		validate_leaf_accounts({row.account for row in self.accounts})
		tracking = tracking_enabled()
		for row in self.accounts:
			_validate_amounts(row)
			if tracking and not row.location:
				# Bank and cash rows too, so cashflow per location is complete (spec 0029 AC-7).
				frappe.throw(_("Row {0}: pick a location for {1}.").format(row.idx, row.account))
		self.total_debit = sum((as_decimal(row.debit) for row in self.accounts), as_decimal(0))
		self.total_credit = sum((as_decimal(row.credit) for row in self.accounts), as_decimal(0))
		if self.total_debit == 0:
			frappe.throw(_("Journal entry total must be greater than zero."))
		if self.total_debit != self.total_credit:
			frappe.throw(
				_("Total debit {0} must equal total credit {1}.").format(self.total_debit, self.total_credit)
			)

	def on_submit(self):
		posting = JournalPosting(self)
		for row in self.accounts:
			# Each row's entry is at that row's location (spec 0029 AC-2).
			posting.debit(row.account, row.debit, location=row.location)
			posting.credit(row.account, row.credit, location=row.location)
		posting.post()

	def on_cancel(self):
		reverse_entries(self)

	def on_trash(self):
		delete_entries(self)


class JournalPosting(LedgerPosting):
	"""A journal's round off cents land at its largest income or expense row's location (spec 0029 AC-2)."""

	def round_off_location(self):
		rows = [row for row in self.voucher.accounts if row.location]
		if not rows:
			return None
		root_types = dict(
			frappe.get_all(
				"Books Account",
				filters={"name": ["in", sorted({row.account for row in rows})]},
				fields=["name", "root_type"],
				as_list=True,
			)
		)
		rows = [row for row in rows if root_types.get(row.account) in ("Income", "Expense")]
		if not rows:
			return None
		largest = max(rows, key=lambda row: as_decimal(row.debit) + as_decimal(row.credit))
		return largest.location


def _validate_amounts(row):
	debit = as_decimal(row.debit)
	credit = as_decimal(row.credit)
	if debit < 0 or credit < 0:
		frappe.throw(_("Debit and credit amounts cannot be negative."))
	if (debit == 0) == (credit == 0):
		frappe.throw(_("Each account row must contain either a debit or a credit."))
