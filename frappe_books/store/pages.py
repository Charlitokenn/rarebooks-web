"""What each online store page shows, as plain values for the templates (specs 0041 to 0044).

Pages are drawn for guests, so nothing here checks permissions: settings come only from `public_settings()` and
items only from the catalogue (AC-20), plus one item's stock and store description on its own page. A page
function returns None when the address has no page.
"""

import json
import re
from decimal import ROUND_FLOOR, Decimal
from urllib.parse import quote, urlencode

import frappe
from frappe import _
from frappe.utils import cint, fmt_money, get_url

from frappe_books.permissions import has_app_permission
from frappe_books.store import ads
from frappe_books.store.catalogue import available_quantities, get_catalogue, inventory_on
from frappe_books.store.settings import (
	DEFAULT_BRAND_COLOR,
	DOCTYPE,
	current_copy,
	public_settings,
	share_picture,
	store_is_open,
)

DEFAULT = "default"
OPEN = "open"
CLOSED = "closed"

GROUP_PREVIEW = 8
PAGE_SIZE = 24
QUERY_LENGTH = (2, 60)
# At this many left or fewer, the item page says how many; a larger count never leaves the server (0042 AC-5).
LOW_STOCK_LINE = 5
# Stock is a sum of floats, so 4.9999999 is 5 (0043 AC-7).
STOCK_PLACES = Decimal("0.000001")
# The most of one item a buyer can order. `MAX_QTY` in `cart_script.html` is the same number.
MAX_LINE_QTY = 20
MORE_FROM_COUNT = 4
# The item page's one read of its own item, besides live stock (0042 AC-16, 0047 AC-9, 0048 AC-10).
ITEM_PAGE_FIELDS = (
	"store_description",
	"store_image",
	"store_image_medium",
	"share_image",
	"share_source",
	"share_width",
	"share_height",
)
# The path of the items with no group. A real group with this name is linked, and read, with it encoded (AC-11).
MORE_SEGMENT = "_more"
ENCODED_MORE = "%5Fmore"
# The unit an item has when nobody chose one, which says nothing to a buyer (AC-8).
PLAIN_UNIT = "Unit"
POLICY_FIELDS = {"delivery": "delivery_policy", "returns": "return_policy", "privacy": "privacy_policy"}
SOCIAL_FIELDS = {"instagram_url": "Instagram", "tiktok_url": "TikTok", "facebook_url": "Facebook"}


def root_state() -> str:
	"""Who the root address belongs to: Frappe (`default`), the store, or its closed page (AC-1)."""
	if not store_opened():
		return DEFAULT
	return OPEN if store_is_open() else CLOSED


def store_opened() -> bool:
	"""Whether the shop ever turned its store on (spec 0041 AC-3, spec 0045 AC-20)."""
	return bool(cint(frappe.db.get_single_value(DOCTYPE, "store_ever_opened")))


def shell() -> dict:
	"""What every open store page shows around its content: header, staff bar and footer."""
	store = store_identity(public_settings())
	return {"store": store, "staff": _is_staff(), "title": store["name"]}


def closed_page() -> dict:
	"""The same page whether the shop turned its store off or the site is locked (AC-4)."""
	store = store_identity(public_settings())
	return {"store": store, "title": store["name"]}


def home_page() -> dict:
	groups, ungrouped = {}, []
	for row in get_catalogue():
		if row["item_group"]:
			groups.setdefault(row["item_group"], []).append(row)
		else:
			ungrouped.append(row)

	page = shell()
	sections = [_section(name, group_path(name), groups[name], page) for name in sorted_groups(groups)]
	if ungrouped:
		sections.append(_section(_("More items"), group_path(None), ungrouped, page))
	if not page["store"]["banner"]:
		_load_first([card for section in sections for card in section["cards"]])
	return with_ads({**page, "path": "/", "is_home": True, "sections": sections}, ads.SHOP)


def group_page(segment: str, name: str, page_arg: str | None) -> dict | None:
	"""One group's items. `segment` is the still encoded path, which tells `_more` from a group of that name."""
	group = None if segment == MORE_SEGMENT else name
	rows = [row for row in get_catalogue() if row["item_group"] == group]
	if not rows:
		return None
	path = group_path(group)
	page = _listing(group or _("More items"), rows, page_arg, path)
	return with_ads({**page, "path": path}, ads.SHOP) if page else None


