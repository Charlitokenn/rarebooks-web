"""A cashier's discount on a whole POS sale: its split, when it comes off, and its checks (spec 0050)."""

import re
from decimal import Decimal
from html import unescape
from pathlib import Path
from unittest.mock import patch

import frappe
from babel.messages.pofile import read_po
from frappe.api.v2 import read_doc, run_doc_method
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate, set_request
from frappe.utils.print_utils import get_print

from frappe_books.accounting.returns import map_return
from frappe_books.currency import smallest_unit
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	credits,
	debits,
	start_pos_shift,
)
from frappe_books.frappe_books.doctype.books_sales_invoice.books_sales_invoice import pay_pos_invoice
from frappe_books.printing import books_format
from frappe_books.reports import gst
from frappe_books.reports.dashboard import get_best_sellers
from frappe_books.tests.accounting import (
	enable_features,
	ensure_user,
	ledger_entries,
	make_account,
	make_item,
	make_party,
	make_tax,
	unique_name,
)

RULE_REFUSED = "A pricing rule or coupon applies to this sale"


class IntegrationTestSaleDiscount(IntegrationTestCase):
	def setUp(self):
		enable_features()
		frappe.db.set_single_value("Books Accounting Settings", "enable_pricing_rule", 0)
		start_pos_shift()
		frappe.db.set_single_value(
			"Books Pos Settings",
			{"pos_profile": None, "max_discount_percent": 0, "max_discount_amount": 0},
		)
		self.receivable = make_account("Discount Receivable", account_type="Receivable")
		self.income = make_account("Discount Income", root_type="Income", account_type="Income Account")
		self.expense = make_account("Discount Expense", root_type="Expense", account_type="Expense Account")
		self.output_tax = make_account("Discount Tax", root_type="Liability", account_type="Tax")
		frappe.db.set_single_value("Books Accounting Settings", "discount_account", self.expense.name)
		self.tax = make_tax(self.output_tax.name, 18).name
		self.party = make_party(self.receivable.name)
		self.items = [make_item(self.income.name, self.expense.name).name for _index in range(3)]

	# covers: AC-5, AC-6
	def test_a_discount_splits_over_the_rows_and_adds_up_exactly(self):
		for currency in ("TZS", "USD", "JPY"):
			unit = smallest_unit(currency)
			party = make_party(self.receivable.name, currency=currency)
			for given in ({"percent": 10}, {"percent": 33.33}, {"amount": 100}, {"amount": 7}):
				with self.subTest(currency=currency, given=given):
					sale = self.sale(
						[(333, 1), (333, 1), (334, 1), (1, 1)],
						party=party.name,
						exchange_rate=2,
						**discount(**given),
					)
					sale.insert()

					total = Decimal(1001) * Decimal(str(given.get("percent", 0))) / 100
					total = Decimal(given["amount"]) if "amount" in given else total
					self.assertEqual(sum(shares(sale)), sale.total_discount)
					self.assertLessEqual(abs(sale.total_discount - total), unit / 2)
					self.assertTrue(all(share % unit == 0 for share in shares(sale)))
					for row, share in zip(sale.items, shares(sale), strict=True):
						self.assertTrue(0 <= share <= row.amount)
						self.assertEqual(row.item_discounted_total, row.amount - share)
					self.assertEqual(sale.grand_total, 1001 - sale.total_discount)

	# covers: AC-6
	def test_a_small_discount_on_many_rows_never_takes_more_than_a_row(self):
		party = make_party(self.receivable.name, currency="JPY")
		for amount in (1, 3, 11, 12):
			with self.subTest(amount=amount):
				sale = self.sale(
					[(1, 1)] * 12, party=party.name, exchange_rate=2, **discount(amount=amount)
				).insert()
				self.assertEqual(sum(shares(sale)), amount)
				self.assertTrue(all(share in (0, 1) for share in shares(sale)))
				self.assertEqual(sale.grand_total, 12 - amount)

	# covers: AC-5
	def test_a_percent_follows_the_cart_and_an_amount_stays(self):
		percent = self.sale([(100, 2)], **discount(percent=10))
		amount = self.sale([(100, 2)], **discount(amount=30))
		for sale, before, after in ((percent, 20, 40), (amount, 30, 30)):
			sale.preview(drop_sale_discount=True)
			self.assertEqual(sale.total_discount, before)
			sale.items[0].update({"quantity": 4, "transfer_quantity": None})
			sale.preview(drop_sale_discount=True)
			self.assertEqual(sale.total_discount, after)

	# covers: AC-6
	def test_zero_price_rows_take_no_share(self):
		sale = self.sale([(0, 1), (100, 1), (0, 1)], **discount(percent=10))
		for row in sale.items:
			row.is_manual_rate = 1
		sale.insert()
		self.assertEqual(shares(sale), [0, 10, 0])

		free = self.sale([(0, 1)], **discount(percent=10))
		free.items[0].is_manual_rate = 1
		free.insert()
		self.assertEqual((shares(free), free.grand_total), ([0], 0))
		# Books refuses to submit a sale of nothing, but older ones may exist.
		free.db_set("docstatus", 1)
		credit_note = map_return("Books Sales Invoice", free.name)
		self.assertEqual((shares(credit_note), credit_note.grand_total), ([0], 0))

	# covers: AC-7, AC-8, AC-9
	def test_it_comes_off_before_tax(self):
		sale = self.sale([(60000, 1), (40000, 1)], tax=self.tax, **discount(amount=5000)).insert()

		self.assertEqual((sale.net_total, sale.total_discount), (100000, 5000))
		self.assertEqual(sale.taxes[0].amount, 17100)
		self.assertEqual(sale.grand_total, 112100)
		self.assertEqual([row.item_taxed_total for row in sale.items], [67260, 44840])

		sale.submit()
		entries = ledger_entries(sale.doctype, sale.name)
		self.assertEqual(debits(entries, self.receivable.name), 112100)
		self.assertEqual(debits(entries, self.expense.name), 5000)
		self.assertEqual(credits(entries, self.income.name), 100000)
		self.assertEqual(credits(entries, self.output_tax.name), 17100)

		(row,) = [row for row in gst.get_data(sale.doctype, {}) if row["invoice_no"] == sale.name]
		self.assertEqual((row["taxable_value"], row["rate"]), (95000, 18))
		sold = {row["item"]: row["amount"] for row in get_best_sellers("This Month")["items"]}
		self.assertEqual([sold.get(item) for item in self.items[:2]], [57000, 38000])

	# covers: AC-7
	def test_it_comes_off_the_taxed_total_with_discount_after_tax(self):
		sale = self.sale(
			[(60000, 1), (40000, 1)], tax=self.tax, discount_after_tax=1, **discount(percent=10)
		).insert()

		self.assertEqual(sale.taxes[0].amount, 18000)
		self.assertEqual(shares(sale), [7080, 4720])
		self.assertEqual((sale.total_discount, sale.grand_total), (11800, 106200))
		self.assertEqual([row.item_taxed_total for row in sale.items], [70800, 47200])
		sale.submit()
		entries = ledger_entries(sale.doctype, sale.name)
		self.assertEqual(debits(entries, self.receivable.name), 106200)
		self.assertEqual(debits(entries, self.expense.name), 11800)

	# covers: AC-8
	def test_a_receipt_prints_one_discount_line(self):
		sale = self.sale([(60000, 1), (40000, 1)], tax=self.tax, **discount(percent=5)).insert().submit()
		amount = books_format(sale.total_discount, "Currency", sale.currency)
		for print_format in ("Business-POS - Sales Invoice", "Business - Sales Invoice"):
			with self.subTest(print_format=print_format):
				html = unescape(get_print(sale.doctype, sale.name, print_format))
				self.assertEqual(html.count(">Discount<"), 1)
				self.assertRegex(html, rf">Discount</\w+>\s*<[^>]+>{re.escape(amount)}<")
				self.assertNotIn("Sale Discount", html)

	# covers: AC-10
	def test_a_full_return_gives_back_what_was_billed(self):
		for after_tax in (0, 1):
			for given in ({"percent": 7}, {"amount": 101}):
				with self.subTest(after_tax=after_tax, given=given):
					sale = self.sale(
						[(333, 3), (57, 7), (1999, 1)],
						tax=self.tax,
						discount_after_tax=after_tax,
						**discount(**given),
					).insert()
					sale.submit()
					credit_note = map_return("Books Sales Invoice", sale.name)

					self.assertFalse(credit_note.sale_discount_type)
					self.assertEqual(
						(credit_note.sale_discount_percent, credit_note.sale_discount_amount), (0, 0)
					)
					self.assertEqual(shares(credit_note), shares(sale))
					self.assertEqual(credit_note.grand_total, -sale.grand_total)
					credit_note.insert().submit()
					entries = ledger_entries(credit_note.doctype, credit_note.name)
					self.assertEqual(credits(entries, self.receivable.name), sale.grand_total)
					self.assertEqual(credits(entries, self.expense.name), sale.total_discount)

	# covers: AC-10
	def test_part_returns_give_back_their_share_within_the_tolerance(self):
		sale = self.sale([(333, 2), (57, 2)], tax=self.tax, **discount(amount=100)).insert()
		sale.submit()
		returned = Decimal(0)
		for _half in range(2):
			credit_note = map_return("Books Sales Invoice", sale.name)
			for row in credit_note.items:
				row.update({"quantity": -1, "transfer_quantity": None})
			credit_note.insert().submit()
			self.assertEqual(credit_note.total_discount, -50)
			returned -= credit_note.grand_total
		self.assertLessEqual(abs(returned - sale.grand_total), 4)
		self.assertTrue(sale.reload().is_fully_returned)

	# covers: AC-10
	def test_one_item_at_two_rates_returns_at_each_rows_share(self):
		sale = self.sale([(100, 1), (300, 1)], **discount(percent=25))
		sale.items[1].item = sale.items[0].item
		sale.items[1].is_manual_rate = 1
		sale.insert().submit()
		credit_note = map_return("Books Sales Invoice", sale.name)
		credit_note.set("items", credit_note.items[1:])
		credit_note.insert()
		self.assertEqual((shares(credit_note), credit_note.grand_total), ([75], -225))
		# Every save works it out again.
		credit_note.items[0].sale_discount_share = 5
		credit_note.sale_discount_type = "Amount"
		credit_note.sale_discount_amount = 200
		credit_note.save()
		self.assertEqual((shares(credit_note), credit_note.sale_discount_type), ([75], None))

	# covers: AC-11
	def test_points_come_off_after_it_and_are_earned_on_what_is_left(self):
		program = frappe.get_doc(
			{
				"doctype": "Books Loyalty Program",
				"name": unique_name("Rewards"),
				"from_date": add_days(nowdate(), -1),
				"to_date": add_days(nowdate(), 30),
				"conversion_factor": 0.5,
				"expiry_duration": 30,
				"expense_account": self.expense.name,
				"collection_rules": [{"tier_name": "Base", "collection_factor": 1, "minimum_total_spent": 0}],
			}
		).insert()
		self.party.db_set("loyalty_program", program.name)

		self.sale([(200, 1)], **discount(percent=10)).insert().submit()
		points = frappe.db.get_value("Books Party", self.party.name, "loyalty_points")
		self.assertEqual(points, 180)

		sale = self.sale(
			[(200, 1)], redeem_loyalty_points=1, loyalty_points=100, **discount(percent=10)
		).insert()
		self.assertEqual((sale.total_discount, sale.grand_total), (20, 130))
		sale.submit()

	# covers: AC-12
	def test_only_a_pos_sale_can_have_one(self):
		sale = self.sale([(100, 1)], is_pos=0, **discount(percent=10))
		self.assertRaisesRegex(
			frappe.ValidationError, "Only POS sales can have a sale discount.", sale.insert
		)

	# covers: AC-12
	def test_a_forged_share_has_no_effect(self):
		sale = self.sale([(100, 1)])
		sale.items[0].sale_discount_share = 90
		sale.insert()
		self.assertEqual((shares(sale), sale.grand_total), ([0], 100))

	def test_one_value_is_kept_and_a_type_without_one_is_cleared(self):
		values = {"sale_discount_percent": 10, "sale_discount_amount": 5}
		for kind, expected in (("Percent", (10, 0)), ("Amount", (0, 5)), ("", (0, 0))):
			sale = self.sale([(100, 1)], sale_discount_type=kind, **values)
			sale.preview()
			self.assertEqual((sale.sale_discount_percent, sale.sale_discount_amount), expected)
		empty = self.sale([(100, 1)], sale_discount_type="Percent").insert()
		self.assertFalse(empty.sale_discount_type)
		unknown = self.sale([(100, 1)], sale_discount_type="Half", **values)
		self.assertRaises(frappe.ValidationError, unknown.insert)

	def test_a_value_out_of_range_is_refused(self):
		for given, message in (
			({"percent": 101}, "percent must be between 0 and 100"),
			({"percent": -1}, "percent must be between 0 and 100"),
			({"amount": -1}, "cannot be negative"),
			({"amount": 101}, "The sale discount cannot be more than the sale."),
		):
			with self.subTest(given=given):
				sale = self.sale([(100, 1)], **discount(**given))
				self.assertRaisesRegex(frappe.ValidationError, message, sale.insert)
		whole = self.sale([(100, 1)], **discount(amount=100)).insert()
		self.assertEqual(whole.grand_total, 0)

	# covers: AC-14, AC-16, AC-24
	def test_a_rule_takes_it_off_in_the_pos_and_refuses_a_save(self):
		self.pricing_rule()
		pos = self.sale([(100, 1)], **discount(percent=10))
		pos.preview(drop_sale_discount=True)
		self.assertEqual((pos.sale_discount_type, pos.sale_discount_percent, shares(pos)), (None, 0, [0]))
		self.assertEqual((pos.is_pricing_rule_applied, pos.grand_total), (1, 95))

		form = self.sale([(100, 1)], **discount(percent=10))
		form.preview()
		self.assertEqual(form.sale_discount_type, "Percent")
		self.assertRaisesRegex(frappe.ValidationError, RULE_REFUSED, form.insert)

	# covers: AC-16
	def test_a_held_sale_that_meets_a_new_rule_is_refused(self):
		sale = self.sale([(100, 1)], **discount(percent=10)).insert()
		self.pricing_rule()
		self.assertRaisesRegex(frappe.ValidationError, RULE_REFUSED, sale.submit)
		sale.reload()
		self.assertEqual((sale.docstatus, sale.sale_discount_type), (0, "Percent"))

	# covers: AC-14
	def test_a_coupon_being_checked_stays_and_takes_it_off(self):
		rule = self.pricing_rule(is_coupon_code_based=1)
		coupon = frappe.get_doc(
			{
				"doctype": "Books Coupon Code",
				"coupon_name": frappe.generate_hash(length=8),
				"pricing_rule": rule.name,
				"valid_from": add_days(nowdate(), -1),
				"valid_to": add_days(nowdate(), 1),
			}
		).insert()
		sale = self.sale([(100, 1)], coupons=[{"coupons": coupon.name}], **discount(amount=10))
		sale.preview(check_coupons=True, drop_sale_discount=True)
		self.assertEqual([row.coupons for row in sale.coupons], [coupon.name])
		self.assertEqual((sale.sale_discount_type, sale.sale_discount_amount), (None, 0))

	# covers: AC-15, AC-24
	def test_an_amount_above_the_cart_comes_off_only_in_the_pos(self):
		pos = self.sale([(100, 1)], **discount(amount=101))
		pos.preview(drop_sale_discount=True)
		self.assertEqual((pos.sale_discount_type, pos.grand_total), (None, 100))

		form = self.sale([(100, 1)], **discount(amount=101))
		form.preview()
		self.assertEqual((form.sale_discount_type, form.sale_discount_amount), ("Amount", 101))
		self.assertEqual(form.grand_total, 0)

	# covers: AC-15
	def test_an_empty_cart_drops_it(self):
		for given in ({"percent": 10}, {"amount": 5}):
			sale = self.sale([], **discount(**given))
			sale.preview(drop_sale_discount=True)
			self.assertFalse(sale.sale_discount_type)
			kept = self.sale([], **discount(**given))
			kept.preview()
			self.assertTrue(kept.sale_discount_type)

	# covers: AC-13, AC-16
	def test_a_line_discount_beside_it_is_kept_in_a_preview_and_refused_in_a_save(self):
		sale = self.sale([(100, 1), (100, 1)], **discount(percent=10))
		sale.items[0].item_discount_percent = 50
		sale.preview(drop_sale_discount=True)
		self.assertEqual((sale.sale_discount_type, shares(sale)), ("Percent", [5, 10]))
		self.assertRaisesRegex(
			frappe.ValidationError,
			"A sale discount cannot be combined with item discounts.",
			sale.insert,
		)

	# covers: AC-12
	def test_each_switch_refuses_it(self):
		sale = self.sale([(100, 1)], **discount(percent=10)).insert()
		frappe.db.set_single_value("Books Pos Settings", "can_edit_discount", 0)
		self.assertRaisesRegex(
			frappe.ValidationError, "The POS profile does not allow a sale discount.", sale.save
		)
		frappe.db.set_single_value("Books Pos Settings", "can_edit_discount", 1)
		frappe.db.set_single_value("Books Accounting Settings", "enable_discounting", 0)
		sale.reload()
		self.assertRaises(frappe.ValidationError, sale.save)
		# The cashier can still take it off.
		sale.reload()
		sale.sale_discount_type = None
		sale.save()
		self.assertEqual(sale.grand_total, 100)

	# covers: AC-17
	def test_the_maximum_is_a_percent_from_0_to_100(self):
		profile = self.pos_profile()
		for doc in (frappe.get_single("Books Pos Settings"), profile):
			for percent in (-1, 101):
				doc.reload()
				doc.max_discount_percent = percent
				self.assertRaisesRegex(frappe.ValidationError, "between 0 and 100", doc.save)
			for percent in (0, 12.5, 100):
				doc.reload()
				doc.max_discount_percent = percent
				doc.save()

	# covers: AC-18
	def test_the_maximum_holds_a_line_and_a_sale(self):
		frappe.db.set_single_value("Books Pos Settings", "max_discount_percent", 12.5)
		# 12.5% of 333.33 is 41.66625, which rounds to 41.67.
		for after_tax, amount in ((0, "41.67"), (1, "49.17")):
			for given, is_allowed in (
				({"percent": 12.5}, True),
				({"percent": 12.51}, False),
				({"amount": amount}, True),
				({"amount": Decimal(amount) + Decimal("0.01")}, False),
			):
				with self.subTest(after_tax=after_tax, given=given):
					values = {"tax": self.tax, "discount_after_tax": after_tax}
					sale = self.sale([(333.33, 1)], **values, **discount(**given))
					allowed = amount.replace(".", r"\.")
					message = rf"The sale discount is above the maximum of 12\.5%, which is .*{allowed}\."
					self.assert_saves(sale, is_allowed, message)
					line = self.sale([(333.33, 1)], **values)
					line.items[0].update(line_discount(**given))
					message = rf"The discount of {self.items[0]} is above the maximum of 12\.5%, which is .*{allowed}\."
					self.assert_saves(line, is_allowed, message)

	# covers: AC-17, AC-18
	def test_the_profile_in_use_decides_the_maximum_0_included(self):
		frappe.db.set_single_value("Books Pos Settings", "max_discount_percent", 5)
		profile = self.pos_profile()
		half = discount(percent=50)
		self.assert_saves(self.sale([(100, 1)], **half), False, "above the maximum of 5%")
		self.assert_saves(self.sale([(100, 1)], pos_profile=profile.name, **half), True)
		profile.db_set("max_discount_percent", 20)
		sale = self.sale([(100, 1)], pos_profile=profile.name, **half)
		self.assert_saves(sale, False, "above the maximum of 20%")

	# covers: AC-18
	def test_rules_and_returns_are_exempt_from_the_maximum(self):
		sale = self.sale([(100, 1)], **discount(percent=50)).insert()
		sale.submit()
		frappe.db.set_single_value("Books Pos Settings", "max_discount_percent", 5)
		map_return("Books Sales Invoice", sale.name).insert().submit()

		self.pricing_rule(discount_percentage=30)
		ruled = self.sale([(100, 1)]).insert()
		self.assertEqual(ruled.grand_total, 70)

	# covers: AC-26
	def test_the_maximum_amount_cannot_be_negative(self):
		for doc in (frappe.get_single("Books Pos Settings"), self.pos_profile()):
			doc.max_discount_amount = -1
			self.assertRaises(frappe.ValidationError, doc.save)
			for amount in (0, 5000):
				doc.reload()
				doc.max_discount_amount = amount
				doc.save()

	# covers: AC-27, AC-31
	def test_the_maximum_amount_holds_all_discounts_of_a_sale_together(self):
		self.limit(amount=50)
		for after_tax in (0, 1):
			values = {"tax": self.tax, "discount_after_tax": after_tax}
			# After tax, the first line's 10% comes off 354 and the sale's off 708.
			percent = Decimal(50) / (Decimal("7.08") if after_tax else 6)
			for lines, given, is_allowed in (
				([{"amount": 50}, {}], {}, True),
				([{"amount": "50.01"}, {}], {}, False),
				([{"amount": 20}, {"amount": 30}], {}, True),
				([{"amount": 20}, {"amount": "30.01"}], {}, False),
				([{}, {}], {"amount": 50}, True),
				([{}, {}], {"amount": "50.01"}, False),
				([{}, {}], {"percent": percent}, True),
				([{}, {}], {"percent": percent + Decimal("0.01")}, False),
			):
				with self.subTest(after_tax=after_tax, lines=lines, given=given):
					sale = self.sale([(300, 1), (300, 1)], **values, **(discount(**given) if given else {}))
					for row, line in zip(sale.items, lines, strict=True):
						row.update(line_discount(**line))
					self.assert_limit(
						sale, "" if is_allowed else r"come to .*50\.\d\d\. The maximum is .*50\.00\."
					)

	# covers: AC-3
	def test_a_line_amount_can_be_all_that_it_comes_off(self):
		# 18% tax makes the line 354, which is what a discount after tax comes off.
		for after_tax, whole in ((0, 300), (1, 354)):
			for amount, is_allowed in ((whole, True), (whole + 1, False)):
				with self.subTest(after_tax=after_tax, amount=amount):
					sale = self.sale([(300, 1)], tax=self.tax, discount_after_tax=after_tax)
					sale.items[0].update(line_discount(amount=amount))
					if is_allowed:
						sale.insert()
						self.assertEqual((sale.total_discount, sale.grand_total), (whole, 0))
					else:
						with self.assertRaisesRegex(frappe.ValidationError, "cannot exceed the row amount"):
							sale.insert()

	# covers: AC-28
	def test_the_limit_that_allows_less_is_named(self):
		for percent, amount, message in (
			(10, 50, r"above the maximum of 10%, which is .*30\.00\."),
			(10, 20, r"The discounts on this sale come to .*90\.00\. The maximum is .*20\.00\."),
			(10, 0, r"above the maximum of 10%, which is .*30\.00\."),
			(0, 50, r"The maximum is .*50\.00\."),
			(40, 50, r"The maximum is .*50\.00\."),
			(0, 0, ""),
		):
			self.limit(percent, amount)
			for as_line in (True, False):
				for given in ({"percent": 30}, {"amount": 90}):
					with self.subTest(percent=percent, amount=amount, as_line=as_line, given=given):
						sale = self.sale([(300, 1)], **({} if as_line else discount(**given)))
						if as_line:
							sale.items[0].update(line_discount(**given))
						self.assert_limit(sale, message)

	# covers: AC-28
	def test_what_the_other_lines_took_decides_which_limit_is_named(self):
		self.limit(10, 50)
		sale = self.sale([(300, 1), (300, 1)])
		sale.items[0].update(line_discount(percent=30))
		sale.items[1].update(line_discount(amount=25))
		# 25 is left of the amount, less than the 30 the percent allows.
		self.assert_limit(sale, r"come to .*115\.00\. The maximum is .*50\.00\.")
		sale.items[1].update(line_discount(amount=10))
		self.assert_limit(
			sale, rf"The discount of {self.items[0]} is above the maximum of 10%, which is .*30\.00\."
		)

	# covers: AC-26, AC-27
	def test_the_profile_in_use_decides_the_maximum_amount_0_included(self):
		self.limit(amount=5)
		profile = self.pos_profile()
		half = discount(percent=50)
		self.assert_limit(self.sale([(100, 1)], **half), r"The maximum is .*5\.00\.")
		self.assert_limit(self.sale([(100, 1)], pos_profile=profile.name, **half), "")
		profile.db_set("max_discount_amount", 20)
		self.assert_limit(
			self.sale([(100, 1)], pos_profile=profile.name, **half), r"The maximum is .*20\.00\."
		)

	# covers: AC-27
	def test_only_cashier_discounts_count(self):
		self.limit(amount=5)
		rule = self.pricing_rule(discount_percentage=30)
		ruled = self.sale([(100, 1), (100, 1)])
		ruled.items[1].update(line_discount(amount=5))
		self.assert_limit(ruled, "")
		self.assertEqual([as_money(row.cashier_discount) for row in ruled.items], [0, 5])
		self.assertEqual(ruled.cashier_discount_total, 5)

		# A rule that sets the rate leaves the discount the cashier's.
		rule.update({"price_discount_type": "rate", "discount_rate": 80}).save()
		rated = self.sale([(100, 1)])
		rated.items[0].update({"is_manual_rate": 0, **line_discount(amount=5)})
		self.assert_limit(rated, "")
		self.assertEqual((rated.items[0].rate, rated.items[0].cashier_discount), (80, 5))
		rated.items[0].item_discount_amount = 6
		rated.docstatus = 0
		self.assertRaisesRegex(frappe.ValidationError, "The maximum is", rated.save)

	# covers: AC-27, AC-31
	def test_a_lines_own_discount_leaves_out_its_share_of_the_sale_discount(self):
		self.limit(amount=20)
		sale = self.sale([(100, 1)], **discount(percent=10))
		self.assert_limit(sale, "")
		self.assertEqual((sale.items[0].cashier_discount, sale.cashier_discount_total), (0, 10))

	# covers: AC-27
	def test_a_return_and_an_online_order_are_exempt(self):
		sale = self.sale([(100, 1)], **discount(percent=50)).insert()
		sale.submit()
		self.limit(amount=5)
		credit_note = map_return("Books Sales Invoice", sale.name)
		self.assertEqual(
			(credit_note.has_cashier_discount_limit, credit_note.discount_limit_message), (0, "")
		)
		credit_note.insert().submit()

		online = self.sale([(100, 1)], **discount(percent=50))
		online.flags.from_online_order = True
		online.insert()
		self.assertEqual(online.total_discount, 50)

	# covers: AC-27
	def test_an_ordinary_invoice_of_a_user_held_to_the_limits_is_refused(self):
		self.limit(amount=5)
		invoice = self.sale([(100, 1)], is_pos=0)
		invoice.items[0].update(line_discount(amount=6))
		invoice.insert()
		self.assertEqual((invoice.has_cashier_discount_limit, invoice.discount_limit_message), (0, ""))
		with patch.object(type(invoice), "is_held_to_pos_limits", return_value=True):
			self.assertRaisesRegex(frappe.ValidationError, "The maximum is", invoice.save)
			invoice.reload()
			self.assertRaisesRegex(frappe.ValidationError, "The maximum is", invoice.submit)
			# Its own form shows no limits; only a save checks them.
			self.assertEqual(invoice.reload().discount_limit_message, "")

	# covers: AC-18, AC-27
	def test_only_a_user_who_can_change_the_limits_may_pass_them_outside_the_pos(self):
		frappe.db.set_single_value("Books Inventory Settings", "enable_point_of_sale", 1)
		frappe.db.set_single_value("Books Pos Settings", {"can_change_rate": 1, "can_edit_discount": 1})
		user = ensure_user("discount-user@example.com", "Books User")
		manager = ensure_user("discount-manager@example.com", "Books Manager")
		for limits, message in (
			({"percent": 5}, "above the maximum of 5%"),
			({"amount": 5}, "The maximum is"),
		):
			with self.subTest(limits=limits):
				self.limit(**limits)
				for discounted, refusal in ((6, message), (5, "")):
					invoice = self.sale([(100, 1)], is_pos=0)
					invoice.items[0].update(line_discount(percent=discounted))
					with self.set_user(user):
						self.assert_saves(invoice, not refusal, refusal)

				invoice = self.sale([(100, 1)], is_pos=0)
				invoice.items[0].update(line_discount(percent=6))
				with self.set_user(manager):
					self.assert_saves(invoice, True)

	# covers: AC-18, AC-27
	def test_a_row_that_claims_a_rule_or_to_be_free_is_still_held(self):
		"""A rule's discounts and free rows don't count, so a changed request must not pass as one."""
		rule = self.pricing_rule(is_enabled=0)
		self.limit(amount=20)
		for forged in ({"pricing_rule": rule.name}, {"is_free_item": 1}):
			with self.subTest(forged=forged):
				sale = self.sale([(100, 1), (100, 1)])
				sale.items[1].update({**forged, **line_discount(amount=50)})
				sale.preview(drop_sale_discount=True)
				if "is_free_item" in forged:
					# Only the server gives free rows, so this one goes.
					self.assertEqual((len(sale.items), sale.total_discount), (1, 0))
				else:
					self.assertIn("The maximum is", sale.discount_limit_message)
					self.assertRaisesRegex(frappe.ValidationError, "The maximum is", sale.insert)

	# covers: AC-17, AC-26
	def test_only_a_manager_can_change_the_limits(self):
		self.limit(5, 5)
		profile = self.pos_profile()
		for role in ("Books Cashier", "Books User"):
			with self.set_user(ensure_user(f"limits-{frappe.scrub(role)}@example.com", role)):
				for doc in (
					frappe.get_single("Books Pos Settings"),
					frappe.get_doc(profile.doctype, profile.name),
				):
					with self.subTest(role=role, doctype=doc.doctype):
						doc.update(
							{"max_discount_percent": 0, "max_discount_amount": 0, "can_edit_discount": 1}
						)
						self.assertRaises(frappe.PermissionError, doc.save)
		self.assertEqual(frappe.db.get_single_value("Books Pos Settings", "max_discount_amount"), 5)

	# covers: AC-29
	def test_the_maximum_amount_follows_the_exchange_rate(self):
		party = make_party(self.receivable.name, currency="JPY")
		self.limit(amount=100)
		for given, message in ((50, ""), (51, r"come to .*51.*The maximum is .*50")):
			sale = self.sale([(1000, 1)], party=party.name, exchange_rate=2, **discount(amount=given))
			self.assert_limit(sale, message)
			self.assertEqual((sale.cashier_discount_limit, sale.has_cashier_discount_limit), (50, 1))

		# 1 at a rate of 3 rounds to no yen at all, which is still a limit.
		self.limit(amount=1)
		sale = self.sale([(1000, 1)], party=party.name, exchange_rate=3, **discount(amount=1))
		self.assert_limit(sale, "The maximum is")
		self.assertEqual((sale.cashier_discount_limit, sale.has_cashier_discount_limit), (0, 1))

	# covers: AC-31, AC-32
	def test_a_held_sale_meets_a_lower_limit_and_a_submitted_one_does_not(self):
		held = self.sale([(100, 1)], **discount(percent=50)).insert()
		submitted = self.sale([(100, 1)], **discount(percent=50)).insert()
		submitted.submit()
		self.limit(amount=20)

		held = frappe.get_doc(held.doctype, held.name)
		self.assertRegex(held.discount_limit_message, r"come to .*50\.00\. The maximum is .*20\.00\.")
		self.assertEqual(held.as_dict()["discount_limit_message"], held.discount_limit_message)
		self.assertRaisesRegex(frappe.ValidationError, re.escape(held.discount_limit_message), held.submit)

		submitted = frappe.get_doc(submitted.doctype, submitted.name)
		self.assertEqual((submitted.discount_limit_message, submitted.has_cashier_discount_limit), ("", 0))
		cash = frappe.db.get_value("Books Payment Method", {"type": "Cash"})
		self.assertTrue(pay_pos_invoice(submitted.name, [{"payment_method": cash, "amount": 50}]))

	# covers: AC-31, AC-32
	def test_a_cashier_gets_the_limits_from_the_calls_the_pos_makes(self):
		frappe.db.set_single_value(
			"Books Pos Settings",
			{"default_account": self.receivable.name, "can_change_rate": 1, "can_edit_discount": 1},
		)
		set_request(method="POST", path="/api/v2/method/run_doc_method")
		self.limit(amount=20)
		with self.set_user(ensure_user("pos-only-cashier@example.com", "Books Cashier")):
			new = self.sale([(100, 1)], **discount(percent=30)).as_dict(convert_dates_to_str=True)
			run_doc_method("preview", {**new, "__islocal": 1}, {"drop_sale_discount": True})
			previewed = frappe.response.docs.pop().as_dict()

			held = self.sale([(100, 1)], **discount(percent=10)).insert()
			frappe.db.set_single_value("Books Pos Settings", "max_discount_amount", 5)
			opened = read_doc(held.doctype, held.name)

		for sent, total, limit in ((previewed, 30, 20), (opened, 10, 5)):
			self.assertEqual((sent["cashier_discount_total"], sent["cashier_discount_limit"]), (total, limit))
			self.assertEqual(sent["has_cashier_discount_limit"], 1)
			self.assertRegex(sent["discount_limit_message"], rf"come to .*{total}\.00\. .* {limit}\.00\.")

	# covers: AC-31
	def test_a_value_sent_for_the_limits_has_no_effect(self):
		self.limit(amount=20)
		forged = {
			"cashier_discount_total": 0,
			"cashier_discount_limit": 999,
			"has_cashier_discount_limit": 0,
			"discount_limit_message": "",
		}
		sale = self.sale([(100, 1)], **forged)
		sale.items[0].update({"cashier_discount": 0, **line_discount(amount=30)})
		sale.preview(drop_sale_discount=True)
		sent = sale.as_dict()
		self.assertEqual([as_money(sent[field]) for field in list(forged)[:3]], [30, 20, 1])
		self.assertIn("The maximum is", sent["discount_limit_message"])
		self.assertEqual(as_money(sent["items"][0]["cashier_discount"]), 30)

	# covers: AC-20
	def test_with_no_limit_set_the_fields_say_so(self):
		sale = self.sale([(100, 1)], **discount(percent=100))
		sale.preview(drop_sale_discount=True)
		self.assertEqual((sale.has_cashier_discount_limit, sale.discount_limit_message), (0, ""))
		empty = self.sale([])
		self.limit(10, 5)
		empty.preview(drop_sale_discount=True)
		self.assertEqual((empty.discount_limit_message, empty.cashier_discount_total), ("", 0))

	# covers: AC-21, AC-33
	def test_every_discount_text_is_in_swahili(self):
		app = Path(frappe.get_app_path("frappe_books"))
		with open(app / "locale" / "sw.po", "rb") as file:
			swahili = read_po(file, locale="sw")
		texts = set()
		for path in ("commerce/sale_discount.py", "commerce/discount_limits.py"):
			texts |= set(re.findall(r'_\(\s*"([^"]+)"', (app / path).read_text()))
		pos = app.parent / "frontend/src"
		for path in (
			"utils/posDiscounts.ts",
			"utils/posSaleDiscount.ts",
			*(
				f"components/POS/{name}.vue"
				for name in (
					"DiscountEditor",
					"LineDiscountButton",
					"LineDiscountEditor",
					"SaleDiscountButton",
					"SaleDiscountEditor",
				)
			),
		):
			texts |= {as_message(text) for text in re.findall(r"\bt`([^`]+)`", (pos / path).read_text())}
		texts |= {
			df.label
			for doctype in ("Books Pos Settings", "Books Pos Profile", "Books Sales Invoice")
			for df in frappe.get_meta(doctype).fields
			if re.match("max_discount|sale_discount", df.fieldname)
		}
		texts |= {
			df.description
			for df in frappe.get_meta("Books Pos Settings").fields
			if df.fieldname.startswith("max_discount")
		}
		self.assertGreater(len(texts), 30)
		# An error passed on as it is has no words of its own.
		for text in sorted(texts - {"{0}"}):
			with self.subTest(text=text):
				message = swahili.get(text)
				self.assertTrue(message and message.string and not message.fuzzy, "Not translated")
				self.assertEqual(
					sorted(re.findall(r"{\d}", message.string)), sorted(re.findall(r"{\d}", text))
				)

	def limit(self, percent=0, amount=0):
		frappe.db.set_single_value(
			"Books Pos Settings", {"max_discount_percent": percent, "max_discount_amount": amount}
		)

	def assert_limit(self, sale, message):
		"""A preview says what a save refuses with; an empty message means both pass (AC-31)."""
		sale.preview(drop_sale_discount=True)
		shown = sale.discount_limit_message
		if not message:
			self.assertEqual(shown, "")
			sale.insert()
			return
		self.assertRegex(shown, message)
		self.assertRaisesRegex(frappe.ValidationError, re.escape(shown), sale.insert)

	def assert_saves(self, sale, is_allowed, message=""):
		if is_allowed:
			sale.insert()
		else:
			self.assertRaisesRegex(frappe.ValidationError, message, sale.insert)

	def pos_profile(self):
		location = frappe.get_doc({"doctype": "Books Location", "name": unique_name("Discount Shop")})
		return frappe.get_doc(
			{
				"doctype": "Books Pos Profile",
				"name": unique_name("Discount Profile"),
				"inventory": location.insert().name,
				"can_change_rate": 1,
				"can_edit_discount": 1,
			}
		).insert()

	# covers: AC-20
	def test_a_quote_and_a_purchase_have_no_sale_discount(self):
		for doctype in ("Books Sales Quote", "Books Purchase Invoice"):
			self.assertFalse(frappe.get_meta(doctype).has_field("sale_discount_type"))

	def sale(self, rows, tax=None, **values):
		"""An unsaved POS sale with a row of its own item for each rate and quantity."""
		items = [
			{
				"item": self.items[index % len(self.items)],
				"account": self.income.name,
				"rate": rate,
				"quantity": quantity,
				"tax": tax,
				"is_manual_rate": 1,
			}
			for index, (rate, quantity) in enumerate(rows)
		]
		return frappe.get_doc(
			{
				"doctype": "Books Sales Invoice",
				"party": self.party.name,
				"account": self.receivable.name,
				"is_pos": 1,
				"items": items,
				**values,
			}
		)

	def pricing_rule(self, **values):
		frappe.db.set_single_value("Books Accounting Settings", "enable_pricing_rule", 1)
		return frappe.get_doc(
			{
				"doctype": "Books Pricing Rule",
				"title": unique_name("Promotion"),
				"applied_items": [{"item": self.items[0], "unit": "Unit"}],
				"discount_type": "Price Discount",
				"price_discount_type": "percentage",
				"discount_percentage": 5,
				"priority": "10",
				**values,
			}
		).insert()


def as_message(template):
	"""A TypeScript `t` text as its message, e.g. `${percent}% off` as {0}% off."""
	parts = re.split(r"\$\{[^}]*\}", template)
	return parts[0] + "".join(f"{{{index}}}{part}" for index, part in enumerate(parts[1:]))


def discount(percent=None, amount=None):
	if amount is not None:
		return {"sale_discount_type": "Amount", "sale_discount_amount": amount}
	return {"sale_discount_type": "Percent", "sale_discount_percent": percent}


def line_discount(percent=0, amount=None):
	return {
		"set_item_discount_amount": amount is not None,
		"item_discount_amount": amount or 0,
		"item_discount_percent": percent,
	}


def shares(invoice):
	return [Decimal(str(row.sale_discount_share or 0)) for row in invoice.items]


def as_money(value):
	return Decimal(str(value))
