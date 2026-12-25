"""Working online orders in Books: fulfil, payment marks, holds, cancel, expiry, rights and history (spec 0045).

Each action goes through a real request, since it starts its own transaction. A request commits by itself, so what
it leaves behind is found again and deleted after each test.
"""

import json
from datetime import timedelta
from threading import Thread
from unittest.mock import patch
from urllib.parse import unquote

import frappe
from frappe import _
from frappe.desk.form import linked_with
from frappe.utils import add_days, get_datetime, getdate, now_datetime, nowdate

from frappe_books.accounting.invoice import get_payments_to_cancel
from frappe_books.accounting.money import as_decimal, company_currency
from frappe_books.accounting.returns import map_return
from frappe_books.linked_entries import get_linked_entries
from frappe_books.store import fulfilment
from frappe_books.store.catalogue import available_quantities
from frappe_books.store.locks import lock_shop
from frappe_books.tests.accounting import (
	ensure_user,
	foreign_currency,
	ledger_entries,
	make_account,
	make_invoice,
	make_party,
	unique_name,
)
from frappe_books.tests.store_site import CLIENT, SETTINGS, fetch
from frappe_books.tests.subscription import (
	SubscriptionTestMixin,
	exc_type,
	lock_site,
	login_sid,
	managed_site,
	unlock_site,
)
from frappe_books.tests.test_location_tracking import give_location, make_location
from frappe_books.tests.test_store_cart import ACCOUNTING, DELIVERY
from frappe_books.tests.test_store_checkout import (
	BOOKS_USER,
	CASHIER,
	MANAGER,
	NAME,
	ORDER,
	PRIVATE,
	StoreCheckoutTestCase,
)

METHOD = "/api/method/frappe_books.store.fulfilment."
INVOICE = "Books Sales Invoice"
SHIPMENT = "Books Shipment"
PAYMENT = "Books Payment"
METHOD_DOCTYPE = "Books Payment Method"
LEDGER = "Books Stock Ledger Entry"
CHANGED = "This order was just {0}. Check it again."
EXPIRED = "This order expired. Check it again."
INVENTORY = "Books Inventory Settings"
# What a posted sale leaves, with their child tables.
POSTED = (
	INVOICE,
	"Books Sales Invoice Item",
	SHIPMENT,
	"Books Shipment Item",
	PAYMENT,
	"Books Payment For",
	"Books Tax Summary",
	"Books Ledger Entry",
	LEDGER,
	"Books Loyalty Point Entry",
	"Books Pricing Rule",
	"Books Pricing Rule Item",
	"Books Price List",
	"Books Price List Item",
	"User Permission",
	"Books Location",
	"Comment",
)


class OnlineOrderTestCase(StoreCheckoutTestCase):
	"""A store whose orders can be posted, and a Books User who works them."""

	def setUp(self):
		super().setUp()
		found = {doctype: set(frappe.get_all(doctype, pluck="name")) for doctype in POSTED}
		self.addCleanup(self.remove_posted, found)
		for user, role in (
			(MANAGER, "Books Manager"),
			(BOOKS_USER, "Books User"),
			(CASHIER, "Books Cashier"),
		):
			ensure_user(user, role)
		self.receivable = self.keep(make_account("Order Receivable", account_type="Receivable"))
		self.cash = self.keep(make_account("Order Cash", account_type="Cash"))
		self.bank = self.keep(make_account("Order Bank", account_type="Bank"))
		self.change_single(
			INVENTORY,
			stock_in_hand=self.keep(make_account("Order Stock", account_type="Stock")),
			cost_of_goods_sold=self.keep(
				make_account("Order COGS", root_type="Expense", account_type="Cost of Goods Sold")
			),
		)
		self.change_single("Books Defaults", sales_payment_account=None, shipment_location=None)
		self.bank_method = self.keep(
			frappe.get_doc(
				{
					"doctype": METHOD_DOCTYPE,
					"name": unique_name("M-Pesa"),
					"type": "Bank",
					"account": self.bank,
				}
			).insert()
		)
		self.commit()
		self.sid = login_sid(BOOKS_USER)

	def remove_posted(self, found):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		for doctype, before in found.items():
			new = [name for name in frappe.get_all(doctype, pluck="name") if name not in before]
			if new:
				frappe.db.delete(doctype, {"name": ["in", new]})
				frappe.db.delete("Version", {"ref_doctype": doctype, "docname": ["in", new]})
		frappe.cache.delete_keys("user_permissions")
		self.commit()

	def change_single(self, doctype, **values):
		before = {field: frappe.db.get_single_value(doctype, field) for field in values}
		self.addCleanup(self.commit)
		self.addCleanup(frappe.db.set_single_value, doctype, before)
		frappe.db.set_single_value(doctype, values)

	def move_stock(self, item, quantity):
		super().move_stock(item, quantity)
		# What a real receipt would have left for the cost and the balance of the next sale.
		entry = frappe.db.get_value(LEDGER, {"item": item, "location": self.shelf}, order_by="creation desc")
		frappe.db.set_value(
			LEDGER, entry, {"stock_queue": json.dumps([[quantity, 1]]), "balance_quantity": quantity}
		)
		self.commit()

	def act(self, action, name=None, status=200, sid=None, **values):
		"""What `action` answers, or the message it refuses with."""
		self.commit()
		if name:
			values["name"] = name
		response = self.post_to(METHOD + action, values, {"Cookie": f"sid={sid or self.sid}"})
		self.assertEqual(response.status_code, status, response.get_data(as_text=True)[-1500:])
		frappe.db.rollback()
		if status == 200:
			return response.json["message"]
		messages = [json.loads(m)["message"] for m in json.loads(response.json.get("_server_messages", "[]"))]
		return messages[-1] if messages else response.json

	def speak(self, language):
		"""The Books User works in `language` from now on."""
		self.addCleanup(self.commit)
		self.addCleanup(frappe.clear_cache, user=BOOKS_USER)
		self.addCleanup(frappe.db.set_value, "User", BOOKS_USER, "language", None)
		frappe.db.set_value("User", BOOKS_USER, "language", language)
		frappe.clear_cache(user=BOOKS_USER)

	def refused(self, action, name, message, **values):
		before = self.traces()
		self.assertEqual(self.act(action, name, status=417, **values), message)
		self.assertEqual(self.traces(), before)

	def traces(self):
		"""Everything a failed action must leave as it was."""
		orders = frappe.get_all(
			ORDER, fields=["name", "status", "is_paid", "hold_until", "modified", "location"], order_by="name"
		)
		return orders, {doctype: frappe.db.count(doctype) for doctype in POSTED}

	def pay(self, **values):
		return {"payment_method": self.bank_method, "paid_on": nowdate(), "reference": "QX12", **values}

	def paid_order(self, *lines, **values):
		order = self.order(self.place(*lines, **values))
		self.act("mark_paid", order.name, **self.pay())
		return order.reload()

	def invoice_of(self, order):
		return frappe.get_doc(INVOICE, {"online_order": order.name})

	def shipment_of(self, invoice):
		return frappe.get_doc(SHIPMENT, {"back_reference": invoice.name})

	def end_hold(self, order):
		order.db_set("hold_until", now_datetime() - timedelta(minutes=1), update_modified=False)
		self.commit()

	def at_once(self, *actions):
		"""Send each `(action, data)` from its own thread; the answers as (status, text), in the same order."""
		self.commit()
		answers = [None] * len(actions)
		site = frappe.local.site

		def send(index, action, data):
			response = CLIENT.post(
				METHOD + action,
				data=json.dumps(data),
				content_type="application/json",
				headers={"X-Frappe-Site-Name": site, "Cookie": f"sid={self.sid}"},
			)
			answers[index] = (response.status_code, response.get_data(as_text=True))
			response.close()

		with patch("frappe.app.get_site_name", return_value=site):
			threads = [Thread(target=send, args=(index, *each)) for index, each in enumerate(actions)]
			for thread in threads:
				thread.start()
			for thread in threads:
				thread.join()
		frappe.db.rollback()
		return answers


