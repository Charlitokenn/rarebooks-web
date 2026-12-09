"""The Lipa Namba fallback (specs 0034 and 0035): how a Tanzanian site pays by M-Pesa when ClickPesa checkout fails.

The payment details live only in Books Lipa Namba Settings on the control site (spec 0035 AC-5). Each site keeps
a checked copy of the payment image and the details, sent in the signed `get_state` answer, so the panel still
shows while the control site is down (AC-9, AC-10).
"""

import base64
import binascii
import glob
import hashlib
import os
import re
import tempfile
import time
from urllib.parse import quote, urlsplit

import frappe
from frappe import _

CURRENCY = "TZS"
PROVIDER = "ClickPesa"
# The phases where a payment can't be taken, as `start_checkout` refuses them (spec 0034 AC-4).
NOT_PAYABLE_PHASES = ("unmanaged", "exempt", "active")
# Spec 0035 AC-8: the `get_state` request key and answer block.
REQUEST_KEY = "lipa_namba_hash"
BLOCK_KEY = "lipa_namba"
# Spec 0035 AC-9: the checks before a cached image is written.
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
MAX_BASE64_LENGTH = 2_800_000
FILE_PREFIX = "books-lipa-namba-"
TEMP_PREFIX = f"{FILE_PREFIX}tmp-"
# A temp file this old is a crash leftover; a younger one may be another pull writing right now.
TEMP_MAX_AGE_SECONDS = 600
# The last hash a disk error kept from being written, so a full disk logs once a day, not on every pull.
WRITE_FAILED_KEY = "books_lipa_namba_write_failed"
TEXT_LENGTH = 140


def is_offered(clock, provider: str | None) -> bool:
	"""Only a ClickPesa site that could start a checkout now gets the fallback (spec 0035 AC-1)."""
	if provider != PROVIDER or clock.phase in NOT_PAYABLE_PHASES:
		return False
	return not clock.subscription_starts_on and not clock.first_payment_overdue


def details(clock, provider: str | None, plans: list[dict] | None) -> dict | None:
	"""The `lipa_namba` block of `get_subscription`, or None when the fallback doesn't apply (spec 0035 AC-1).

	`plans` is the validated plans cache, before it is cut to the offered plans. Everything comes from the
	cached Books Subscription fields, so it works with the control site down (AC-10). Without an image by the
	AC-2 test, `image_url`, `alt`, `number` and `account_name` are None and the page asks people to contact
	us instead (AC-3).
	"""
	if not is_offered(clock, provider):
		return None
	facts = clock.facts
	amount = yearly_amount(plans) or facts.last_yearly_price or None
	amount_text = f"{CURRENCY} {amount:,}" if amount else None
	image = has_image(facts)
	whatsapp = facts.lipa_namba_whatsapp or None
	return {
		"image_url": facts.lipa_namba_image_url if image else None,
		"alt": _("Lipa Namba {0}, {1}").format(facts.lipa_namba_number, facts.lipa_namba_account_name or "")
		if image
		else None,
		"number": facts.lipa_namba_number if image else None,
		"account_name": facts.lipa_namba_account_name if image else None,
		"amount": amount,
		"amount_text": amount_text,
		"currency": CURRENCY,
		"whatsapp_url": whatsapp_url(whatsapp, amount_text) if whatsapp else None,
		# Read directly: the support chat boot block exists only when chat is on (AC-4).
		"support_email": frappe.conf.get("books_support_email") or None,
	}


def yearly_amount(plans: list[dict] | None) -> int | None:
	"""The ClickPesa Yearly price in whole TZS, or None when the plans hold none (AC-6)."""
	for plan in plans or []:
		if (plan.get("provider"), plan.get("billing_period")) != (PROVIDER, "Yearly"):
			continue
		amount = plan.get("amount")
		if isinstance(amount, int | float) and not isinstance(amount, bool) and amount > 0:
			return round(amount)
	return None


def has_image(facts) -> bool:
	"""Spec 0035 AC-2: the hash, URL and number are set and the cached file is on disk."""
	if not (facts.lipa_namba_image_hash and facts.lipa_namba_image_url and facts.lipa_namba_number):
		return False
	return os.path.exists(file_path(facts.lipa_namba_image_url))


def whatsapp_url(number: str | None, amount_text: str | None) -> str | None:
	"""`https://wa.me/<number>?text=<message>`, the message in the user's language, UTF 8 percent encoded (AC-4).

	Only the digits of the number go in the path, so a stored value can never change the link; None without any.
	"""
	digits = re.sub(r"\D", "", number or "")
	if not digits:
		return None
	site = site_host()
	if amount_text:
		message = _("I paid {0} by Lipa Namba for {1}. My confirmation message:").format(amount_text, site)
	else:
		message = _("I paid by Lipa Namba for {0}. My confirmation message:").format(site)
	return f"https://wa.me/{digits}?text={quote(message, safe='')}"


def site_host() -> str:
	"""The site's public host, which names its Books Hosted Site on the control site (AC-4).

	Never `get_url()`, which can be the request's own host.
	"""
	from frappe_books.subscription.onboarding import _primary_host

	primary = _primary_host()
	return (urlsplit(primary).hostname if primary else None) or frappe.local.site


