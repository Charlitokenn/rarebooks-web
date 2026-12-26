"""What search engines may list, what a shared link shows, and the small copy of each picture it uses (spec 0047).

The pages are drawn for guests, so the tags and facts hold only what the same page already shows. The copies are
made by a background job after the save: chat apps skip heavy pictures, and no save may wait for one or fail over it.
"""

import json
import re
import time
from contextlib import contextmanager, suppress
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

import frappe
from frappe import _
from frappe.utils import fmt_money
from frappe.utils.data import get_number_format
from frappe.www import robots
from markupsafe import Markup
from PIL import Image, ImageFile, ImageOps
from rq.timeouts import JobTimeoutException

from frappe_books.store import images, pages
from frappe_books.store.catalogue import get_catalogue, is_listed
from frappe_books.store.settings import DOCTYPE as SETTINGS
from frappe_books.store.settings import share_source
from frappe_books.subscription import address, clock
from frappe_books.subscription.lock import SiteLockedError

ITEM = "Books Item"

# The pages a search engine may keep and a shared link describes; every other page stays out of search (AC-2).
FINDABLE_KINDS = ("home", "group", "item", "policies")
CLOSED_KIND = "closed"
DESCRIPTION_LENGTH = 200
SCHEMA = "https://schema.org"

# The sitemap format's own limit (AC-5).
MAX_ADDRESSES = 50_000
# Never a store page or `/files/`: a blocked page's `noindex` is never read (AC-6).
ROBOTS_RULES = """User-agent: *
Disallow: /api/
Disallow: /app/
Disallow: /desk/
Disallow: /books/
Disallow: /login
"""

SHARE_FIELDS = ("share_image", "share_source", "share_width", "share_height")
ITEM_FIELDS = ("store_image", "show_in_store", "item_usage", "has_batch", "has_serial_number", *SHARE_FIELDS)
NO_COPY = {"share_image": None, "share_width": 0, "share_height": 0}
MAX_BYTES = 300 * 1024
MAX_PIXELS = 64_000_000
# The box the picture is fitted to and the JPEG quality, tried in this order (AC-10).
ATTEMPTS = ((1200, 82), (1200, 70), (1200, 60), (800, 60))
# What browsers show in a store. Pillow opens more, some by running another program.
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP")
COPY_PREFIX = "share-"

JOB = "frappe_books.store.sharing.update_share_images"
CATCH_UP_JOB = "frappe_books.store.sharing.update_missing_share_images"
CATCH_UP_SECONDS = 20 * 60
LOG_TITLE = "Books store share picture"
# These end a job rather than count against one picture (AC-12).
STOP_ERRORS = (JobTimeoutException, SiteLockedError, frappe.InReadOnlyMode)


class BadPicture(Exception):
	"""The picture will never make a copy, however often it is tried."""


# What can be found


def is_findable() -> bool:
	"""Whether search engines may list the store: open, and asked for on its final address (AC-1)."""
	if pages.root_state() != pages.OPEN:
		return False
	if not clock.is_managed():
		return True
	return bool(address.primary_host()) and not address.on_temporary_address()


def sitemap() -> str:
	"""Every page a search engine may keep, as the sitemap format has it (AC-5)."""
	store = pages.shell()["store"]
	rows = get_catalogue()
	groups = {row["item_group"] for row in rows}
	paths = ["/"]
	paths += [pages.group_path(group) for group in pages.sorted_groups(groups - {None})]
	if None in groups:
		paths.append(pages.group_path(None))
	paths += [policy["url"] for policy in store["policies"]]
	paths += [pages.item_path(row["name"]) for row in rows]
	entries = "".join(
		f"<url><loc>{escape(store['url'] + path)}</loc></url>\n" for path in paths[:MAX_ADDRESSES]
	)
	return (
		'<?xml version="1.0" encoding="UTF-8"?>\n'
		f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}</urlset>\n'
	)


def robots_txt() -> str:
	"""The text an admin typed, else the store's own rules, with the sitemap's address while findable (AC-6)."""
	text = robots.get_context(frappe._dict())["robots_txt"] or ROBOTS_RULES
	if not is_findable():
		return text
	line = f"Sitemap: {pages.shell()['store']['url']}/sitemap.xml"
	if line in (typed.strip() for typed in text.splitlines()):
		return text
	return f"{text.rstrip()}\n\n{line}\n"


# The words and facts of a page


