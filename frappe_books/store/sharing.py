"""What search engines may list, what a shared link shows (spec 0047), and the small copies of each picture that
links and pages use (specs 0047 and 0048).

The pages are drawn for guests, so the tags and facts hold only what the same page already shows. The copies are
made by a background job after the save: chat apps skip heavy pictures, cheap phones choke on them, and no save may
wait for one or fail over it.
"""

import json
import re
import time
from collections.abc import Callable
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from decimal import Decimal
from xml.sax.saxutils import escape

import frappe
from frappe import _
from frappe.utils import fmt_money
from frappe.utils.data import get_number_format
from frappe.www import robots
from markupsafe import Markup
from rq.timeouts import JobTimeoutException

from frappe_books.queueing import enqueue_or_fail_fast
from frappe_books.store import images, pages, pictures
from frappe_books.store.catalogue import clear_catalogue, get_catalogue, is_listed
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

JOB = "frappe_books.store.sharing.update_share_images"
CATCH_UP_JOB = "frappe_books.store.sharing.update_missing_share_images"
CATCH_UP_SECONDS = 20 * 60
LOG_TITLE = "Books store small picture"
# These end a job rather than count against one picture (AC-12).
STOP_ERRORS = (JobTimeoutException, SiteLockedError, frappe.InReadOnlyMode)


# The sets of small copies


@dataclass
class Made:
	"""What one photo became: the bytes of each copy by its field, the size fields, and what went wrong on the way
	with only some of the copies."""

	files: dict[str, bytes]
	sizes: dict[str, int]
	problem: Exception | None = None


@dataclass(frozen=True)
class PictureSet:
	"""The copies made from one picture of a record, which are written, emptied and checked together (0048 AC-6).

	`marker` is the field that holds the picture they were made from. `copies` maps the field of each copy to its
	File's prefix and extension; 16 random characters come between, so a new picture always has a new address.
	"""

	name: str
	doctype: str
	source: Callable
	marker: str
	copies: dict[str, tuple[str, str]]
	make: Callable[[bytes], Made]
	sizes: tuple[str, ...] = ()

	@property
	def empty(self) -> dict:
		return {**dict.fromkeys(self.copies), **dict.fromkeys(self.sizes, 0)}


def _share_copy(content: bytes) -> Made:
	made, width, height = pictures.make_picture(content)
	return Made({"share_image": made}, {"share_width": width, "share_height": height})


def _item_copies(content: bytes) -> Made:
	made = _share_copy(content)
	try:
		small, medium = pictures.make_copies(content, pictures.SMALL, pictures.MEDIUM)
	except JobTimeoutException:
		raise
	except Exception as error:
		# Links keep their preview, and the daily job tries the small ones again (0048 AC-6).
		made.problem = error
	else:
		made.files.update({"store_image_small": small[0], "store_image_medium": medium[0]})
	return made


def _logo_copy(content: bytes) -> Made:
	[(made, _width, _height)] = pictures.make_copies(content, pictures.LOGO)
	return Made({"logo_small": made}, {})


def _banner_copies(content: bytes) -> Made:
	small, (large, width, height) = pictures.make_copies(
		content, pictures.BANNER_SMALL, pictures.BANNER_LARGE
	)
	return Made(
		{"banner_small": small[0], "banner_large": large}, {"banner_width": width, "banner_height": height}
	)


