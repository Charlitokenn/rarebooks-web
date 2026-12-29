"""The discount a cashier gives on a whole POS sale, and each row's share of it (spec 0050).

The invoice holds what the cashier typed. Every calculation splits it over the rows in proportion to what is
left of them, and takes each share off its row's `item_discounted_total`, which tax, posting, reports and
returns already read.
"""

import frappe
from frappe import _

from frappe_books.accounting.money import as_decimal, rounded, sum_decimal

FIELDS = ("sale_discount_type", "sale_discount_percent", "sale_discount_amount")


def set_shares(invoice, original=None, drop=False):
	"""Take the sale discount off the rows, whose `item_discounted_total` already has their own discount off.

	`original` is the invoice a return takes back, which gives the return its discount. `drop` takes off a
	discount that no longer fits the sale, instead of keeping it for the save to refuse.
	"""
	if not invoice.meta.has_field("sale_discount_type"):
		return
	_clear_unused_values(invoice)
	# Worked out in positive figures; a return's rows are negative.
	sign = -1 if original else 1
	bases = [max(sign * as_decimal(row.item_discounted_total), as_decimal(0)) for row in invoice.items]
	base_total = sum_decimal(bases)
	if drop and _no_longer_fits(invoice, base_total):
		clear(invoice)
	total = _discount_total(invoice, base_total, original)
	for row, share in zip(invoice.items, _split(total, bases, invoice.get("currency")), strict=True):
		row.sale_discount_share = share
		row.item_discounted_total = as_decimal(row.item_discounted_total) - sign * share


def clear(invoice):
	invoice.sale_discount_type = None
	invoice.sale_discount_percent = 0
	invoice.sale_discount_amount = 0


def base_before(invoice):
	"""What the sale discount of a calculated sale came off."""
	return sum_decimal(
		abs(as_decimal(row.item_discounted_total)) + as_decimal(row.sale_discount_share)
		for row in invoice.items
	)


def validate(invoice):
	"""Refuse a sale discount this sale can't have; the POS profile's limits are checked with its others."""
	if not invoice.sale_discount_type:
		return
	if not invoice.is_pos:
		frappe.throw(_("Only POS sales can have a sale discount."))
	if invoice.is_pricing_rule_applied:
		frappe.throw(
			_("A pricing rule or coupon applies to this sale. Remove the sale discount to continue.")
		)
	if any(line_discount(row) for row in invoice.items):
		frappe.throw(_("A sale discount cannot be combined with item discounts."))
	if invoice.sale_discount_type == "Percent":
		if not 0 < as_decimal(invoice.sale_discount_percent) <= 100:
			frappe.throw(_("Sale discount percent must be between 0 and 100."))
	elif as_decimal(invoice.sale_discount_amount) < 0:
		frappe.throw(_("Sale discount amount cannot be negative."))
	elif as_decimal(invoice.sale_discount_amount) > base_before(invoice):
		frappe.throw(_("The sale discount cannot be more than the sale."))


def line_discount(row):
	"""The percent or amount in use on the row itself."""
	fieldname = "item_discount_amount" if row.set_item_discount_amount else "item_discount_percent"
	return as_decimal(row.get(fieldname))


def _clear_unused_values(invoice):
	"""Keep one value, of the type picked, and no type without a value; a return is given its discount."""
	if invoice.get("return_against"):
		clear(invoice)
	elif invoice.sale_discount_type == "Percent" and as_decimal(invoice.sale_discount_percent):
		invoice.sale_discount_amount = 0
	elif invoice.sale_discount_type == "Amount" and as_decimal(invoice.sale_discount_amount):
		invoice.sale_discount_percent = 0
	elif invoice.sale_discount_type in (None, "", "Percent", "Amount"):
		clear(invoice)


def _no_longer_fits(invoice, base_total):
	if not invoice.sale_discount_type:
		return False
	is_too_much = (
		invoice.sale_discount_type == "Amount" and as_decimal(invoice.sale_discount_amount) > base_total
	)
	return bool(not invoice.items or invoice.is_pricing_rule_applied or is_too_much)


def _discount_total(invoice, base_total, original):
	"""The discount of the whole sale, held to what there is to discount."""
	if original:
		total = _returned_discount(base_total, original)
	elif invoice.sale_discount_type == "Percent":
		total = base_total * as_decimal(invoice.sale_discount_percent) / 100
	elif invoice.sale_discount_type == "Amount":
		total = as_decimal(invoice.sale_discount_amount)
	else:
		total = as_decimal(0)
	return min(max(rounded(total, invoice.get("currency")), as_decimal(0)), base_total)


def _returned_discount(base_total, original):
	"""A return gives back the part of the original's sale discount that its rows were given (AC-10)."""
	original_base = base_before(original)
	if not original_base:
		return as_decimal(0)
	return base_total * sum_decimal(row.sale_discount_share for row in original.items) / original_base


def _split(total, bases, currency):
	"""Share the total by the bases. Running totals make the shares add up to it exactly, and keep each share
	within its base (AC-6)."""
	base_total = sum_decimal(bases)
	shares = []
	running = taken = as_decimal(0)
	for base in bases:
		running += base
		reached = rounded(total * running / base_total, currency) if base_total else as_decimal(0)
		shares.append(reached - taken)
		taken = reached
	return shares