def head(kind: str, page: dict) -> dict:
	"""The values `head_tags.html` draws for a page. `kind` is the first part of its address, `home` or `closed`;
	any other kind only stays out of search (AC-2, AC-3, AC-7)."""
	store = page["store"]
	if kind == CLOSED_KIND:
		return {"noindex": True, "preview": _preview(store, store["name"], store["share_image"])}
	if kind not in FINDABLE_KINDS:
		return {"noindex": True}

	title, description = _words(kind, page)
	own = page.get("share_image")
	preview = _preview(store, title, own or store["share_image"], page["item"]["name"] if own else None)
	preview["description"] = description
	if not is_findable():
		return {"noindex": True, "preview": preview}
	canonical = f"{store['url']}{page['path']}"
	if page.get("page_number", 1) > 1:
		canonical += f"?page={page['page_number']}"
	return {
		"noindex": False,
		"canonical": canonical,
		"preview": preview,
		"facts": json_ld(_facts(kind, page)),
	}


def _preview(store: dict, title: str, picture: dict | None, alt: str | None = None) -> dict:
	shown = picture and {
		**picture,
		"url": f"{store['url']}{picture['url']}",
		"alt": alt or store["name"],
	}
	return {"title": title, "picture": shown}


def _words(kind: str, page: dict) -> tuple[str, str]:
	"""The title and description of a shared link (AC-8)."""
	store = page["store"]
	name, tagline = store["name"], store["tagline"]
	if kind == "home":
		return name, shortened(tagline or _("See what {0} sells and order online.").format(name))
	if kind == "group":
		return _titled(page), shortened(_("{0} at {1}.").format(page["heading"], name), tagline)
	if kind == "policies":
		return _titled(page), shortened(page["text"] or _("{0} at {1}.").format(page["heading"], name))
	item = page["item"]
	price = item["price"]
	return (
		f"{item['name']} · {price}" if price else item["name"],
		shortened(
			_("{0} at {1}.").format(price, name) if price else _("Ask for price at {0}.").format(name),
			_("Sold out.") if page["limit"] == 0 else "",
			page["description"] or tagline,
		),
	)


def _titled(page: dict) -> str:
	return pages.page_title(page["heading"], page)


def shortened(*parts: str) -> str:
	"""The parts on one line, cut at a word to at most 200 characters (AC-8)."""
	text = " ".join(" ".join(parts).split())
	if len(text) <= DESCRIPTION_LENGTH:
		return text
	cut = text.rfind(" ", 0, DESCRIPTION_LENGTH)
	return f"{text[: cut if cut > 0 else DESCRIPTION_LENGTH - 1]}…"


def _facts(kind: str, page: dict) -> list[dict]:
	"""The page's facts in schema.org's words (AC-16)."""
	store = page["store"]
	url = f"{store['url']}{page['path']}"
	if kind == "home":
		shop = {"@type": "OnlineStore", "name": store["name"], "url": url}
		if store["logo"]:
			shop["logo"] = f"{store['url']}{store['logo']}"
		if store["social"]:
			shop["sameAs"] = [link["url"] for link in store["social"]]
		return [{"@type": "WebSite", "name": store["name"], "url": url}, shop]
	if kind == "group":
		return [_trail(store, (page["heading"], page["path"]))]
	if kind == "policies":
		return []

	item = page["item"]
	trail = _trail(store, (page["back_label"], page["back_url"]), (item["name"], page["path"]))
	return [trail, _product(page, url)] if page["price"] > 0 else [trail]


def _trail(store: dict, *steps: tuple[str, str]) -> dict:
	return {
		"@type": "BreadcrumbList",
		"itemListElement": [
			{"@type": "ListItem", "position": position, "name": name, "item": f"{store['url']}{path}"}
			for position, (name, path) in enumerate(((store["name"], "/"), *steps), start=1)
		],
	}


def _product(page: dict, url: str) -> dict:
	store, item = page["store"], page["item"]
	product = {"@type": "Product", "name": item["name"], "productID": item["name"], "url": url}
	if item["image"]:
		product["image"] = f"{store['url']}{item['image']}"
	if page["description"]:
		product["description"] = page["description"]
	product["offers"] = {
		"@type": "Offer",
		"url": url,
		"price": plain_amount(page["price"], store["currency"]),
		"priceCurrency": store["currency"],
		"availability": f"{SCHEMA}/{'OutOfStock' if page['limit'] == 0 else 'InStock'}",
		"seller": {"@type": "OnlineStore", "name": store["name"]},
	}
	return product