SHARE_FILE = ("share-", "jpg")
SHARE_SIZES = ("share_width", "share_height")
ITEM_SET = PictureSet(
	name="item",
	doctype=ITEM,
	source=lambda stored: stored.get("store_image"),
	marker="share_source",
	copies={
		"share_image": SHARE_FILE,
		"store_image_small": ("small-", "webp"),
		"store_image_medium": ("medium-", "webp"),
	},
	sizes=SHARE_SIZES,
	make=_item_copies,
)
SHOP_SHARE_SET = PictureSet(
	name="shared link",
	doctype=SETTINGS,
	source=share_source,
	marker="share_source",
	copies={"share_image": SHARE_FILE},
	sizes=SHARE_SIZES,
	make=_share_copy,
)
LOGO_SET = PictureSet(
	name="logo",
	doctype=SETTINGS,
	source=lambda stored: stored.get("logo"),
	marker="logo_source",
	copies={"logo_small": ("logo-", "webp")},
	make=_logo_copy,
)
BANNER_SET = PictureSet(
	name="banner",
	doctype=SETTINGS,
	source=lambda stored: stored.get("banner"),
	marker="banner_source",
	copies={"banner_small": ("banner-", "webp"), "banner_large": ("banner-", "webp")},
	sizes=("banner_width", "banner_height"),
	make=_banner_copies,
)
SETS = {ITEM: (ITEM_SET,), SETTINGS: (SHOP_SHARE_SET, LOGO_SET, BANNER_SET)}
# The fields the shop's own pictures are in.
SOURCES = {ITEM: ("store_image",), SETTINGS: ("logo", "banner")}
# The fields only the job writes (0047 AC-14, 0048 AC-9).
JOB_FIELDS = {
	doctype: tuple(field for kind in kinds for field in (kind.marker, *kind.copies, *kind.sizes))
	for doctype, kinds in SETS.items()
}
ITEM_FIELDS = (
	*SOURCES[ITEM],
	"show_in_store",
	"item_usage",
	"has_batch",
	"has_serial_number",
	*JOB_FIELDS[ITEM],
)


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
	"""Only the job writes its fields, so a save puts back what is stored and a new record starts empty
	(AC-14)."""
	before = doc.get_doc_before_save()
	for fieldname in JOB_FIELDS[doc.doctype]:
		doc.set(fieldname, before.get(fieldname) if before else None)


def queue_for(doc) -> None:
	"""Ask for the saved record's copies to be made or taken away, when any are out of step (AC-11)."""
	if any(_needs_work(_state(kind, doc)) for kind in SETS[doc.doctype]):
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
		# the rest itself.
		queue_missing()
		return
	frappe.local.flags.books_store_share_queued = True
	_queue(JOB, items=[item for item in wanted if item is not None], settings=None in wanted)


def queue_missing() -> None:
	"""Run the daily check once, now; not queued again while it waits or runs (AC-13, 0048 AC-7)."""
	_queue(CATCH_UP_JOB, job_id=CATCH_UP_JOB, deduplicate=True)


def _queue(job: str, **values) -> None:
	try:
		enqueue_or_fail_fast(job, queue="long", **values)
	except Exception as error:
		# Not even a log that can't be written may fail what is saved. The daily check catches up.
		with suppress(Exception):
			frappe.log_error(title=LOG_TITLE, message=f"Could not queue: {type(error).__name__}")


# The jobs


def update_share_images(items: list[str], settings: bool = False) -> None:
	"""Job: make each record's copies match its pictures (AC-11). A deadlock goes up to Frappe, which runs the job
	again, and the sets already done are left alone."""
	targets = [*(_settings_targets() if settings else []), *((ITEM_SET, item) for item in items)]
	with _clearing_catalogue() as changed:
		for kind, name in targets:
			if _is_locked():
				return
			_update_or_log(
				kind, name, changed, (*STOP_ERRORS, frappe.QueryDeadlockError, frappe.QueryTimeoutError)
			)


def update_missing_share_images() -> None:
	"""Daily job: every copy that is missing or old, for as long as the time allows (AC-13).

	It looks again until it finds nothing new, since a save while it runs may count on it.
	"""
	stop_at = time.monotonic() + CATCH_UP_SECONDS
	tried = set()
	with _clearing_catalogue() as changed:
		while left := [
			(kind, name)
			for kind, name in (*_settings_targets(), *_items_to_update())
			if (kind.name, name) not in tried
		]:
			for kind, name in left:
				if time.monotonic() > stop_at or _is_locked():
					return
				tried.add((kind.name, name))
				_update_or_log(kind, name, changed, STOP_ERRORS)
			# A fresh transaction, to see what was saved meanwhile.
			frappe.db.rollback()


@contextmanager
def _clearing_catalogue():
	"""Drop the kept list once a run is over, however it ends, if it changed an item: the job writes around the
	controller, which would do so (0048, key invariants)."""
	changed = set()
	try:
		yield changed
	finally:
		if ITEM in changed:
			# Before the callback is set, since a rollback drops it, and since a run that was stopped may leave a
			# set half written.
			frappe.db.rollback()
			clear_catalogue()
			frappe.db.commit()  # nosemgrep


