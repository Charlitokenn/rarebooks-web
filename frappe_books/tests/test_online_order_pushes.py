"""The pushes of online orders: who gets one, what it says, and that no failure reaches the order (spec 0045)."""

import json
from unittest.mock import patch

import frappe

from frappe_books import notifications
from frappe_books.notifications import fcm, online_orders
from frappe_books.tests.accounting import ensure_user
from frappe_books.tests.subscription import login_sid
from frappe_books.tests.test_location_tracking import give_location, make_location
from frappe_books.tests.test_online_orders import INVOICE, METHOD_DOCTYPE, OnlineOrderTestCase
from frappe_books.tests.test_push_notifications import DEVICE, add_device
from frappe_books.tests.test_store_cart import DELIVERY
from frappe_books.tests.test_store_checkout import BOOKS_USER, CASHIER, MANAGER, PLACE, PRIVATE

SETTINGS = "Books Notification Settings"
FAR_USER = "books-order-far@example.com"


def push_on():
	"""Patched itself, since each request thread reads its own copy of the site's config."""
	return patch.object(fcm, "is_configured", return_value=True)


class IntegrationTestOnlineOrderPushes(OnlineOrderTestCase):
	def setUp(self):
		super().setUp()
		ensure_user(FAR_USER, "Books User")
		far = make_location("Far shop")
		give_location(FAR_USER, far)
		kept = frappe.get_all(DEVICE, pluck="name")
		self.addCleanup(self.commit)
		self.addCleanup(lambda: frappe.db.delete(DEVICE, {"name": ["not in", [*kept, ""]]}))
		self.devices = {add_device(user).name: user for user in (MANAGER, BOOKS_USER, CASHIER, FAR_USER)}
		self.item("Hammer", stock=9, rate=1000)
		self.commit()

	def pushes(self, work):
		"""Run `work` with push on; returns its answer and the queued jobs as (method, values)."""
		jobs = []

		def enqueue(method, **values):
			jobs.append((method.rsplit(".", 1)[1], values))

		with push_on(), patch.object(online_orders.frappe, "enqueue", enqueue):
			answer = work()
		return answer, [
			(name, {key: value for key, value in values.items() if key not in ("queue", "timeout")})
			for name, values in jobs
			if name.startswith("send_order")
		]

	def sent(self, job, **values):
		"""The messages the job sends to this test's devices, by user."""
		frappe.db.rollback()
		with push_on(), patch.object(online_orders, "send_job") as send:
			getattr(notifications, job)(**values)
		messages = send.call_args[0][0] if send.called else []
		return {
			self.devices[message.pop("device")]: message
			for message in map(dict, messages)
			if message["device"] in self.devices
		}

	# covers: AC-18
	def test_each_new_order_tells_the_staff_who_may_read_it_once(self):
		alpha, _beta = self.two_points()
		self.move_stock("Hammer", 9)
		body = self.body(("Hammer", 2), fulfil=alpha)
		answer, jobs = self.pushes(lambda: self.send(PLACE, body))
		number = answer["number"]
		self.assertEqual(jobs, [("send_order_placed", {"order": number})])
		again, jobs = self.pushes(lambda: self.send(PLACE, body))
		self.assertEqual((again["number"], jobs), (number, []))

		sent = self.sent("send_order_placed", order=number)
		self.assertEqual(set(sent), {MANAGER, BOOKS_USER})
		message = sent[BOOKS_USER]
		self.assertEqual(message["title"], f"New online order {number}")
		self.assertRegex(message["body"], r"^\S+ 2,000, pickup at Alpha$")
		self.assertEqual(message["link"], f"/books/edit/OnlineOrder/{number}")
		self.assertEqual(message["tag"], f"online_order:{number}")
		for private in PRIVATE:
			self.assertNotIn(private, json.dumps(message))

		frappe.db.set_value("User", BOOKS_USER, "language", "sw")
		self.addCleanup(frappe.db.set_value, "User", BOOKS_USER, "language", None)
		self.change_single(SETTINGS, online_order=0)
		self.commit()
		self.assertEqual(self.sent("send_order_placed", order=number), {})
		self.assertEqual(self.sent("send_order_placed", order="WEB-NO"), {})

		body = self.body(("Hammer", 1), fulfil=DELIVERY, buyer={"phone": "0712000444"})
		answer, _jobs = self.pushes(lambda: self.send(PLACE, body))
		frappe.db.set_single_value(SETTINGS, "online_order", 1)
		self.commit()
		message = self.sent("send_order_placed", order=answer["number"])[MANAGER]
		self.assertRegex(message["body"], r"^\S+ 6,000, delivery$")

	# covers: AC-18
	def test_no_push_failure_reaches_the_order_or_names_the_buyer(self):
		body = self.body(("Hammer", 1))
		frappe.db.delete("Error Log")
		with push_on(), patch.object(online_orders.frappe, "enqueue", side_effect=RuntimeError(PRIVATE[0])):
			answer = self.send(PLACE, body)
		self.assertEqual(answer["state"], "placed")
		with push_on(), patch.object(online_orders, "build_messages", side_effect=RuntimeError(PRIVATE[0])):
			notifications.send_order_placed(answer["number"])
		self.commit()
		logged = self.logged()
		self.assertEqual(logged.count('"method": "Books push: online order failed"'), 2)
		for private in PRIVATE:
			self.assertNotIn(private, logged)

	# covers: AC-19
	def test_a_paid_order_gives_one_payment_push_in_all(self):
		frappe.db.set_value(METHOD_DOCTYPE, self.bank_method, "account", self.bank)
		paid = self.order(self.place(("Hammer", 1)))
		_answer, jobs = self.pushes(lambda: self.act("mark_paid", paid.name, **self.pay()))
		self.assertEqual(jobs, [("send_order_paid", {"order": paid.name, "marked_by": BOOKS_USER})])
		with patch("frappe_books.notifications.events.notify") as notify:
			_answer, jobs = self.pushes(lambda: self.act("fulfil", paid.name, money="paid"))
			self.assertEqual(jobs, [])
			now = self.order(self.place(("Hammer", 1)))
			_answer, jobs = self.pushes(lambda: self.act("fulfil", now.name, money="now", payment=self.pay()))
			self.assertEqual([name for name, _values in jobs], ["send_order_paid"])
			later = self.order(self.place(("Hammer", 1)))
			_answer, jobs = self.pushes(lambda: self.act("fulfil", later.name, money="not_yet"))
			self.assertEqual(jobs, [])
		self.assertFalse(notify.called)
		self.assertEqual(frappe.db.count(INVOICE, {"online_order": ["in", [paid.name, now.name]]}), 2)

		sent = self.sent("send_order_paid", order=paid.name, marked_by=BOOKS_USER)
		self.assertEqual(set(sent), {MANAGER})
		message = sent[MANAGER]
		self.assertEqual(message["title"], "Payment received")
		self.assertRegex(message["body"], rf"^Order {paid.name}: \S+ 1,000$")
		self.assertEqual(message["tag"], f"online_order_paid:{paid.name}")
		self.assertEqual(message["link"], f"/books/edit/OnlineOrder/{paid.name}")
		self.assertEqual(self.sent("send_order_paid", order=paid.name, marked_by=MANAGER), {})
		sid = login_sid(MANAGER)
		other = self.order(self.place(("Hammer", 1)))
		self.act("mark_paid", other.name, sid=sid, **self.pay())

	# covers: AC-18, AC-19, AC-26
	def test_each_push_is_in_the_readers_language(self):
		alpha, _beta = self.two_points()
		self.move_stock("Hammer", 9)
		order = self.order(self.place(("Hammer", 1), fulfil=alpha))
		frappe.db.set_value("User", MANAGER, "language", "sw")
		self.addCleanup(self.commit)
		self.addCleanup(frappe.db.set_value, "User", MANAGER, "language", None)
		self.commit()
		placed = self.sent("send_order_placed", order=order.name)
		self.assertEqual(placed[MANAGER]["title"], f"Oda mpya ya mtandaoni {order.name}")
		self.assertRegex(placed[MANAGER]["body"], r"^\S+ 1,000, kuchukua Alpha$")
		self.assertEqual(placed[BOOKS_USER]["title"], f"New online order {order.name}")
		paid = self.sent("send_order_paid", order=order.name, marked_by=BOOKS_USER)[MANAGER]
		self.assertEqual(paid["title"], "Malipo yamepokelewa")
		self.assertRegex(paid["body"], rf"^Oda {order.name}: \S+ 1,000$")

	# covers: AC-19
	def test_the_payment_switch_turns_off_only_the_payment_push(self):
		order = self.order(self.place(("Hammer", 1)))
		self.change_single(SETTINGS, payment_received=0)
		self.commit()
		self.assertEqual(self.sent("send_order_paid", order=order.name, marked_by=BOOKS_USER), {})
		self.assertIn(MANAGER, self.sent("send_order_placed", order=order.name))