def request_hash(facts) -> str | None:
	"""The `lipa_namba_hash` a ClickPesa site sends in `get_state` (AC-8): a refused hash first, so the same bad
	image isn't sent again, else the cached hash while its file exists, else None to ask for the image."""
	if facts.lipa_namba_refused_hash:
		return facts.lipa_namba_refused_hash
	if facts.lipa_namba_image_hash and has_image(facts):
		return facts.lipa_namba_image_hash
	return None


def sync(block) -> bool:
	"""Apply the `lipa_namba` block of a verified `get_state` answer. Returns whether the fields changed.

	A missing or malformed block changes nothing; only `enabled: false` clears the fields and the files (AC-9).
	A bad image keeps the previous copy and stores its hash as refused; the pull never fails for it.
	"""
	from frappe_books.subscription.state import save_lipa_namba

	if not isinstance(block, dict) or not isinstance(block.get("enabled"), bool):
		return False
	if not block["enabled"]:
		changed = save_lipa_namba(None, None)
		_clean_after_commit()
		return changed

	text = {key: _text(block.get(key)) for key in ("number", "account_name", "whatsapp_number")}
	if not isinstance(block.get("hash"), str) or not HASH_PATTERN.match(block["hash"]) or not text["number"]:
		return False
	values = {**text, "hash": block["hash"]}
	file_url = refused = None
	if "image" in block:
		try:
			file_url = store_image(block["hash"], block["image"])
		except OSError:
			# A full or unwritable disk is not a bad image: keep the old copy and don't refuse the hash, so the
			# next pull asks again. The pull itself must still commit the state (AC-9).
			_log_write_failed(block["hash"])
		else:
			if not file_url:
				refused = block["hash"]
				if frappe.db.get_single_value("Books Subscription", "lipa_namba_refused_hash") != refused:
					# One error per refused hash (AC-9).
					frappe.log_error("Books billing: Lipa Namba image refused", refused, defer_insert=True)
	changed = save_lipa_namba(values, file_url, refused)
	if file_url or changed:
		_clean_after_commit()
	return changed


def store_image(expected_hash: str, encoded) -> str | None:
	"""Check the sent image and write it as a plain public file; its `/files/...` URL, or None when refused.

	Nothing sent beyond the bytes is trusted: the extension comes from the byte signature (AC-9). A plain file
	with no File document, so the lock's doc event never fires and a locked site can still update it.
	"""
	if not isinstance(encoded, str) or len(encoded) > MAX_BASE64_LENGTH:
		return None
	try:
		content = base64.b64decode(encoded, validate=True)
	except (binascii.Error, ValueError):
		return None
	if hashlib.sha256(content).hexdigest() != expected_hash:
		return None
	extension = image_extension(content)
	if not extension:
		return None

	folder = files_folder()
	os.makedirs(folder, exist_ok=True)
	name = f"{FILE_PREFIX}{expected_hash[:12]}.{extension}"
	descriptor, temporary = tempfile.mkstemp(prefix=TEMP_PREFIX, dir=folder)
	try:
		with os.fdopen(descriptor, "wb") as file:
			file.write(content)
			file.flush()
			os.fsync(file.fileno())
		# mkstemp makes the file readable by its owner only; the web server serves it to everyone.
		os.chmod(temporary, 0o644)
		os.replace(temporary, os.path.join(folder, name))
	except BaseException:
		if os.path.exists(temporary):
			os.remove(temporary)
		raise
	return f"/files/{name}"


def image_extension(content: bytes) -> str | None:
	"""`jpg`, `png` or `webp` from the first bytes, else None (AC-9)."""
	if content.startswith(b"\xff\xd8\xff"):
		return "jpg"
	if content.startswith(b"\x89PNG\r\n\x1a\n"):
		return "png"
	if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
		return "webp"
	return None


def files_folder() -> str:
	return os.path.abspath(frappe.get_site_path("public", "files"))


def file_path(file_url: str) -> str:
	"""The disk path of a cached image URL, never outside the public files folder."""
	return os.path.join(files_folder(), os.path.basename(file_url or "") or ".missing")


def remove_old_files():
	"""Delete every cached Lipa Namba file except the current one, leftovers of a crash included (AC-9)."""
	current = frappe.db.get_single_value("Books Subscription", "lipa_namba_image_url")
	keep = file_path(current) if current else None
	for path in glob.glob(os.path.join(files_folder(), f"{FILE_PREFIX}*")):
		if path == keep:
			continue
		try:
			if os.path.basename(path).startswith(TEMP_PREFIX) and _is_recent(path):
				# Another pull may be writing it right now; its os.replace would fail without it.
				continue
			os.remove(path)
		except FileNotFoundError:
			pass


def _is_recent(path: str) -> bool:
	return time.time() - os.path.getmtime(path) < TEMP_MAX_AGE_SECONDS


def _log_write_failed(image_hash: str):
	"""Log a disk error once a day per hash, with its traceback (AC-9)."""
	if frappe.cache.get_value(WRITE_FAILED_KEY) == image_hash:
		return
	frappe.cache.set_value(WRITE_FAILED_KEY, image_hash, expires_in_sec=86400)
	frappe.log_error("Books billing: Lipa Namba image not written", image_hash, defer_insert=True)


def _clean_after_commit():
	"""Only after the commit, so a rolled back write never points at a deleted file (AC-9)."""
	frappe.db.after_commit.add(remove_old_files)


def _text(value) -> str | None:
	if not isinstance(value, str):
		return None
	return value.strip()[:TEXT_LENGTH] or None