def _settings_targets() -> list[tuple[PictureSet, str]]:
	return [(kind, SETTINGS) for kind in SETS[SETTINGS]]


def _items_to_update() -> list[tuple[PictureSet, str]]:
	rows = frappe.get_all(
		ITEM,
		or_filters=[[field, "is", "set"] for field in (*SOURCES[ITEM], ITEM_SET.marker, *ITEM_SET.copies)],
		fields=["name", *ITEM_FIELDS],
		order_by="name",
	)
	return [(ITEM_SET, row.name) for row in rows if _needs_work(_state(ITEM_SET, row))]


def _is_locked() -> bool:
	"""`clock.is_locked()` keeps what it first read for the whole job, so a lock pushed meanwhile would not
	stop it (AC-12)."""
	if not clock.is_managed():
		return False
	return clock.SubscriptionClock(frappe.get_doc(clock.DOCTYPE), True, clock.utc_now()).locked


def _update_or_log(kind: PictureSet, name: str, changed: set, stop: tuple) -> None:
	"""Update one set and note its kind of record in `changed`; any error but `stop` counts against this set only."""
	try:
		if _update(kind, name):
			changed.add(kind.doctype)
	except stop:
		raise
	except Exception as error:
		frappe.db.rollback()
		_log(kind, name, error)
		frappe.db.commit()  # nosemgrep


def _update(kind: PictureSet, name: str) -> bool:
	"""Make, replace or take away the copies of one set; whether it wrote them. They are made before the record is
	locked, since that is slow."""
	seen = _read(kind, name)
	if not seen or not _needs_work(seen):
		return False
	source = seen.source if seen.shown else None
	made, problem = None, None
	if source:
		try:
			made = kind.make(_source_bytes(source))
			problem = made.problem
		except pictures.BadPicture as error:
			problem = error

	# A fresh transaction whose first read is the lock, so what it sees is what is stored now.
	frappe.db.rollback()
	now = _read(kind, name, for_update=True)
	if not now or any(now[key] != seen[key] for key in ("source", "shown", "marker", "copies")):
		frappe.db.rollback()
		return False

	values = {**kind.empty, kind.marker: source}
	if made:
		values.update(made.sizes)
		for field, content in made.files.items():
			values[field] = _kept_or_saved(kind, name, field, now.copies[field], content)
	_drop_copies(kind, name, now.copies, _addresses(kind.doctype, {**now.stored, **values}))
	_store(kind.doctype, name, values)
	if problem:
		_log(kind, name, problem.__cause__ or problem)
	frappe.db.commit()  # nosemgrep
	return True


def _source_bytes(url: str) -> bytes:
	content = images.read_public(url)
	if content is None:
		raise pictures.BadPicture("Not a file of this site")
	return content


def _read(kind: PictureSet, name: str, for_update: bool = False) -> frappe._dict | None:
	stored = _stored(kind.doctype, name, for_update)
	return _state(kind, stored) if stored is not None else None


def _stored(doctype: str, name: str, for_update: bool = False) -> frappe._dict | None:
	if doctype == SETTINGS:
		# Every row of the single, since one saved before a marker existed has no row for it to lock.
		return frappe.db.get_singles_dict(SETTINGS, for_update=for_update)
	return frappe.db.get_value(ITEM, name, ITEM_FIELDS, as_dict=True, for_update=for_update)


def _state(kind: PictureSet, stored) -> frappe._dict:
	"""The picture a set has, the one its copies were made from, and the copies; None for any that is empty."""
	return frappe._dict(
		stored=stored,
		source=kind.source(stored) or None,
		shown=is_listed(stored) if kind.doctype == ITEM else True,
		marker=stored.get(kind.marker) or None,
		copies={field: stored.get(field) or None for field in kind.copies},
	)


def _needs_work(state: frappe._dict) -> bool:
	copies = [url for url in state.copies.values() if url]
	if state.source != state.marker:
		return bool(state.shown or copies)
	# Published before there were small copies, or they failed. Never one taken off the store, which would lose
	# its share picture (0048 AC-7).
	if state.shown and copies and len(copies) < len(state.copies):
		return True
	# Records with equal copies share one file, and it can be lost when one drops it just as another takes it.
	return not all(images.is_on_disk(url) for url in copies)


