"""The site's addresses, and the move from its temporary Frappe Cloud name to its primary address (spec 0038).

A new sign up opens on the pool site's `.frappe.cloud` name (the temporary address) before its `rarebooks.cc`
address is set up. Once the control site's Primary step writes `host_name`, browser pages on the temporary
address are redirected to the primary address, and a signed in user is carried across with a single use move
token, so nobody signs in twice (AC-8 to AC-10). API, asset and file requests are never redirected, so the
control site's calls and the checkout returns on the old name keep working.
"""

import json
import re
import secrets
from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from werkzeug.exceptions import HTTPException
from werkzeug.utils import redirect
from werkzeug.wrappers import Response

from frappe_books.request_path import raw_path
from frappe_books.subscription import clock

# Set once by `claim_site` from the control site's `planned_host` (AC-6), shown by the banner (AC-13).
PLANNED_HOST_DEFAULT = "books_planned_host"
PLANNED_HOST_PATTERN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")

MOVE_KEY_PREFIX = "books_move:"
MOVE_SECONDS = 60
TAKES_PER_MINUTE = 30
PATH_MAX = 2000
DEFAULT_PATH = "/books"
NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

# The browser pages that move (AC-9). Everything else, `/api/`, `/assets/`, `/files/`, `/private/` and
# `/socket.io/` included, is served on the temporary address as today.
# `/search`, `/cart`, `/checkout`, `/group/`, `/item/`, `/policies/` and `/order/` are the online store's pages
# (specs 0041 AC-16, 0042 AC-18, 0043 AC-1, 0044 AC-1). `/sitemap.xml` and `/robots.txt` tell search engines about
# the final address only, store or not (spec 0047 AC-4).
REDIRECT_PATHS = frozenset(
	{
		"/",
		"/login",
		"/update-password",
		"/books",
		"/app",
		"/search",
		"/cart",
		"/checkout",
		"/sitemap.xml",
		"/robots.txt",
	}
)
REDIRECT_PREFIXES = (
	"/books/",
	"/app/",
	"/group/",
	"/item/",
	"/policies/",
	"/cart/",
	"/checkout/",
	"/order/",
)
# The service worker and manifest routes of `pwa/__init__.py` (`website_route_rules` in hooks.py): a worker or
# installed app on the temporary address must keep reading its own files.
NEVER_REDIRECTED = frozenset({"/books/sw.js", "/books/manifest.webmanifest"})


class NoPrimaryAddress(frappe.ValidationError):
	http_status_code = 409


def primary_host() -> str | None:
	"""`https://` plus the site's `host_name`, once it is an address other than the pool site's own name (AC-8).

	The control site sets `host_name` to the subdomain address in the Primary step (spec 0012 AC-8); before
	that the site answers on its Frappe Cloud name only.
	"""
	host_name = frappe.conf.get("host_name") or ""
	host = urlsplit(host_name if "://" in host_name else f"https://{host_name}").hostname
	if not host or host == frappe.local.site:
		return None
	return f"https://{host}"


def current_host() -> str:
	"""The primary address, else the site's own Frappe Cloud name (AC-8)."""
	return primary_host() or f"https://{frappe.local.site}"


def on_temporary_address() -> bool:
	"""Whether this request reached a hosted site on its own `.frappe.cloud` name (AC-8).

	Only the `Host` header counts (`X-Forwarded-Host` is not read). Any other host, a `www` alias or an extra
	domain, is never treated as temporary, on purpose.
	"""
	return clock.is_managed() and _request_host() == frappe.local.site


def redirect_to_primary():
	"""`before_request` hook, listed before `lock_request`: a browser page on the temporary address moves (AC-9).

	Frappe 16 runs `before_request` inside `application()`'s `try`, after `HTTPRequest()` has resumed the cookie
	session, so `frappe.session.user` is known here. A raised `frappe.Redirect` would reach `handle_exception`,
	which has no redirect branch and renders a server error page, so the hook raises a werkzeug
	`HTTPException` carrying the 302 instead: `application()` answers `e.get_response()` for those as is
	(spec 0038 build task 2, checked on Frappe 16.65).
	"""
	request = frappe.request
	if request.method not in ("GET", "HEAD") or not _is_page_path(request.path):
		return
	primary = primary_host()
	if not primary or not on_temporary_address():
		return

	path = _request_path()
	target = primary + path
	user = frappe.session.user if frappe.session else "Guest"
	if request.method == "GET" and user != "Guest" and not _is_prefetch():
		target = _move_url(primary, _new_move_token(user, path))
	raise HTTPException(response=_redirect(target))


