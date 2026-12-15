"""Which shop location income and expenses belong to (spec 0029).

Ledger rows carry the location of the document that posted them, so the P&L can show one location or all of
them. Tracking is off until a Books Manager turns it on in Books Accounting Settings; which locations a user may
see comes from their User Permissions on Books Location.
"""

import frappe
from frappe import _
from frappe.permissions import get_user_permissions

LOCATION = "Books Location"
# The filter value a report or the dashboard sends for ledger rows with no location (spec 0029 AC-11, AC-14).
NO_LOCATION = "__none__"

# Where a new document's location comes from after the user's own (spec 0029 AC-3): the existing stock
# location of the shop, reused as the money default.
SALES_FALLBACK = (("Books Defaults", "shipment_location"),)
PURCHASE_FALLBACK = (("Books Defaults", "purchase_receipt_location"),)
STOCK_FALLBACK = (("Books Inventory Settings", "default_location"),)


def tracking_enabled() -> bool:
	return bool(frappe.db.get_single_value("Books Accounting Settings", "enable_location_tracking"))


def allowed_locations(user: str | None = None) -> list[frappe._dict]:
	"""The user's Books Location User Permission rows; none means no limit (Administrator never has one)."""
	rows = get_user_permissions(user or frappe.session.user).get(LOCATION) or []
	seen = set()
	unique = []
	for row in rows:
		if row.doc not in seen:
			seen.add(row.doc)
			unique.append(row)
	return unique


def is_limited(user: str | None = None) -> bool:
	return bool(allowed_locations(user))


def user_default_location(user: str | None = None) -> str | None:
	"""The location marked default for the user, else their only allowed one (spec 0029 AC-3)."""
	rows = allowed_locations(user)
	for row in rows:
		if row.is_default:
			return row.doc
	if len(rows) == 1:
		return rows[0].doc
	return None


def default_location(fallbacks=STOCK_FALLBACK) -> str | None:
	"""The default chain of spec 0029 AC-3: the user's location, then the shop's stock location."""
	if location := user_default_location():
		return location
	for doctype, fieldname in fallbacks:
		if location := frappe.db.get_single_value(doctype, fieldname):
			return location
	return None


def fill_location(doc, fallbacks=STOCK_FALLBACK, fieldname="location"):
	"""Fill an empty location from the default chain while tracking is on."""
	if tracking_enabled() and not doc.get(fieldname):
		doc.set(fieldname, default_location(fallbacks))


def require_location(doc, fieldname="location"):
	if tracking_enabled() and not doc.get(fieldname):
		frappe.throw(_("Pick a location."), title=_("Location required"))


def invoice_fallbacks(invoice):
	"""A sales invoice falls back to where it ships from, a purchase invoice to where it receives (AC-3)."""
	return PURCHASE_FALLBACK if invoice.is_purchase else SALES_FALLBACK


def shared_location(values) -> str | None:
	"""The one location every value has, or None when they differ, any is empty, or there are none (AC-9)."""
	values = list(values)
	if values and all(values) and len(set(values)) == 1:
		return values[0]
	return None


def location_conditions(location: str | None) -> list[list]:
	"""The ledger filter for one report or dashboard location pick; none while tracking is off (AC-1, AC-11).

	An empty pick is "All locations". "No location" is only for users who can see every location, since the
	rows it finds are hidden from the others (AC-16).
	"""
	if not location or not tracking_enabled():
		return []
	if location == NO_LOCATION:
		if is_limited():
			frappe.throw(
				_("Only users who can see every location can view entries with no location."),
				frappe.PermissionError,
			)
		return [["location", "is", "not set"]]
	return [["location", "=", location]]


def validate_tracking_switch(settings):
	"""Turning tracking on needs two locations to tell apart (spec 0029 AC-1)."""
	if settings.enable_location_tracking and settings.has_value_changed("enable_location_tracking"):
		if frappe.db.count(LOCATION) < 2:
			_throw_two_locations()


def validate_location_delete(location):
	"""While tracking is on, a location can't be deleted if fewer than two would be left (spec 0029 AC-1)."""
	if tracking_enabled() and frappe.db.count(LOCATION, {"name": ["!=", location.name]}) < 2:
		_throw_two_locations()


def _throw_two_locations():
	frappe.throw(_("Add a second location before tracking income and expenses by location."))


