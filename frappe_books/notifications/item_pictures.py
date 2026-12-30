"""The small private copies of an item's picture that a push shows (spec 0052 AC-6, AC-7).

A push carries only an address on this site. The service worker loads it with its user's sign in, and each
request checks that the user may read the item, so a private photo stays private.
"""

import hashlib
from urllib.parse import quote

import frappe
from frappe import _
from rq.timeouts import JobTimeoutException
from werkzeug.wrappers import Response

from frappe_books.store import pictures

ITEM = "Books Item"
METHOD = "/api/method/frappe_books.notifications.item_picture"
SIZES = {"small": pictures.PUSH_SMALL, "wide": pictures.PUSH_WIDE}
CACHE_SECONDS = 3600
# Any other address is on another site, and is never fetched.
OWN_FILES = ("/files/", "/private/files/")


@frappe.whitelist(methods=["GET"])
def item_picture(item: str, size: str) -> Response:
	"""A small copy of the item's picture, for a signed in user who may read the item."""
	frappe.has_permission(ITEM, "read", throw=True)
	if size not in SIZES or not frappe.db.exists(ITEM, item):
		_not_found()
	# Before the cache is read, on every request.
	frappe.has_permission(ITEM, "read", doc=item, throw=True)
	copies = _copies(frappe.db.get_value(ITEM, item, "image"))
	if not copies:
		_not_found()
	response = Response(copies[size], content_type="image/webp")
	response.headers["Content-Disposition"] = "inline"
	response.headers["Cache-Control"] = "no-store"
	response.headers["X-Content-Type-Options"] = "nosniff"
	return response


def picture_address(item: str, image: str | None) -> str | None:
	"""Where a push finds the item's picture, once both copies are made, so the first device doesn't wait."""
	return f"{METHOD}?item={quote(item, safe='')}" if _copies(image) else None


def _copies(image: str | None) -> dict[str, bytes] | None:
	"""Both copies of the picture at `image`, kept for an hour under its address, so a changed picture is never
	served from an old copy. None for a picture that can't be used."""
	if not image or not image.startswith(OWN_FILES):
		return None
	digest = hashlib.sha256(image.encode()).hexdigest()
	keys = {size: f"books_push_picture:{digest}:{size}" for size in SIZES}
	kept = {size: frappe.cache.get_value(key, expires=True) for size, key in keys.items()}
	if all(kept.values()):
		return kept
	try:
		made = _make(image)
	except JobTimeoutException:
		raise
	except Exception:
		# A photo that is gone or broken leaves out the picture only (AC-6).
		return None
	if made:
		for size, key in keys.items():
			frappe.cache.set_value(key, made[size], expires_in_sec=CACHE_SECONDS)
	return made


def _make(image: str) -> dict[str, bytes] | None:
	name = frappe.db.get_value("File", {"file_url": image, "is_folder": 0})
	content = frappe.get_doc("File", name).get_content() if name else None
	# Text such as an SVG comes back as str.
	if not isinstance(content, bytes):
		return None
	made = pictures.make_copies(content, *SIZES.values())
	return {size: data for size, (data, _width, _height) in zip(SIZES, made, strict=True)}


def _not_found():
	frappe.throw(_("Not found."), frappe.DoesNotExistError)
