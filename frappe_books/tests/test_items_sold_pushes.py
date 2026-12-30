"""One push for each item sold, at the POS or in a fulfilled online order (spec 0052)."""

import json
import random
from contextlib import contextmanager
from io import BytesIO
from unittest.mock import patch
from urllib.parse import quote

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime
from PIL import Image

from frappe_books import notifications
from frappe_books.accounting.money import as_decimal, sum_decimal
from frappe_books.accounting.returns import map_return
from frappe_books.frappe_books.doctype.books_pos_opening_shift.test_books_pos_opening_shift import (
	start_pos_shift,
)
from frappe_books.frappe_books.doctype.books_sales_invoice.books_sales_invoice import pay_pos_invoice
from frappe_books.notifications import fcm, item_pictures, items_sold, sending
from frappe_books.store import pictures
from frappe_books.tests.accounting import (
	enable_features,
	ensure_user,
	make_account,
	make_item,
	make_party,
	make_tax,
	unique_name,
)
from frappe_books.tests.subscription import login_sid
from frappe_books.tests.test_location_tracking import give_location, make_location
from frappe_books.tests.test_online_order_pushes import push_on as order_push_on
from frappe_books.tests.test_online_orders import OnlineOrderTestCase
from frappe_books.tests.test_push_notifications import (
	DEVICE,
	SETTINGS,
	add_device,
	committed_after,
	push_off,
	push_on,
	queued_pushes,
)
from frappe_books.tests.test_store_checkout import CLIENT, PRIVATE, make_request
from frappe_books.tests.test_store_checkout import MANAGER as SHOP_MANAGER

INVOICE = "Books Sales Invoice"
MANAGER = "sold-manager@books.test"
SELLER = "sold-seller@books.test"
CASHIER = "sold-cashier@books.test"
FAR_MANAGER = "sold-far@books.test"
JOB = "frappe_books.notifications.send_items_sold"
LOG = {"method": items_sold.LOG_TITLE}


class ItemsSoldTestCase(IntegrationTestCase):
	def setUp(self):
		for user in (MANAGER, SELLER):
			ensure_user(user, "Books Manager")
		ensure_user(CASHIER, "Books Cashier")
		frappe.db.delete(DEVICE)
		frappe.db.delete("Singles", {"doctype": SETTINGS})
		enable_features()
		frappe.db.set_single_value(
			"Books Accounting Settings",
			{
				"enable_pricing_rule": 0,
				"enable_partial_payment": 1,
				"discount_after_tax": 0,
				"enable_location_tracking": 0,
			},
		)
		start_pos_shift()
		self.device = add_device(MANAGER)
		add_device(SELLER)
		add_device(CASHIER)
		self.receivable = make_account("Sold Receivable", account_type="Receivable")
		self.income = make_account("Sold Income", root_type="Income", account_type="Income Account")
		self.expense = make_account("Sold Expense", root_type="Expense", account_type="Expense Account")
		frappe.db.set_single_value("Books Accounting Settings", "discount_account", self.expense.name)
		self.party = make_party(self.receivable.name)

	def items(self, count):
		return [make_item(self.income.name, self.expense.name).name for _ in range(count)]

	def sale(self, rows, paid=None, **values):
		"""A draft POS sale of `rows`, each an item, a rate, a quantity and any other values."""
		if paid is not None:
			values["payments"] = [{"payment_method": "Cash", "amount": paid}]
		values.setdefault("party", self.party.name)
		return frappe.get_doc(
			{
				"doctype": INVOICE,
				"account": self.receivable.name,
				"date": now_datetime(),
				"is_pos": 1,
				"items": [
					{
						"item": item,
						"account": self.income.name,
						"rate": rate,
						"quantity": quantity,
						**(more[0] if more else {}),
					}
					for item, rate, quantity, *more in rows
				],
				**values,
			}
		).insert()

	def submit(self, invoice, user=SELLER):
		"""Submit with push on; the messages one Manager's device gets, in order."""
		queue, enqueue = queued_pushes()
		with push_on(), enqueue, self.set_user(user):
			invoice.submit()
		return self.delivered(queue)

	def delivered(self, queue):
		messages = []
		for method, values in queue.calls:
			if method == JOB:
				self.assertEqual((values["queue"], values["timeout"]), ("short", 300))
				values = {key: value for key, value in values.items() if key not in ("queue", "timeout")}
				with push_on(), patch.object(items_sold, "send_job") as send:
					notifications.send_items_sold(**values)
				messages.extend(send.call_args[0][0])
			else:
				messages.extend(values["messages"])
		users = {frappe.db.get_value(DEVICE, message["device"], "user") for message in messages}
		self.assertLessEqual(users, {MANAGER, FAR_MANAGER})
		return [message for message in messages if message["device"] == self.device.name]

	def kinds(self, messages):
		"""`total`, `rest` or the item's name for each message, in order."""
		kinds = []
		for message in messages:
			if message["tag"].startswith("payment:"):
				kinds.append("total")
			else:
				_sold, _invoice, item = message["tag"].split(":", 2)
				kinds.append("rest" if item == "more" else item)
		return kinds

	def switches(self, items=1, payments=1):
		frappe.db.set_single_value(SETTINGS, {"items_sold": items, "payment_received": payments})