# Documents whose location sits on their rows, not their header (spec 0029 AC-16): the row doctype, the table
# field and the row's location fields.
ROW_LOCATIONS = {
	"Books Journal Entry": ("Books Journal Entry Account", "accounts", ("location",)),
	"Books Shipment": ("Books Shipment Item", "items", ("location",)),
	"Books Purchase Receipt": ("Books Purchase Receipt Item", "items", ("location",)),
	"Books Stock Movement": ("Books Stock Movement Item", "items", ("from_location", "to_location")),
}
USER_PERMISSION = "User Permission"
LOCATION_USER = "Books Location User"


def allowed_location_names(user: str | None = None, doctype: str | None = None) -> list[str]:
	"""The locations a limited user may see on `doctype`; empty means no limit."""
	return [
		row.doc
		for row in allowed_locations(user)
		if not row.applicable_for or (doctype and row.applicable_for == doctype)
	]


def hides_unlocated(user: str | None = None) -> bool:
	"""While tracking is on, a limited user sees nothing without a location (spec 0029 AC-16, AC-20)."""
	return tracking_enabled() and is_limited(user)


def location_query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	"""The list condition that hides entries with no location, or with a row at another location (AC-16).

	Frappe's User Permissions already limit a header `location` to the user's locations, but they let an empty
	one through and never look at child rows.
	"""
	if not doctype or not hides_unlocated(user):
		return ""
	if doctype in ROW_LOCATIONS:
		return _row_locations_condition(doctype, allowed_location_names(user, doctype))
	return f"ifnull(`tab{doctype}`.`location`, '') != ''"


def _row_locations_condition(doctype: str, allowed: list[str]) -> str:
	"""Visible only when every row location the document has is one of the user's."""
	row_doctype, parentfield, fieldnames = ROW_LOCATIONS[doctype]
	if not allowed:
		return ""
	values = ", ".join(frappe.db.escape(value) for value in allowed)
	elsewhere = " or ".join(
		f"(ifnull(row.`{fieldname}`, '') != '' and row.`{fieldname}` not in ({values}))"
		for fieldname in fieldnames
	)
	return (
		f"not exists (select 1 from `tab{row_doctype}` row where row.parent = `tab{doctype}`.name"
		f" and row.parenttype = {frappe.db.escape(doctype)}"
		f" and row.parentfield = {frappe.db.escape(parentfield)} and ({elsewhere}))"
	)


def has_location_permission(doc, ptype: str | None = None, user: str | None = None, debug=False) -> bool:
	"""Refuse a saved document or ledger entry with no location to a limited user (AC-16).

	Frappe reads a falsy answer as a refusal, so every other case must say True. A new document is let through:
	`before_validate` fills its location after Frappe's create check.
	"""
	if doc.get("__islocal") or doc.get("location"):
		return True
	return not hides_unlocated(user)


def check_sees_every_location():
	"""The Balance Sheet, Trial Balance and account balances stay combined, so a limited user can't read them
	(spec 0029 AC-17). Called before any data is read."""
	if hides_unlocated():
		frappe.throw(_("Only users who can see every location can view this report."), frappe.PermissionError)


def validate_location_users(location):
	"""The rules of a location's Users table, checked before it is synced (spec 0029 AC-15)."""
	seen = set()
	for row in location.users:
		if row.user in seen:
			frappe.throw(_("{0} is listed more than once.").format(row.user))
		seen.add(row.user)
		if row.is_default and (other := _other_default(row.user, location.name)):
			frappe.throw(_("{0} already has {1} as their default location.").format(row.user, other))
	if not location.is_new():
		for user in _listed_users(location.name) - seen:
			_check_no_open_shift(user, location.name)


def _other_default(user: str, location: str) -> str | None:
	return frappe.db.get_value(
		LOCATION_USER,
		{"user": user, "is_default": 1, "parenttype": LOCATION, "parent": ["!=", location]},
		"parent",
	)


def _listed_users(location: str) -> set[str]:
	return set(
		frappe.get_all(LOCATION_USER, filters={"parent": location, "parenttype": LOCATION}, pluck="user")
	)