def plain_amount(amount: Decimal, currency: str) -> str:
	"""`12000` or `12.50`: plain digits with a point, whatever the site's number format, and with the decimals
	`pages.money_text` shows (AC-16)."""
	if amount == amount.to_integral_value():
		return f"{amount:.0f}"
	separator = get_number_format().decimal_separator
	shown = re.search(rf"{re.escape(separator)}(\d+)\D*$", fmt_money(amount, currency=currency))
	return f"{amount:.{len(shown[1]) if separator and shown else 0}f}"


def json_ld(items: list[dict]) -> Markup | None:
	"""The facts as text that is safe inside a `<script>`, which nothing else may build (AC-17)."""
	if not items:
		return None
	text = json.dumps([{"@context": SCHEMA, **item} for item in items], ensure_ascii=False)
	for char in "<>&\u2028\u2029":
		text = text.replace(char, f"\\u{ord(char):04x}")
	return Markup(text)  # nosemgrep: every character that could end the script is escaped above


# Keeping the copies in step, on save


def keep_stored_fields(doc) -> None:
	"""Only the job writes the share fields, so a save puts back what is stored and a new record starts empty
	(AC-14)."""
	before = doc.get_doc_before_save()
	for fieldname in SHARE_FIELDS:
		doc.set(fieldname, before.get(fieldname) if before else None)


def queue_for(doc) -> None:
	"""Ask for the saved record's copy to be made or taken away, when it is out of step (AC-11)."""
	if _needs_work(_state(doc.doctype, doc)):
		_collect(None if doc.doctype == SETTINGS else doc.name)


def _collect(item: str | None) -> None:
	"""Remember an item, or the settings for None, for the one job this request queues once it commits."""
	wanted = frappe.local.flags.setdefault("books_store_share_images", {})
	wanted[item] = True
	# Every time, since a rollback drops the callback and may leave the names. The first to run takes them all.
	frappe.db.after_commit.add(_queue_collected)


def _queue_collected() -> None:
	wanted = frappe.local.flags.pop("books_store_share_images", None)
	if not wanted:
		return
	if frappe.local.flags.books_store_share_queued:
		# An import or a bulk edit commits each row, and a job for each would fill the queue. So one job finds
		# the rest itself, and is not queued again while it waits or runs.
		_queue(CATCH_UP_JOB, job_id=CATCH_UP_JOB, deduplicate=True)
		return
	frappe.local.flags.books_store_share_queued = True
	_queue(JOB, items=[item for item in wanted if item is not None], settings=None in wanted)


def queue_missing() -> None:
	"""Run the daily check once, now (AC-13)."""
	_queue(CATCH_UP_JOB)


def _queue(job: str, **values) -> None:
	try:
		frappe.enqueue(job, queue="long", **values)
	except Exception as error:
		# Not even a log that can't be written may fail what is saved. The daily check catches up.
		with suppress(Exception):
			frappe.log_error(title=LOG_TITLE, message=f"Could not queue: {type(error).__name__}")


# The jobs


def update_share_images(items: list[str], settings: bool = False) -> None:
	"""Job: make each record's copy match its picture (AC-11). A deadlock goes up to Frappe, which runs the job
	again, and the records already done are left alone."""
	for item in [*([None] if settings else []), *items]:
		if _is_locked():
			return
		_update_or_log(item, (*STOP_ERRORS, frappe.QueryDeadlockError, frappe.QueryTimeoutError))


def update_missing_share_images() -> None:
	"""Daily job: every copy that is missing or old, for as long as the time allows (AC-13).

	It looks again until it finds nothing new, since a save while it runs may count on it.
	"""
	stop_at = time.monotonic() + CATCH_UP_SECONDS
	tried = set()
	while left := [item for item in (None, *_items_to_update()) if item not in tried]:
		for item in left:
			if time.monotonic() > stop_at or _is_locked():
				return
			tried.add(item)
			_update_or_log(item, STOP_ERRORS)
		# A fresh transaction, to see what was saved meanwhile.
		frappe.db.rollback()


def _items_to_update() -> list[str]:
	rows = frappe.get_all(
		ITEM,
		or_filters=[
			["store_image", "is", "set"],
			["share_source", "is", "set"],
			["share_image", "is", "set"],
		],
		fields=["name", *ITEM_FIELDS],
		order_by="name",
	)
	return [row.name for row in rows if _needs_work(_state(ITEM, row))]


