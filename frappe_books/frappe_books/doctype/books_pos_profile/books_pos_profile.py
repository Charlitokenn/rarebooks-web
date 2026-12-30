# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_books.accounting.accounts import validate_changed_accounts
from frappe_books.commerce.pos_profiles import (
	clear_allowed_profiles,
	validate_frozen_counter,
	validate_max_discount,
)
from frappe_books.frappe_books.doctype.books_pos_settings.books_pos_settings import ACCOUNT_TYPES
from frappe_books.printing import validate_print_format


class BooksPosProfile(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from frappe_books.frappe_books.doctype.books_pos_profile_user.books_pos_profile_user import (
			BooksPosProfileUser,
		)

		can_change_rate: DF.Check
		can_edit_discount: DF.Check
		cancel_button_colour: DF.Color | None
		cash_account: DF.Link | None
		held_button_colour: DF.Color | None
		hide_unavailable_items: DF.Check
		ignore_pricing_rule: DF.Check
		inventory: DF.Link
		item_visibility: DF.Literal["Inventory Items", "Non-Inventory Items", "All Items"]
		max_discount_amount: DF.Currency
		max_discount_percent: DF.Float
		pay_button_colour: DF.Color | None
		pos_customer: DF.Link | None
		pos_print_template: DF.Link | None
		pos_ui: DF.Literal["Classic", "Modern"]
		return_button_colour: DF.Color | None
		save_button_colour: DF.Color | None
		users: DF.Table[BooksPosProfileUser]
	# end: auto-generated types

	_DOCTYPE_NAME = "Books Pos Profile"

	def validate(self):
		validate_print_format(self.pos_print_template, "Books Sales Invoice")
		# The profile's counter is checked like the POS Settings one (spec 0028 AC-1).
		validate_changed_accounts(self, {"cash_account": ACCOUNT_TYPES["cash_account"]})
		validate_max_discount(self)
		self.validate_users()
		validate_frozen_counter(self, self.name)

	def validate_users(self):
		seen = set()
		for row in self.users:
			if row.user in seen:
				frappe.throw(_("User {0} is listed more than once.").format(row.user))
			seen.add(row.user)

	def on_update(self):
		clear_allowed_profiles()

	def on_trash(self):
		clear_allowed_profiles()
