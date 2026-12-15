"""Point-of-sale shift state, reconciliation amounts, and cash journals."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import getdate
from frappe.utils.caching import site_cache

from frappe_books.accounting import settlement
from frappe_books.accounting.money import as_decimal, rounded
from frappe_books.commerce.pos_profiles import fresh_counter_read, invoice_counter_account, settings_profile

_SETTINGS_PROFILE = object()


def open_shift_name(profile=_SETTINGS_PROFILE, lock=False):
	"""Return the profile's submitted opening shift that has no submitted closing shift.

	`None` is the default counter, which matches shifts with an empty profile (spec 0028 AC-5). With no
	profile given it is the POS Settings one, as for any POS call that sends none (AC-2).

	Pass `lock` once the counter lock is held. A plain read sees the transaction's snapshot, which can
	be older than the lock wait, so it would miss a shift opened or closed while this request waited
	(AC-5, AC-8). A locking read sees the latest committed rows, and only this profile's, by the index;
	where the database refuses it instead (snapshot isolation), the request is asked to try again.
	"""
	if profile is _SETTINGS_PROFILE:
		profile = settings_profile()
	query, opening = _open_shifts_query(ordered=not lock)
	if lock:
		# A locking read locks every row it walks, so it must walk this profile's rows only. Walking the
		# date index (what `ORDER BY opening_date` invites) would lock other profiles' shifts and hold up
		# their sales; a profile has at most one open shift, so the order is not needed here (AC-5).
		if index := profile_index_name():
			query = query.force_index(index)
	if profile:
		query = query.where(opening.pos_profile == profile)
	else:
		query = query.where(opening.pos_profile.isnull() | (opening.pos_profile == ""))
	query = query.limit(1)
	if lock:
		with fresh_counter_read(profile):
			names = query.for_update().run(pluck=True)
	else:
		names = query.run(pluck=True)
	return names[0] if names else None


@site_cache()
def profile_index_name():
	"""Return the name of the opening shift `pos_profile` index, or `None` if the table has none.

	Frappe names one index two ways: `pos_profile` when it creates the table (a new site) and
	`pos_profile_index` when it adds the field to a table that already exists (`bench migrate`). Forcing
	a name the table lacks fails every locked read with MariaDB error 1176, so look it up by its column.
	"""
	index = frappe.db.get_column_index("tabBooks Pos Opening Shift", "pos_profile")
	return index.Key_name if index else None


def open_shifts():
	"""Return every open shift as {profile: shift name}, `None` being the default counter."""
	query, opening = _open_shifts_query()
	rows = query.select(opening.pos_profile).run(as_dict=True)
	shifts = {}
	for row in rows:
		shifts.setdefault(row.pos_profile or None, row.name)
	return shifts


def _open_shifts_query(ordered=True):
	opening = frappe.qb.DocType("Books Pos Opening Shift")
	closing = frappe.qb.DocType("Books Pos Closing Shift")
	query = (
		frappe.qb.from_(opening)
		.left_join(closing)
		.on((closing.opening_shift == opening.name) & (closing.docstatus == 1))
		.select(opening.name)
		.where((opening.docstatus == 1) & closing.name.isnull())
	)
	if ordered:
		query = query.orderby(opening.opening_date, order=Order.desc)
	return query, opening


def pos_customer(profile):
	"""Return the customer of the POS profile, else the Books Defaults POS customer."""
	customer = profile and frappe.db.get_value("Books Pos Profile", profile, "pos_customer")
	return customer or frappe.db.get_single_value("Books Defaults", "pos_customer")


def is_cash_method(payment_method):
	"""Cash-type methods go through the counter, which the POS shift counts and reconciles."""
	return frappe.get_cached_value("Books Payment Method", payment_method, "type") == "Cash"


def counter_payment_account(payment_method, invoice):
	"""Cash goes through the invoice's counter; other methods use their own account."""
	if is_cash_method(payment_method):
		return invoice_counter_account(invoice)
	return frappe.get_cached_value("Books Payment Method", payment_method, "account")