def _check_no_open_shift(user: str, location: str):
	"""A cashier who loses a location mid shift could not close it, so the shift closes first (AC-15)."""
	from frappe_books.commerce.pos import open_shifts
	from frappe_books.commerce.pos_profiles import profile_label, profile_value

	for profile, shift in open_shifts().items():
		if profile_value(profile, "inventory") != location:
			continue
		if frappe.db.get_value("Books Pos Opening Shift", shift, "owner") == user:
			frappe.throw(
				_("Close the open POS shift for {0} before removing {1} from this location.").format(
					profile_label(profile), user
				)
			)


def sync_location_users(location):
	"""Make the User Permissions /books owns for this location match its Users table (spec 0029 AC-15).

	Rows made in desk for some doctypes only (`apply_to_all_doctypes` 0) are not ours and are left alone.
	"""
	if not location.flags.ignore_permissions:
		location.check_permission("write")
	wanted = {row.user: int(row.is_default) for row in location.users}
	kept = {}
	removed = set()
	for row in _owned_permissions(location.name):
		if row.user in wanted and row.user not in kept:
			kept[row.user] = row
		else:
			frappe.delete_doc(USER_PERMISSION, row.name, ignore_permissions=True)
			removed.add(row.user)
	# Frappe allows one default per user, so defaults are cleared before any is set.
	for user, row in sorted(kept.items(), key=lambda item: wanted[item[0]]):
		if row.is_default != wanted[user]:
			permission = frappe.get_doc(USER_PERMISSION, row.name)
			permission.is_default = wanted[user]
			permission.save(ignore_permissions=True)
	for user, is_default in sorted(wanted.items(), key=lambda item: item[1]):
		if user not in kept:
			_insert_permission(user, location.name, is_default)
	removed -= set(wanted)
	_clear_permission_cache(set(wanted) | removed)
	for user in sorted(removed):
		if not frappe.db.exists(LOCATION_USER, {"user": user, "parenttype": LOCATION}):
			frappe.msgprint(_("{0} can now see every location.").format(user), indicator="orange")


def delete_location_permissions(location: str):
	"""A deleted location takes its User Permissions with it, desk made ones too (AC-15)."""
	rows = frappe.get_all(
		USER_PERMISSION, filters={"allow": LOCATION, "for_value": location}, fields=["name", "user"]
	)
	for row in rows:
		frappe.delete_doc(USER_PERMISSION, row.name, ignore_permissions=True)
	_clear_permission_cache({row.user for row in rows})


def _owned_permissions(location: str) -> list[frappe._dict]:
	return frappe.get_all(
		USER_PERMISSION,
		filters={"allow": LOCATION, "for_value": location, "apply_to_all_doctypes": 1},
		fields=["name", "user", "is_default"],
		order_by="creation asc",
	)


def _insert_permission(user: str, location: str, is_default: int):
	frappe.get_doc(
		{
			"doctype": USER_PERMISSION,
			"user": user,
			"allow": LOCATION,
			"for_value": location,
			"apply_to_all_doctypes": 1,
			"is_default": is_default,
		}
	).insert(ignore_permissions=True)


def _clear_permission_cache(users):
	from frappe_books.commerce.pos_profiles import clear_allowed_profiles

	for user in users:
		frappe.cache.hdel("user_permissions", user)
	clear_allowed_profiles()


def boot_block() -> dict:
	"""What /books needs to show the location fields, filters and picker (spec 0029 decision)."""
	try:
		return {
			"enabled": tracking_enabled(),
			"limited": is_limited(),
			"default": user_default_location(),
		}
	except Exception:
		# The boot must never fail over this; the screens treat a missing block as tracking off.
		frappe.log_error(title="Books locations boot")
		return {"enabled": False, "limited": False, "default": None}


# The backfill of spec 0029 AC-18: run once tracking is turned on, never at upgrade, so a one shop site's
# history isn't put at that shop before a second one exists.
BACKFILL_JOB = "frappe_books.accounting.locations.backfill_locations"
BACKFILL_CHUNK = 500
BACKFILL_SAVEPOINT = "books_location_backfill"
LEDGER = "Books Ledger Entry"
SALES_INVOICE = "Books Sales Invoice"
INVOICES = (SALES_INVOICE, "Books Purchase Invoice")
PAYMENT = "Books Payment"
JOURNAL_ENTRY = "Books Journal Entry"
# The documents whose header location is the location of every ledger row they post.
HEADER_DOCTYPES = (*INVOICES, "Books Expense", PAYMENT)
STOCK_DOCTYPES = ("Books Shipment", "Books Purchase Receipt", "Books Stock Movement")
SHIFT_DOCTYPES = ("Books Pos Opening Shift", "Books Pos Closing Shift")


