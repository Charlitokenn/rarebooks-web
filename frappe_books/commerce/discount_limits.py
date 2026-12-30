"""The most a cashier can take off a sale: a percent of each discount, and an amount for all of them (spec 0050).

A cashier discount is one typed on a line or on the whole sale. What a pricing rule or coupon gives is not
theirs, so it never counts. The caller decides which invoices are held to the limits.
"""

from frappe import _
from frappe.utils import fmt_money

from frappe_books.accounting.invoice import row_discount
from frappe_books.accounting.money import as_decimal, plain_number, rounded, sum_decimal
from frappe_books.commerce import pricing, sale_discount
from frappe_books.commerce.pos_profiles import invoice_profile, profile_value


def refusal(invoice) -> str:
	"""Why the discounts of a calculated invoice are above a limit, else an empty text.

	A save throws it and the open POS shows it, so the two can't disagree. It never throws itself.
	"""
	percent = as_decimal(profile_value(invoice_profile(invoice), "max_discount_percent"))
	return _above_percent(invoice, percent) or _above_amount(invoice)


def cashier_total(invoice):
	"""All cashier discounts on the invoice, as the amounts really taken off (AC-27)."""
	return sum_decimal(row_discount(invoice, row) for row in _cashier_rows(invoice))


def line_total(invoice, row):
	"""What the row's own cashier discount takes off, without its share of a sale discount."""
	if not _is_cashier_row(row):
		return as_decimal(0)
	return row_discount(invoice, row) - as_decimal(row.sale_discount_share)


def amount_limit(invoice):
	"""The maximum amount in the invoice's currency, or None for no limit.

	The setting decides whether there is one: a limit that rounds to 0 here allows nothing (AC-29).
	"""
	maximum = as_decimal(profile_value(invoice_profile(invoice), "max_discount_amount"))
	return pricing.in_invoice_currency(invoice, maximum) if maximum else None


def _above_percent(invoice, percent):
	"""The first line above the maximum percent, else the sale discount above it."""
	if not percent:
		return ""
	for row in _cashier_rows(invoice):
		undiscounted = row.item_taxed_total if invoice.discount_after_tax else row.amount
		allowed = rounded(as_decimal(undiscounted) * percent / 100, invoice.currency)
		given = sale_discount.line_discount(row)
		if given > (allowed if row.set_item_discount_amount else percent):
			if _is_amount_lower(invoice, line_total(invoice, row), allowed):
				return _above_amount(invoice)
			return _("The discount of {0} is above the maximum of {1}%, which is {2}.").format(
				row.item, plain_number(percent), _money(invoice, allowed)
			)

	is_amount = invoice.sale_discount_type == "Amount"
	allowed = rounded(sale_discount.base_before(invoice) * percent / 100, invoice.currency)
	given = as_decimal(invoice.sale_discount_amount if is_amount else invoice.sale_discount_percent)
	if given > (allowed if is_amount else percent):
		taken = sum_decimal(row.sale_discount_share for row in _cashier_rows(invoice))
		if _is_amount_lower(invoice, taken, allowed):
			return _above_amount(invoice)
		return _("The sale discount is above the maximum of {0}%, which is {1}.").format(
			plain_number(percent), _money(invoice, allowed)
		)
	return ""


def _is_amount_lower(invoice, taken, allowed):
	"""Whether the maximum amount leaves less for a discount of `taken` than the `allowed` by percent, so a
	cashier who follows the message is not stopped again for the same discount (AC-28)."""
	limit = amount_limit(invoice)
	if limit is None:
		return False
	total = cashier_total(invoice)
	return total > limit and max(limit - (total - taken), 0) < allowed


def _above_amount(invoice):
	limit = amount_limit(invoice)
	total = cashier_total(invoice)
	if limit is None or total <= limit:
		return ""
	return _("The discounts on this sale come to {0}. The maximum is {1}.").format(
		_money(invoice, total), _money(invoice, limit)
	)


def _cashier_rows(invoice):
	return [row for row in invoice.items if _is_cashier_row(row)]


def _is_cashier_row(row):
	return not row.is_free_item and not pricing.is_rule_priced(row, "discount")


def _money(invoice, amount):
	return fmt_money(amount, currency=invoice.currency)