def counter_payment_amounts(rows, due):
	"""Return each tendered row with the amount it pays. Cash beyond what is due is change."""
	amounts = []
	for row in rows:
		tendered = as_decimal(row.amount)
		if tendered <= 0:
			frappe.throw(_("Please enter an amount greater than zero."))
		if tendered > due and not is_cash_method(row.payment_method):
			frappe.throw(_("Non-cash payment amount cannot exceed the outstanding amount."))
		paid = min(tendered, due)
		due -= paid
		amounts.append((row, paid))
	return [(row, paid) for row, paid in amounts if paid]


def transacted_amounts(opening_shift, lock=False):
	"""Return the payments per method of the POS invoices sold under the opening shift (spec 0028 AC-7).

	The close passes `lock` once it holds the counter lock, so a sale committed while it waited is
	counted: a plain read would see the snapshot from before the wait (AC-8).
	"""
	invoices = _read(
		"Books Sales Invoice",
		{"is_pos": 1, "docstatus": 1, "pos_opening_shift": opening_shift},
		["name", "return_against"],
		lock,
	)
	if not invoices:
		return {}
	references = _read(
		"Books Payment For",
		{
			"parenttype": "Books Payment",
			"reference_type": "Books Sales Invoice",
			"reference_name": ["in", [invoice.name for invoice in invoices]],
		},
		["parent", "reference_name", "amount"],
		lock,
	)
	methods = _submitted_payment_methods({reference.parent for reference in references}, lock)
	invoices = {invoice.name: invoice for invoice in invoices}
	result = defaultdict(as_decimal)
	for reference in references:
		method = methods.get(reference.parent)
		if method:
			result[method] += settlement.signed(invoices[reference.reference_name], reference.amount)
	return {method: rounded(amount) for method, amount in result.items()}


def _read(doctype, filters, fields, lock):
	return frappe.qb.get_query(doctype, fields=fields, filters=filters, for_update=lock).run(as_dict=True)


def validate_cash_rows(rows):
	for row in rows:
		if as_decimal(row.denomination) <= 0 or int(row.count or 0) < 0:
			frappe.throw(_("Cash denominations must be positive and counts cannot be negative."))


def cash_total(rows):
	return rounded(sum((as_decimal(row.denomination) * int(row.count or 0) for row in rows), as_decimal(0)))


def cash_account():
	if not frappe.db.exists("Books Account", "Cash"):
		frappe.throw(_("The standard Cash account is required for POS shifts."))
	return "Cash"


def make_cash_journal(posting_date, rows, remark, location=None):
	"""Submit a cash journal of the rows' non-zero net per account, as the counter can be the cash account.

	Every row is at `location`, the shift profile's, so the counter's cash is at its shop (spec 0029 AC-7).
	"""
	net = defaultdict(as_decimal)
	for account, debit, credit in rows:
		net[account] += as_decimal(debit) - as_decimal(credit)
	accounts = [
		{
			"account": account,
			"debit": rounded(max(amount, 0)),
			"credit": rounded(max(-amount, 0)),
			"location": location,
		}
		for account, amount in net.items()
		if rounded(amount)
	]
	if not accounts:
		return None
	journal = frappe.get_doc(
		{
			"doctype": "Books Journal Entry",
			"entry_type": "Cash Entry",
			"posting_date": getdate(posting_date),
			"user_remark": remark,
			"accounts": accounts,
		}
	).insert(ignore_permissions=True)
	journal.submit()
	return journal.name


def cancel_cash_journal(name):
	if not name:
		return
	journal = frappe.get_doc("Books Journal Entry", name)
	journal.flags.ignore_permissions = True
	journal.cancel()


def _submitted_payment_methods(names, lock=False):
	if not names:
		return {}
	rows = _read(
		"Books Payment", {"name": ["in", sorted(names)], "docstatus": 1}, ["name", "payment_method"], lock
	)
	return {row.name: row.payment_method for row in rows}