def search_page(query: str | None, page_arg: str | None) -> dict | None:
	shortest, longest = QUERY_LENGTH
	query = (query or "").strip()[:longest].strip()
	rows = []
	message = _("Type at least 2 letters to search.")
	if len(query) >= shortest:
		wanted = query.casefold()
		rows = [row for row in get_catalogue() if wanted in row["name"].casefold()]
		message = _("No items match {0}.").format(query)
	page = _listing(_("Search"), rows, page_arg, "/search", {"q": query} if query else {})
	if page is None:
		return None
	return {**page, "query": query, "message": None if rows else message}


def policy_page(kind: str) -> dict | None:
	page = shell()
	policy = next((policy for policy in page["store"]["policies"] if policy["kind"] == kind), None)
	if not policy:
		return None
	return {
		**page,
		"path": policy["url"],
		"heading": policy["label"],
		"text": policy["text"],
		"ad_notice": kind == "privacy" and page["store"]["ad_networks"],
		"title": page_title(policy["label"], page),
	}


def item_page(name: str) -> dict | None:
	"""One listed item, with its stock read now rather than from the kept list (spec 0042)."""
	rows = get_catalogue()
	row = next((row for row in rows if row["name"] == name), None)
	if not row:
		return None
	counts_stock = row["track_item"] and inventory_on()
	stock_line, limit = item_limit(row, _whole_stock(row["name"]) if counts_stock else None, counts_stock)

	page = shell()
	store, group = page["store"], row["item_group"]
	path = item_path(row["name"])
	page_url = f"{store['url']}{path}"
	stored = frappe.db.get_value("Books Item", row["name"], ITEM_PAGE_FIELDS, as_dict=True) or {}
	medium = current_copy(stored, "store_image_medium", "share_source", stored.get("store_image"))
	card = item_card(row, store)
	more = [other for other in rows if other["item_group"] == group and other["name"] != row["name"]]
	shown = {
		**page,
		"path": path,
		"title": page_title(row["name"], page),
		"item": card,
		"main_picture": _image_url(medium) or card["image"],
		"price": row["price"],
		"share_image": _share_image(share_picture(stored, stored.get("store_image"))),
		"stock_line": stock_line,
		"limit": limit,
		"can_add": limit > 0 and row["price"] > 0,
		# What the buyer saw, kept in their browser so the cart can say when it changed (0043 AC-10).
		"seen_price": str(row["price"]),
		"description": (stored.get("store_description") or "").strip(),
		"back_url": group_path(group),
		"back_label": group or _("More items"),
		"more_heading": _("More from {0}").format(group) if group else _("More items"),
		"more": [item_card(other, store) for other in more[:MORE_FROM_COUNT]],
		"ask_url": whatsapp_link(
			store["whatsapp_url"], _("Hello, I have a question about {0}: {1}").format(row["name"], page_url)
		),
		"order_url": whatsapp_link(
			store["whatsapp_url"], _("Hello, I would like to order {0}: {1}").format(row["name"], page_url)
		),
	}
	events = store["pixels"] and ads.quietly(ads.item_events, row["name"], row["price"], store["currency"])
	return with_ads(shown, ads.SHOP, item=json.dumps(events) if events else None)


def cart_page() -> dict:
	"""The cart before its lines, which only the buyer's browser knows (0043 AC-2)."""
	page = shell()
	shown = {
		**page,
		"title": page_title(_("Cart"), page),
		"order_url": whatsapp_link(page["store"]["whatsapp_url"], _("Hello, I would like to order.")),
	}
	return with_ads(shown, ads.SHOP)


def checkout_page() -> dict:
	"""The checkout form before its summary, which only the buyer's cart can fill (0044 AC-2)."""
	page = shell()
	shown = {
		**page,
		"title": page_title(_("Checkout"), page),
		"is_checkout": True,
		"has_privacy_policy": any(policy["kind"] == "privacy" for policy in page["store"]["policies"]),
		"order_url": whatsapp_link(page["store"]["whatsapp_url"], _("Hello, I would like to order.")),
	}
	return with_ads(shown, ads.CHECKOUT)


def with_ads(page: dict, kind: str, **more) -> dict:
	"""`page` with its ad settings, for the few pages that may load a pixel (spec 0046 AC-4).

	Never for a page whose address holds an order's token or what the buyer searched for: a pixel sends the address.
	"""
	settings = ads.page_ads(kind, page["store"]["pixels"])
	return {**page, "ads": settings and {**settings, **more}}


