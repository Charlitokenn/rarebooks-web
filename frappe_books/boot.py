from frappe.locale import get_locale_value
from frappe.utils.jinja_globals import bundled_asset

from frappe_books.accounting.locations import boot_block as locations_block
from frappe_books.analytics import boot_block as analytics_block
from frappe_books.coa import chart_options
from frappe_books.language import boot_block as language_block
from frappe_books.notifications import boot_block as push_block
from frappe_books.regional import INDIAN_STATES
from frappe_books.settings import regional_code
from frappe_books.store.pages import store_opened
from frappe_books.subscription import current_clock
from frappe_books.subscription.address import boot_block as address_block
from frappe_books.support_chat import boot_block as support_chat_block


def extend_bootinfo(bootinfo):
	"""Add what the Books app starts with to the session boot."""
	bootinfo.books = {
		"country_code": regional_code(),
		"charts_of_accounts": chart_options(),
		"indian_states": INDIAN_STATES,
		# The stylesheet Frappe prints with, for print previews in /books
		"print_style": bundled_asset("print.bundle.css"),
		# The trial clock and lock state, for the banner (spec 0005)
		"subscription": current_clock().status(),
		# The signed tawk.to visitor, or None when the chat is off (spec 0009)
		"support_chat": support_chat_block(),
		# The public Firebase config for push, or None when push is off (spec 0026 AC-1, AC-12)
		"push": push_block(),
		# The PostHog key and keyed person id, or None when analytics is off (spec 0027 AC-1)
		"analytics": analytics_block(),
		# Whether locations are tracked, whether this user is limited to some, and their default (spec 0029)
		"locations": locations_block(),
		# The number format Frappe's importer reads for this user, which the Import Wizard writes numbers in
		# (spec 0025 AC-17): the user's Language record, else System Settings.
		"number_format": get_locale_value("number_format") or "#,###.##",
		# The language picker: this user's language and the enabled ones they can pick (spec 0033 AC-1 to AC-4)
		"language": language_block(),
		# The primary and planned addresses on a hosted site, else None: the app's move and the temporary
		# address banner (spec 0038 AC-11)
		"address": address_block(),
		# Whether the online store was ever opened, so the sidebar shows Online Orders (spec 0045 AC-20)
		"store_opened": store_opened(),
	}
