# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from frappe_books.accounting.locations import (
	delete_location_permissions,
	sync_location_users,
	validate_location_delete,
	validate_location_users,
)


class BooksLocation(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from frappe_books.frappe_books.doctype.books_location_user.books_location_user import (
			BooksLocationUser,
		)

		address: DF.Link | None
		users: DF.Table[BooksLocationUser]
	# end: auto-generated types

	_DOCTYPE_NAME = "Books Location"

	def validate(self):
		validate_location_users(self)

	def on_update(self):
		# The Users table decides which locations each user sees (spec 0029 AC-15).
		sync_location_users(self)

	def on_trash(self):
		validate_location_delete(self)
		delete_location_permissions(self.name)