def _is_locked() -> bool:
	"""`clock.is_locked()` keeps what it first read for the whole job, so a lock pushed meanwhile would not
	stop it (AC-12)."""
	if not clock.is_managed():
		return False
	return clock.SubscriptionClock(frappe.get_doc(clock.DOCTYPE), True, clock.utc_now()).locked


def _update_or_log(item: str | None, stop: tuple) -> None:
	try:
		_update(item)
	except stop:
		raise
	except Exception as error:
		frappe.db.rollback()
		_log(item, error)
		frappe.db.commit()  # nosemgrep


def _update(item: str | None) -> None:
	"""Make, replace or take away one copy. The picture is made before the record is locked, since that is slow."""
	seen = _read(item)
	if not seen or not _needs_work(seen):
		return
	source = seen.source if seen.shown else None
	picture, problem = None, None
	if source:
		try:
			picture = make_picture(_source_bytes(source))
		except BadPicture as error:
			problem = error

	# A fresh transaction whose first read is the lock, so what it sees is what is stored now.
	frappe.db.rollback()
	now = _read(item, for_update=True)
	if not now or (now.source, now.share_source, now.share_image) != (
		seen.source,
		seen.share_source,
		seen.share_image,
	):
		frappe.db.rollback()
		return

	values = {**NO_COPY, "share_source": source}
	if picture:
		content, width, height = picture
		url = now.share_image if _is_same_copy(item, now.share_image, content) else None
		if not url:
			file_name = f"{COPY_PREFIX}{frappe.generate_hash(length=16)}.jpg"
			url = images.save_public(*_record(item), file_name, content)
		values.update({"share_image": url, "share_width": width, "share_height": height})
	if now.share_image and now.share_image != values["share_image"]:
		_drop_copy(item, now.share_image)
	_store(item, values)
	if problem:
		_log(item, problem.__cause__ or problem)
	frappe.db.commit()  # nosemgrep


def _source_bytes(url: str) -> bytes:
	content = images.read_public(url)
	if content is None:
		raise BadPicture("Not a file of this site")
	return content


def _record(item: str | None) -> tuple[str, str]:
	return (SETTINGS, SETTINGS) if item is None else (ITEM, item)


def _read(item: str | None, for_update: bool = False) -> frappe._dict | None:
	if item is None:
		# Every row of the single, since one saved before these fields existed has no `share_source` row to lock.
		return _state(SETTINGS, frappe.db.get_singles_dict(SETTINGS, for_update=for_update))
	row = frappe.db.get_value(ITEM, item, ITEM_FIELDS, as_dict=True, for_update=for_update)
	return _state(ITEM, row) if row else None


def _state(doctype: str, stored) -> frappe._dict:
	"""The picture a record has, the one its copy was made from, and the copy; None for any that is empty."""
	is_item = doctype == ITEM
	return frappe._dict(
		source=(stored.get("store_image") if is_item else share_source(stored)) or None,
		shown=is_listed(stored) if is_item else True,
		share_source=stored.get("share_source") or None,
		share_image=stored.get("share_image") or None,
	)


def _needs_work(state: frappe._dict) -> bool:
	if state.source != state.share_source:
		return bool(state.shown or state.share_image)
	# Records with equal copies share one file, and it can be lost when one drops it just as another takes it.
	return bool(state.share_image) and not images.is_on_disk(state.share_image)


def _store(item: str | None, values: dict) -> None:
	# Not a user's edit, so a form open on the record can still be saved (AC-14).
	if item is None:
		frappe.db.set_single_value(SETTINGS, values, update_modified=False)
	else:
		frappe.db.set_value(ITEM, item, values, update_modified=False)


def _is_same_copy(item: str | None, url: str | None, content: bytes) -> bool:
	doctype, name = _record(item)
	attached = {"file_url": url, "attached_to_doctype": doctype, "attached_to_name": name}
	if not url or not frappe.db.exists("File", attached):
		return False
	try:
		return images.read_public(url) == content
	except OSError:
		return False


def _drop_copy(item: str | None, url: str) -> None:
	"""Take a copy offline without the File hook, which would take every row with the same address (AC-11).

	Equal bytes share one address, so only rows this module named are the record's copy.
	"""
	doctype, name = _record(item)
	frappe.db.delete(
		"File",
		{
			"file_url": url,
			"file_name": ("like", f"{COPY_PREFIX}%"),
			"attached_to_doctype": doctype,
			"attached_to_name": name,
		},
	)
	images.delete_unused(url)