def queue_backfill(settings):
	"""Turning tracking on (again) fills in the locations history can be given (spec 0029 AC-1, AC-18)."""
	if settings.enable_location_tracking and settings.has_value_changed("enable_location_tracking"):
		frappe.enqueue(
			BACKFILL_JOB,
			queue="long",
			timeout=3600,
			enqueue_after_commit=True,
			job_id="books_location_backfill",
			deduplicate=True,
		)


def backfill_locations():
	"""Give history a location where it can be worked out (spec 0029 AC-18).

	Only empty values are filled, so it can run again safely; the rest shows as "No location". Submitted and
	cancelled documents alike are written with `frappe.db.set_value`, in chunks with a commit after each.
	"""
	if not tracking_enabled() or frappe.db.count(LOCATION) < 2:
		return
	_backfill_pos_invoices()
	_backfill_stock_postings()
	_backfill_invoices_from_transfers()
	_backfill_payments()
	_backfill_cash_journals()
	_backfill_ledger_rows()


def _backfill_pos_invoices():
	"""Step 1: a POS sale is at its profile's location, as AC-4 sets it today."""
	from frappe_books.commerce.pos_profiles import invoice_profile, profile_value

	rows = frappe.get_all(
		SALES_INVOICE,
		filters={**_unlocated_filters(), "is_pos": 1},
		fields=["name", "pos_profile"],
		order_by="creation asc",
	)

	def stamp(row):
		_stamp(SALES_INVOICE, row.name, profile_value(invoice_profile(row), "inventory"))

	_in_chunks(rows, stamp)


def _backfill_stock_postings():
	"""Step 2: a stock posting is at the locations its stock ledger entries moved stock (AC-8)."""
	for doctype in STOCK_DOCTYPES:
		_in_chunks(
			_unlocated_vouchers(doctype), lambda name, doctype=doctype: _stamp_stock_posting(doctype, name)
		)


def _stamp_stock_posting(doctype, name):
	from frappe_books.accounting import ledger
	from frappe_books.inventory import stock_posting, valuation

	docstatus = frappe.db.get_value(doctype, name, "docstatus")
	if docstatus == 2:
		# A cancelled one's stock ledger entries are gone, so its item rows say where it moved stock.
		_stamp_ledger(doctype, name, _row_location(doctype, name))
		return
	shares = valuation.transaction_location_values(frappe._dict(doctype=doctype, name=name))
	located = {location for location, share in shares.items() if location and share}
	if len(located) == 1:
		_stamp_ledger(doctype, name, located.pop())
	elif len(located) > 1:
		# Posted before the split existed: post it again the way `_repost` does, one pair per location.
		transaction = frappe.get_doc(doctype, name)
		ledger.delete_entries(transaction)
		stock_posting._post_stock_value(transaction)


def _row_location(doctype, name) -> str | None:
	row_doctype, parentfield, fieldnames = ROW_LOCATIONS[doctype]
	rows = frappe.get_all(
		row_doctype,
		filters={"parent": name, "parenttype": doctype, "parentfield": parentfield},
		fields=list(fieldnames),
	)
	values = {row.get(fieldname) for row in rows for fieldname in fieldnames} - {None, ""}
	return values.pop() if len(values) == 1 else None


def _backfill_invoices_from_transfers():
	"""Step 3: an invoice is where its automatic transfer moved its stock (AC-6)."""
	from frappe_books.inventory.invoice_transfer import linked_doctype

	for doctype in INVOICES:
		filters = {**_unlocated_filters(), "make_auto_stock_transfer": 1}
		if frappe.get_meta(doctype).has_field("is_pos"):
			filters["is_pos"] = 0
		names = frappe.get_all(doctype, filters=filters, pluck="name", order_by="creation asc")
		transfer_doctype = linked_doctype(doctype)

		def stamp(name, doctype=doctype, transfer_doctype=transfer_doctype):
			transfers = frappe.get_all(
				transfer_doctype, filters={"back_reference": name, "docstatus": ["!=", 0]}, pluck="name"
			)
			values = {_row_location(transfer_doctype, transfer) for transfer in transfers}
			_stamp(doctype, name, shared_location(values))

		_in_chunks(names, stamp)