class IntegrationTestFulfil(OnlineOrderTestCase):
	# covers: AC-2, AC-5, AC-9, AC-10, AC-12, AC-25
	def test_a_prepaid_pickup_order_becomes_a_posted_sale(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=5, rate=1000, tax=self.tax(18))
		plain = self.item("Nails", stock=9, rate=500)
		order = self.order(self.place(("Hammer", 2), ("Nails", 3), fulfil=alpha))
		self.assertFalse(order.cancel_reason)
		order.db_set("date", add_days(now_datetime(), -2), update_modified=False)
		yesterday = add_days(nowdate(), -1)

		answer = self.act("order_details", order.name)
		self.assertEqual(
			answer["actions"], ["mark_paid", "fulfil", "keep_longer", "change_customer", "cancel"]
		)
		self.assertEqual((answer["locations"], answer["shortages"], answer["history"]), ([], [], []))
		answer = self.act("mark_paid", order.name, **self.pay(paid_on=yesterday))
		self.assertEqual(answer["actions"], ["fulfil", "mark_unpaid", "change_customer", "cancel"])
		self.assertEqual(
			[row["text"] for row in answer["history"]], [f"Marked as paid: {self.bank_method}, QX12"]
		)
		self.assertEqual(frappe.db.count(PAYMENT, {"payment_method": self.bank_method}), 0)

		# A tax the item gains later is not what the buyer agreed to.
		plain.db_set("tax", self.tax(10))
		answer = self.act("fulfil", order.name, money="paid")
		order.reload()
		invoice = self.invoice_of(order)
		self.assertEqual((answer["status"], answer["actions"]), ("Fulfilled", []))
		self.assertEqual(answer["sales_invoice"], {"name": invoice.name, "status": "Paid"})
		self.assertEqual(
			[row["text"] for row in answer["history"]],
			["Fulfilled", f"Marked as paid: {self.bank_method}, QX12"],
		)
		self.assertEqual((order.status, order.sales_invoice), ("Fulfilled", invoice.name))
		self.assertEqual(as_decimal(invoice.grand_total), 3860)
		self.assertEqual(as_decimal(order.grand_total), 3860)
		self.assertEqual((invoice.docstatus, invoice.outstanding_amount, invoice.is_pos), (1, 0, 0))
		self.assertEqual((invoice.party, invoice.location), (order.party, self.locations[0]))
		self.assertEqual([bool(row.tax) for row in invoice.items], [True, False])
		self.assertEqual(getdate(invoice.date), getdate())

		shipment = self.shipment_of(invoice)
		self.assertEqual(shipment.docstatus, 1)
		self.assertEqual({row.location for row in shipment.items}, {self.locations[0]})
		self.assertEqual(available_quantities(["Hammer", "Nails"]), {"Hammer": 3, "Nails": 6})

		payment = frappe.get_doc(PAYMENT, {"payment_method": self.bank_method})
		self.assertEqual((payment.docstatus, as_decimal(payment.amount)), (1, 3860))
		self.assertEqual(payment.date, get_datetime(yesterday))
		self.assertEqual((payment.payment_account, payment.reference_id), (self.bank, "QX12"))
		paid_in = [row for row in ledger_entries(PAYMENT, payment.name) if row.account == self.bank]
		self.assertEqual([as_decimal(row.debit) for row in paid_in], [3860])
		self.assertIn("Your order is complete.", self.html(f"/order/{order.token}"))

	# covers: AC-9, AC-10, AC-12
	def test_a_delivery_order_ships_from_the_picked_place_and_stays_unpaid(self):
		self.two_points(fee_tax=self.tax(18))
		self.item("Hammer", stock=0)
		town, warehouse = self.locations
		self.shelf = warehouse
		self.move_stock("Hammer", 4)
		order = self.order(self.place(("Hammer", 2), fulfil=DELIVERY))
		answer = self.act("order_details", order.name)
		self.assertEqual(
			answer["shortages"],
			[{"item": "Hammer", "needed": "2", "here": "0", "location": town, "elsewhere": warehouse}],
		)
		self.assertEqual(answer["ship_from"], town)
		self.assertTrue({town, warehouse} <= set(answer["locations"]))
		self.assertEqual(self.act("order_details", order.name, location=warehouse)["shortages"], [])
		self.refused(
			"fulfil", order.name, f"Hammer: 0 of 2 at {town}. {warehouse} has enough.", money="not_yet"
		)
		self.refused("fulfil", order.name, "Pick a location you can use.", money="not_yet", location="Mars")

		self.act("fulfil", order.name, money="not_yet", location=warehouse)
		order.reload()
		invoice = self.invoice_of(order)
		self.assertEqual((order.status, order.is_paid, order.location), ("Fulfilled", 0, warehouse))
		self.assertEqual((invoice.status, invoice.location), ("Unpaid", warehouse))
		self.assertEqual(as_decimal(invoice.outstanding_amount), 7900)
		fee = invoice.items[-1]
		self.assertEqual((fee.item, fee.quantity, as_decimal(fee.rate)), (order.delivery_fee_item, 1, 5000))
		self.assertEqual({row.location for row in self.shipment_of(invoice).items}, {warehouse})
		self.assertFalse(frappe.db.exists("Books Payment For", {"reference_name": invoice.name}))

	# covers: AC-5, AC-9
	def test_yes_now_stores_and_posts_the_payment(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		self.refused("fulfil", order.name, "Pick a payment method.", money="now")
		self.act("fulfil", order.name, money="now", payment=self.pay())
		order.reload()
		invoice = self.invoice_of(order)
		payment = frappe.get_doc(PAYMENT, {"payment_method": self.bank_method})
		self.assertEqual(
			(order.is_paid, order.paid_method, order.payment_reference), (1, self.bank_method, "QX12")
		)
		self.assertEqual((invoice.status, payment.date), ("Paid", invoice.date))
		texts = [row["text"] for row in self.act("order_details", order.name)["history"]]
		self.assertEqual(texts, ["Fulfilled", f"Marked as paid: {self.bank_method}, QX12"])

	# covers: AC-9
	def test_the_method_or_the_default_gives_the_account(self):
		self.item("Hammer", stock=5)
		frappe.db.set_value(METHOD_DOCTYPE, self.bank_method, "account", None)
		order = self.paid_order(("Hammer", 1))
		self.refused("fulfil", order.name, "Set a default payment account in Books Defaults.", money="paid")
		frappe.db.set_single_value("Books Defaults", "sales_payment_account", self.bank)
		self.act("fulfil", order.name, money="paid")
		payment = frappe.get_doc(PAYMENT, {"payment_method": self.bank_method})
		self.assertEqual(payment.payment_account, self.bank)

	# covers: AC-9, AC-12
	def test_a_pickup_order_ships_from_its_own_place(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=5)
		town, other = self.locations
		order = self.order(self.place(("Hammer", 1), fulfil=alpha))
		self.refused("fulfil", order.name, f"This order ships from {town}.", money="not_yet", location=other)
		self.act("fulfil", order.name, money="not_yet", location=town)

	# covers: AC-9, AC-12
	def test_an_order_with_no_place_asks_for_one(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		order.db_set("location", None)
		answer = self.act("order_details", order.name)
		self.assertIn(self.shelf, answer["locations"])
		self.assertEqual((answer["shortages"], answer["ship_from"]), ([], None))
		frappe.db.set_single_value("Books Defaults", "shipment_location", self.shelf)
		self.assertEqual(self.act("order_details", order.name)["ship_from"], self.shelf)
		self.refused("fulfil", order.name, "Pick a location you can use.", money="not_yet")
		self.act("fulfil", order.name, money="not_yet", location=self.shelf)
		self.assertEqual(order.reload().location, self.shelf)

	# covers: AC-9
	def test_with_inventory_off_nothing_ships(self):
		self.item("Hammer", stock=0)
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 0)
		order = self.order(self.place(("Hammer", 3)))
		answer = self.act("order_details", order.name)
		self.assertEqual((answer["locations"], answer["shortages"]), ([], []))
		self.act("fulfil", order.name, money="not_yet")
		self.assertFalse(frappe.db.exists(SHIPMENT, {"back_reference": self.invoice_of(order).name}))

	# covers: AC-12
	def test_stock_dated_later_is_short_on_the_screen_and_at_fulfil(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 4)))
		later = frappe.get_doc(LEDGER, {"item": "Hammer"})
		taken = frappe.copy_doc(later)
		taken.update({"date": add_days(now_datetime(), 1), "quantity": -3, "balance_quantity": 2})
		taken.name = unique_name("STORE-SLE")
		taken.db_insert()
		self.assertEqual(self.act("order_details", order.name)["shortages"][0]["here"], "2")
		self.refused("fulfil", order.name, f"Hammer: 2 of 4 at {self.shelf}.", money="not_yet")

	# covers: AC-10
	def test_nothing_changes_the_price_the_buyer_agreed_to(self):
		self.change_single(INVENTORY, enable_point_of_sale=1)
		self.change_single(ACCOUNTING, enable_pricing_rule=1, discount_account=self.expense)
		item = self.item("Hammer", stock=9, rate=1000, tax=self.tax(18))
		gift = self.item("Gift", stock=9, rate=10)
		self.item("Nails", rate=100)
		order = self.order(self.place(("Hammer", 2), ("Nails", 1)))
		item.db_set({"rate": 1500, "tax": None})
		for name, values in (
			(
				"Hammer",
				{
					"discount_type": "Price Discount",
					"price_discount_type": "percentage",
					"discount_percentage": 50,
				},
			),
			("Nails", {"discount_type": "Product Discount", "free_item": gift.name, "free_item_quantity": 1}),
		):
			frappe.get_doc(
				{
					"doctype": "Books Pricing Rule",
					"title": unique_name("Rule"),
					"is_enabled": 1,
					"applied_items": [{"item": name, "unit": "Unit"}],
					"priority": "1",
					"rounding_method": "ceil",
					"min_quantity": 1,
					**values,
				}
			).insert()
		frappe.db.set_value("Books Party", order.party, "currency", foreign_currency())
		self.act("fulfil", order.name, money="not_yet")
		invoice = self.invoice_of(order)
		self.assertEqual(as_decimal(invoice.grand_total), 2460)
		self.assertEqual((invoice.currency, invoice.exchange_rate), (order.currency, 1))
		self.assertEqual(
			[(row.item, as_decimal(row.rate), row.item_discount_percent) for row in invoice.items],
			[("Hammer", 1000, 0), ("Nails", 100, 0)],
		)
		self.assertFalse(invoice.price_list)

		# The same rules do change a sale made by hand, so they were live, and this user is held to POS rates.
		party = make_party(self.receivable).name
		by_hand = [
			make_invoice(INVOICE, party, self.receivable, name, self.income).items
			for name in ("Hammer", "Nails")
		]
		self.assertEqual(by_hand[0][0].item_discount_percent, 50)
		self.assertEqual([row.item for row in by_hand[1]], ["Nails", gift.name])
		self.assertFalse(frappe.has_permission("Books Pos Settings", "write", user=BOOKS_USER))

	# covers: AC-10
	def test_the_customer_earns_loyalty_points(self):
		self.item("Hammer", stock=5, rate=1000)
		order = self.order(self.place(("Hammer", 2)))
		program = frappe.get_doc(
			{
				"doctype": "Books Loyalty Program",
				"name": unique_name("Rewards"),
				"from_date": add_days(nowdate(), -1),
				"to_date": add_days(nowdate(), 30),
				"conversion_factor": 0.5,
				"expense_account": self.expense,
				"collection_rules": [{"tier_name": "Base", "collection_factor": 1, "minimum_total_spent": 0}],
			}
		).insert()
		self.addCleanup(frappe.db.delete, "Books Collection Rules Items", {"parent": program.name})
		self.keep(program)
		frappe.db.set_value("Books Party", order.party, "loyalty_program", program.name)
		self.act("fulfil", order.name, money="not_yet")
		self.assertEqual(self.invoice_of(order).loyalty_program, program.name)
		self.assertEqual(frappe.db.get_value("Books Party", order.party, "loyalty_points"), 2000)

	# covers: AC-4, AC-7, AC-9
	def test_an_expired_order_is_fulfilled_in_one_step(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 2)))
		self.end_hold(order)
		fulfilment.expire_orders()
		answer = self.act("order_details", order.name)
		self.assertEqual(
			(answer["status"], answer["actions"]),
			("Expired", ["mark_paid", "fulfil", "keep_longer", "change_customer", "cancel"]),
		)
		self.act("fulfil", order.name, money="now", payment=self.pay())
		self.assertEqual((order.reload().status, order.is_paid), ("Fulfilled", 1))
		self.assertEqual(frappe.db.count(INVOICE, {"online_order": order.name}), 1)
		self.assertEqual(self.invoice_of(order).status, "Paid")
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 0})

	# covers: AC-7, AC-9, AC-12
	def test_an_item_whose_stock_is_not_tracked_is_never_short(self):
		self.item("Advice", rate=500)
		order = self.order(self.place(("Advice", 3)))
		self.end_hold(order)
		self.assertEqual(self.act("order_details", order.name)["shortages"], [])
		self.act("keep_longer", order.name)
		self.act("fulfil", order.name, money="not_yet")
		self.assertFalse(frappe.db.exists(SHIPMENT, {"back_reference": self.invoice_of(order).name}))

	# covers: AC-11
	def test_a_changed_tax_rate_stops_the_sale(self):
		tax = self.tax(18)
		self.item("Hammer", stock=5, rate=1000, tax=tax)
		order = self.paid_order(("Hammer", 1))
		frappe.db.set_value("Books Tax Detail", {"parent": tax}, "rate", 20)
		frappe.clear_document_cache("Books Tax", tax)
		message = self.act("fulfil", order.name, status=417, money="paid")
		self.assertRegex(message, r"The buyer agreed to \S+ 1,180, and the invoice would be \S+ 1,200\.")
		self.assertEqual(order.reload().status, "Open")
		self.assertFalse(frappe.db.exists(INVOICE, {"online_order": order.name}))

	# covers: AC-9
	def test_a_failure_in_the_payment_leaves_nothing(self):
		self.item("Hammer", stock=5)
		order = self.paid_order(("Hammer", 1))
		# No payment can go into a stock account, which only the payment itself finds out.
		frappe.db.set_value(METHOD_DOCTYPE, self.bank_method, "account", self.stock_account)
		self.commit()
		before = self.traces()
		self.act("fulfil", order.name, status=417, money="paid")
		self.assertEqual(self.traces(), before)

		unpaid = self.order(self.place(("Hammer", 1), buyer={"phone": "0712000333"}))
		before = self.traces()
		self.act("fulfil", unpaid.name, status=417, money="now", payment=self.pay())
		self.assertEqual(self.traces(), before)
		self.assertFalse([field for field in fulfilment.PAYMENT_FIELDS if unpaid.reload().get(field)])