def item_limit(row: dict, n: int | None, inventory_on: bool) -> tuple[str | None, int]:
	"""The stock line and the most a buyer can add, 0 when sold out; `n` is the whole stock (0042 AC-5)."""
	if not (row["track_item"] and inventory_on):
		return None, MAX_LINE_QTY
	if not n or n < 0:
		return _("Sold out"), 0
	if n <= LOW_STOCK_LINE:
		return _("Only {0} left").format(n), n
	return _("In stock"), MAX_LINE_QTY


def not_found_page(is_item: bool = False) -> dict:
	page = shell()
	if is_item:
		return {
			**page,
			"title": page_title(_("Not available"), page),
			"heading": _("This item is not available."),
		}
	return {
		**page,
		"title": page_title(_("Page not found"), page),
		"heading": _("Page not found"),
		"message": _("This page is not in the store."),
	}


def store_identity(settings: dict) -> dict:
	"""The public settings as the pages draw them.

	A direct database write skips the settings controller's checks, so a value that goes into CSS or a link is
	checked again here, and one that fails is left out (AC-18).
	"""
	name = (settings["store_name"] or "").strip() or _company_name() or _("Online Store")
	pixels = ads.checked_ids(settings)
	policies = [
		{"kind": kind, "label": label, "text": text, "url": f"/policies/{kind}"}
		for kind, label in _policy_labels().items()
		# With a pixel set the privacy page always exists, for the notice drawn on it (spec 0046 AC-13).
		if (text := (settings[POLICY_FIELDS[kind]] or "").strip()) or (kind == "privacy" and pixels)
	]
	whatsapp = _phone_digits(settings["whatsapp_number"]).removeprefix("+")
	email = (settings["email"] or "").strip()
	return {
		"name": name,
		"url": (settings["store_url"] or get_url()).rstrip("/"),
		"tagline": (settings["store_tagline"] or "").strip(),
		"logo": _image_url(settings["logo"]),
		# What the pages draw; the facts keep the full logo (0048 AC-10, AC-13).
		"logo_picture": _image_url(settings["logo_small"]) or _image_url(settings["logo"]),
		"banner": _image_url(settings["banner"]),
		"banner_copies": _banner_copies(settings["banner_copies"]),
		"share_image": _share_image(settings["share_image"]),
		"brand_color": _brand_color(settings["brand_color"]),
		"currency": settings["currency"],
		"whatsapp_url": f"https://wa.me/{whatsapp}" if whatsapp else None,
		"phone": (settings["phone"] or "").strip(),
		"phone_url": f"tel:{digits}" if (digits := _phone_digits(settings["phone"])) else None,
		"email": email,
		"email_url": f"mailto:{quote(email, safe='@')}" if email else None,
		"address": (settings["contact_address"] or "").strip(),
		"social": [
			{"label": label, "url": url}
			for field, label in SOCIAL_FIELDS.items()
			if (url := _https_url(settings[field]))
		],
		"policies": policies,
		"pixels": pixels,
		"ad_networks": ads.names_of(pixels),
	}


def item_card(row: dict, store: dict) -> dict:
	"""The only facts about an item a buyer sees (AC-7)."""
	image = _image_url(row["store_image"])
	return {
		"name": row["name"],
		"url": item_path(row["name"]),
		"image": image,
		# What a card or cart line draws; the facts keep the full size (0048 AC-13).
		"picture": _image_url(row["image_small"]) or image,
		"price": price_text(row["price"], row["unit"], store["currency"]),
		"ask_url": ask_price_url(row["name"], store["whatsapp_url"]),
		"sold_out": row["sold_out"],
	}


def price_text(price: Decimal, unit: str | None, currency: str) -> str | None:
	"""`TSh 12,000 / Kg`; None when the shop set no price (AC-8)."""
	if price <= 0:
		return None
	text = money_text(price, currency)
	return f"{text} / {unit}" if unit and unit != PLAIN_UNIT else text


def money_text(amount: Decimal, currency: str) -> str:
	# A whole amount has no decimals, whatever the site's number format adds.
	return fmt_money(amount, precision=0 if amount == amount.to_integral_value() else None, currency=currency)


