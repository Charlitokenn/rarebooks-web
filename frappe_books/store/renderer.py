"""Serves the online store at the site's root address (specs 0041 to 0044), with its own
`/sitemap.xml` and `/robots.txt` for search engines (spec 0047).

Frappe asks each `page_renderer` before it looks for a page of its own. While the shop never opened a store this
one claims nothing, so every address answers exactly as it did before the store existed (AC-2).
"""

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

from frappe_books.request_path import decoded, raw_segments
from frappe_books.store import orders, pages, sharing

METHODS = ("GET", "HEAD")
# The first path segment of every store page besides the home at `/`.
SECTIONS = ("group", "item", "search", "policies", "cart", "checkout", "order")
SITEMAP = ["sitemap.xml"]
ROBOTS = ["robots.txt"]
MESSAGE_PAGE = "message"
# The staff bar depends on who is signed in, so no shared cache may keep a page (AC-19).
HEADERS = {"Cache-Control": "private, no-cache", "Vary": "Cookie"}
# The address of an order's page is its key, so it is kept nowhere and told to no other site (spec 0044 AC-15).
ORDER_HEADERS = {**HEADERS, "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
# The address holds what the buyer typed, which the next page's pixel must not read (spec 0046 AC-4).
SEARCH_HEADERS = {**HEADERS, "Referrer-Policy": "origin"}


class StorePage(BaseRenderer):
	def can_render(self) -> bool:
		# Frappe's own message page, such as "Updating" during maintenance, is drawn at whatever address was asked.
		if self.path == MESSAGE_PAGE:
			return False
		# Otherwise `self.path` is no help: for `/` Frappe gives its own home page's name, such as `login`.
		request = getattr(frappe.local, "request", None)
		if not request or request.method not in METHODS or not is_store_path():
			return False
		return pages.root_state() != pages.DEFAULT

	def render(self) -> Response:
		# English only for now, whatever the site, the user or the browser asks for (AC-17).
		frappe.local.lang = "en"
		# Before the closed page, which would answer them with HTML (spec 0047 AC-4).
		if raw_segments() == SITEMAP:
			return sitemap_file()
		if raw_segments() == ROBOTS:
			return text_file(sharing.robots_txt())
		if pages.root_state() == pages.CLOSED:
			return respond("closed", pages.closed_page(), kind=sharing.CLOSED_KIND)
		template, context = open_page()
		if context is None:
			# Never Frappe's own 404, which it remembers by address: the page would stay missing once the group
			# has items again.
			return respond("not_found", pages.not_found_page(is_under("item")), 404, kind="not_found")
		return respond(template, context, kind=page_kind())


def is_store_path() -> bool:
	segments = raw_segments()
	if not segments or segments in (SITEMAP, ROBOTS):
		return True
	return decoded(segments[0]) in SECTIONS


def page_kind() -> str:
	"""What `sharing.head` knows the page by: the first part of its address, or `home`."""
	return next((decoded(segment) for segment in raw_segments()[:1]), "home")


def is_under(section: str) -> bool:
	return [decoded(segment) for segment in raw_segments()[:1]] == [section]


def open_page() -> tuple[str, dict | None]:
	"""The template and values for the address; None as the values when there is no such page."""
	args = frappe.request.args
	match raw_segments():
		case []:
			return "home", pages.home_page()
		case [section] if decoded(section) == "search":
			return "listing", pages.search_page(args.get("q"), args.get("page"))
		case [section] if decoded(section) == "cart":
			return "cart", pages.cart_page()
		case [section] if decoded(section) == "checkout":
			return "checkout", pages.checkout_page()
		case [section, segment] if decoded(section) == "order":
			return "order", orders.order_page(decoded(segment))
		case [section, segment] if decoded(section) == "group":
			return "listing", pages.group_page(segment, decoded(segment), args.get("page"))
		case [section, segment] if decoded(section) == "item":
			return "item", pages.item_page(decoded(segment))
		case [section, segment] if decoded(section) == "policies":
			return "policy", pages.policy_page(decoded(segment))
	return "not_found", None


def sitemap_file() -> Response:
	if not sharing.is_findable():
		return text_file("Not found", 404)
	return Response(sharing.sitemap(), content_type="application/xml; charset=utf-8", headers=HEADERS)


def text_file(text: str, status: int = 200) -> Response:
	return Response(text, status=status, mimetype="text/plain", headers=HEADERS)


def respond(template: str, context: dict, status: int = 200, *, kind: str) -> Response:
	context = {**context, **sharing.head(kind, context)}
	html = frappe.get_template(f"templates/store/{template}.html").render(context)
	# Its own response, since Frappe's guesses the type from a dot in the path, as in a group named `x.png`.
	headers = HEADERS
	if is_under("order"):
		headers = ORDER_HEADERS
	elif is_under("search"):
		headers = SEARCH_HEADERS
	return Response(html, status=status, mimetype="text/html", headers=headers)
