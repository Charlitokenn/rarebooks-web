"""The path a request asked for, before the web server decodes it.

`frappe.request.path` is already decoded, so an encoded `/` (`%2F`) or `?` (`%3F`) inside one segment looks like
a path break, and `%5Fmore` looks like `_more`. Store pages carry group and item names in their paths (specs
0041 AC-11 and 0042 AC-1), so they read the raw path and decode each segment once.
"""

from urllib.parse import quote, unquote_to_bytes

import frappe

PATH_SAFE = "/:@!$&'()*+,;=-._~"


def raw_path() -> str:
	"""The still encoded path, without the query string."""
	request = frappe.request
	for key in ("RAW_URI", "REQUEST_URI"):
		path = (request.environ.get(key) or "").partition("?")[0]
		# A proxy may send the whole URL, which names a host this must never return.
		if path.startswith("/"):
			# What is not encoded yet is, and a `%` that is already part of an escape stays.
			return quote(path.encode("latin-1", "replace"), safe=f"{PATH_SAFE}%")
	return quote(request.path, safe=PATH_SAFE)


def raw_segments() -> list[str]:
	"""The still encoded segments of the path, one trailing slash ignored; `/` has none."""
	path = raw_path().removeprefix("/").removesuffix("/")
	return path.split("/") if path else []


def decoded(segment: str) -> str:
	return unquote_to_bytes(segment).decode("utf-8", "replace")
