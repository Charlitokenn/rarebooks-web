"""Each user's own language for /books (spec 0033).

The picker lists every enabled Language row from the boot, a user saves only their own
`User.language`, and the page reloads in it. Swahili ships in this app and is enabled on every site.
"""

import frappe
from frappe import _

from frappe_books.permissions import has_app_permission

# A language stays Draft until a native speaker's reviewed sheet is applied (AC-4, AC-15).
DRAFT_LANGUAGES = frozenset({"sw"})
SWAHILI = "sw"


def boot_block() -> dict:
	"""The language picker for the booting user: their current language and the ones they can pick (AC-1 to AC-4).

	The Draft badge comes translated from here because it needs its own context, so it never shares a
	translation with the document status "Draft" (AC-4).
	"""
	current = frappe.local.lang
	rows = frappe.get_all(
		"Language",
		filters={"enabled": 1},
		fields=["name", "language_name", "enabled"],
	)
	# A user keeps a language a Manager has since disabled; it stays marked, but can't be picked (AC-3).
	if current and current not in {row.name for row in rows}:
		disabled = frappe.db.get_value(
			"Language", current, ["name", "language_name", "enabled"], as_dict=True
		)
		if disabled:
			rows.append(disabled)

	options = [
		{
			"code": row.name,
			# Each language names itself, so the name is not translated.
			"name": row.language_name or row.name,
			"enabled": bool(row.enabled),
			"draft": row.name in DRAFT_LANGUAGES,
		}
		for row in rows
	]
	options.sort(key=lambda option: option["name"].casefold())
	return {
		"current": current,
		"draft_label": _("Draft", context="language picker"),
		"options": options,
	}


@frappe.whitelist(methods=["POST"])
def set_my_language(language: str) -> None:
	"""Save the signed in user's own language (AC-5). There is no user argument: only the caller changes."""
	user = frappe.session.user
	if user == "Guest" or not has_app_permission():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not frappe.db.get_value("Language", language, "enabled"):
		frappe.throw(_("{0} is not an enabled language.").format(language))

	try:
		_save_language(user, language)
	except frappe.TimestampMismatchError:
		# Someone saved the same User in the desk at that moment: save once more on the fresh copy.
		_save_language(user, language)


def _save_language(user: str, language: str) -> None:
	# Saving the document (not db.set_value) runs User.on_update, which clears this user's cached boot
	# and language and sets the locale defaults. A Cashier can't write User rows, hence ignore_permissions.
	doc = frappe.get_doc("User", user)
	doc.language = language
	doc.save(ignore_permissions=True)


def on_language_update(doc, method=None) -> None:
	"""Enabling or disabling a Language clears every user's cached boot, so each list is current (AC-3)."""
	frappe.clear_cache()


def enable_swahili() -> None:
	"""Enable Kiswahili once, creating its row if missing (AC-8).

	Runs from `after_install` on new sites and as a patch on existing ones, never again, so a System Manager
	who disables it later is respected. Its formats stay blank: Language.on_update copies them into the
	defaults of every user of that language, which would change their numbers and dates (AC-9).
	"""
	if frappe.db.exists("Language", SWAHILI):
		doc = frappe.get_doc("Language", SWAHILI)
	else:
		doc = frappe.new_doc("Language")
		doc.language_code = SWAHILI
		doc.language_name = "Kiswahili"
	if doc.enabled and not doc.is_new():
		return
	doc.enabled = 1
	doc.save(ignore_permissions=True)
