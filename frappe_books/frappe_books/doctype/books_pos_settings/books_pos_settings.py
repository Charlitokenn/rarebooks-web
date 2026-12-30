# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_books.accounting.accounts import validate_changed_accounts
from frappe_books.commerce.pos import open_shift_name
from frappe_books.commerce.pos_profiles import profile_label, validate_frozen_counter, validate_max_discount

ACCOUNT_TYPES = {
	"cash_account": {"account_types": ("Cash",), "root_types": ("Asset",)},
	"write_off_account": {"root_types": ("Expense",)},
	"default_account": {"account_types": ("Receivable",)},
}


class BooksPosSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		can_change_rate: DF.Check
		can_edit_discount: DF.Check
		cash_account: DF.Link
		check_digits: DF.Int
		default_account: DF.Link
		hide_unavailable_items: DF.Check
		ignore_pricing_rule: DF.Check
		inventory: DF.Link | None
		item_code_digits: DF.Int
		item_visibility: DF.Literal["Inventory Items", "Non-Inventory Items", "All Items"]
		max_discount_amount: DF.Currency
		max_discount_percent: DF.Float
		pos_profile: DF.Link | None
		pos_ui: DF.Literal["Classic", "Modern"]
		weight_enabled_barcode: DF.Check
		write_off_account: DF.Link | None
	# end: auto-generated types

	_DOCTYPE_NAME = "Books Pos Settings"

	def validate(self):
		validate_changed_accounts(self, ACCOUNT_TYPES)
		validate_max_discount(self)
		# With no profile named, these are the default counter's location and account (spec 0028 AC-12).
		before = self.get_doc_before_save()
		if not self.pos_profile and not (before and before.pos_profile):
			validate_frozen_counter(self, None)
		self.validate_profile_change()

	def validate_profile_change(self):
		"""The default profile changes only while neither the default counter nor the profile named now
		has an open shift, so no open shift loses the profile its sales count under (spec 0028 AC-12)."""
		before = self.get_doc_before_save()
		if not before or not self.has_value_changed("pos_profile"):
			return
		for profile in (None, before.pos_profile or None):
			if open_shift_name(profile):
				frappe.throw(
					_("Close the open POS shift for {0} before changing the POS profile.").format(
						profile_label(profile)
					)
				)
