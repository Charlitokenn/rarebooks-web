import frappe
from frappe import _

BOOKS_MODULE = "Frappe Books"


def has_app_permission() -> bool:
	"""Show and open Books for users who can read one of its doctypes."""
	readable = frappe.get_user().get_can_read()
	return bool(frappe.db.exists("DocType", {"module": BOOKS_MODULE, "name": ("in", readable)}))


def check_preview_permission(doc) -> None:
	"""A preview shows what a save would store, so it needs the right to make or edit `doc`."""
	if doc.is_new():
		doc.check_permission("create")
	else:
		frappe.has_permission(doc.doctype, "write", doc=doc.name, throw=True)


# The doctypes whose Users table picks a user: POS profiles (spec 0028) and locations (spec 0029 AC-15).
USERS_TABLE_DOCTYPES = ("Books Location", "Books Pos Profile")


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_users(
	doctype: str,
	txt: str,
	searchfield: str,
	start: int,
	page_len: int,
	filters: list | dict | None = None,
	**kwargs,
) -> list[frappe._dict]:
	"""The user picker of a Users table: enabled staff users, by email or name.

	Frappe's own user search reads through `get_list`, which shows a user who is not a System Manager only
	themselves. So it is gated on the right to edit a table that picks users, and reads with `get_all`.
	"""
	if not any(frappe.has_permission(parent, "write") for parent in USERS_TABLE_DOCTYPES):
		frappe.throw(_("You are not allowed to pick users."), frappe.PermissionError)
	pattern = f"%{txt}%"
	return frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]},
		or_filters=[["name", "like", pattern], ["full_name", "like", pattern]],
		fields=["name", "full_name as description"],
		order_by="name asc",
		limit_start=start,
		limit_page_length=page_len,
	)