@frappe.whitelist(methods=["POST"])
def start_move(path: str | None = None) -> dict:
	"""A move URL for the signed in caller, made by the open app before it moves (AC-10, AC-12).

	A POST, so Frappe's CSRF check stops another site from minting a token for a visitor.
	"""
	primary = primary_host() if clock.is_managed() else None
	if not primary:
		frappe.throw(_("This site has no permanent address yet."), NoPrimaryAddress)
	return {"url": _move_url(primary, _new_move_token(frappe.session.user, _safe_path(path)))}


@frappe.whitelist(methods=["GET"])
def primary_address() -> dict:
	"""The primary address, which the open app checks every 60 seconds while it is on another one (AC-12)."""
	return {"primary_host": primary_host()}


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=TAKES_PER_MINUTE, seconds=60)
def take_move(token: str | None = None) -> Response:
	"""Sign the token's user in on the primary address and send them to the stored path (AC-10).

	Any refusal (a missing, expired, used or wrong host token, or a disabled user) goes to `/login` on the primary
	address. The path comes from the server's cache entry, never from this request, so this can't be an open
	redirect. The token is never logged.
	"""
	primary = primary_host()
	login = f"{primary or current_host()}/login"
	if not primary or _request_host() != urlsplit(primary).hostname:
		return _redirect(login)
	if not isinstance(token, str) or not token or len(token) > PATH_MAX:
		return _redirect(login)

	move = _take_move_token(token)
	if not move or not frappe.db.get_value("User", move["user"], "enabled"):
		return _redirect(login)

	frappe.local.login_manager.login_as(move["user"])
	# Frappe rolls back a GET unless asked, and the new session must be stored.
	frappe.local.flags.commit = True
	return _redirect(primary + move["path"])


def boot_block() -> dict | None:
	"""`books.address` for the boot, on a hosted site only (AC-11)."""
	if not clock.is_managed():
		return None
	return {
		"primary_host": primary_host(),
		"planned_host": frappe.db.get_default(PLANNED_HOST_DEFAULT) or None,
	}


def store_planned_host(value) -> None:
	"""Keep the control site's planned address when it is a bare lowercase host name; ignore anything else (AC-6)."""
	if isinstance(value, str) and PLANNED_HOST_PATTERN.match(value):
		frappe.db.set_default(PLANNED_HOST_DEFAULT, value)


def _new_move_token(user: str, path: str) -> str:
	token = secrets.token_urlsafe(32)
	frappe.cache.set(_move_key(token), json.dumps({"user": user, "path": path}), ex=MOVE_SECONDS)
	return token


def _take_move_token(token: str) -> dict | None:
	"""The token's entry, read and deleted in one Redis step (`GETDEL`), so only one request ever gets it."""
	raw = frappe.cache.getdel(_move_key(token))
	if not raw:
		return None
	try:
		move = json.loads(raw)
	except ValueError:
		return None
	if not isinstance(move, dict) or not isinstance(move.get("user"), str):
		return None
	return {"user": move["user"], "path": _safe_path(move.get("path"))}


def _move_key(token: str) -> str:
	return frappe.cache.make_key(MOVE_KEY_PREFIX + token)


def _move_url(primary: str, token: str) -> str:
	return f"{primary}/api/method/frappe_books.subscription.address.take_move?token={token}"


def _safe_path(path) -> str:
	"""A path on this site starting with a single `/`, else `/books` (AC-10)."""
	if not isinstance(path, str) or not path.startswith("/") or len(path) > PATH_MAX:
		return DEFAULT_PATH
	if path.startswith(("//", "/\\")) or "://" in path or any(ord(char) < 32 for char in path):
		return DEFAULT_PATH
	parts = urlsplit(path)
	if parts.scheme or parts.netloc:
		return DEFAULT_PATH
	return path


def _is_page_path(path: str) -> bool:
	if path in NEVER_REDIRECTED:
		return False
	return path in REDIRECT_PATHS or path.startswith(REDIRECT_PREFIXES)


def _is_prefetch() -> bool:
	headers = frappe.request.headers
	return any("prefetch" in (headers.get(name) or "").lower() for name in ("Sec-Purpose", "Purpose"))


def _request_host() -> str | None:
	"""The request's `Host`, lowercased, with no port."""
	host = frappe.request.host if frappe.request else ""
	return urlsplit(f"//{host}").hostname if host else None


def _request_path() -> str:
	"""The request's path and query, as sent: a store group named `a/b` must stay `a%2Fb` (spec 0041 AC-16)."""
	path = raw_path()
	query = frappe.request.query_string.decode("latin-1")
	return f"{path}?{query}" if query else path


def _redirect(location: str) -> Response:
	response = redirect(location, 302)
	response.headers.update(NO_STORE)
	return response