class IntegrationTestExactlyOnce(OnlineOrderTestCase):
	# covers: AC-9, AC-15
	def test_two_people_fulfil_at_once(self):
		self.item("Hammer", stock=5)
		for other in (
			("fulfil", {"money": "not_yet"}),
			("cancel_order", {"reason": "Buyer asked", "was_paid": False}),
		):
			with self.subTest(other[0]):
				order = self.order(self.place(("Hammer", 1)))
				answers = self.at_once(
					("fulfil", {"name": order.name, "money": "not_yet"}),
					(other[0], {"name": order.name, **other[1]}),
				)
				self.assertEqual(sorted(status for status, _text in answers), [200, 417], answers)
				lost = next(text for status, text in answers if status == 417)
				done = order.reload().status
				self.assertIn(CHANGED.format(done.lower()), lost)
				self.assertEqual(
					frappe.db.count(INVOICE, {"online_order": order.name}), int(done == "Fulfilled")
				)

	# covers: AC-15
	def test_a_counter_sale_at_the_same_moment_is_seen(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 2)))
		party = make_party(self.receivable).name
		sale = make_invoice(INVOICE, party, self.receivable, "Hammer", self.income).submit()
		self.commit()
		shipment = frappe.get_doc(
			{
				"doctype": SHIPMENT,
				"party": party,
				"date": now_datetime(),
				"items": [{"item": "Hammer", "location": self.shelf, "quantity": 1, "rate": 25}],
			}
		).insert()
		shipment.submit()
		# Fulfil waits for the counter's item lock, then sees what was taken.
		thread_answer = []
		site = frappe.local.site

		def fulfil():
			response = CLIENT.post(
				METHOD + "fulfil",
				data=json.dumps({"name": order.name, "money": "not_yet"}),
				content_type="application/json",
				headers={"X-Frappe-Site-Name": site, "Cookie": f"sid={self.sid}"},
			)
			thread_answer.append(response.get_data(as_text=True))
			response.close()

		with patch("frappe.app.get_site_name", return_value=site):
			thread = Thread(target=fulfil)
			thread.start()
			thread.join(1.5)
			self.assertTrue(thread.is_alive())
			self.commit()
			thread.join()
		self.assertIn(f"Hammer: 1 of 2 at {self.shelf}.", thread_answer[0])
		self.assertTrue(sale.name)

	# covers: AC-15
	def test_a_clash_is_tried_once_more(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		real, tries = fulfilment._make_invoice, []

		def lose(times):
			def attempt(*args):
				tries.append(1)
				if len(tries) <= times:
					raise frappe.QueryDeadlockError(NAME)
				return real(*args)

			return patch.object(fulfilment, "_make_invoice", attempt)

		with lose(2):
			self.refused(
				"fulfil",
				order.name,
				"Something else changed at the same moment. Try again.",
				money="not_yet",
			)
		tries.clear()
		with lose(1):
			self.act("fulfil", order.name, money="not_yet")
		self.assertEqual(frappe.db.count(INVOICE, {"online_order": order.name}), 1)

	# covers: AC-15
	def test_a_busy_store_says_so(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		with patch.object(fulfilment, "lock_shop", side_effect=frappe.QueryTimeoutError):
			for action, values in (
				("mark_paid", self.pay()),
				("keep_longer", {}),
				("fulfil", {"money": "not_yet"}),
			):
				self.refused(action, order.name, "The store is busy. Try again.", **values)
			self.act("cancel_order", order.name, reason="Not paid", was_paid=False)

	# covers: AC-4, AC-15
	def test_only_what_staff_saw_is_done(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		cancel = {"reason": "Out of stock"}
		self.act("mark_paid", order.name, **self.pay())
		paid = CHANGED.format("marked as paid")
		self.refused("fulfil", order.name, paid, money="not_yet")
		self.refused("fulfil", order.name, paid, money="now", payment=self.pay())
		self.refused("cancel_order", order.name, paid, was_paid=False, **cancel)
		self.refused("mark_paid", order.name, paid, **self.pay())
		self.refused("keep_longer", order.name, paid)
		self.act("mark_unpaid", order.name)
		unpaid = CHANGED.format("marked as not paid")
		self.refused("fulfil", order.name, unpaid, money="paid")
		self.refused("fulfil", order.name, unpaid, money="")
		self.refused("cancel_order", order.name, unpaid, was_paid=True, **cancel)
		self.refused("mark_unpaid", order.name, unpaid)
		self.act("cancel_order", order.name, was_paid=False, **cancel)
		for action, values in (
			("mark_paid", self.pay()),
			("mark_unpaid", {}),
			("keep_longer", {}),
			("fulfil", {"money": "not_yet"}),
			("change_customer", {"party": order.party}),
			("cancel_order", {"was_paid": False, **cancel}),
		):
			self.refused(action, order.name, CHANGED.format("cancelled"), **values)


class IntegrationTestOrderMarks(OnlineOrderTestCase):
	# covers: AC-5
	def test_what_a_payment_needs(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		before, after = (
			"The payment date can't be before the order's date.",
			"The payment date can't be after today.",
		)
		for values, message in (
			({"payment_method": "Shells"}, "Pick a payment method."),
			({"paid_on": ""}, "Pick the date the buyer paid."),
			({"paid_on": add_days(nowdate(), -1)}, before),
			({"paid_on": add_days(nowdate(), 1)}, after),
			({"reference": " "}, "Please enter a reference number."),
			({"reference": "x" * 141}, "The reference can be at most 140 characters."),
		):
			with self.subTest(values):
				self.refused("mark_paid", order.name, message, **self.pay(**values))
		frappe.db.set_value(METHOD_DOCTYPE, self.bank_method, "requires_clearance_date", 1)
		self.refused("mark_paid", order.name, "Please select a clearance date.", **self.pay())
		clears = add_days(nowdate(), 3)
		self.act("mark_paid", order.name, **self.pay(clearance_date=clears))
		order.reload()
		self.assertEqual((order.status, order.is_paid, order.paid_on), ("Open", 1, getdate()))
		self.assertEqual(order.payment_clearance_date, getdate(clears))
		self.act("mark_unpaid", order.name)
		order.reload()
		self.assertEqual((order.status, order.is_paid), ("Open", 0))
		self.assertFalse([field for field in fulfilment.PAYMENT_FIELDS if order.get(field)])
		self.act("mark_paid", order.name, payment_method="Cash", paid_on=nowdate(), clearance_date=clears)
		self.assertFalse(order.reload().payment_clearance_date)

	# covers: AC-6
	def test_not_paid_after_the_hold_ended_expires(self):
		self.item("Hammer", stock=5)
		order = self.paid_order(("Hammer", 1))
		self.end_hold(order)
		self.assertFalse(self.act("order_details", order.name)["hold_ended"])
		answer = self.act("mark_unpaid", order.name)
		self.assertEqual((answer["status"], answer["hold_ended"]), ("Expired", True))
		self.assertEqual(answer["history"][0]["text"], "Marked as not paid")
		self.assertEqual(len(answer["history"]), 2)
		self.refused("fulfil", order.name, EXPIRED, money="paid")

	# covers: AC-7, AC-8
	def test_an_order_comes_back_only_while_the_store_can_sell_it(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 2)))
		self.end_hold(order)
		newer = self.order(self.place(("Hammer", 1), buyer={"phone": "0712000333"}))
		message = "Not enough stock to bring this order back: Hammer, 1 left of 2."
		for status in ("Open", "Expired"):
			order.db_set("status", status, update_modified=False)
			self.refused("mark_paid", order.name, message, **self.pay())
			self.refused("keep_longer", order.name, message)
			self.refused("fulfil", order.name, message, money="not_yet")
		self.act("cancel_order", newer.name, reason="Fake order", was_paid=False)
		answer = self.act("keep_longer", order.name)
		order.reload()
		self.assertEqual((order.status, answer["hold_ended"]), ("Open", False))
		hours = frappe.db.get_single_value(SETTINGS, "hold_hours")
		self.assertAlmostEqual((order.hold_until - now_datetime()).total_seconds(), hours * 3600, delta=30)
		self.assertRegex(answer["history"][0]["text"], r"^Kept until \d.*:\d\d")
		order.db_set({"status": "Expired", "hold_until": now_datetime()}, update_modified=False)
		self.act("mark_paid", order.name, **self.pay())
		self.assertEqual(order.reload().status, "Open")
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 0})

	# covers: AC-7
	def test_each_short_item_is_named_and_never_below_zero(self):
		self.item("Hammer", stock=5)
		self.item("Saw", stock=5)
		order = self.order(self.place(("Hammer", 1), ("Saw", 2)))
		self.end_hold(order)
		# The counter sold more than there was of one, and all but one of the other.
		frappe.db.set_value(LEDGER, {"item": "Hammer"}, "quantity", -2)
		frappe.db.set_value(LEDGER, {"item": "Saw"}, "quantity", 1)
		message = "Not enough stock to bring this order back: {0}, {1} left of {2}."
		self.refused(
			"keep_longer",
			order.name,
			"\n".join([message.format("Hammer", 0, 1), message.format("Saw", 1, 2)]),
		)
		frappe.db.set_single_value(ACCOUNTING, "enable_inventory", 0)
		self.act("keep_longer", order.name)

	# covers: AC-7
	def test_a_lapsed_delivery_order_comes_back_on_stock_elsewhere(self):
		alpha, _beta = self.two_points()
		self.item("Hammer", stock=0)
		town, self.shelf = self.locations
		self.move_stock("Hammer", 1)
		self.shelf = town
		delivery = self.order(self.place(("Hammer", 1), fulfil=DELIVERY))
		self.end_hold(delivery)
		pickup = self.order(self.place(("Hammer", 1), fulfil=_beta, buyer={"phone": "0712000333"}))
		self.end_hold(pickup)
		pickup.db_set("location", town)
		self.refused(
			"keep_longer",
			pickup.name,
			"Not enough stock to bring this order back: Hammer, 0 left of 1.",
		)
		self.act("keep_longer", delivery.name)
		self.assertTrue(alpha)

	# covers: AC-8
	def test_a_hold_is_never_made_shorter(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 2)))
		far = now_datetime() + timedelta(days=90)
		order.db_set("hold_until", far, update_modified=False)
		self.act("keep_longer", order.name)
		self.assertEqual(order.reload().hold_until, far)

	# covers: AC-7
	def test_bringing_back_waits_for_a_checkout(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 2)))
		self.commit()
		lock_shop()
		site, done = frappe.local.site, []

		def keep():
			response = CLIENT.post(
				METHOD + "keep_longer",
				data=json.dumps({"name": order.name}),
				content_type="application/json",
				headers={"X-Frappe-Site-Name": site, "Cookie": f"sid={self.sid}"},
			)
			done.append(response.status_code)
			response.close()

		with patch("frappe.app.get_site_name", return_value=site):
			thread = Thread(target=keep)
			thread.start()
			thread.join(1)
			self.assertTrue(thread.is_alive())
			frappe.db.rollback()
			thread.join()
		self.assertEqual(done, [200])

	# covers: AC-23, AC-25
	def test_another_customer(self):
		self.item("Hammer", stock=2)
		order = self.order(self.place(("Hammer", 1)))
		customer = self.keep(make_party(self.receivable))
		supplier = self.keep(make_party(None, role="Supplier"))
		for party in (supplier, "Nobody", ""):
			self.refused("change_customer", order.name, "Pick a customer.", party=party)
		answer = self.act("change_customer", order.name, party=customer)
		self.assertEqual(answer["history"][0]["text"], f"Customer changed to {customer}")
		user = frappe.db.get_value("User", BOOKS_USER, "full_name")
		self.assertEqual(answer["history"][0]["user"], user)
		order.reload()
		self.assertEqual((order.party, order.buyer_name), (customer, NAME))
		self.act("fulfil", order.name, money="not_yet")
		self.assertEqual(self.invoice_of(order).party, customer)

	# covers: AC-13, AC-25
	def test_cancel(self):
		self.item("Hammer", stock=2)
		order = self.paid_order(("Hammer", 1))
		for values, message in (
			({"reason": "Sale cancelled"}, "Pick a reason."),
			({"reason": ""}, "Pick a reason."),
			({"reason": "Other"}, "Write a note that says why."),
			({"reason": "Other", "note": "  "}, "Write a note that says why."),
			({"reason": "Not paid", "note": "x" * 301}, "The note can be at most 300 characters."),
		):
			self.refused("cancel_order", order.name, message, was_paid=True, **values)
		answer = self.act("cancel_order", order.name, reason="Other", note="Secret reason", was_paid=True)
		self.assertEqual(answer["history"][0]["text"], "Cancelled: Other")
		order.reload()
		self.assertEqual((order.status, order.is_paid, order.paid_method), ("Cancelled", 1, self.bank_method))
		self.assertEqual((order.cancel_reason, order.cancel_note), ("Other", "Secret reason"))
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 2})
		html = self.html(f"/order/{order.token}")
		self.assertIn("This order was cancelled.", html)
		self.assertNotIn("Secret reason", html)

	# covers: AC-25, AC-26
	def test_history_reads_in_the_readers_language_whoever_acted(self):
		self.item("Hammer", stock=5)
		sold, dropped, lapsed = (
			self.order(self.place(("Hammer", 1), buyer={"phone": f"07120005{n:02}"})) for n in range(3)
		)
		self.end_hold(lapsed)
		self.speak("sw")
		self.act("fulfil", sold.name, money="not_yet")
		self.act("cancel_order", dropped.name, reason="Buyer asked", was_paid=False)
		# The job runs in the site's language.
		with patch.object(frappe.local, "lang", "sw"):
			fulfilment.expire_orders()
			self.assertEqual(frappe.local.lang, "sw")

		def read():
			return [
				self.act("order_details", order.name)["history"][0]["text"]
				for order in (sold, dropped, lapsed)
			]

		self.assertEqual(
			read(),
			[
				_("Fulfilled", lang="sw"),
				_("Cancelled: {0}", lang="sw").format(_("Buyer asked", lang="sw")),
				_("Expired", lang="sw"),
			],
		)
		self.speak("en")
		self.assertEqual(read(), ["Fulfilled", "Cancelled: Buyer asked", "Expired"])

	# covers: AC-14
	def test_the_message_to_the_buyer_follows_the_state(self):
		self.item("Hammer", stock=5, rate=1000)
		order = self.order(self.place(("Hammer", 1)))
		hello = "Hello, this is Kilima Hardware. "
		sent = {
			"waiting": f"We have your order {order.name} for ",
			"preparing": f"We received your order {order.name} and are preparing it: ",
			"ended": f"We no longer keep the items of your order {order.name}. Do you still want them? ",
			"fulfilled": f"Thank you for your order {order.name}: ",
			"cancelled": f"Your order {order.name} was cancelled: ",
		}
		for state, values in (
			("waiting", {}),
			("preparing", {"pay_on_delivery": 1}),
			("ended", {"hold_until": now_datetime()}),
			("preparing", {"is_paid": 1}),
			("ended", {"is_paid": 0, "status": "Expired"}),
			("fulfilled", {"status": "Fulfilled"}),
			("cancelled", {"status": "Cancelled"}),
		):
			if values:
				order.db_set(values, update_modified=False)
			answer = self.act("order_details", order.name)
			address, text = answer["whatsapp_url"].split("?text=")
			self.assertEqual(address, "https://wa.me/255712000111")
			text = unquote(text)
			self.assertTrue(text.startswith(hello + sent[state]), text)
			self.assertTrue(text.endswith(answer["page_url"]))
			self.assertTrue(answer["page_url"].endswith(f"/order/{order.token}"))
			self.assertNotIn(NAME, text)
		self.assertEqual(answer["phone"], order.phone)