def _backfill_payments():
	"""Step 4: a payment is at the location every invoice it settles shares (AC-9)."""
	names = frappe.get_all(PAYMENT, filters=_unlocated_filters(), pluck="name", order_by="creation asc")

	def stamp(name):
		references = frappe.get_all(
			"Books Payment For",
			filters={"parent": name, "parenttype": PAYMENT},
			fields=["reference_type", "reference_name"],
		)
		values = [
			frappe.db.get_value(row.reference_type, row.reference_name, "location")
			for row in references
			if row.reference_type in INVOICES and row.reference_name
		]
		_stamp(PAYMENT, name, shared_location(values))

	_in_chunks(names, stamp)


def _backfill_cash_journals():
	"""Step 5: a shift's cash journal is at its profile's location (AC-7)."""
	from frappe_books.commerce.pos_profiles import normalise, profile_value

	shifts = [
		row
		for doctype in SHIFT_DOCTYPES
		for row in frappe.get_all(
			doctype,
			filters={"journal_entry": ["is", "set"]},
			fields=["journal_entry", "pos_profile"],
			order_by="creation asc",
		)
	]

	def stamp(shift):
		if location := profile_value(normalise(shift.pos_profile), "inventory"):
			frappe.db.set_value(
				"Books Journal Entry Account",
				{"parent": shift.journal_entry, "parenttype": JOURNAL_ENTRY, "location": ["is", "not set"]},
				"location",
				location,
				update_modified=False,
			)

	_in_chunks(shifts, stamp)


def _backfill_ledger_rows():
	"""Step 6: each document's ledger rows take its location; a journal's only when its rows agree."""
	for doctype in HEADER_DOCTYPES:
		_in_chunks(
			_unlocated_vouchers(doctype),
			lambda name, doctype=doctype: _stamp_ledger(
				doctype, name, frappe.db.get_value(doctype, name, "location")
			),
		)

	def stamp_journal(name):
		rows = frappe.get_all(
			"Books Journal Entry Account",
			filters={"parent": name, "parenttype": JOURNAL_ENTRY},
			pluck="location",
		)
		_stamp_ledger(JOURNAL_ENTRY, name, shared_location(rows))

	_in_chunks(_unlocated_vouchers(JOURNAL_ENTRY), stamp_journal)


def _unlocated_filters() -> dict:
	return {"docstatus": ["!=", 0], "location": ["is", "not set"]}


def _unlocated_vouchers(doctype) -> list[str]:
	return frappe.get_all(
		LEDGER,
		filters={"voucher_type": doctype, "location": ["is", "not set"]},
		pluck="voucher_no",
		distinct=True,
		order_by="voucher_no asc",
	)


def _stamp(doctype, name, location):
	if location:
		frappe.db.set_value(doctype, name, "location", location, update_modified=False)


def _stamp_ledger(doctype, name, location):
	"""Fill the empty ledger rows of a document, reverted ones too, so a cancelled document stays whole."""
	if location:
		frappe.db.set_value(
			LEDGER,
			{"voucher_type": doctype, "voucher_no": name, "location": ["is", "not set"]},
			"location",
			location,
			update_modified=False,
		)


def _in_chunks(items, stamp):
	for start in range(0, len(items), BACKFILL_CHUNK):
		for item in items[start : start + BACKFILL_CHUNK]:
			_stamp_one(stamp, item)
		_commit()


def _stamp_one(stamp, item):
	"""One document that fails, say a split shipment that can't post again, is undone and logged; the rest of
	the job still runs (spec 0029 AC-18). Left empty, it shows as "No location" and a later run tries again."""
	frappe.db.savepoint(BACKFILL_SAVEPOINT)
	try:
		stamp(item)
	except Exception:
		frappe.db.rollback(save_point=BACKFILL_SAVEPOINT)
		name = item.get("journal_entry") or item.get("name") if isinstance(item, dict) else item
		frappe.log_error(title=f"Books location backfill: {name}")
	else:
		frappe.db.release_savepoint(BACKFILL_SAVEPOINT)


def _commit():
	# A long job on a big site: each chunk is kept, so a failure part way loses at most one chunk.
	frappe.db.commit()  # nosemgrep
