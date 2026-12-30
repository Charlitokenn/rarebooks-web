"""A queue that is down never makes the user wait (spec 0052 AC-11)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import background_jobs
from redis.exceptions import ConnectionError

from frappe_books.notifications import sending
from frappe_books.store import sharing
from frappe_books.tests.test_push_notifications import committed_after


class IntegrationTestQueueing(IntegrationTestCase):
	# covers: spec 0052 AC-11
	def test_a_queue_that_is_down_is_tried_once_and_logged(self):
		def push():
			with committed_after(frappe.enqueue):
				sending.queue_after_commit("send_job", "Queue is down", messages=[])

		for queue, title in ((push, "Queue is down"), (sharing.queue_missing, sharing.LOG_TITLE)):
			with (
				self.subTest(title),
				patch.object(background_jobs, "_redis_queue_conn", None),
				patch.object(
					background_jobs.RedisQueue, "get_connection", side_effect=ConnectionError
				) as connect,
				patch.object(background_jobs.get_redis_conn.retry, "sleep") as wait,
				# Frappe's live updates use the same connection, and never wait for it.
				patch.object(frappe, "publish_realtime"),
			):
				frappe.db.delete("Error Log", {"method": title})
				queue()
				self.assertFalse(wait.called)
				self.assertEqual(connect.call_count, 1)
				self.assertEqual(frappe.db.count("Error Log", {"method": title}), 1)