class IntegrationTestItemsSold(ItemsSoldTestCase):
	# covers: AC-1, AC-2, AC-3, AC-5, AC-9, AC-11
	def test_a_paid_sale_says_what_sold_and_for_how_much(self):
		first, second = self.items(2)
		invoice = self.sale([(first, 100, 2, {"item_discount_percent": 10}), (second, 50, 1)], paid=230)
		messages = self.submit(invoice)

		self.assertEqual(self.kinds(messages), ["total", second, first])
		total, cheap, dear = messages
		self.assertIn("230", total["body"])
		self.assertNotIn("More items", total["body"])
		unit = frappe.db.get_value("Books Item", first, "unit") or ""
		self.assertEqual(dear["title"], f"Sold: {' '.join(part for part in ('2', unit, first) if part)}")
		self.assertRegex(dear["body"], r"Paid \S+ 180, discount \S+ 20$")
		self.assertRegex(cheap["body"], r"Paid \S+ 50$")
		self.assertEqual(dear["link"], f"/books/edit/SalesInvoice/{invoice.name}")
		self.assertEqual(dear["tag"], f"sold:{invoice.name}:{first}")
		self.assertNotIn("image", dear)
		self.assertNotIn(self.party.name, json.dumps([cheap, dear]))

	# covers: AC-5, AC-8, AC-10 (a payment push only as before)
	def test_which_pushes_go_out(self):
		names = sorted(self.items(7))
		# The dearest first in `top`, so the pushes come in the opposite order.
		rows = [(name, 100 - index * 10, 1) for index, name in enumerate(names)]
		top = names[:5][::-1]
		one, three, seven = rows[:1], rows[:3], rows
		cases = [
			# rows, money, on and on, payments off, items off
			(one, 100, [names[0]], [names[0]], ["total"]),
			(one, 40, ["total", names[0]], [names[0]], ["total"]),
			(three, 270, ["total", *names[:3][::-1]], names[:3][::-1], ["total"]),
			(seven, 490, ["total", *top], ["rest", *top], ["total"]),
			(three, None, names[:3][::-1], names[:3][::-1], []),
			(seven, None, ["rest", *top], ["rest", *top], []),
		]
		for sold, paid, *expected in cases:
			for (items, payments), kinds in zip(((1, 1), (1, 0), (0, 1)), expected, strict=True):
				with self.subTest(items=len(sold), paid=paid, switches=(items, payments)):
					self.switches(items, payments)
					self.assertEqual(self.kinds(self.submit(self.sale(sold, paid=paid))), kinds)
		self.switches(0, 0)
		self.assertEqual(self.submit(self.sale(three, paid=270)), [])

	# covers: AC-5
	def test_the_total_or_the_rest_push_counts_the_other_items(self):
		names = self.items(7)
		rows = [(name, 10, 1) for name in names]
		total = self.submit(self.sale(rows, paid=70))[0]
		self.assertRegex(total["body"], r" paid \S+ 70\.?0*\. More items sold: 2$")
		self.switches(1, 0)
		for paid, end in ((70, r"\S+ 70"), (20, r"\S+ 70, partly paid"), (None, r"\S+ 70, not paid yet")):
			rest = self.submit(self.sale(rows, paid=paid))[0]
			self.assertEqual(rest["title"], "More items sold: 2")
			self.assertRegex(rest["body"], rf"^Sale total: {end}$")
			self.assertNotIn(self.party.name, json.dumps(rest))

	# covers: AC-1, AC-3
	def test_an_item_on_many_rows_is_one_item(self):
		name, given = self.items(2)
		invoice = self.sale([(name, 100, 1), (name, 100, 2, {"item_discount_percent": 50})], paid=200)
		(message,) = self.submit(invoice)
		self.assertRegex(message["title"], r"^Sold: 3 ")
		self.assertRegex(message["body"], r"Paid \S+ 200, discount \S+ 100$")

		# One free of the same item, and one of another.
		frappe.db.set_single_value("Books Accounting Settings", "enable_pricing_rule", 1)
		for free, kinds in ((name, [name]), (given, ["total", given, name])):
			rule = frappe.get_doc(
				{
					"doctype": "Books Pricing Rule",
					"title": unique_name("Sold Promotion"),
					"applied_items": [{"item": name, "unit": "Unit"}],
					"discount_type": "Product Discount",
					"free_item": free,
					"free_item_quantity": 1,
					"free_item_unit": "Unit",
					"priority": "10",
				}
			).insert()
			messages = self.submit(self.sale([(name, 100, 2)], paid=200))
			rule.db_set("is_enabled", 0)
			self.assertEqual(self.kinds(messages), kinds)
			self.assertRegex(messages[-1]["title"], r"^Sold: 3 " if free == name else r"^Sold: 2 ")
			self.assertRegex(messages[-1]["body"], r"Paid \S+ 200$")
		self.assertRegex(messages[1]["title"], r"^Sold: 1 ")
		self.assertRegex(messages[1]["body"], r"(^|\. )Free$")

	# covers: AC-3
	def test_the_item_amounts_add_up_to_the_sale(self):
		payable = make_account("Sold VAT", root_type="Liability", account_type="Tax")
		tax = make_tax(payable.name, 18).name
		first, second = self.items(2)
		sale_discount = {"sale_discount_type": "Percent", "sale_discount_percent": 7}
		for after_tax in (0, 1):
			for line, whole in ((10, {}), (0, sale_discount)):
				with self.subTest(after_tax=after_tax, line=line):
					frappe.db.set_single_value("Books Accounting Settings", "discount_after_tax", after_tax)
					invoice = self.sale(
						[
							(first, 1000, 2, {"tax": tax, "item_discount_percent": line}),
							(second, 333, 1, {"tax": tax}),
						],
						discount_after_tax=after_tax,
						**whole,
					)
					self.assertEqual(invoice.discount_after_tax, after_tax)
					items = items_sold._sold_items(invoice)
					self.assertEqual(
						sum_decimal(item.amount for item in items), as_decimal(invoice.grand_total)
					)
					discount = sum_decimal(item.discount for item in items)
					self.assertGreater(discount, 0)
					self.assertEqual(discount, as_decimal(invoice.total_discount))

	# covers: AC-3, AC-5
	def test_one_item_in_another_currency_is_one_push(self):
		party = make_party(self.receivable.name, currency="JPY")
		(name,) = self.items(1)
		invoice = self.sale([(name, 1000, 1)], paid=2000, party=party.name, exchange_rate=2)
		self.assertEqual(invoice.currency, "JPY")
		messages = self.submit(invoice)
		self.assertEqual(self.kinds(messages), [name])
		self.assertRegex(messages[0]["body"], r"Paid \S+ 1,000$")

	# covers: AC-3, AC-5
	def test_points_and_a_full_discount(self):
		program = frappe.get_doc(
			{
				"doctype": "Books Loyalty Program",
				"name": unique_name("Sold Points"),
				"from_date": "2020-01-01",
				"to_date": "2099-01-01",
				"is_enabled": 1,
				"conversion_factor": 1,
				"expense_account": self.expense.name,
				"collection_rules": [{"tier_name": "Any", "collection_factor": 1, "minimum_total_spent": 0}],
			}
		).insert()
		self.party.db_set("loyalty_program", program.name)
		(name,) = self.items(1)
		points = {"loyalty_program": program.name, "redeem_loyalty_points": 1}
		self.sale([(name, 1000, 1)], paid=1000).submit()  # Earns the points.
		partly = self.submit(self.sale([(name, 100, 1)], paid=60, loyalty_points=40, **points))
		wholly = self.submit(self.sale([(name, 100, 1)], loyalty_points=100, **points))
		owed = self.submit(self.sale([(name, 100, 1)], paid=20, loyalty_points=40, **points))
		self.assertEqual(self.kinds(partly), ["total", name])
		self.assertRegex(partly[1]["body"], r"\S+ 100, points used$")
		self.assertEqual(self.kinds(wholly), [name])
		self.assertRegex(wholly[0]["body"], r"\S+ 100, points used$")
		self.assertRegex(owed[1]["body"], r"\S+ 100, partly paid$")

		self.party.db_set("loyalty_program", None)
		free = self.submit(self.sale([(name, 50, 1, {"item_discount_percent": 100})]))
		self.assertEqual(self.kinds(free), [name])
		self.assertRegex(free[0]["body"], r"Paid \S+ 0, discount \S+ 50$")

	# covers: AC-4
	def test_what_is_left_counts_every_location(self):
		(name,) = self.items(1)
		frappe.db.set_value("Books Item", name, {"track_item": 1, "unit": "Kg"})
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 1)
		invoice = self.sale([(name, 100, 1)], paid=100)
		item = items_sold.SoldItem(name, as_decimal("1.5"), as_decimal(100), as_decimal(0), False)

		def body(quantities):
			frappe.db.delete(items_sold.LEDGER, {"item": name})
			for quantity in quantities:
				frappe.get_doc(
					{
						"doctype": items_sold.LEDGER,
						"name": frappe.generate_hash(),
						"item": name,
						"quantity": quantity,
						"location": unique_name("Place"),
					}
				).db_insert()
			items_sold._add_details([item])
			return items_sold._item_message(invoice, item, "paid", "")("en")

		message = body([7, 5.5, -2])
		self.assertEqual(message["title"], f"Sold: 1.5 Kg {name}")
		self.assertRegex(message["body"], r"^10\.5 Kg left\. Paid ")
		self.assertRegex(body([])["body"], r"^0 Kg left\. Paid ")
		self.assertRegex(body([-3])["body"], r"^-3 Kg left\. Paid ")
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 0)
		item.left = None
		self.assertRegex(body([4])["body"], r"^Paid ")

	# covers: AC-10
	def test_refunds_amendments_and_later_payments_name_no_items(self):
		(name,) = self.items(1)
		sold = self.sale([(name, 100, 1)], paid=100)
		self.submit(sold)
		refund = map_return(INVOICE, sold.name)
		refund.set("payments", [{"payment_method": "Cash", "amount": 40}])
		refund.insert()
		self.assertEqual(self.submit(refund), [])
		queue, enqueue = queued_pushes()
		with push_on(), enqueue:
			pay_pos_invoice(refund.name, [{"payment_method": "Cash", "amount": 60}])
		self.assertEqual(queue.calls, [])

		later = self.sale([(name, 100, 1)])
		self.submit(later)
		queue, enqueue = queued_pushes()
		with push_on(), enqueue, self.set_user(SELLER):
			pay_pos_invoice(later.name, [{"payment_method": "Cash", "amount": 100}])
		self.assertEqual(self.kinds(self.delivered(queue)), ["total"])

		cancelled = self.sale([(name, 100, 1)])
		self.submit(cancelled)
		queue, enqueue = queued_pushes()
		with push_on(), enqueue:
			cancelled.cancel()
		self.assertEqual(queue.calls, [])
		amended = frappe.copy_doc(cancelled)
		amended.update({"amended_from": cancelled.name, "docstatus": 0})
		amended.set("payments", [{"payment_method": "Cash", "amount": 100}])
		amended.insert()
		self.assertEqual(self.submit(amended), [])

	# covers: AC-13
	def test_a_manager_of_another_location_hears_nothing_of_the_sale(self):
		# The limits count only while location tracking is on.
		frappe.db.set_single_value("Books Accounting Settings", "enable_location_tracking", 1)
		ensure_user(FAR_MANAGER, "Books Manager")
		far = add_device(FAR_MANAGER)
		here, there = make_location("Sold here"), make_location("Sold there")
		give_location(FAR_MANAGER, there)
		# A POS sale is made where the POS ships from.
		frappe.db.set_single_value("Books Pos Settings", "inventory", here)
		names = self.items(6)
		rows = [(name, 10, 1) for name in names]
		for payments in (1, 0):
			self.switches(1, payments)
			invoice = self.sale(rows, paid=60)
			self.assertEqual(invoice.location, here)
			queue, enqueue = queued_pushes()
			with push_on(), enqueue, self.set_user(SELLER):
				invoice.submit()
			self.assertNotIn(far.name, json.dumps(queue.calls, default=str))
			with push_on(), patch.object(items_sold, "send_job") as send:
				notifications.send_items_sold(invoice.name, SELLER, "paid", True)
			devices = {message["device"] for message in send.call_args[0][0]}
			self.assertEqual(devices, {self.device.name})

	# covers: AC-11
	def test_no_failure_reaches_the_sale_or_names_the_customer(self):
		(name,) = self.items(1)

		def fail(*_args, **_values):
			raise RuntimeError(self.party.name)

		@contextmanager
		def one_log():
			frappe.db.delete("Error Log")
			yield
			found = frappe.get_all("Error Log", filters=LOG, fields=["*"])
			self.assertEqual(len(found), 1)
			self.assertNotIn(self.party.name, json.dumps(found, default=str))

		# The item part fails in the submit: the total goes out as before.
		with one_log(), patch.object(items_sold, "_sold_items", side_effect=fail):
			invoice = self.sale([(name, 100, 1)], paid=100)
			self.assertEqual(self.kinds(self.submit(invoice)), ["total"])
		self.assertEqual(invoice.reload().docstatus, 1)

		# The queue is down.
		self.switches(1, 0)
		with one_log(), push_on():
			with committed_after(fail):
				invoice = self.sale([(name, 100, 1)], paid=100)
				invoice.submit()
		self.assertEqual(invoice.reload().docstatus, 1)

		# The job fails.
		with one_log(), push_on(), patch.object(items_sold, "_add_details", side_effect=fail):
			notifications.send_items_sold(invoice.name, SELLER, "paid", False)

		# The sale is gone by the time the job runs.
		frappe.db.set_value(INVOICE, invoice.name, "docstatus", 2)
		with push_on(), patch.object(items_sold, "send_job") as send:
			notifications.send_items_sold(invoice.name, SELLER, "paid", True)
		self.assertEqual(send.call_args[0][0], [])

	# covers: AC-11
	def test_a_rolled_back_sale_sends_nothing(self):
		(name,) = self.items(1)
		queue, enqueue = queued_pushes()
		with push_on(), enqueue:
			self.sale([(name, 100, 1)], paid=100).submit()
			self.assertEqual(queue.calls, [])
			frappe.db.after_commit.reset()  # What a rollback does.
		self.assertEqual(queue.calls, [])
		with push_off(), patch.object(items_sold, "queue_after_commit") as queue:
			self.sale([(name, 100, 1)], paid=100).submit()
		self.assertFalse(queue.called)

	# covers: AC-8
	def test_the_patch_turns_the_switch_on_and_keeps_a_choice(self):
		from frappe_books.patches import add_items_sold_push

		add_items_sold_push.execute()
		self.assertEqual(frappe.db.get_singles_dict(SETTINGS).items_sold, "1")
		self.switches(0, 1)
		add_items_sold_push.execute()
		self.assertEqual(frappe.db.get_singles_dict(SETTINGS).items_sold, "0")

	# covers: AC-9, AC-12
	def test_a_push_is_in_the_readers_language_and_a_long_name_is_cut(self):
		frappe.db.set_value("User", MANAGER, "language", "sw")
		self.addCleanup(frappe.db.set_value, "User", MANAGER, "language", None)
		(name,) = self.items(1)
		(message,) = self.submit(self.sale([(name, 100, 1)], paid=100))
		self.assertRegex(message["title"], r"^Imeuzwa: 1 ")
		self.assertRegex(message["body"], r"Imelipwa \S+ 100$")
		long = items_sold.SoldItem("x" * 100, as_decimal(1), as_decimal(1), as_decimal(0), False)
		message = items_sold._item_message(self.sale([(name, 1, 1)]), long, "paid", "")("en")
		self.assertEqual(message["title"], f"Sold: 1 {'x' * 60}")
		self.assertTrue(message["tag"].endswith("x" * 100))