def whole_units(quantity: Decimal) -> int:
	"""How many whole units a stock quantity holds; part of a unit counts as none."""
	return int(quantity.quantize(STOCK_PLACES).to_integral_value(ROUND_FLOOR))


def ask_price_url(item: str, whatsapp_url: str | None) -> str | None:
	return whatsapp_link(whatsapp_url, _("Hello, what is the price of {0}?").format(item))


def item_path(item: str) -> str:
	return f"/item/{quote(item, safe='')}"


def group_path(group: str | None) -> str:
	if group is None:
		return f"/group/{MORE_SEGMENT}"
	return f"/group/{ENCODED_MORE if group == MORE_SEGMENT else quote(group, safe='')}"


def sorted_groups(groups) -> list[str]:
	"""The order the home page and the sitemap list groups in."""
	return sorted(groups, key=lambda name: (name.casefold(), name))


def _whole_stock(item: str) -> int:
	return whole_units(available_quantities([item]).get(item, Decimal(0)))


def whatsapp_link(whatsapp_url: str | None, text: str) -> str | None:
	return f"{whatsapp_url}?text={quote(text, safe='')}" if whatsapp_url else None


def _section(heading: str, url: str, rows: list[dict], page: dict) -> dict:
	return {
		"heading": heading,
		"url": url if len(rows) > GROUP_PREVIEW else None,
		"cards": [item_card(row, page["store"]) for row in rows[:GROUP_PREVIEW]],
	}


def _listing(
	heading: str, rows: list[dict], page_arg: str | None, path: str, params: dict | None = None
) -> dict | None:
	"""One page of cards with its Previous and Next links; None for a page that does not exist (AC-11)."""
	last = max(1, -(-len(rows) // PAGE_SIZE))
	number = _page_number(page_arg)
	if not number or number > last:
		return None

	def link(target: int) -> str:
		query = urlencode({**(params or {}), **({"page": target} if target > 1 else {})})
		return f"{path}?{query}" if query else path

	page = shell()
	start = (number - 1) * PAGE_SIZE
	cards = [item_card(row, page["store"]) for row in rows[start : start + PAGE_SIZE]]
	_load_first(cards)
	return {
		**page,
		"title": page_title(heading, page),
		"heading": heading,
		"cards": cards,
		"page_number": number,
		"last_page": last,
		"previous_url": link(number - 1) if number > 1 else None,
		"next_url": link(number + 1) if number < last else None,
	}


def _load_first(cards: list[dict]) -> None:
	"""Mark the first card with a picture, which the browser then loads before anything else (0048 AC-12)."""
	card = next((card for card in cards if card["picture"]), None)
	if card:
		card["load_first"] = True


def _page_number(value: str | None) -> int | None:
	if value is None:
		return 1
	# ASCII digits only, and few enough that no address can ask for a number too long to read.
	return int(value) if re.fullmatch(r"[0-9]{1,9}", value) else None


def page_title(heading: str, page: dict) -> str:
	return f"{heading} · {page['store']['name']}"


def _policy_labels() -> dict[str, str]:
	return {"delivery": _("Delivery"), "returns": _("Returns"), "privacy": _("Privacy")}


def _company_name() -> str:
	return (frappe.db.get_single_value("Books Print Settings", "company_name") or "").strip()


def _is_staff() -> bool:
	return frappe.session.user != "Guest" and has_app_permission()


def _brand_color(value: str | None) -> str:
	return value if value and re.fullmatch(r"#[0-9a-f]{6}", value) else DEFAULT_BRAND_COLOR


def _image_url(value: str | None) -> str | None:
	return quote(value, safe="/") if value and value.startswith("/files/") else None


def _share_image(picture: dict | None) -> dict | None:
	url = _image_url(picture["url"]) if picture else None
	return {**picture, "url": url} if url else None


def _banner_copies(copies: dict | None) -> dict | None:
	small, large = (_image_url(copies[key]) if copies else None for key in ("small", "large"))
	return {**copies, "small": small, "large": large} if small and large else None


def _https_url(value: str | None) -> str | None:
	return value if value and value.startswith("https://") else None


def _phone_digits(value: str | None) -> str:
	"""The number's digits, and its leading plus when it has one."""
	value = (value or "").strip()
	digits = re.sub(r"[^0-9]", "", value)
	return f"+{digits}" if digits and value.startswith("+") else digits
