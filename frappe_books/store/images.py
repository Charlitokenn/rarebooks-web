"""Public copies of store images, so guests can load them (spec 0040 AC-9).

A logo, banner or item image is usually a private File. The store needs a URL a guest can load, so a save
makes a public copy of the file and stores its URL, and leaves the private original untouched.

Frappe keeps the bytes of a rolled back File when another File has the same content hash, and the
private original always has; a rollback to a savepoint runs no callbacks at all. So every public path
written here is remembered, and `discard_orphans()` deletes any that no File row points to any more.
"""

import os

import frappe
from frappe import _

from frappe_books.subscription.lock import SiteLockedError

# A store limit below the site's own upload limit (AC-9).
MAX_BYTES = 5 * 1024 * 1024

# Refusals that must stop the whole request rather than count as a bad image: the site lock, and the
# database's own read only or transaction errors, which a savepoint can't recover from (AC-8).
ABORT_ERRORS = (SiteLockedError, frappe.InReadOnlyMode, frappe.QueryDeadlockError, frappe.QueryTimeoutError)

PUBLIC_PREFIX = "/files/"


class StoreImageError(frappe.ValidationError):
	pass


def failure_message() -> str:
	return _("The image could not be prepared for the online store.")


def image_kind(content: bytes) -> str | None:
	"""The file extension for a JPEG, PNG or WebP, read from the content itself; None for anything else."""
	if content.startswith(b"\xff\xd8\xff"):
		return "jpg"
	if content.startswith(b"\x89PNG\r\n\x1a\n"):
		return "png"
	if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
		return "webp"
	return None


def public_url(doc, url: str | None) -> str | None:
	"""A URL guests can load for the image at `url`, attached to `doc`; None when there is no image.

	A file that is already public is kept as it is. A private one is copied into a new public File. Any
	failure refuses the save with one message, and the save's own rollback takes the copy with it.
	"""
	if not url:
		return None
	messages = len(frappe.message_log)
	try:
		source = _readable_file(url)
		if not source.is_private:
			return source.file_url
		return _copy(doc, source)
	except ABORT_ERRORS:
		raise
	except Exception:
		frappe.log_error(title="Books store image")
	# Whatever File added to the message log would otherwise show beside the one refusal (AC-8).
	del frappe.message_log[messages:]
	frappe.throw(failure_message(), StoreImageError)


def _readable_file(url: str):
	"""The File at `url` that the user may read, so a URL alone can't make someone else's file public."""
	for name in frappe.get_all("File", filters={"file_url": url, "is_folder": 0}, pluck="name"):
		if frappe.has_permission("File", "read", doc=name):
			return frappe.get_doc("File", name)
	raise StoreImageError(f"No readable File for {url}")


def _copy(doc, source) -> str:
	content = source.get_content()
	# Text such as an SVG comes back as str, and is never a store image.
	if not isinstance(content, bytes):
		raise StoreImageError("Not a binary image")
	kind = image_kind(content)
	if not kind:
		raise StoreImageError("Not a JPEG, PNG or WebP")
	if len(content) > MAX_BYTES:
		raise StoreImageError("Larger than the store limit")

	stem = os.path.splitext(source.file_name or "")[0] or "store-image"
	copy = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{stem}.{kind}",
			"content": content,
			"is_private": 0,
			# No field, so the copy never clashes with the private upload Frappe attached to it.
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
		}
	)
	copy.insert(ignore_permissions=True)
	_remember(copy.file_url)
	return copy.file_url


def _remember(url: str) -> None:
	written = frappe.local.flags.setdefault("books_store_image_copies", [])
	# Every time: a commit drops the callbacks, and a job may commit between two copies. Running it
	# twice is harmless.
	frappe.db.after_rollback.add(discard_orphans)
	if url not in written:
		written.append(url)


def discard_orphans() -> None:
	"""Delete the public copies written in this request that no File row points to, after a rollback."""
	written = frappe.local.flags.get("books_store_image_copies") or []
	for url in list(written):
		if frappe.db.exists("File", {"file_url": url}):
			continue
		written.remove(url)
		path = _public_path(url)
		if path and os.path.isfile(path):
			os.remove(path)


def _public_path(url: str) -> str | None:
	if not url.startswith(PUBLIC_PREFIX):
		return None
	name = url[len(PUBLIC_PREFIX) :]
	if not name or "/" in name or name in (".", ".."):
		return None
	return frappe.get_site_path("public", "files", name)
