"""Who gets a push, in which language, and the job that sends it (spec 0026 AC-5, AC-9, AC-10)."""

from collections.abc import Callable
from contextlib import suppress
from typing import NamedTuple

import frappe
from frappe.exceptions import InReadOnlyMode

from frappe_books.notifications import fcm
from frappe_books.notifications.devices import DOCTYPE as DEVICE_DOCTYPE
from frappe_books.queueing import enqueue_or_fail_fast
from frappe_books.store.locks import where

SETTINGS = "Books Notification Settings"
RECIPIENT_ROLES = ("Books Manager", "System Manager")
JOBS = "frappe_books.notifications."
JOB_TIMEOUT = 120

# A message builder takes the recipient's language and returns its title, body, link and tag, and any image.
MessageBuilder = Callable[[str], dict]


EVENTS = ("payment_received", "items_sold", "online_order", "low_stock", "low_stock_daily", "subscription")


class SendReport(NamedTuple):
	"""How many pushes went out and how many Google refused (spec 0026 AC-7, AC-15)."""

	sent: int = 0
	failed: int = 0

	@property
	def ok(self) -> bool:
		"""At least one push went out, or none was refused (no devices counts as done)."""
		return self.sent > 0 or not self.failed


def store_default_events():
	"""Store every event switch as on, keeping any value already set (spec 0026 AC-8).

	Frappe fills a single's defaults only while none of its values is stored, and the hourly job stores
	`last_subscription_phase` on every site. Without this, the Settings tab would show unset switches off
	(and a save would turn them off) while the server still sends.
	"""
	stored = frappe.db.get_singles_dict(SETTINGS)
	for fieldname in EVENTS:
		if stored.get(fieldname) is None:
			frappe.db.set_single_value(SETTINGS, fieldname, 1)


def event_enabled(fieldname: str) -> bool:
	"""A Books Notification Settings checkbox; an unset value counts as on (AC-8)."""
	value = frappe.db.get_singles_dict(SETTINGS).get(fieldname)
	return value is None or str(value) not in ("0", "")


def recipients(
	exclude_user: str | None = None,
	roles: tuple[str, ...] = RECIPIENT_ROLES,
	may_get: Callable[[str], bool] | None = None,
) -> dict[str, list[str]]:
	"""Device names by language for the enabled Managers and System Managers (AC-5), or for other `roles`, when
	`may_get` says yes to the user."""
	users = set(
		frappe.get_all(
			"Has Role",
			filters={"role": ["in", roles], "parenttype": "User"},
			pluck="parent",
		)
	)
	users.discard(exclude_user)
	if not users:
		return {}

	devices = frappe.get_all(
		DEVICE_DOCTYPE, filters={"user": ["in", sorted(users)]}, fields=["name", "user"], order_by="name"
	)
	if not devices:
		return {}

	enabled = frappe.get_all(
		"User",
		filters={"name": ["in", sorted({device.user for device in devices})], "enabled": 1},
		fields=["name", "language"],
	)
	site_language = frappe.db.get_single_value("System Settings", "language") or "en"
	languages = {
		user.name: user.language or site_language for user in enabled if not may_get or may_get(user.name)
	}

	by_language: dict[str, list[str]] = {}
	for device in devices:
		if device.user in languages:
			by_language.setdefault(languages[device.user], []).append(device.name)
	return by_language


def build_messages(build: MessageBuilder, exclude_user: str | None = None, **chosen) -> list[dict]:
	"""One message per device, each written once per language (AC-9). `chosen` goes to `recipients`."""
	return address_messages(build, recipients(exclude_user, **chosen))


def address_messages(build: MessageBuilder, by_language: dict[str, list[str]]) -> list[dict]:
	"""One message per device of `recipients`, for a caller that writes more than one to the same devices."""
	messages = []
	for language, devices in by_language.items():
		message = build(language)
		messages.extend({"device": device, **message} for device in devices)
	return messages


def notify(build: MessageBuilder, exclude_user: str | None = None, **chosen):
	"""Queue the push for after the commit, so a rolled back submit sends nothing (AC-10). `chosen` goes to
	`recipients`."""
	if not fcm.is_configured():
		return
	messages = build_messages(build, exclude_user, **chosen)
	if messages:
		queue_after_commit("send_job", "Books push: queueing failed", messages=messages)


def queue_after_commit(job: str, log_title: str, *, timeout: int = JOB_TIMEOUT, **values):
	"""Queue `frappe_books.notifications.<job>` once the caller's work is committed.

	Not `enqueue_after_commit`, whose failure would fail a request that is already saved.
	"""

	def queue():
		problem = None
		try:
			enqueue_or_fail_fast(f"{JOBS}{job}", queue="short", timeout=timeout, **values)
		except Exception as error:
			problem = where(error)
		if problem:
			log_problem(log_title, problem)

	frappe.db.after_commit.add(queue)


def log_problem(title: str, problem: str):
	"""Log `where` of an error. Not even a log that can't be written may fail what is saved."""
	with suppress(Exception):
		frappe.log_error(title=title, message=problem)


def send_now(build: MessageBuilder) -> SendReport:
	"""Send inside the current job, for the scheduled pushes (AC-7, AC-10, AC-15).

	Passes on `send_job`'s report, so the caller can decide whether the next run tries again.
	"""
	if not fcm.is_configured():
		return SendReport()
	messages = build_messages(build)
	if not messages:
		return SendReport()
	return send_job(messages)


def send_job(messages: list[dict]) -> SendReport:
	"""Send each message to its device, delete the dead ones and log any failure once (AC-10).

	Nothing is retried. Reports how many pushes went out and how many failed.
	"""
	if not messages or not fcm.is_configured():
		return SendReport()
	try:
		# One exchange up front: a bad key fails the job once, not once per device.
		fcm.access_token()
	except fcm.FcmError as error:
		_log_failures([error], len(messages))
		return SendReport(failed=len(messages))

	tokens = dict(
		frappe.get_all(
			DEVICE_DOCTYPE,
			filters={"name": ["in", sorted({message["device"] for message in messages})]},
			fields=["name", "token"],
			as_list=True,
		)
	)
	dead, failures, sent = [], [], 0
	for message in messages:
		token = tokens.get(message["device"])
		if not token:
			continue
		outcome = fcm.send(
			token,
			message["title"],
			message["body"],
			message["link"],
			message["tag"],
			message.get("image"),
		)
		if outcome == fcm.SENT:
			sent += 1
		elif outcome == fcm.DEAD:
			dead.append(message["device"])
		else:
			failures.append(outcome)

	_delete_dead(dead)
	if failures:
		_log_failures(failures, len(messages))
	return SendReport(sent=sent, failed=len(failures))


def _delete_dead(names: list[str]):
	if not names:
		return
	try:
		frappe.db.delete(DEVICE_DOCTYPE, {"name": ["in", names]})
	except InReadOnlyMode:
		# A locked site's job can't write; the next send tries the delete again.
		pass


def _log_failures(failures: list, total: int):
	"""Only the HTTP status and FCM's error code: never a token, a request or a key (AC-10, AC-12)."""
	lines = [
		f"status {getattr(outcome, 'status', None)}, code {getattr(outcome, 'code', None)}"
		for outcome in failures
	]
	try:
		frappe.log_error(
			title=f"Books push: {len(failures)} of {total} sends failed",
			message="\n".join(sorted(set(lines))),
		)
	except InReadOnlyMode:
		frappe.logger("frappe_books.notifications").warning("Books push failed: %s", "; ".join(lines))
