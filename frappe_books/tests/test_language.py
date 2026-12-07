from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import get_user_lang

from frappe_books.boot import extend_bootinfo
from frappe_books.hooks import after_install, doc_events
from frappe_books.language import (
	DRAFT_LANGUAGES,
	boot_block,
	enable_swahili,
	on_language_update,
	set_my_language,
)
from frappe_books.tests.subscription import make_user

CASHIER = "language-cashier@books.test"
MANAGER = "language-manager@books.test"
BOOKS_USER = "language-user@books.test"
# A desk user with no Books role, who can't open /books.
OUTSIDER = "language-outsider@books.test"
FORMATS = ("date_format", "time_format", "number_format", "first_day_of_the_week")


def set_enabled(code, enabled):
	doc = frappe.get_doc("Language", code)
	doc.enabled = enabled
	doc.save(ignore_permissions=True)


class IntegrationTestLanguage(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(CASHIER, "Books Cashier")
		make_user(MANAGER, "Books Manager")
		make_user(BOOKS_USER, "Books User")
		make_user(OUTSIDER, "Inbox User")
		enable_swahili()
		frappe.db.set_value("Language", "fr", "enabled", 1)

	def setUp(self):
		for user in (CASHIER, MANAGER, BOOKS_USER):
			frappe.db.set_value("User", user, "language", None)
		frappe.clear_cache()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.set_value("Language", "sw", "enabled", 1)
		frappe.db.set_value("Language", "fr", "enabled", 1)
		super().tearDown()

	def block_for(self, user):
		frappe.set_user(user)
		frappe.local.lang = get_user_lang(user)
		return boot_block()

	# covers: AC-5, AC-1
	def test_every_books_role_saves_only_its_own_language(self):
		for user in (CASHIER, MANAGER, BOOKS_USER):
			with self.subTest(user=user):
				frappe.set_user(user)
				set_my_language("sw")
				frappe.set_user("Administrator")
				self.assertEqual(frappe.db.get_value("User", user, "language"), "sw")
				# The cached language is cleared at once, so the next page load reads Swahili.
				self.assertEqual(get_user_lang(user), "sw")
		# Nobody else changed: the cashier's save left the manager's own pick, and System Settings is untouched.
		self.assertEqual(frappe.db.get_single_value("System Settings", "language"), "en")

	# covers: AC-1 (the code is stored as is, en included, never left empty)
	def test_english_is_stored_as_en(self):
		frappe.set_user(CASHIER)
		set_my_language("sw")
		set_my_language("en")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("User", CASHIER, "language"), "en")

	# covers: AC-5
	def test_guest_and_users_without_books_access_are_refused(self):
		before = frappe.db.get_value("User", OUTSIDER, "language")
		for user in ("Guest", OUTSIDER):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					set_my_language("sw")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("User", OUTSIDER, "language"), before)

	# covers: AC-5, AC-3
	def test_unknown_and_disabled_languages_are_refused(self):
		set_enabled("fr", 0)
		frappe.set_user(CASHIER)
		for code in ("xx", "fr"):
			with self.subTest(code=code):
				with self.assertRaisesRegex(frappe.ValidationError, f"{code} is not an enabled language."):
					set_my_language(code)
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_value("User", CASHIER, "language"))

	# covers: AC-5 (a desk edit at the same moment is retried once)
	def test_a_timestamp_mismatch_is_saved_once_more(self):
		from frappe_books import language

		calls = []
		real_save = language._save_language

		def flaky_save(user, code):
			calls.append(code)
			if len(calls) == 1:
				raise frappe.TimestampMismatchError
			real_save(user, code)

		frappe.set_user(CASHIER)
		with patch.object(language, "_save_language", flaky_save):
			set_my_language("sw")
		frappe.set_user("Administrator")
		self.assertEqual(calls, ["sw", "sw"])
		self.assertEqual(frappe.db.get_value("User", CASHIER, "language"), "sw")

	# covers: AC-2, AC-4
	def test_the_boot_lists_enabled_languages_by_name_with_the_draft_badge(self):
		block = self.block_for(CASHIER)
		self.assertEqual(set(block), {"current", "draft_label", "options"})
		self.assertEqual(block["current"], "en")
		names = [option["name"] for option in block["options"]]
		self.assertEqual(names, sorted(names, key=str.casefold))
		enabled = set(frappe.get_all("Language", filters={"enabled": 1}, pluck="name"))
		self.assertEqual({option["code"] for option in block["options"]}, enabled)
		swahili = next(option for option in block["options"] if option["code"] == "sw")
		self.assertEqual(swahili, {"code": "sw", "name": "Kiswahili", "enabled": True, "draft": True})
		english = next(option for option in block["options"] if option["code"] == "en")
		self.assertFalse(english["draft"])
		self.assertIn("sw", DRAFT_LANGUAGES)
		self.assertEqual(block["draft_label"], "Draft")

	# covers: AC-1 (every enabled row is listed, regional codes included)
	def test_regional_codes_are_listed_when_enabled(self):
		frappe.db.set_value("Language", "pt-BR", "enabled", 1)
		codes = {option["code"] for option in self.block_for(CASHIER)["options"]}
		self.assertIn("pt-BR", codes)

	# covers: AC-3
	def test_a_disabled_current_language_stays_marked_but_cannot_be_picked(self):
		frappe.set_user(CASHIER)
		set_my_language("fr")
		frappe.set_user("Administrator")
		set_enabled("fr", 0)
		# Disabling never changes the user's language.
		self.assertEqual(frappe.db.get_value("User", CASHIER, "language"), "fr")
		block = self.block_for(CASHIER)
		self.assertEqual(block["current"], "fr")
		french = next(option for option in block["options"] if option["code"] == "fr")
		self.assertFalse(french["enabled"])
		# A user on English doesn't see the disabled one.
		codes = {option["code"] for option in self.block_for(MANAGER)["options"]}
		self.assertNotIn("fr", codes)

	# covers: AC-3
	def test_saving_a_language_clears_every_users_cached_boot(self):
		self.assertEqual(doc_events["Language"]["on_update"], "frappe_books.language.on_language_update")
		with patch("frappe.clear_cache") as clear_cache:
			set_enabled("fr", 0)
		clear_cache.assert_any_call()
		with patch("frappe.clear_cache") as clear_cache:
			on_language_update(frappe.get_doc("Language", "fr"))
		clear_cache.assert_called_once_with()

	# covers: AC-1 (the block is in the boot as books.language)
	def test_the_block_is_in_the_boot(self):
		frappe.set_user(CASHIER)
		bootinfo = frappe._dict()
		extend_bootinfo(bootinfo)
		self.assertEqual(set(bootinfo.books["language"]), {"current", "draft_label", "options"})

	# covers: AC-8
	def test_swahili_is_enabled_once_on_install_and_by_the_patch(self):
		self.assertIn("frappe_books.language.enable_swahili", after_install)
		with open(frappe.get_app_path("frappe_books", "patches.txt")) as patches:
			self.assertIn("frappe_books.patches.enable_swahili", patches.read().split())

		frappe.delete_doc("Language", "sw", force=True, ignore_permissions=True)
		enable_swahili()
		row = frappe.db.get_value("Language", "sw", ["language_name", "enabled", *FORMATS], as_dict=True)
		self.assertEqual(row.language_name, "Kiswahili")
		self.assertEqual(row.enabled, 1)
		for key in FORMATS:
			self.assertFalse(row[key], key)

	# covers: AC-8 (a System Manager who disables it is respected by a later run)
	def test_enabling_again_leaves_an_enabled_row_alone(self):
		with patch("frappe.model.document.Document.save") as save:
			enable_swahili()
		save.assert_not_called()

	# covers: AC-8, AC-9
	def test_saving_the_swahili_row_never_fills_formats_or_user_defaults(self):
		frappe.set_user(CASHIER)
		set_my_language("sw")
		frappe.set_user("Administrator")
		set_enabled("sw", 0)
		set_enabled("sw", 1)
		row = frappe.db.get_value("Language", "sw", list(FORMATS), as_dict=True)
		for key in FORMATS:
			with self.subTest(key=key):
				self.assertFalse(row[key])
				self.assertFalse(
					frappe.db.get_value("DefaultValue", {"parent": CASHIER, "defkey": key}, "defvalue")
				)