class IntegrationTestOnlineOrderItems(OnlineOrderTestCase):
	def setUp(self):
		super().setUp()
		kept = frappe.get_all(DEVICE, pluck="name")
		self.addCleanup(self.commit)
		self.addCleanup(lambda: frappe.db.delete(DEVICE, {"name": ["not in", [*kept, ""]]}))
		self.device = add_device(SHOP_MANAGER).name
		self.item("Hammer", stock=9, rate=1000)
		self.commit()

	def fulfil(self, order, **values):
		"""Fulfil with push on; what the item job then sends to the Manager."""
		jobs = []

		def enqueue(method, **kwargs):
			if method == JOB:
				jobs.append(kwargs)

		with order_push_on(), patch.object(sending.frappe, "enqueue", enqueue):
			self.act("fulfil", order.name, **values)
		((kwargs),) = jobs
		frappe.db.rollback()
		with order_push_on(), patch.object(items_sold, "send_job") as send:
			notifications.send_items_sold(
				**{key: value for key, value in kwargs.items() if key not in ("queue", "timeout")}
			)
		return [message for message in send.call_args[0][0] if message["device"] == self.device]

	# covers: AC-1, AC-2, AC-9, AC-11
	def test_a_fulfilled_order_names_its_items_and_never_the_fee_or_the_buyer(self):
		from frappe_books.tests.test_store_cart import DELIVERY

		(message,) = self.fulfil(self.paid_order(("Hammer", 1)), money="paid")
		self.assertRegex(message["body"], r"^8 .*left\. Paid \S+ 1,000$")

		self.two_points()
		self.move_stock("Hammer", 9)
		order = self.order(self.place(("Hammer", 2), fulfil=DELIVERY))
		self.assertGreater(order.delivery_fee, 0)
		(message,) = self.fulfil(order, money="not_yet")
		self.assertRegex(message["title"], r"^Sold: 2 .*Hammer$")
		self.assertRegex(message["body"], r"^15 .*left\. \S+ 2,000, not paid yet$")
		self.assertEqual(message["link"], f"/books/edit/OnlineOrder/{order.name}")
		for private in PRIVATE:
			self.assertNotIn(private, json.dumps(message))

	# covers: AC-6, AC-7
	def test_the_address_in_the_push_answers_the_signed_in_manager_only(self):
		saved = frappe.get_doc(
			{"doctype": "File", "file_name": "hammer.jpg", "content": photo((300, 200)), "is_private": 1}
		).insert()
		self.addCleanup(self.commit)
		self.addCleanup(frappe.delete_doc, "File", saved.name, force=True)
		frappe.db.set_value("Books Item", "Hammer", "image", saved.file_url)
		(message,) = self.fulfil(self.paid_order(("Hammer", 1)), money="paid")

		def get(size, sid="Guest"):
			return make_request(
				target=CLIENT.get,
				args=(f"{message['image']}&size={size}",),
				kwargs={
					"headers": {"X-Frappe-Site-Name": frappe.local.site, "Cookie": f"sid={sid}"},
				},
			)

		sid = login_sid(SHOP_MANAGER)
		self.commit()
		for size, shape in (("small", (192, 192)), ("wide", (1024, 512))):
			answer = get(size, sid)
			self.assertEqual((answer.status_code, answer.content_type), (200, "image/webp"))
			self.assertEqual(Image.open(BytesIO(answer.get_data())).size, shape)
		self.assertEqual(get("huge", sid).status_code, 404)
		self.assertEqual(get("small").status_code, 403)

	# covers: AC-11
	def test_a_failing_push_never_undoes_the_order(self):
		order = self.paid_order(("Hammer", 1))
		with order_push_on(), patch.object(items_sold, "_queue_job", side_effect=RuntimeError(PRIVATE[0])):
			self.act("fulfil", order.name, money="paid")
		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value(order.doctype, order.name, "status"), "Fulfilled")
		for private in PRIVATE:
			self.assertNotIn(private, self.logged())


