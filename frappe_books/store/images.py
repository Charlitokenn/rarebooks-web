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

from frappe_books.store.catalogue import clear_catalogue
from frappe_books.subscription.lock import SiteLockedError

# A store limit below the site's own upload limit (AC-9).
MAX_BYTES = 5 * 1024 * 1024

# Refusals that must stop the whole request rather than count as a bad image: the site lock, and the
# database's own read only or transaction errors, which a savepoint can't recover from (AC-8).
ABORT_ERRORS = (SiteLockedError, frappe.InReadOnlyMode, frappe.QueryDeadlockError, frappe.QueryTimeoutError)

PUBLIC_PREFIX = "/files/"
# The records public copies are attached to.
STORE_DOCTYPES = ("Books Item", "Books Store Settings")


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


def public_url(doc, url: str | None, label: str | None = None) -> str | None:
	"""A URL guests can load for the image at `url`, attached to `doc`; None when there is no image.

	A file that is already public is kept as it is. A private one is copied into a new public File. Any
	failure refuses the save with one message, led by the field's `label` when given, and the save's own
	rollback takes the copy with it.
	"""
	if not url:
		return None
	messages = list(frappe.message_log)
	try:
		source = _readable_file(url)
		if not source.is_private:
			return source.file_url
		return _copy(doc, source)
	except ABORT_ERRORS:
		raise
	except Exception:
		frappe.log_error(title="Books store image")
	finally:
		# What File adds would show beside the one refusal (AC-8), and on a new record it clears the log.
		frappe.local.message_log = messages
	message = failure_message()
	frappe.throw(f"{label}: {message}" if label else message, StoreImageError)


def is_usable(url: str | None) -> bool:
	"""Whether a save could make the image at `url` public, for a value the user didn't pick (AC-11)."""
	if not url:
		return False
	messages = list(frappe.message_log)
	try:
		source = _readable_file(url)
		if source.is_private:
			_image_content(source)
	except Exception:
		return False
	finally:
		frappe.local.message_log = messages
	return True


def _readable_file(url: str):
	"""The File at `url` that the user may read, so a URL alone can't make someone else's file public."""
	for name in frappe.get_all("File", filters={"file_url": url, "is_folder": 0}, pluck="name"):
		if frappe.has_permission("File", "read", doc=name):
			return frappe.get_doc("File", name)
	raise StoreImageError(f"No readable File for {url}")


def _image_content(source) -> tuple[bytes, str]:
	"""The bytes and extension of a File the store can show; raises for anything else."""
	content = source.get_content()
	# Text such as an SVG comes back as str, and is never a store image.
	if not isinstance(content, bytes):
		raise StoreImageError("Not a binary image")
	kind = image_kind(content)
	if not kind:
		raise StoreImageError("Not a JPEG, PNG or WebP")
	if len(content) > MAX_BYTES:
		raise StoreImageError("Larger than the store limit")
	return content, kind


def _copy(doc, source) -> str:
	content, kind = _image_content(source)
	stem = os.path.splitext(source.file_name or "")[0] or "store-image"
	return save_public(doc.doctype, doc.name, f"{stem}.{kind}", content)


def save_public(doctype: str, name: str, file_name: str, content: bytes) -> str:
	"""The URL of a new public File holding `content`, attached to the record; a rollback takes it away."""
	copy = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"content": content,
			"is_private": 0,
			# No field, so the copy never clashes with the private upload Frappe attached to it.
			"attached_to_doctype": doctype,
			"attached_to_name": name,
		}
	)
	try:
		copy.insert(ignore_permissions=True)
	finally:
		# The bytes are written before the row, so an insert that fails may leave them too.
		if copy.file_url:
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
	written = frappe.local.flags.get("books_store_image_copies")
	if not written:
		return
	kept = set(frappe.get_all("File", filters={"file_url": ("in", written)}, pluck="file_url"))
	for url in written:
		if url not in kept:
			_delete_public(url)
	written[:] = [url for url in written if url in kept]


def on_file_trash(file, method=None) -> None:
	"""Take a deleted public copy off its record and offline (AC-9).

	Frappe keeps bytes the private original shares, and adds a second File row for a logo or banner. The
	bytes stay while another record still shows the same picture.
	"""
	if file.is_private or not file.file_url or file.attached_to_doctype not in STORE_DOCTYPES:
		return
	attached = {"attached_to_doctype": file.attached_to_doctype, "attached_to_name": file.attached_to_name}
	frappe.db.delete("File", {"file_url": file.file_url, "name": ("!=", file.name), **attached})
	_clear_fields(file)

	delete_unused(file.file_url)


def delete_unused(url: str) -> None:
	"""Once this transaction commits, delete the public bytes at `url` unless a File row still points to them."""

	def delete():
		if not frappe.db.exists("File", {"file_url": url}):
			_delete_public(url)

	frappe.db.after_commit.add(delete)


def read_public(url: str | None) -> bytes | None:
	"""The bytes of the site's own public file at `url`; None for any other address, which is never fetched."""
	path = _public_path(url or "")
	if not path:
		return None
	with open(path, "rb") as file:
		return file.read()


def is_on_disk(url: str) -> bool:
	path = _public_path(url)
	return bool(path) and os.path.isfile(path)


def _clear_fields(file) -> None:
	"""Empty the fields that show the deleted copy, so the store has its placeholder, not a dead link."""
	if file.attached_to_doctype == "Books Item":
		shown = {"name": file.attached_to_name, "store_image": file.file_url}
		if frappe.db.exists("Books Item", shown):
			# Not a user's edit, so a form open on the item can still be saved.
			frappe.db.set_value(
				"Books Item", file.attached_to_name, "store_image", None, update_modified=False
			)
			clear_catalogue()
		return
	for fieldname in ("logo", "banner"):
		if frappe.db.get_single_value("Books Store Settings", fieldname) == file.file_url:
			frappe.db.set_single_value("Books Store Settings", fieldname, None)


def _delete_public(url: str) -> None:
	path = _public_path(url or "")
	if path and os.path.isfile(path):
		os.remove(path)


def _public_path(url: str) -> str | None:
	if not url.startswith(PUBLIC_PREFIX):
		return None
	name = url[len(PUBLIC_PREFIX) :]
	if not name or "/" in name or name in (".", ".."):
		return None
	return frappe.get_site_path("public", "files", name)
