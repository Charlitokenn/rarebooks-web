"""The path a request asked for, before the web server decodes it (spec 0041 AC-11, AC-16)."""

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from frappe_books.request_path import decoded, raw_path, raw_segments


def asking_for(path="/", raw="", request_uri=""):
	"""A request for `path` whose server also gives these raw values; an empty one is a server that does not."""
	environ = EnvironBuilder(path=path).get_environ()
	environ.update({"RAW_URI": raw, "REQUEST_URI": request_uri})
	return patch.object(frappe.local, "request", Request(environ), create=True)


class UnitTestRequestPath(UnitTestCase):
	# covers: AC-11
	def test_the_raw_path_keeps_its_escapes_and_loses_its_query(self):
		for raw, request_uri, expected in (
			("/group/a%2Fb%3Fc?page=2", "/other", "/group/a%2Fb%3Fc"),
			("", "/group/%5Fmore?page=2", "/group/%5Fmore"),
			("/group/a+b%20&%20c", "", "/group/a+b%20&%20c"),
		):
			with self.subTest(expected), asking_for("/decoded", raw, request_uri):
				self.assertEqual(raw_path(), expected)

	# covers: AC-11
	def test_characters_a_client_sent_unescaped_are_escaped(self):
		sent_as_bytes = "/group/Vifaa é <b>".encode().decode("latin-1")
		with asking_for(raw=sent_as_bytes):
			self.assertEqual(raw_path(), "/group/Vifaa%20%C3%A9%20%3Cb%3E")

	# covers: AC-11
	def test_without_a_raw_path_the_decoded_one_is_escaped_again(self):
		with asking_for("/group/Vifaa é"):
			self.assertEqual(raw_path(), "/group/Vifaa%20%C3%A9")

	# covers: AC-16
	def test_a_whole_url_never_gives_its_host_away(self):
		with asking_for("/search", "https://evil.example.com/group/x", "http://evil.example.com/"):
			self.assertEqual(raw_path(), "/search")

	# covers: AC-11
	def test_segments_ignore_one_trailing_slash_and_keep_an_escaped_one(self):
		for raw, segments in (
			("/", []),
			("/?page=2", []),
			("/search/", ["search"]),
			("/group/a%2Fb", ["group", "a%2Fb"]),
			("/group/x/", ["group", "x"]),
			("/group/a/b", ["group", "a", "b"]),
		):
			with self.subTest(raw), asking_for(raw=raw):
				self.assertEqual(raw_segments(), segments)

	# covers: AC-11
	def test_a_segment_is_decoded_once_and_bad_bytes_do_not_fail(self):
		self.assertEqual(decoded("50%2525%20off"), "50%25 off")
		self.assertEqual(decoded("%C3%A9"), "é")
		self.assertEqual(decoded("%FF"), "\ufffd")