def _addresses(doctype: str, stored) -> set[str]:
	"""Every picture the record shows, as a source or as a copy of any of its sets. Equal pictures share one
	address, so what one set drops another may still use (0048 AC-8)."""
	fields = (*SOURCES[doctype], *(field for kind in SETS[doctype] for field in kind.copies))
	return {stored.get(field) for field in fields} - {None, ""}


def _store(doctype: str, name: str, values: dict) -> None:
	# Not a user's edit, so a form open on the record can still be saved (AC-14).
	if doctype == SETTINGS:
		frappe.db.set_single_value(SETTINGS, values, update_modified=False)
	else:
		frappe.db.set_value(ITEM, name, values, update_modified=False)


def _kept_or_saved(kind: PictureSet, name: str, field: str, url: str | None, content: bytes) -> str:
	"""The address of the copy in `content`: the one it has at `url` when that is the same picture, else a new
	File's."""
	attached = {"file_url": url, "attached_to_doctype": kind.doctype, "attached_to_name": name}
	if url and frappe.db.exists("File", attached):
		with suppress(OSError):
			if images.read_public(url) == content:
				return url
	prefix, extension = kind.copies[field]
	file_name = f"{prefix}{frappe.generate_hash(length=16)}.{extension}"
	return images.save_public(kind.doctype, name, file_name, content)


def _drop_copies(kind: PictureSet, name: str, copies: dict, used: set[str]) -> None:
	"""Take the copies that nothing on the record uses offline, without the File hook, which would take every row
	with the same address (AC-11).

	Equal bytes share one address, so only rows this set named are its copies.
	"""
	prefixes = tuple({prefix for prefix, _extension in kind.copies.values()})
	for url in {url for url in copies.values() if url} - used:
		attached = {"file_url": url, "attached_to_doctype": kind.doctype, "attached_to_name": name}
		for row in frappe.get_all("File", attached, ["name", "file_name"]):
			if (row.file_name or "").startswith(prefixes):
				frappe.db.delete("File", {"name": row.name})
		images.delete_unused(url)


def _log(kind: PictureSet, name: str, error: BaseException) -> None:
	frappe.log_error(
		title=LOG_TITLE,
		message=f"{type(error).__name__}: a small copy of the {kind.name} picture of {kind.doctype} {name} "
		"was not made.",
	)


# Deleting


def on_file_trash(file, method=None) -> None:
	"""`File` hook, before the one in `images.py`: copies go offline with the picture they were made from, and
	with each other (AC-15, 0048 AC-8).

	A photo that was already public may be attached elsewhere or to nothing, so records are found by address.
	"""
	url = file.file_url
	if file.is_private or not url:
		return
	found = _sets_with(url)
	if not found:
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
	emptied = []
	for kind, name, state in found:
		is_owner = (kind.doctype, name) == owner
		if state.marker == url and (is_last or (is_owner and state.source == url)):
			_store(kind.doctype, name, {**kind.empty, kind.marker: None})
			if kind.doctype == SETTINGS:
				_collect(None)  # A deleted banner gives way to the logo's copy.
		elif url in state.copies.values() and (is_last or is_owner):
			# The marker stays, so they are not made again until the picture changes.
			_store(kind.doctype, name, kind.empty)
		else:
			continue
		emptied.append((kind, name, state))
	# Only once every set is emptied is it known what the record still uses.
	for kind, name, state in emptied:
		used = _addresses(kind.doctype, _stored(kind.doctype, name))
		_drop_copies(kind, name, state.copies, used | {url})
		if kind.doctype == ITEM:
			clear_catalogue()


def _sets_with(url: str) -> list[tuple[PictureSet, str, frappe._dict]]:
	"""Every set that has `url` as a copy, or was made from it."""
	rows = frappe.get_all(
		ITEM,
		or_filters=dict.fromkeys((ITEM_SET.marker, *ITEM_SET.copies), url),
		fields=["name", *ITEM_FIELDS],
	)
	found = [(ITEM_SET, row.name, _state(ITEM_SET, row)) for row in rows]
	stored = _stored(SETTINGS, SETTINGS)
	found += [(kind, SETTINGS, _state(kind, stored)) for kind in SETS[SETTINGS]]
	# The database compares without case; an address must match exactly.
	return [
		(kind, name, state) for kind, name, state in found if url in (state.marker, *state.copies.values())
	]