def photo(size=(1600, 1200), kind="JPEG", **save):
	output = BytesIO()
	Image.effect_noise(size, 90).convert("RGB").save(output, kind, **save)
	return output.getvalue()


class IntegrationTestItemPicture(IntegrationTestCase):
	def setUp(self):
		ensure_user(MANAGER, "Books Manager")
		income = make_account("Pic Income", root_type="Income", account_type="Income Account")
		expense = make_account("Pic Expense", root_type="Expense", account_type="Expense Account")
		self.item = make_item(income.name, expense.name).name

	def give(self, content, name="photo.jpg"):
		saved = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{random.randrange(10**9)}-{name}",
				"content": content,
				"is_private": 1,
			}
		).insert()
		frappe.db.set_value("Books Item", self.item, "image", saved.file_url)
		return saved.file_url

	def get(self, size="small", user=MANAGER, item=None):
		with self.set_user(user):
			return item_pictures.item_picture(item or self.item, size)

	# covers: AC-6, AC-7
	def test_the_two_copies_are_small_whole_and_clean(self):
		exif = Image.Exif()
		exif[0x010E] = "home at 6.82 south"
		self.give(photo(exif=exif, comment=b"home at 6.82 south"))
		for size, shape, limit in (("small", (192, 192), 10), ("wide", (1024, 512), 60)):
			answer = self.get(size)
			data = answer.get_data()
			self.assertLessEqual(len(data), limit * 1024)
			self.assertNotIn(b"6.82", data)
			picture = Image.open(BytesIO(data))
			self.assertEqual((picture.format, picture.size), ("WEBP", shape))
			self.assertEqual(answer.headers["Cache-Control"], "no-store")
			self.assertEqual(answer.headers["X-Content-Type-Options"], "nosniff")
			self.assertEqual(answer.content_type, "image/webp")

	# covers: AC-6
	def test_the_wide_copy_shows_the_whole_photo_on_white(self):
		tall = Image.new("RGBA", (400, 800), (255, 0, 0, 255))
		output = BytesIO()
		tall.save(output, "PNG")
		_small, (wide, *_size) = pictures.make_copies(
			output.getvalue(), pictures.PUSH_SMALL, pictures.PUSH_WIDE
		)
		picture = Image.open(BytesIO(wide)).convert("RGB")

		def near(pixel, colour):
			return all(abs(a - b) < 12 for a, b in zip(pixel, colour, strict=True))

		self.assertTrue(near(picture.getpixel((100, 256)), (255, 255, 255)))
		for point in ((512, 6), (512, 505), (390, 256), (634, 256)):
			self.assertTrue(near(picture.getpixel(point), (255, 0, 0)), point)

	# covers: AC-7
	def test_only_a_reader_of_the_item_gets_it(self):
		self.give(photo())
		self.get()  # Cached now, and still refused below.
		nobody = ensure_user("pic-nobody@books.test")
		for user in ("Guest", nobody):
			with self.assertRaises(frappe.PermissionError):
				self.get(user=user)
		with patch.object(item_pictures.frappe, "has_permission", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				self.get()
		with self.assertRaises(frappe.DoesNotExistError):
			self.get(size="huge")
		with self.assertRaises(frappe.DoesNotExistError):
			self.get(item="No such item")

	# covers: AC-6, AC-7
	def test_what_can_not_be_a_picture_gives_none(self):
		svg = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
		for content, name in ((svg, "a.svg"), (photo()[:3000], "cut.jpg"), (b"text", "a.txt")):
			url = self.give(content, name)
			self.assertIsNone(item_pictures.picture_address(self.item, url), name)
			with self.assertRaises(frappe.DoesNotExistError):
				self.get()
		outside = "https://evil.test/files/a.jpg"
		frappe.get_doc({"doctype": "File", "file_url": outside, "file_name": "a.jpg"}).db_insert()
		frappe.db.set_value("Books Item", self.item, "image", outside)
		with patch.object(item_pictures.frappe, "get_doc") as opened:
			self.assertIsNone(item_pictures.picture_address(self.item, outside))
		self.assertFalse(opened.called)
		self.assertIsNone(item_pictures.picture_address(self.item, None))

	# covers: AC-6, AC-7
	def test_a_new_picture_is_never_served_from_the_old_copy(self):
		self.give(photo())
		first = self.get().get_data()
		with patch.object(item_pictures, "_make") as make:
			self.assertEqual(self.get().get_data(), first)
		self.assertFalse(make.called)
		self.give(photo())
		self.assertNotEqual(self.get().get_data(), first)

	# covers: AC-2, AC-6
	def test_the_push_carries_the_address_and_only_when_there_is_one(self):
		url = self.give(photo())
		name = "Nyundo & msumari 50%"
		self.assertEqual(
			item_pictures.picture_address(name, url),
			f"/api/method/frappe_books.notifications.item_picture?item={quote(name, safe='')}",
		)
		with (
			push_on(),
			patch.object(fcm, "access_token", return_value="ya29.test"),
			patch.object(fcm.requests, "post") as post,
		):
			post.return_value.status_code = 200
			fcm.send("token", "t", "b", "/books/", "tag", "/picture")
			self.assertEqual(post.call_args.kwargs["json"]["message"]["data"]["image"], "/picture")
			fcm.send("token", "t", "b", "/books/", "tag")
			self.assertNotIn("image", post.call_args.kwargs["json"]["message"]["data"])
