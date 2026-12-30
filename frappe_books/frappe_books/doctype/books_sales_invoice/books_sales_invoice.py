# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import now_datetime

from frappe_books import notifications
from frappe_books.accounting import settlement
from frappe_books.accounting.invoice import PostingInvoiceController
from frappe_books.accounting.money import as_decimal, rounded
from frappe_books.accounting.payment import map_invoice_payment, validate_payment_details
from frappe_books.accounting.returns import map_return
from frappe_books.commerce import discount_limits, loyalty, pricing, sale_discount
from frappe_books.commerce.pos import counter_payment_account, counter_payment_amounts, open_shift_name
from frappe_books.commerce.pos_profiles import (
	check_profile,
	invoice_profile,
	lock_counter,
	normalise,
	profile_label,
	profile_value,
)
from frappe_books.inventory.availability import validate_pos_stock
from frappe_books.inventory.invoice_transfer import default_location, map_invoice_transfer
from frappe_books.inventory.stock import fill_serial_numbers
from frappe_books.store.fulfilment import sale_cancelled


class BooksSalesInvoice(PostingInvoiceController):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from frappe_books.frappe_books.doctype.books_applied_coupon_codes.books_applied_coupon_codes import (
			BooksAppliedCouponCodes,
		)
		from frappe_books.frappe_books.doctype.books_pricing_rule_detail.books_pricing_rule_detail import (
			BooksPricingRuleDetail,
		)
		from frappe_books.frappe_books.doctype.books_sales_invoice_item.books_sales_invoice_item import (
			BooksSalesInvoiceItem,
		)
		from frappe_books.frappe_books.doctype.books_sales_invoice_payment.books_sales_invoice_payment import (
			BooksSalesInvoicePayment,
		)
		from frappe_books.frappe_books.doctype.books_tax_summary.books_tax_summary import BooksTaxSummary

		account: DF.Link
		amended_from: DF.Link | None
		attachment: DF.Attach | None
		available_loyalty_points: DF.Int
		back_reference: DF.Link | None
		base_grand_total: DF.Currency
		coupons: DF.Table[BooksAppliedCouponCodes]
		currency: DF.Link | None
		date: DF.Datetime
		discount_after_tax: DF.Check
		exchange_rate: DF.Float
		grand_total: DF.Currency
		is_fully_returned: DF.Check
		is_pos: DF.Check
		is_pricing_rule_applied: DF.Check
		is_returned: DF.Check
		items: DF.Table[BooksSalesInvoiceItem]
		location: DF.Link | None
		loyalty_points: DF.Int
		loyalty_program: DF.Link | None
		make_auto_payment: DF.Check
		make_auto_stock_transfer: DF.Check
		net_total: DF.Currency
		number_series: DF.Link
		online_order: DF.Link | None
		outstanding_amount: DF.Currency
		party: DF.Link
		payments: DF.Table[BooksSalesInvoicePayment]
		pos_opening_shift: DF.Link | None
		pos_profile: DF.Link | None
		price_list: DF.Link | None
		pricing_rule_detail: DF.Table[BooksPricingRuleDetail]
		quote: DF.Link | None
		redeem_loyalty_points: DF.Check
		return_against: DF.Link | None
		sale_discount_amount: DF.Currency
		sale_discount_percent: DF.Float
		sale_discount_type: DF.Literal["", "Percent", "Amount"]
		status: DF.Literal["Saved", "Unpaid", "Partly Paid", "Paid", "Return", "Return Issued", "Cancelled"]
		stock_not_transferred: DF.Float
		taxes: DF.Table[BooksTaxSummary]
		terms: DF.Text | None
	# end: auto-generated types

	transaction_type = "sales"
	is_purchase = False
	party_account_type = "Receivable"
	item_account_field = "income_account"

	@property
	def loyalty_points_amount(self):
		"""What the redeemed points take off the grand total, as a virtual field."""
		return loyalty.redemption_amount(self)

	# The limits a cashier's discounts are held to, as virtual fields for the open POS (spec 0050 AC-31).
	# Only a draft is measured: a submitted sale can always be paid, whatever the limits are now.

	@property
	def cashier_discount_total(self):
		return discount_limits.cashier_total(self) if self._shows_discount_limits() else 0

	@property
	def cashier_discount_limit(self):
		"""Means nothing while `has_cashier_discount_limit` is off."""
		return (discount_limits.amount_limit(self) or 0) if self._shows_discount_limits() else 0

	@property
	def has_cashier_discount_limit(self):
		return int(self._shows_discount_limits() and discount_limits.amount_limit(self) is not None)

	@property
	def discount_limit_message(self):
		"""Why a save would refuse the sale's discounts, else empty."""
		return discount_limits.refusal(self) if self._shows_discount_limits() else ""

	def _shows_discount_limits(self):
		return bool(self.is_pos and self.docstatus == 0 and self.is_held_to_pos_limits())

	def calculate(self, drop_invalid_coupons=False, drop_sale_discount=False):
		"""Also show the points the party can redeem."""
		super().calculate(drop_invalid_coupons, drop_sale_discount)
		loyalty.set_available_points(self)

	def set_prices(self, drop_invalid_coupons=False):
		"""Apply pricing rules and coupons too; a return keeps its original's prices, and an online order's
		invoice the ones the buyer agreed to (spec 0045 AC-10)."""
		if self.return_against or self.flags.from_online_order:
			super().set_prices()
		else:
			pricing.price(self, drop_invalid_coupons)

	def populate_party_defaults(self):
		"""Also join the party's loyalty program; a return keeps its original's."""
		party = super().populate_party_defaults()
		if party and not self.return_against:
			self.loyalty_program = party.loyalty_program
		return party

	def deduct_redemption(self, total):
		"""A return gives back its share of the points its original redeemed."""
		if self.return_against:
			loyalty.set_return_redemption(self, total)
		return total - loyalty.redemption_amount(self)

	def get_ledger_posting(self):
		"""Also expense the redeemed loyalty points, on the party's side."""
		posting = super().get_ledger_posting()
		redeemed = loyalty.redemption_amount(self)
		if redeemed:
			posting.on_party_side(loyalty.loyalty_expense_account(self), redeemed)
		return posting

	@frappe.whitelist()
	def preview(self, check_coupons: bool = False, drop_sale_discount: bool = False):
		"""Also give a POS sale's serialised rows serial numbers in stock where it ships from."""
		super().preview(check_coupons, drop_sale_discount)
		if self.is_pos and not self.return_against:
			fill_serial_numbers(self.items, default_location(self))

	def before_validate(self):
		if self.amended_from:
			# Desk copies `no_copy` fields on an amendment, which is a sale of its own (spec 0045 AC-22).
			self.online_order = None
		if self.is_pos and self._action == "submit":
			# A POS sale is dated when it is checked out.
			self.date = now_datetime()
		super().before_validate()

	def validate(self):
		if self.online_order and not self.flags.from_online_order:
			frappe.throw(_("Only fulfilling an online order links it to an invoice."))
		self.validate_pos_profile()
		super().validate()
		sale_discount.validate(self)
		loyalty.validate_invoice_loyalty(self)
		if self.is_pos:
			# Ship in the submit transaction, so a stock error also rejects the sale.
			self.make_auto_stock_transfer = 1
		if self.is_held_to_pos_limits():
			self.validate_pos_permissions()
		self.validate_payments()

	def validate_pos_profile(self):
		"""A POS sale is made under a profile the user may use, and a held sale keeps its own (spec 0028)."""
		if not self.is_pos:
			self.pos_profile = None
			self.pos_opening_shift = None
			return
		self.pos_profile = normalise(self.pos_profile)
		before = self.get_doc_before_save()
		if before and before.is_pos and normalise(before.pos_profile) != self.pos_profile:
			frappe.throw(
				_("This sale belongs to POS profile {0}.").format(
					profile_label(normalise(before.pos_profile))
				)
			)
		check_profile(self.pos_profile)

	def is_held_to_pos_limits(self):
		"""POS sales keep the POS rates and discounts; with POS on, so do all sales of users who cannot change them."""
		if self.return_against or self.flags.from_online_order:
			return False
		if self.is_pos:
			return True
		pos_enabled = frappe.db.get_single_value("Books Inventory Settings", "enable_point_of_sale")
		return bool(pos_enabled) and not frappe.has_permission("Books Pos Settings", "write")

	def validate_payments(self):
		if self.payments and not self.is_pos:
			frappe.throw(_("Only POS invoices take counter payments."))
		for row in self.payments:
			validate_payment_details(row.payment_method, row.reference_id, row.clearance_date)
		counter_payment_amounts(self.payments, settlement.due(self))

	def before_submit(self):
		super().before_submit()
		if self.is_pos:
			self.link_pos_shift()
		if self.is_pos and not self.return_against:
			validate_pos_stock(self.items, self.pos_profile)

	def link_pos_shift(self):
		"""Link the sale, or the refund, to its profile's open shift, under the lock the close takes, so a
		sale is never linked to a shift that is being closed (spec 0028 AC-8, AC-10)."""
		lock_counter(self.pos_profile)
		self.pos_opening_shift = open_shift_name(self.pos_profile, lock=True)
		if self.pos_opening_shift:
			return
		if self.return_against:
			frappe.throw(
				_("Open a POS shift for {0} before refunding a POS invoice.").format(
					profile_label(self.pos_profile)
				)
			)
		if not self.pos_profile:
			frappe.throw(_("Open a POS shift before submitting a POS invoice."))
		frappe.throw(_("Open a POS shift for {0} before submitting a POS invoice.").format(self.pos_profile))

	def on_submit(self):
		super().on_submit()
		self.update_coupon_usage(1)
		loyalty.process_invoice(self)
		_names, amounts = self._take_counter_payments(self.payments)
		if self.is_pos and not self.return_against and not self.amended_from:
			notifications.pos_sale_submitted(self, amounts)

	def on_cancel(self):
		super().on_cancel()
		self.update_coupon_usage(-1)
		loyalty.reverse_invoice(self)
		if self.online_order:
			sale_cancelled(self)

	def update_coupon_usage(self, delta):
		"""Count the coupons as used, or unused on cancel; a return uses none."""
		if not self.return_against:
			pricing.update_coupon_usage(self, delta)

	def pay_at_counter(self, rows):
		"""Pay a sale made earlier: submit a payment for each tendered row and return their names."""
		names, amounts = self._take_counter_payments(rows)
		if not self.return_against:
			notifications.pos_sale_paid(self, amounts)
		return names

	def _take_counter_payments(self, rows):
		"""The names of the submitted payments and the amounts taken, for the one push of the sale (spec 0026
		AC-5)."""
		amounts = counter_payment_amounts(rows, settlement.due(self))
		names = [self.make_counter_payment(row, amount) for row, amount in amounts]
		settlement.reload_balance(self)
		return names, [amount for _row, amount in amounts]

	def make_counter_payment(self, row, amount):
		# The sale takes its money, so it needs no right to make payments.
		payment = map_invoice_payment(self.doctype, self.name, ignore_permissions=True)
		payment.flags.ignore_permissions = True
		# The sale pushes once for all its counter payments (spec 0026 AC-5).
		payment.flags.books_counter_payment = True
		payment.update(
			{
				"payment_method": row.payment_method,
				"payment_account": counter_payment_account(row.payment_method, self),
				"amount": amount,
				"reference_id": row.reference_id,
				"clearance_date": row.clearance_date,
			}
		)
		payment.payment_references[0].amount = amount
		payment.insert()
		payment.submit()
		return payment.name

	def validate_pos_permissions(self):
		"""Hold the rows to the rates and discounts the POS profile allows."""
		rows = [row for row in self.items if not row.is_free_item]
		profile = invoice_profile(self)
		if not profile_value(profile, "can_change_rate"):
			self._validate_pos_rates(rows)
		if not profile_value(profile, "can_edit_discount"):
			self._validate_pos_discounts(rows)
			if self.sale_discount_type:
				frappe.throw(_("The POS profile does not allow a sale discount."))
		if reason := discount_limits.refusal(self):
			frappe.throw(reason)

	def _validate_pos_rates(self, rows):
		rates = pricing.standard_rates(self)
		for row in rows:
			rate = pricing.standard_rate(self, row, rates)
			# Rows without a standard rate, or priced by a rule, keep the rate they have.
			if rate is None or pricing.is_rule_priced(row, "rate"):
				continue
			if rounded(row.rate, self.currency) != rate:
				frappe.throw(_("The POS profile does not allow changing the rate of {0}.").format(row.item))

	def _validate_pos_discounts(self, rows):
		for row in rows:
			if pricing.is_rule_priced(row, "discount"):
				continue
			if as_decimal(row.item_discount_percent) or as_decimal(row.item_discount_amount):
				frappe.throw(
					_("The POS profile does not allow editing the discount of {0}.").format(row.item)
				)


@frappe.whitelist(methods=["POST"])
def pay_pos_invoice(invoice: str, payments: list[dict]) -> list[str]:
	"""Pay a submitted POS invoice at the counter and return the payment names."""
	doc = frappe.get_doc("Books Sales Invoice", invoice, for_update=True)
	doc.check_permission("submit")
	if not (doc.is_pos and doc.docstatus == 1):
		frappe.throw(_("Only submitted POS invoices can be paid at the counter."))
	return doc.pay_at_counter([frappe._dict(row) for row in payments])


@frappe.whitelist()
def make_payment(source_name: str):
	return map_invoice_payment("Books Sales Invoice", source_name)


@frappe.whitelist()
def make_return(source_name: str):
	return map_return("Books Sales Invoice", source_name)


@frappe.whitelist()
def make_shipment(source_name: str):
	return map_invoice_transfer("Books Sales Invoice", source_name)
