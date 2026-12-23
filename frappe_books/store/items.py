"""Publish or remove many items at once from the Item list (spec 0040 AC-8)."""

import frappe
from frappe import _
from frappe.utils import cint, strip_html

from frappe_books.subscription.lock import SiteLockedError

DOCTYPE = "Books Item"
PUBLISHERS = ("Books Manager", "System Manager")
MAX_ITEMS = 500
SAVEPOINT = "books_set_published"

# A refusal that must stop the whole call, not skip one item: the site lock (AC-8) and the database's own
# read only or transaction errors, which a savepoint can't recover from.
ABORT_ERRORS = (SiteLockedError, frappe.InReadOnlyMode, frappe.QueryDeadlockError, frappe.QueryTimeoutError)


@frappe.whitelist(methods=["POST"])
def set_published(items: list[str], publish: bool) -> dict:
	"""Set `show_in_store` on `items`, saving each through its controller so AC-7 and AC-9 apply.

	Each item saves inside its own savepoint: one that fails rolls back to it and is skipped with its
	reason, and the request's commit keeps the rest. An item already in the asked state is left alone.
	"""
	frappe.only_for(list(PUBLISHERS))
	if len(items) > MAX_ITEMS:
		frappe.throw(_("Choose at most {0} items at a time.").format(MAX_ITEMS))

	value = 1 if publish else 0
	changed = 0
	skipped = []
	for name in dict.fromkeys(items):
		if not frappe.db.exists(DOCTYPE, name):
			skipped.append({"item": name, "reason": _("Not found")})
			continue
		reason = _save(name, value)
		if reason is None:
			changed += 1
		elif reason:
			skipped.append({"item": name, "reason": reason})
	return {"changed": changed, "skipped": skipped}


def _save(name: str, value: int) -> str | None:
	"""None when the item changed, "" when it was already in the asked state, else why it was skipped."""
	doc = frappe.get_doc(DOCTYPE, name)
	if cint(doc.show_in_store) == value:
		return ""
	messages = len(frappe.message_log)
	frappe.db.savepoint(SAVEPOINT)
	try:
		doc.show_in_store = value
		doc.save()
	except ABORT_ERRORS:
		raise
	except (frappe.ValidationError, frappe.PermissionError) as error:
		frappe.db.rollback(save_point=SAVEPOINT)
		reason = _reason(error, frappe.message_log[messages:])
		# The refusal goes back in the result, not as a message box beside it.
		del frappe.message_log[messages:]
		return reason
	return None


def _reason(error: Exception, messages: list) -> str:
	"""The readable refusal. A missing required field raises a coded `[doctype, name]: fields` text and
	sends the translated "Value missing" line as a message, so the messages the save added come first.
	"""
	texts = [frappe.parse_json(message).get("message") for message in messages]
	text = "\n".join(str(t) for t in texts if t) or str(error)
	return strip_html(text).strip() or _("Could not be saved")
