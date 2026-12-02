"""Opening stock: the rules that keep a ticked Material Receipt the first stock of its items (spec 0031).

A submitted opening receipt is the first stock ledger entry for each of its items at each of its
locations, and stays the first. The history check guards entries before it (AC-6), the backdating
check guards entries dated before it (AC-8), and the cancel guard keeps a cancel from leaving later
stock with no opening (AC-10). They rely on cancel deleting a document's stock ledger entries
(`valuation.delete_entries`), so a cancelled document never counts as history.

Every query here is a locking read made after `validate_stock_available` has locked the items. A plain
read would still see the snapshot taken before that wait (REPEATABLE READ), so a concurrent submit of
the same item could slip past (AC-7).
"""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import format_datetime
from pypika.terms import Criterion

from frappe_books.inventory.stock import parse_serial_numbers

LEDGER = "Books Stock Ledger Entry"
MOVEMENT = "Books Stock Movement"
MANAGER_ROLES = ("Books Manager", "System Manager")
OPENING_EQUITY_ACCOUNT = "Opening Balance Equity"
# Made by `books_stock_ledger_entry.on_doctype_update`. Forced so a locking read takes only the entries at
# the document's (item, location) pairs, never the `date` index's entries of every item.
PAIR_INDEX = "item_location_batch_date_index"


class StockChangedError(frappe.ValidationError):
	"""The stock changed while this request waited for its lock; a new request reads it afresh."""


@contextmanager
def fresh_stock_read():
	"""Turn a refused locking read into a message the user can act on (AC-7).

	With MariaDB's `innodb_snapshot_isolation` (on from 11.8), a locking read of a row another request
	committed while this one waited on the item lock fails with error 1020, which Frappe raises as a
	deadlock. Nothing was written, and a new request starts a fresh snapshot, so trying again is the
	whole recovery, as with the POS counter (`pos_profiles.fresh_counter_read`).
	"""
	try:
		yield
	except frappe.QueryDeadlockError:
		frappe.throw(_("Someone else changed this stock just now. Try again."), StockChangedError)


def check_can_submit():
	"""Only a manager loads opening stock, through the UI, the API or Data Import alike (AC-4)."""
	if not set(MANAGER_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only a Books Manager can submit opening stock."), frappe.PermissionError)


def validate_no_history(movement):
	"""Refuse an opening row whose item already has stock at its location, or whose serial has any (AC-6).

	The receipt's own entries are written only in `on_submit`, so two rows of one receipt for the same
	item and location pass; this check must not move after the entries are written.
	"""
	pairs = {(row.item, row.to_location) for row in movement.items if row.item and row.to_location}
	if pairs:
		with fresh_stock_read():
			found = _other_entries_at(pairs, movement)
		if found:
			frappe.throw(_("{0} already has stock history at {1}.").format(*found[0]))
	_validate_serials_have_no_history(movement)


def _validate_serials_have_no_history(movement):
	serial_numbers = sorted(
		{serial for row in movement.items for serial in parse_serial_numbers(row.serial_number)}
	)
	if not serial_numbers:
		return
	sle = frappe.qb.DocType(LEDGER)
	# A serial number belongs to one item (`validate_transfer_rows` refuses another item's), so the
	# `item` index narrows the locked rows without missing any of the serial's entries.
	query = (
		frappe.qb.from_(sle)
		.select(sle.serial_number)
		.where(
			sle.item.isin(sorted({row.item for row in movement.items if row.item}))
			& sle.serial_number.isin(serial_numbers)
			& _not_this(sle, movement)
		)
		.orderby(sle.serial_number)
		.limit(1)
		.for_update()
	)
	with fresh_stock_read():
		found = query.run(pluck=True)
	if found:
		frappe.throw(_("Serial number {0} already has stock history.").format(found[0]))


def validate_not_before_opening(transaction, invoice=None):
	"""Refuse a stock document dated at or before an opening receipt of an item and location it touches (AC-8).

	`invoice` names the invoice whose automatic transfer this is, so the user sees the document they
	submitted.
	"""
	pairs = {
		(row["item"], location)
		for row in transaction.transfer_rows()
		for location in (row.get("from_location"), row.get("to_location"))
		if row.get("item") and location
	}
	if not pairs:
		return
	with fresh_stock_read():
		opening = _latest_opening(pairs, transaction)
	if not opening:
		return
	message = _("{0} at {1} has opening stock from {2} on {3}. Date this entry after it.").format(
		opening.item, opening.location, opening.reference_name, format_datetime(opening.date)
	)
	if invoice:
		message = _("Invoice {0}: {1}").format(invoice, message)
	frappe.throw(message)


def _latest_opening(pairs, transaction):
	"""Return the latest opening entry dated at or after the transaction for any of its item and locations.

	It reads the ledger at the exact (item, location) pairs, through `PAIR_INDEX`, and joins each movement by its primary key. The lock covers the ledger entries it reads and
	the movement rows those entries belong to, so a document that changed one of them while this
	request waited on the item lock gets "try again" (AC-7).
	"""
	sle = frappe.qb.DocType(LEDGER)
	movement = frappe.qb.DocType(MOVEMENT)
	rows = (
		frappe.qb.from_(sle)
		.force_index(PAIR_INDEX)
		.join(movement)
		.on(movement.name == sle.reference_name)
		.select(sle.item, sle.location, sle.reference_name, sle.date)
		.where(
			_at_pairs(sle, pairs)
			& (sle.reference_type == MOVEMENT)
			& (sle.date >= transaction.date)
			& _not_this(sle, transaction)
			& (movement.docstatus == 1)
			& (movement.is_opening_stock == 1)
		)
		.orderby(sle.date, order=frappe.qb.desc)
		.limit(1)
		.for_update()
	).run(as_dict=True)
	return rows[0] if rows else None


def validate_cancel(movement):
	"""Cancel an opening only while nothing else has stock of its items at its locations (AC-10).

	Then a cancelled opening can always be entered again, since it is still the first entry.
	"""
	pairs = {(row.item, row.to_location) for row in movement.items if row.item and row.to_location}
	if not pairs:
		return
	with fresh_stock_read():
		found = _other_entries_at(pairs, movement)
	if found:
		frappe.throw(_("Cancel the later stock entries for {0} at {1} first.").format(*found[0]))


def _other_entries_at(pairs, movement):
	"""Lock other documents' ledger entries at the (item, location) pairs; return the pairs that have any."""
	sle = frappe.qb.DocType(LEDGER)
	rows = (
		frappe.qb.from_(sle)
		.force_index(PAIR_INDEX)
		.select(sle.item, sle.location)
		.where(_at_pairs(sle, pairs) & _not_this(sle, movement))
		.for_update()
	).run()
	return sorted({tuple(row) for row in rows})


def _at_pairs(sle, pairs):
	"""Match only the exact (item, location) pairs, so the lock is not taken on their cross product."""
	return Criterion.any((sle.item == item) & (sle.location == location) for item, location in sorted(pairs))


def _not_this(sle, transaction):
	return (sle.reference_type != transaction.doctype) | (sle.reference_name != transaction.name)


def default_equity_account() -> str | None:
	"""Return the chart's "Opening Balance Equity" ledger, matched by name only (AC-13).

	MariaDB compares names without case, and they are unique that way, so at most one ledger matches.
	No fallback by type, so Retained Earnings or Capital is never picked quietly.
	"""
	return frappe.db.get_value(
		"Books Account", {"name": OPENING_EQUITY_ACCOUNT, "is_group": 0, "root_type": "Equity"}
	)