def _log(item: str | None, error: BaseException) -> None:
	doctype, name = _record(item)
	frappe.log_error(
		title=LOG_TITLE,
		message=f"{type(error).__name__}: no small copy was made of the picture of {doctype} {name}.",
	)


# Making the picture


def make_picture(content: bytes) -> tuple[bytes, int, int]:
	"""A small JPEG of the whole picture with its width and height, upright, on white, and with none of the
	photo's own data, which can say where it was taken (AC-10)."""
	try:
		with _whole_files_only(), Image.open(BytesIO(content), formats=FORMATS) as photo:
			if photo.width * photo.height > MAX_PIXELS:
				raise BadPicture("Too many pixels")
			small = _on_white(photo)
	except (BadPicture, MemoryError, JobTimeoutException):
		raise
	except Exception as error:
		raise BadPicture("Not a picture") from error

	data = b""
	for side, quality in ATTEMPTS:
		small.thumbnail((side, side), Image.Resampling.LANCZOS)
		output = BytesIO()
		small.save(output, "JPEG", quality=quality, optimize=True)
		data = output.getvalue()
		if len(data) <= MAX_BYTES:
			break
	return data, small.width, small.height


def _on_white(photo: Image.Image) -> Image.Image:
	if photo.mode.startswith("I;16"):
		# 16 bits of grey, which Pillow would cut off at 255 rather than scale.
		clear = photo.info.get("transparency")
		photo = photo.point(lambda value: value * (1 / 256)).convert("L")
		if clear is not None:
			photo.info["transparency"] = clear >> 8
	# A picture with no alpha of its own can still name one colour as see through.
	if photo.has_transparency_data:
		photo = photo.convert("RGBA")
	elif photo.mode not in ("RGB", "L"):
		photo = photo.convert("RGB")
	# Made small first, since turning or pasting a full size photo takes far more memory.
	side = ATTEMPTS[0][0]
	photo.thumbnail((side, side), Image.Resampling.LANCZOS)
	photo = ImageOps.exif_transpose(photo)
	# A new picture, since Pillow can carry a comment or a place from the old one into the saved file.
	clean = Image.new("RGB", photo.size, "white")
	clean.paste(photo, mask=photo if photo.mode == "RGBA" else None)
	return clean


@contextmanager
def _whole_files_only():
	"""Frappe tells Pillow to fill in what is missing of a cut off photo; here that is a bad picture."""
	before = ImageFile.LOAD_TRUNCATED_IMAGES
	ImageFile.LOAD_TRUNCATED_IMAGES = False
	try:
		yield
	finally:
		ImageFile.LOAD_TRUNCATED_IMAGES = before


# Deleting


def on_file_trash(file, method=None) -> None:
	"""`File` hook, before the one in `images.py`: a copy goes offline with the picture it was made from (AC-15).

	A photo that was already public may be attached elsewhere or to nothing, so records are found by address.
	"""
	url = file.file_url
	if file.is_private or not url:
		return
	records = _records_with(url)
	if not records:
		return
	owner = (file.attached_to_doctype, file.attached_to_name)
	others = frappe.get_all(
		"File",
		filters={"file_url": url, "name": ("!=", file.name)},
		fields=["attached_to_doctype", "attached_to_name"],
	)
	# The next hook takes every row of the same store record with this one.
	in_store = file.attached_to_doctype in images.STORE_DOCTYPES
	is_last = not [
		row for row in others if not (in_store and (row.attached_to_doctype, row.attached_to_name) == owner)
	]
	for item, state in records:
		is_owner = _record(item) == owner
		if state.share_source == url and (is_last or (is_owner and state.source == url)):
			if state.share_image:
				_drop_copy(item, state.share_image)
			_store(item, {**NO_COPY, "share_source": None})
			if item is None:
				_collect(None)  # A deleted banner gives way to the logo's copy.
		elif state.share_image == url and (is_last or is_owner):
			# `share_source` stays, so it is not made again until the picture changes.
			_store(item, NO_COPY)


def _records_with(url: str) -> list[tuple[str | None, frappe._dict]]:
	rows = frappe.get_all(
		ITEM, or_filters={"share_source": url, "share_image": url}, fields=["name", *ITEM_FIELDS]
	)
	found = [(row.name, _state(ITEM, row)) for row in rows]
	found.append((None, _read(None)))
	# The database compares without case; an address must match exactly.
	return [(item, state) for item, state in found if url in (state.share_source, state.share_image)]