class IntegrationTestUndoneSales(OnlineOrderTestCase):
	# covers: AC-22, AC-24
	def test_cancelling_the_invoice_ends_the_order(self):
		self.item("Hammer", stock=5)
		order = self.paid_order(("Hammer", 2))
		self.act("fulfil", order.name, money="paid")
		invoice = self.invoice_of(order)
		with self.assertRaisesRegex(frappe.ValidationError, "A fulfilled online order can't be deleted."):
			frappe.delete_doc(ORDER, order.name)
		frappe.db.rollback()
		linked = [row["name"] for row in get_payments_to_cancel(INVOICE, invoice.name)]
		self.assertEqual(len(linked), 1)
		invoice.cancel_with_linked_docs([{"doctype": PAYMENT, "name": linked[0], "docstatus": 1}])
		order.reload()
		self.assertEqual((order.status, order.cancel_reason), ("Cancelled", "Sale cancelled"))
		self.assertEqual((order.is_paid, order.sales_invoice), (1, invoice.name))
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 5})
		self.commit()
		answer = self.act("order_details", order.name)
		self.assertEqual(answer["history"][0]["text"], "Cancelled: Sale cancelled")
		self.assertEqual(answer["actions"], [])

		# An amendment is a sale of its own, priced as any other.
		amended = frappe.copy_doc(invoice)
		amended.update({"amended_from": invoice.name, "docstatus": 0, "online_order": order.name})
		# Its shipment was cancelled with it.
		amended.back_reference = None
		amended.insert()
		self.assertFalse(amended.online_order)

		frappe.delete_doc(ORDER, order.name)
		self.assertFalse(frappe.db.exists(ORDER, order.name))
		self.assertFalse(frappe.db.get_value(INVOICE, invoice.name, "online_order"))

	# covers: AC-22
	def test_a_return_leaves_the_order_fulfilled(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 2)))
		self.act("fulfil", order.name, money="not_yet")
		invoice = self.invoice_of(order)
		returned = map_return(INVOICE, invoice.name)
		returned.insert().submit()
		self.assertFalse(returned.online_order)
		self.assertEqual(order.reload().status, "Fulfilled")

	# covers: AC-22
	def test_nobody_links_an_order_by_hand(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		party = make_party(self.receivable).name
		message = "Only fulfilling an online order links it to an invoice."
		with self.assertRaisesRegex(frappe.ValidationError, message):
			make_invoice(INVOICE, party, self.receivable, "Hammer", self.income, online_order=order.name)
		draft = make_invoice(INVOICE, party, self.receivable, "Hammer", self.income)
		draft.online_order = order.name
		self.assertRaisesRegex(frappe.ValidationError, message, draft.save)

	# covers: AC-10, AC-22
	def test_a_return_and_an_amendment_keep_currency_and_rate(self):
		self.item("Hammer", stock=5, rate=1000)
		order = self.order(self.place(("Hammer", 2)))
		foreign = foreign_currency()
		frappe.db.set_value("Books Party", order.party, "currency", foreign)
		self.act("fulfil", order.name, money="not_yet")
		invoice = self.invoice_of(order)
		returned = map_return(INVOICE, invoice.name).insert()
		self.assertEqual((returned.currency, returned.exchange_rate), (order.currency, 1))
		returned.delete()
		invoice.cancel()

		def amend(**values):
			amended = frappe.copy_doc(invoice)
			amended.update({"amended_from": invoice.name, "docstatus": 0, "back_reference": None, **values})
			return amended

		same = amend().insert()
		self.assertEqual((same.currency, same.exchange_rate), (order.currency, 1))
		same.delete()
		other = make_party(self.receivable, currency=foreign).name
		with patch("frappe_books.accounting.invoice.get_exchange_rate", return_value=2500):
			moved = amend(party=other).insert()
		self.assertEqual((moved.currency, moved.exchange_rate), (foreign, 2500))

	# covers: AC-22
	def test_a_purchase_return_and_amendment_keep_currency_and_rate(self):
		self.item("Advice")
		foreign = foreign_currency()
		payable = make_account("Order Payable", root_type="Liability", account_type="Payable").name
		supplier = make_party(payable, role="Supplier", currency=foreign).name
		purchase = "Books Purchase Invoice"
		with patch("frappe_books.accounting.invoice.get_exchange_rate", return_value=2500):
			bill = make_invoice(purchase, supplier, payable, "Advice", self.expense).submit()
		self.assertEqual((bill.currency, bill.exchange_rate), (foreign, 2500))

		# Neither the supplier's currency nor the rate of today is asked for again.
		frappe.db.set_value("Books Party", supplier, "currency", None)
		with patch("frappe_books.accounting.invoice.get_exchange_rate", return_value=9):
			returned = map_return(purchase, bill.name).insert()
			self.assertEqual((returned.currency, returned.exchange_rate), (foreign, 2500))
			returned.delete()
			returned = map_return(purchase, bill.name)
			returned.exchange_rate = 2600
			# A return is always worth what the bill was.
			self.assertEqual(returned.insert().exchange_rate, 2500)
			returned.delete()
			bill.cancel()
			amended = frappe.copy_doc(bill)
			amended.update({"amended_from": bill.name, "docstatus": 0})
			amended.insert()
			self.assertEqual((amended.currency, amended.exchange_rate), (foreign, 2500))

			# A wrong rate is put right by typing another on the amendment; an emptied one is the bill's again.
			for typed, expected in ((2600, 2600), (None, 2500)):
				amended.exchange_rate = typed
				amended.save()
				self.assertEqual((amended.currency, amended.exchange_rate), (foreign, expected))
				self.assertEqual(
					as_decimal(amended.base_grand_total), as_decimal(amended.grand_total) * expected
				)
			# A rate typed for another currency says nothing about this one.
			amended.update({"currency": company_currency(), "exchange_rate": 1})
			amended.save()
			self.assertEqual((amended.currency, amended.exchange_rate), (foreign, 2500))

	# covers: AC-22
	def test_an_ordinary_invoice_still_cancels_lists_its_links_and_deletes(self):
		self.item("Hammer", stock=5)
		party = make_party(self.receivable).name
		invoice = make_invoice(INVOICE, party, self.receivable, "Hammer", self.income).submit()
		self.assertNotIn(ORDER, linked_with.get(INVOICE, invoice.name) or {})
		self.assertNotIn(ORDER, get_linked_entries(INVOICE, invoice.name))
		invoice.cancel()
		invoice.delete()
		self.assertFalse(frappe.db.exists(INVOICE, invoice.name))


class IntegrationTestExpiryAndMany(OnlineOrderTestCase):
	def orders_for(self, count):
		return [
			self.order(self.place(("Hammer", 1), buyer={"phone": f"07120004{n:02}"})) for n in range(count)
		]

	# covers: AC-17, AC-25
	def test_the_job_expires_only_what_it_should(self):
		self.item("Hammer", stock=9)
		due, running, paid, raced, broken = self.orders_for(5)
		for order in (due, raced, broken):
			self.end_hold(order)
		paid.db_set({"is_paid": 1, "hold_until": now_datetime()}, update_modified=False)
		self.commit()
		real = fulfilment._lock_orders

		def lock(names):
			if names == [raced.name]:
				# Someone marks it paid after the job listed it.
				frappe.db.set_value(ORDER, raced.name, "is_paid", 1)
				frappe.db.commit()
			if names == [broken.name]:
				raise RuntimeError(NAME)
			return real(names)

		with patch.object(fulfilment, "_lock_orders", lock):
			fulfilment.expire_orders()
		statuses = [order.reload().status for order in (due, running, paid, raced, broken)]
		self.assertEqual(statuses, ["Expired", "Open", "Open", "Open", "Open"])
		logged = self.logged()
		self.assertIn("Books online orders: expiry failed", logged)
		for private in PRIVATE:
			self.assertNotIn(private, logged)
		row = self.act("order_details", due.name)["history"][0]
		self.assertEqual((row["text"], row["user"]), ("Expired", "Books"))
		fulfilment.expire_orders()
		self.assertEqual(broken.reload().status, "Expired")

	# covers: AC-16
	def test_many_at_once(self):
		self.item("Hammer", stock=9)
		first, second, third, paid, sold, gone = self.orders_for(6)
		self.act("mark_paid", paid.name, **self.pay())
		self.act("fulfil", sold.name, money="not_yet")
		self.act("cancel_order", gone.name, reason="Not paid", was_paid=False)
		third.db_set("status", "Expired")
		names = [order.name for order in (sold, third, second, first, paid, gone)]
		answer = self.act("cancel_orders", names=[*names, first.name, "WEB-NO"], reason="Fake order")
		self.assertEqual(answer["cancelled"], sorted([first.name, second.name, third.name]))
		self.assertEqual(
			{row["name"]: row["reason"] for row in answer["skipped"]},
			{
				paid.name: "Paid. Open it to cancel.",
				sold.name: "Already fulfilled.",
				gone.name: "Already cancelled.",
				"WEB-NO": "Not found.",
			},
		)
		self.assertEqual(first.reload().cancel_reason, "Fake order")
		self.refused("cancel_orders", None, "Pick at least one order.", names=[], reason="Not paid")
		self.refused(
			"cancel_orders",
			None,
			"Pick at most 100 orders.",
			names=[f"X{n}" for n in range(101)],
			reason="Not paid",
		)
		self.refused("cancel_orders", None, "Pick a reason.", names=names, reason="Sale cancelled")

	# covers: AC-13, AC-16
	def test_many_share_one_note_and_a_hundred_is_the_most(self):
		self.item("Hammer", stock=9)
		first, second = self.orders_for(2)
		names = [first.name, second.name, *(f"X{n}" for n in range(98))]
		self.refused("cancel_orders", None, "Write a note that says why.", names=names, reason="Other")
		answer = self.act("cancel_orders", names=names, reason="Other", note=" Closed for a week ")
		self.assertEqual((len(answer["cancelled"]), len(answer["skipped"])), (2, 98))
		for order in (first, second):
			order.reload()
			self.assertEqual((order.cancel_reason, order.cancel_note), ("Other", "Closed for a week"))
		self.assertEqual(available_quantities(["Hammer"]), {"Hammer": 9})

	# covers: AC-17
	def test_expiry_runs_every_hour(self):
		self.assertIn(
			"frappe_books.store.fulfilment.expire_orders", frappe.get_hooks("scheduler_events")["hourly"]
		)


class IntegrationTestOrderRights(SubscriptionTestMixin, OnlineOrderTestCase):
	def every_action(self, order):
		return (
			("order_details", {}),
			("mark_paid", self.pay()),
			("mark_unpaid", {}),
			("keep_longer", {}),
			("fulfil", {"money": "not_yet"}),
			("change_customer", {"party": order.party}),
			("cancel_order", {"reason": "Not paid", "was_paid": False}),
		)

	# covers: AC-9, AC-12, AC-16, AC-21
	def test_only_staff_who_may_read_the_order_work_it(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		town = self.shelf
		other = make_location("Order other shop")
		self.commit()
		cashier = login_sid(CASHIER)
		for action, values in self.every_action(order):
			self.act(action, order.name, status=403, sid=cashier, **values)
		self.act("cancel_orders", names=[order.name], reason="Not paid", status=403, sid=cashier)

		give_location(BOOKS_USER, other)
		self.commit()
		for action, values in self.every_action(order):
			self.act(action, order.name, status=403, **values)
		answer = self.act("cancel_orders", names=[order.name], reason="Not paid")
		self.assertEqual(answer["skipped"], [{"name": order.name, "reason": "Not found."}])
		self.act("order_details", "WEB-NO", status=404)
		self.act("keep_longer", "WEB-NO", status=404)

		frappe.db.delete("User Permission", {"user": BOOKS_USER})
		give_location(BOOKS_USER, town)
		self.commit()
		order.db_set({"fulfilment": "Delivery"})
		answer = self.act("order_details", order.name)
		self.assertEqual((answer["locations"], answer["ship_from"]), ([town], town))
		self.refused("fulfil", order.name, "Pick a location you can use.", money="not_yet", location=other)
		frappe.db.set_value(LEDGER, {"item": "Hammer"}, "location", other)
		self.assertIsNone(self.act("order_details", order.name)["shortages"][0]["elsewhere"])
		frappe.db.set_value(LEDGER, {"item": "Hammer"}, "location", town)
		self.act("fulfil", order.name, money="not_yet", location=town)

	# covers: AC-17, AC-21
	def test_a_locked_site_refuses_the_actions_and_still_expires(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		self.addCleanup(self.commit)
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.commit()
			self.act("order_details", order.name)
			for action, values in self.every_action(order):
				if action not in ("order_details", "mark_unpaid"):
					response = self.post_to(
						METHOD + action, {"name": order.name, **values}, {"Cookie": f"sid={self.sid}"}
					)
					self.assertEqual(exc_type(response), "SiteLockedError", (action, response.json))
			self.end_hold(order)
			fulfilment.expire_orders()
		self.assertEqual(order.reload().status, "Expired")

	# covers: AC-6, AC-16, AC-21
	def test_a_locked_site_refuses_not_paid_and_cancelling_many(self):
		self.item("Hammer", stock=5)
		paid = self.paid_order(("Hammer", 1))
		unpaid = self.order(self.place(("Hammer", 1), buyer={"phone": "0712000333"}))
		self.addCleanup(self.commit)
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.commit()
			before = self.traces()
			for action, values in (
				("mark_unpaid", {"name": paid.name}),
				("cancel_orders", {"names": [unpaid.name], "reason": "Not paid"}),
			):
				response = self.post_to(METHOD + action, values, {"Cookie": f"sid={self.sid}"})
				self.assertEqual(exc_type(response), "SiteLockedError", (action, response.json))
			frappe.db.rollback()
			self.assertEqual(self.traces(), before)

	# covers: AC-21
	def test_a_guest_and_an_opened_address_do_nothing(self):
		self.item("Hammer", stock=5)
		order = self.order(self.place(("Hammer", 1)))
		self.commit()
		before = self.traces()
		for action, values in (
			*self.every_action(order),
			("cancel_orders", {"names": [order.name], "reason": "Not paid"}),
		):
			response = self.post_to(METHOD + action, {"name": order.name, **values})
			self.assertEqual(response.status_code, 403, action)
			self.assertNotIn(NAME, response.get_data(as_text=True))
		for query in (
			f"fulfil?name={order.name}&money=not_yet",
			f"cancel_order?name={order.name}&reason=Not paid&was_paid=0",
		):
			self.assertEqual(fetch(METHOD + query, self.sid).status_code, 403, query)
		frappe.db.rollback()
		self.assertEqual(self.traces(), before)
