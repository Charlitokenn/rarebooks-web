# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_books.series import SeriesNamingMixin
from frappe_books.store.catalogue import clear_catalogue


class BooksOnlineOrder(SeriesNamingMixin, Document):
	"""What a buyer agreed to in the online store, copied so later changes to items or settings never reach it
	(spec 0044 AC-7). Only `store.checkout.place_order` makes one, and nothing here touches the ledger or stock.
	"""

	def on_change(self):
		# Runs on every insert, save, `db_set` and delete, so a hold made or freed shows in the listing (AC-9).
		clear_catalogue()

	def on_trash(self):
		if self.status == "Fulfilled":
			frappe.throw(_("A fulfilled online order can't be deleted."))

	def as_json(self):
		"""The copy Frappe keeps in Deleted Document holds the number alone, never the buyer's details (AC-21)."""
		if self.flags.in_delete:
			return frappe.as_json({"doctype": self.doctype, "name": self.name})
		return super().as_json()
