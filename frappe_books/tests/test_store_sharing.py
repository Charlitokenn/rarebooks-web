"""What search engines may list, what a shared link shows, and the small copies it uses (spec 0047)."""

import json
import os
import random
import re
from contextlib import contextmanager
from decimal import Decimal
from html import unescape
from io import BytesIO
from unittest.mock import patch
from urllib.parse import quote
from xml.etree import ElementTree

import frappe
from frappe.tests import UnitTestCase
from frappe.utils.background_jobs import get_queue
from PIL import Image, ImageFile
from rq.timeouts import JobTimeoutException

from frappe_books.store import images, pictures, sharing
from frappe_books.store.items import set_published
from frappe_books.store.pages import item_path
from frappe_books.tests.store_site import SETTINGS, StoreSiteTestCase, fetch
from frappe_books.tests.subscription import (
	SubscriptionTestMixin,
	call,
	lock_site,
	login_sid,
	make_user,
	managed_site,
	unlock_site,
)
from frappe_books.tests.test_store_look import private_file

ITEM = "Books Item"
ATTACK = "</script><script>alert(1)</script>"
NOINDEX = '<meta name="robots" content="noindex">'
FINAL = "kilima.rarebooks.cc"
FINAL_URL = f"https://{FINAL}"
GPS_TAG = 0x8825
ORIENTATION_TAG = 0x0112
MANAGER = "books-sharing-manager@example.com"
SITEMAP_NAMESPACE = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def photo(size=(40, 30), kind="JPEG", mode="RGB", color=None, **save):
	"""A real picture in a colour of its own, so no other File shares its bytes."""
	color = color or tuple(random.randbytes(len(mode)))
	output = BytesIO()
	Image.new(mode, size, color).save(output, kind, **save)
	return output.getvalue()


def noise(size, kind="JPEG", **save):
	"""A picture that hardly shrinks, as a busy phone photo."""
	output = BytesIO()
	Image.frombytes("RGB", size, random.randbytes(size[0] * size[1] * 3)).save(output, kind, **save)
	return output.getvalue()


def opened(content):
	return Image.open(BytesIO(content))


def tags(html):
	"""The page's `og:`, `twitter:` and named tags, as a chat app reads them."""
	found = re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]*)">', html)
	return {name: unescape(value) for name, value in found}


def canonical(html):
	found = re.findall(r'<link rel="canonical" href="([^"]*)">', html)
	return unescape(found[0]) if found else None


def facts(html):
	found = re.findall(r'<script type="application/ld\+json">([^<]*)</script>', html)
	return {fact["@type"]: fact for fact in json.loads(found[0])} if found else None


def emptied(doctype):
	"""The fields the job writes, as a record that never had a copy has them."""
	values = {}
	for kind in sharing.SETS[doctype]:
		values |= {**kind.empty, kind.marker: None}
	return values


def copies_of(row):
	"""The addresses of every copy on a record, from `SharingTestCase.stored`."""
	fields = [field for kinds in sharing.SETS.values() for kind in kinds for field in kind.copies]
	return {row[field] for field in fields if row.get(field)}


def on_disk(url):
	return os.path.isfile(frappe.get_site_path("public", url.lstrip("/")))


def file_urls(name):
	return frappe.get_all("File", filters={"attached_to_name": name, "is_private": 0}, pluck="file_url")


class UnitTestSharePicture(UnitTestCase):
	# covers: AC-10
	def test_a_turned_photo_with_a_place_is_upright_and_says_nothing(self):
		exif = Image.Exif()
		exif[ORIENTATION_TAG] = 6
		exif.get_ifd(GPS_TAG)[1] = "S"
		content = photo((400, 200), exif=exif, comment=b"at home")
		self.assertTrue(opened(content).getexif().get_ifd(GPS_TAG))
		made, width, height = pictures.make_picture(content)
		self.assertEqual((width, height), (200, 400))
		small = opened(made)
		self.assertEqual((small.format, small.size), ("JPEG", (200, 400)))
		self.assertFalse(small.getexif())
		self.assertNotIn("comment", small.info)
		self.assertNotIn(b"at home", made)

	# covers: AC-10
	def test_see_through_parts_are_white(self):
		for mode, color in (("RGBA", (255, 0, 0, 0)), ("LA", (0, 0))):
			with self.subTest(mode):
				made, *_size = pictures.make_picture(photo(kind="PNG", mode=mode, color=color))
				self.assertEqual(opened(made).getpixel((5, 5)), (255, 255, 255))
		palette = Image.new("P", (20, 20), 0)
		palette.putpalette([0, 0, 0, 255, 0, 0])
		output = BytesIO()
		palette.save(output, "PNG", transparency=0)
		made, *_size = pictures.make_picture(output.getvalue())
		self.assertEqual(opened(made).getpixel((5, 5)), (255, 255, 255))

	# covers: AC-10
	def test_one_see_through_colour_is_white_and_the_rest_stays(self):
		for mode, clear, ink, expected in (
			("L", 0, 90, (90, 90, 90)),
			("RGB", (0, 0, 0), (90, 90, 90), (90, 90, 90)),
			("I;16", 0, 90 * 257, (90, 90, 90)),
			("I;16", None, 90 * 257, (90, 90, 90)),
		):
			with self.subTest(mode, clear=clear):
				picture = Image.new(mode, (60, 30), clear or 0)
				picture.paste(ink, (30, 0, 60, 30))
				output = BytesIO()
				picture.save(output, "PNG", **({} if clear is None else {"transparency": clear}))
				made = opened(pictures.make_picture(output.getvalue())[0])
				ground = (0, 0, 0) if clear is None else (255, 255, 255)
				for point, color in (((5, 15), ground), ((55, 15), expected)):
					for got, wanted in zip(made.getpixel(point), color, strict=True):
						self.assertAlmostEqual(got, wanted, delta=3)

	# covers: AC-10
	def test_it_is_fitted_whole_and_never_enlarged(self):
		for size, expected in (((3000, 1500), (1200, 600)), ((16, 9), (16, 9)), ((900, 2400), (450, 1200))):
			with self.subTest(size):
				self.assertEqual(pictures.make_picture(photo(size))[1:], expected)

	# covers: AC-10
	def test_every_kind_the_store_takes_is_read(self):
		for kind, mode in (("WEBP", "RGB"), ("PNG", "L"), ("JPEG", "CMYK"), ("GIF", "P")):
			with self.subTest(kind=kind, mode=mode):
				color = 3 if mode in ("L", "P") else None
				made, *_size = pictures.make_picture(photo(kind=kind, mode=mode, color=color))
				self.assertEqual(opened(made).mode, "RGB")

	# covers: AC-10
	def test_a_heavy_photo_is_made_light_and_the_last_try_is_kept(self):
		made, width, height = pictures.make_picture(noise((1600, 1600)))
		self.assertEqual((width, height), (800, 800))
		self.assertGreater(len(made), 0)
		smooth = BytesIO()
		Image.radial_gradient("L").resize((2400, 2400)).convert("RGB").save(smooth, "JPEG", quality=95)
		made, width, height = pictures.make_picture(smooth.getvalue())
		self.assertLessEqual(len(made), 300 * 1024)
		self.assertEqual((width, height), (1200, 1200))

	# covers: AC-12
	def test_a_bad_picture_is_told_apart_and_frappes_setting_is_kept(self):
		cut_off = noise((300, 300))
		svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
		postscript = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n"
		for before in (True, False):
			with patch.object(ImageFile, "LOAD_TRUNCATED_IMAGES", before):
				for bad in (cut_off[: len(cut_off) // 2], svg, postscript, b"", b"not an image"):
					with self.subTest(bad[:12], before=before), self.assertRaises(pictures.BadPicture):
						pictures.make_picture(bad)
				self.assertEqual(ImageFile.LOAD_TRUNCATED_IMAGES, before)
		with patch.object(pictures, "MAX_PIXELS", 99), self.assertRaises(pictures.BadPicture):
			pictures.make_picture(photo((10, 10)))

	# covers: AC-12
	def test_a_timeout_or_no_memory_is_never_a_bad_picture(self):
		for error in (JobTimeoutException, MemoryError):
			with self.subTest(error), patch.object(pictures, "_on_white", side_effect=error):
				self.assertRaises(error, pictures.make_picture, photo())


class UnitTestShareWords(UnitTestCase):
	# covers: AC-8
	def test_a_long_description_is_cut_at_a_word(self):
		self.assertEqual(sharing.shortened("a\n\n b\t c ", "", "d"), "a b c d")
		self.assertEqual(sharing.shortened("x" * 200), "x" * 200)
		self.assertEqual(sharing.shortened("x" * 201), "x" * 199 + "…")
		exactly = "x" * 199 + " y"
		self.assertEqual(sharing.shortened(exactly), "x" * 199 + "…")
		self.assertEqual(sharing.shortened("word " * 60), " ".join(["word"] * 40) + "…")

	# covers: AC-17
	def test_the_facts_can_never_end_their_script(self):
		text = sharing.json_ld([{"name": f"{ATTACK} & \u2028\u2029 Ünï"}])
		for char in "<>&\u2028\u2029":
			self.assertNotIn(char, text)
		self.assertEqual(json.loads(text)[0]["name"], f"{ATTACK} & \u2028\u2029 Ünï")
		self.assertIsNone(sharing.json_ld([]))


class SharingTestCase(SubscriptionTestMixin, StoreSiteTestCase):
	"""An open store whose jobs a test runs itself; every File made is removed."""

	def setUp(self):
		super().setUp()
		frappe.db.set_single_value(SETTINGS, {"logo": None, "banner": None, **emptied(SETTINGS)})
		self.commit()
		self.addCleanup(self._remove_files, frappe.get_all("File", pluck="name"))

	def _remove_files(self, before):
		frappe.db.rollback()
		for row in frappe.get_all("File", {"name": ("not in", before)}, ["name", "file_url", "is_private"]):
			frappe.db.delete("File", {"name": row.name})
			path = frappe.get_site_path("private" if row.is_private else "public", "files")
			path = os.path.join(path, os.path.basename(row.file_url or ""))
			if os.path.isfile(path):
				os.remove(path)
		frappe.db.commit()

	def commit(self):
		super().commit()
		# Each commit of a test stands for a request of its own.
		frappe.local.flags.pop("books_store_share_queued", None)

	def upload(self, content=None, file_name="photo.jpg", **values):
		return private_file(content or photo(), file_name, **values).file_url

	def item_with_photo(self, name="Hammer", content=None, **values):
		return self.item(name, image=self.upload(content), **values)

	def stored(self, item=None):
		if item:
			return frappe.db.get_value(ITEM, item, ["store_image", *sharing.JOB_FIELDS[ITEM]], as_dict=True)
		single = frappe.db.get_singles_dict(SETTINGS, cast=True)
		return frappe._dict(
			{field: single.get(field) for field in (*sharing.JOB_FIELDS[SETTINGS], "logo", "banner")}
		)

	def run_job(self, *items, settings=False):
		sharing.update_share_images(list(items), settings)

	def waiting_jobs(self):
		"""This site's part of the queue, which every site of the bench shares."""
		return [job for job in get_queue("long").jobs if job.kwargs.get("site") == frappe.local.site]

	def jobs_before(self):
		"""The ids of the jobs already waiting, without a catch up job, which would take the place of a new one. Jobs
		added after this are removed with the test."""
		for job in self.waiting_jobs():
			if job.kwargs.get("method") == sharing.CATCH_UP_JOB:
				job.delete()
		before = {job.id for job in self.waiting_jobs()}
		self.addCleanup(lambda: [job.delete() for job in self.waiting_jobs() if job.id not in before])
		return before

	def set_images(self, **values):
		settings = frappe.get_single(SETTINGS)
		settings.update(values)
		settings.save()
		self.commit()
		return settings

	def raw(self, path="/", **kwargs):
		return fetch(path, **kwargs).get_data(as_text=True)

	def error_logs(self):
		return frappe.db.count("Error Log", {"method": sharing.LOG_TITLE})

	@contextmanager
	def hosted(self, host_name=FINAL):
		conf = {"host_name": host_name}
		with managed_site(), patch.dict(frappe.local.conf, conf):
			get_conf = frappe.get_site_config
			with patch("frappe.get_site_config", lambda *a, **k: frappe._dict(get_conf(*a, **k), **conf)):
				yield


class IntegrationTestStoreFinding(SharingTestCase):
	def locs(self, **kwargs):
		response = fetch("/sitemap.xml", **kwargs)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.headers["Content-Type"], "application/xml; charset=utf-8")
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache")
		root = ElementTree.fromstring(response.get_data())
		return [loc.text for loc in root.iter(f"{SITEMAP_NAMESPACE}loc")]

	def assert_not_listed(self, **kwargs):
		"""The rows of the AC-4 table where the store can't be found."""
		response = fetch("/sitemap.xml", **kwargs)
		self.assertEqual((response.status_code, response.get_data(as_text=True)), (404, "Not found"))
		self.assertEqual(response.headers["Content-Type"], "text/plain; charset=utf-8")
		response = fetch("/robots.txt", **kwargs)
		self.assertEqual((response.status_code, response.get_data(as_text=True)), (200, sharing.ROBOTS_RULES))

	# covers: AC-4
	def test_a_site_that_never_opened_a_store_keeps_frappes_files(self):
		self.never_opened()
		self.assertEqual(fetch("/robots.txt").headers["X-Page-Name"], "robots.txt")
		self.assertEqual(fetch("/sitemap.xml").headers["X-Page-Name"], "sitemap.xml")

	# covers: AC-1, AC-4, AC-6
	def test_an_open_store_serves_both_files_and_a_closed_one_no_sitemap(self):
		home = self.locs()[0]
		response = fetch("/robots.txt")
		self.assertEqual(response.headers["Content-Type"], "text/plain; charset=utf-8")
		self.assertEqual(
			response.get_data(as_text=True), f"{sharing.ROBOTS_RULES}\nSitemap: {home}sitemap.xml\n"
		)
		for path in ("/sitemap.xml", "/robots.txt"):
			head = fetch(path, method="head")
			self.assertEqual((head.status_code, head.get_data()), (200, b""))
		self.save_store(store_enabled=0)
		self.assert_not_listed()

	# covers: AC-1, AC-2, AC-3, AC-4
	def test_a_hosted_store_is_found_only_on_its_final_address(self):
		self.item("Hammer")
		temporary = frappe.local.site
		with self.hosted(host_name=None):
			self.assert_not_listed(host=temporary)
			html = self.raw("/item/Hammer", host=temporary)
			self.assertIn(NOINDEX, html)
			self.assertIsNone(canonical(html))
			self.assertIsNone(facts(html))
			self.assertEqual(tags(html)["og:title"], "Hammer · " + self.price_of(html))
			self.assertNotIn("og:url", tags(html))
		with self.hosted():
			self.assertIn(f"{FINAL_URL}/item/Hammer", self.locs(host=FINAL))
			html = self.raw("/item/Hammer", host=FINAL)
			self.assertNotIn("noindex", html)
			self.assertEqual(canonical(html), f"{FINAL_URL}/item/Hammer")
			for path in ("/sitemap.xml", "/robots.txt"):
				response = fetch(path, host=temporary)
				self.assertEqual((response.status_code, response.location), (302, f"{FINAL_URL}{path}"))

	def price_of(self, html):
		return re.search(r'<p class="price">([^<]*)</p>', html)[1]

	# covers: AC-5
	def test_the_sitemap_lists_what_is_published_in_order(self):
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 1)
		tools, slash = self.group("Tools"), self.group("a/b")
		more = self.group("_more")
		self.item("Saw & Co", item_group=tools)
		self.item("Pipe", item_group=slash)
		self.item("Odd", item_group=more)
		self.item("Loose")
		self.item("Gone", stock=0)
		self.item("Private", show_in_store=0, item_group=self.group("Empty Group"))
		self.item("Bought")
		frappe.db.set_value(ITEM, "Bought", "item_usage", "Purchases")
		self.save_store(privacy_policy="We keep it.", return_policy=None, delivery_policy=None)
		home, *rest = self.locs()
		base = home.removesuffix("/")
		self.assertEqual(
			[loc.removeprefix(base) for loc in rest],
			[
				"/group/%5Fmore",
				"/group/a%2Fb",
				"/group/Tools",
				"/group/_more",
				"/policies/privacy",
				"/item/Loose",
				"/item/Odd",
				"/item/Pipe",
				"/item/Saw%20%26%20Co",
				"/item/Gone",
			],
		)
		for path in ["/", *(loc.removeprefix(base) for loc in rest)]:
			with self.subTest(path):
				response = fetch(path)
				self.assertEqual(response.status_code, 200)
				html = response.get_data(as_text=True)
				self.assertNotIn("noindex", html)
				self.assertEqual(canonical(html), f"{base}{path}")

		saw = frappe.get_doc(ITEM, "Saw & Co")
		saw.show_in_store = 0
		saw.save()
		self.commit()
		left = [loc.removeprefix(base) for loc in self.locs()]
		self.assertFalse({"/group/Tools", "/item/Saw%20%26%20Co"} & set(left))
		with patch.object(sharing, "MAX_ADDRESSES", 3):
			self.assertEqual(len(self.locs()), 3)

	# covers: AC-2, AC-6
	def test_pages_that_stay_out_of_search_are_never_blocked(self):
		self.item("Hammer")
		paths = (
			"/search?q=ham",
			"/cart",
			"/checkout",
			"/order/none",
			"/item/None",
			"/group/None",
		)
		blocked = re.findall(r"Disallow: (\S+)", sharing.ROBOTS_RULES)
		for path in paths:
			with self.subTest(path):
				html = self.raw(path)
				self.assertEqual(html.count(NOINDEX), 1)
				self.assertIsNone(canonical(html))
				self.assertIsNone(facts(html))
				self.assertFalse([name for name in tags(html) if name.startswith(("og:", "twitter:"))])
				self.assertFalse(path.startswith(tuple(blocked)))
		self.assertFalse("/files/x.jpg".startswith(tuple(blocked)))

	# covers: AC-3
	def test_the_canonical_address_is_the_stores_own(self):
		self.item("Hammer & Co")
		for number in range(24):
			self.item(f"Nail {number:02}")
		base = self.locs()[0].removesuffix("/")
		for path, expected in (
			("/?fbclid=1", "/"),
			("/item/Hammer%20%26%20Co?fbclid=1&utm_source=x", "/item/Hammer%20%26%20Co"),
			("/group/_more?page=1", "/group/_more"),
			("/group/_more?page=2&fbclid=1", "/group/_more?page=2"),
		):
			with self.subTest(path):
				self.assertEqual(canonical(self.raw(path)), f"{base}{expected}")
		conf = {"host_name": "https://shop.example.com"}
		get_conf = frappe.get_site_config
		with patch("frappe.get_site_config", lambda *a, **k: frappe._dict(get_conf(*a, **k), **conf)):
			html = self.raw("/", host="evil.example.com")
			self.assertEqual(canonical(html), "https://shop.example.com/")
			self.assertNotIn("evil.example.com", html)

	# covers: AC-6
	def test_a_typed_robots_text_is_served_as_it_is(self):
		home = self.locs()[0]
		line = f"Sitemap: {home}sitemap.xml"
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.set_single_value, "Website Settings", "robots_txt", None)
		for typed, expected in (
			("User-agent: *\nDisallow: /item/", f"User-agent: *\nDisallow: /item/\n\n{line}\n"),
			(f"User-agent: x\n {line}\nAllow: /", f"User-agent: x\n {line}\nAllow: /"),
		):
			with self.subTest(typed):
				frappe.db.set_single_value("Website Settings", "robots_txt", typed)
				self.commit()
				self.assertEqual(self.raw("/robots.txt"), expected)
		self.save_store(store_enabled=0)
		self.assertEqual(self.raw("/robots.txt"), typed)

		frappe.db.set_single_value("Website Settings", "robots_txt", None)
		self.commit()
		path = os.path.abspath(frappe.get_site_path("private", "files", "typed-robots.txt"))
		with open(path, "w") as file:
			file.write("User-agent: from-file")
		self.addCleanup(os.remove, path)
		get_conf = frappe.get_site_config
		with patch(
			"frappe.get_site_config", lambda *a, **k: frappe._dict(get_conf(*a, **k), robots_txt=path)
		):
			self.assertEqual(self.raw("/robots.txt"), "User-agent: from-file")


class IntegrationTestStorePreview(SharingTestCase):
	def shared(self, path):
		return tags(self.raw(path))

	# covers: AC-7, AC-8, AC-9, AC-10, AC-11
	def test_a_published_photo_ends_up_in_the_preview(self):
		doc = self.item_with_photo(
			content=noise((1500, 1500), quality=90),
			rate=12000,
			unit="Kg",
			store_description="Steel head.\n\nWooden handle.",
		)
		self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertRegex(row.share_image, r"^/files/share-[0-9a-f]{16}\.jpg$")
		html = self.raw("/item/Hammer")
		price = re.search(r'<p class="price">([^<]*)</p>', html)[1]
		base = canonical(html).removesuffix("/item/Hammer")
		self.assertEqual(
			tags(html) | {"viewport": "", "theme-color": ""},
			{
				"viewport": "",
				"theme-color": "",
				"description": f"{price} at Kilima Hardware. Steel head. Wooden handle.",
				"og:description": f"{price} at Kilima Hardware. Steel head. Wooden handle.",
				"og:type": "website",
				"og:site_name": "Kilima Hardware",
				"og:title": f"Hammer · {price}",
				"og:url": f"{base}/item/Hammer",
				"og:image": f"{base}{row.share_image}",
				"og:image:width": str(row.share_width),
				"og:image:height": str(row.share_height),
				"og:image:alt": "Hammer",
				"twitter:card": "summary_large_image",
			},
		)
		self.assertIn("Kg", price)
		self.assertIn("<title>Hammer · Kilima Hardware</title>", html)

	# covers: AC-8
	def test_the_words_of_every_page(self):
		tools = self.group("Tools")
		self.item("Priced", item_group=tools)
		self.item("Free", rate=0)
		self.save_store(store_tagline=None, privacy_policy="We  keep\nit.", delivery_policy=None)
		at = "at Kilima Hardware."
		for path, title, description in (
			("/", "Kilima Hardware", "See what Kilima Hardware sells and order online."),
			("/group/Tools", "Tools · Kilima Hardware", f"Tools {at}"),
			("/group/_more", "More items · Kilima Hardware", f"More items {at}"),
			("/policies/privacy", "Privacy · Kilima Hardware", "We keep it."),
			("/item/Free", "Free", "Ask for price at Kilima Hardware."),
		):
			with self.subTest(path):
				found = self.shared(path)
				self.assertEqual((found["og:title"], found["og:description"]), (title, description))
				self.assertEqual(found["description"], description)
				self.assertEqual(found["twitter:card"], "summary")
				self.assertNotIn("og:image", found)
		self.save_store(
			store_tagline="Tools in {0}", privacy_policy=None, tiktok_pixel_id="C4A1B2C3D4E5F6G7H8I9"
		)
		self.assertEqual(self.shared("/")["description"], "Tools in {0}")
		self.assertEqual(self.shared("/group/Tools")["description"], f"Tools {at} Tools in {{0}}")
		self.assertEqual(
			self.shared("/item/Free")["description"], "Ask for price at Kilima Hardware. Tools in {0}"
		)
		self.assertEqual(self.shared("/policies/privacy")["description"], f"Privacy {at}")

	# covers: AC-8, AC-16
	def test_sold_out_comes_from_the_stock_now(self):
		frappe.db.set_single_value("Books Accounting Settings", "enable_inventory", 1)
		self.item("Hammer", stock=2)
		self.raw("/")
		self.assertNotIn("Sold out", self.shared("/item/Hammer")["description"])
		self.move_stock("Hammer", -2)
		html = self.raw("/item/Hammer")
		self.assertIn("at Kilima Hardware. Sold out.", tags(html)["description"])
		self.assertEqual(facts(html)["Product"]["offers"]["availability"], "https://schema.org/OutOfStock")

	# covers: AC-9
	def test_the_shops_picture_stands_in_and_an_old_copy_is_never_shown(self):
		self.item("Plain")
		doc = self.item_with_photo()
		self.set_images(logo=self.upload())
		self.run_job(settings=True)
		shop = self.stored()
		for path in ("/", "/group/_more", "/item/Plain", "/item/Hammer"):
			with self.subTest(path):
				found = self.shared(path)
				self.assertTrue(found["og:image"].endswith(shop.share_image))
				self.assertEqual(found["og:image:alt"], "Kilima Hardware")
		self.run_job(doc.name)
		self.assertEqual(self.shared("/item/Hammer")["og:image:alt"], "Hammer")
		for values in (
			{"share_source": "/files/other.jpg"},
			{"share_image": "https://evil.example.com/x.jpg"},
		):
			with self.subTest(values):
				kept = self.stored(doc.name)
				frappe.db.set_value(ITEM, doc.name, dict(values))  # Frappe adds to the dict it is given.
				self.commit()
				self.assertTrue(self.shared("/item/Hammer")["og:image"].endswith(shop.share_image))
				frappe.db.set_value(ITEM, doc.name, {field: kept[field] for field in values})

	# covers: AC-7, AC-9
	def test_the_closed_page_shows_the_shop_and_never_the_item(self):
		self.item_with_photo()
		self.run_job("Hammer")
		self.set_images(banner=self.upload())
		self.run_job(settings=True)
		self.save_store(store_enabled=0)
		html = self.raw("/item/Hammer")
		found = tags(html)
		self.assertNotIn("Hammer", html)
		self.assertEqual(found["og:title"], "Kilima Hardware")
		self.assertTrue(found["og:image"].endswith(self.stored().share_image))
		self.assertEqual(found["og:image:alt"], "Kilima Hardware")
		self.assertFalse({"description", "og:description", "og:url"} & set(found))
		self.assertEqual(html, self.raw("/"))

	# covers: AC-7, AC-17
	def test_names_are_escaped_in_the_tags(self):
		name = 'A "quoted" & odd'
		self.item(name)
		html = self.raw(item_path(name))
		self.assertTrue(tags(html)["og:title"].startswith(name))
		self.assertIn("&#34;quoted&#34; &amp; odd", html.split('property="og:title"')[1][:80])


class IntegrationTestStoreFacts(SharingTestCase):
	# covers: AC-16
	def test_an_item_with_a_price_is_a_product(self):
		tools = self.group("Tools")
		doc = self.item_with_photo(rate=12000, item_group=tools, store_description="Steel head.")
		html = self.raw("/item/Hammer")
		url = canonical(html)
		base = url.removesuffix("/item/Hammer")
		found = facts(html)
		self.assertEqual(
			found["Product"],
			{
				"@context": "https://schema.org",
				"@type": "Product",
				"name": "Hammer",
				"productID": "Hammer",
				"url": url,
				"image": f"{base}{quote(doc.store_image)}",
				"description": "Steel head.",
				"offers": {
					"@type": "Offer",
					"url": url,
					"price": "12000",
					"priceCurrency": frappe.db.get_single_value("Books System Settings", "currency")
					or found["Product"]["offers"]["priceCurrency"],
					"availability": "https://schema.org/InStock",
					"seller": {"@type": "OnlineStore", "name": "Kilima Hardware"},
				},
			},
		)
		self.assertEqual(
			[
				(step["position"], step["name"], step["item"])
				for step in found["BreadcrumbList"]["itemListElement"]
			],
			[(1, "Kilima Hardware", f"{base}/"), (2, "Tools", f"{base}/group/Tools"), (3, "Hammer", url)],
		)

	# covers: AC-16
	def test_an_item_with_no_price_picture_or_text_claims_none(self):
		self.item("Free", rate=0)
		self.item("Plain")
		self.set_images(banner=self.upload())
		self.assertEqual(set(facts(self.raw("/item/Free"))), {"BreadcrumbList"})
		product = facts(self.raw("/item/Plain"))["Product"]
		self.assertFalse({"image", "description", "sku"} & set(product))

	# covers: AC-16
	def test_the_price_is_plain_digits_as_the_page_shows_it(self):
		for number_format, precision, amount, expected in (
			("#,###.##", "", "12.5", "12.50"),
			("#.###,##", "", "1234.5", "1234.50"),
			("#,###.##", "", "12000", "12000"),
			("#,###", "", "12000.4", "12000"),
			("#,###.###", "3", "1.234", "1.234"),
		):
			with (
				self.subTest(number_format, amount=amount),
				self.change_settings(
					"System Settings", number_format=number_format, currency_precision=precision
				),
			):
				self.assertEqual(sharing.plain_amount(Decimal(amount), "USD"), expected)

	# covers: AC-16, AC-18
	def test_the_shop_is_described_without_its_contacts(self):
		self.item("Nail")
		settings = self.save_store(
			phone="0712000111",
			email="shop@example.com",
			contact_address="Sokoine Road",
			instagram_url="https://instagram.com/kilima",
		)
		self.set_images(logo=self.upload())
		html = self.raw("/")
		found = facts(html)
		url = canonical(html)
		self.assertEqual(set(found), {"WebSite", "OnlineStore"})
		self.assertEqual((found["WebSite"]["name"], found["WebSite"]["url"]), ("Kilima Hardware", url))
		self.assertEqual(set(found["OnlineStore"]), {"@context", "@type", "name", "url", "logo", "sameAs"})
		self.assertEqual(found["OnlineStore"]["sameAs"], [settings.instagram_url])
		text = json.dumps(found)
		for secret in ("0712000111", "shop@example.com", "Sokoine", "255712345678"):
			self.assertNotIn(secret, text)
		self.assertEqual(
			[step["name"] for step in facts(self.raw("/group/_more"))["BreadcrumbList"]["itemListElement"]],
			["Kilima Hardware", "More items"],
		)

	# covers: AC-17
	def test_a_name_that_ends_a_script_runs_nothing(self):
		self.item("Attack")
		self.made.append((ITEM, ATTACK))
		frappe.db.sql("update `tabBooks Item` set name=%s where name='Attack'", ATTACK)
		self.commit()
		self.drop_catalogue()
		html = self.raw(item_path(ATTACK))
		self.assertEqual(facts(html)["Product"]["name"], ATTACK)
		self.assertNotIn("alert(1)</script>", html)
		self.assertNotIn("<script>alert", html)


class IntegrationTestShareCopies(SharingTestCase):
	# covers: AC-11
	def test_one_request_queues_one_job(self):
		photos = [self.upload() for _ in range(3)]
		names = [self.item(f"Bulk {n}", image=url, show_in_store=0).name for n, url in enumerate(photos)]
		broken = self.item("Broken", image=self.upload(b"\x89PNG\r\n\x1a\nx", "x.png"), show_in_store=0).name
		frappe.db.set_value(
			"File",
			{"file_url": frappe.db.get_value(ITEM, broken, "image")},
			"file_url",
			"/private/files/gone.png",
		)
		self.commit()
		with patch("frappe.enqueue") as enqueue:
			result = set_published([*names, broken], True)
			self.assertFalse(enqueue.called)
			self.commit()
			self.assertEqual((result["changed"], len(result["skipped"])), (3, 1))
			enqueue.assert_called_once_with(sharing.JOB, queue="long", items=names, settings=False)
			self.commit()
			self.assertEqual(enqueue.call_count, 1)

	# covers: AC-11
	def test_a_flow_that_commits_each_row_queues_two_jobs_at_most(self):
		names = [self.item_with_photo(f"Row {n}", show_in_store=0).name for n in range(5)]
		before = self.jobs_before()
		for name in names:
			doc = frappe.get_doc(ITEM, name)
			doc.show_in_store = 1
			doc.save()
			frappe.db.commit()
		queued = [job.kwargs for job in self.waiting_jobs() if job.id not in before]
		ours = [job["method"] for job in queued if job["method"] in (sharing.JOB, sharing.CATCH_UP_JOB)]
		self.assertEqual(ours, [sharing.JOB, sharing.CATCH_UP_JOB])
		self.assertEqual(queued[0]["kwargs"]["items"], names[:1])
		sharing.update_missing_share_images()
		self.assertTrue(all(self.stored(name).share_image for name in names))

	# covers: AC-13
	def test_the_catch_up_job_takes_what_is_saved_while_it_runs(self):
		first, second = self.item_with_photo("A one"), self.item_with_photo("B two", show_in_store=0)
		make = pictures.make_picture

		def publish_meanwhile(content):
			if not second.show_in_store:
				second.show_in_store = 1
				second.save()
				self.commit()
			return make(content)

		with patch.object(pictures, "make_picture", publish_meanwhile):
			sharing.update_missing_share_images()
		self.assertTrue(self.stored(first.name).share_image)
		self.assertTrue(self.stored(second.name).share_image)

	# covers: AC-11
	def test_only_a_record_out_of_step_is_queued(self):
		doc = self.item_with_photo()
		self.run_job(doc.name)
		with patch("frappe.enqueue") as enqueue:
			doc.reload()
			doc.rate = 5
			doc.save()
			self.item("No photo")
			self.item_with_photo("Unpublished", show_in_store=0)
			self.save_store()
			self.assertFalse(enqueue.called)
			doc.reload()
			doc.image = self.upload()
			doc.save()
			frappe.db.rollback()
			self.commit()
			self.assertFalse(enqueue.called)
			self.set_images(banner=self.upload())
			self.assertTrue(enqueue.call_args.kwargs["settings"])

	# covers: AC-11
	def test_a_full_queue_never_fails_the_save(self):
		before = self.error_logs()
		with patch("frappe.enqueue", side_effect=ConnectionError):
			doc = self.item_with_photo()
		self.commit()
		self.assertTrue(frappe.db.exists(ITEM, doc.name))
		self.assertEqual(self.error_logs(), before + 1)
		sharing.update_missing_share_images()
		self.assertTrue(self.stored(doc.name).share_image)

	# covers: AC-11
	def test_a_full_queue_is_logged_by_a_real_save(self):
		doc = self.item("Hammer")
		url = self.upload()
		before = self.error_logs()
		with patch("frappe.enqueue", side_effect=ConnectionError):
			response = call(
				"put", f"/api/resource/{ITEM}/{doc.name}", login_sid("Administrator"), {"image": url}
			)
		self.assertEqual(response.status_code, 200)
		# Only what the request itself committed.
		frappe.db.rollback()
		self.assertTrue(self.stored(doc.name).store_image)
		self.assertEqual(self.error_logs(), before + 1)

	# covers: AC-9, AC-11
	def test_a_new_photo_replaces_the_copy_and_the_old_bytes_go(self):
		doc = self.item_with_photo()
		self.run_job(doc.name)
		first = self.stored(doc.name)
		self.assertTrue(on_disk(first.share_image))
		doc.reload()
		doc.image = self.upload(photo((50, 60)))
		doc.save()
		self.commit()
		self.run_job(doc.name)
		second = self.stored(doc.name)
		self.assertEqual(
			(second.share_source, second.share_width, second.share_height), (doc.store_image, 50, 60)
		)
		self.assertNotEqual(second.share_image, first.share_image)
		self.assertFalse(on_disk(first.share_image))
		self.assertTrue(on_disk(second.share_image))
		self.assertTrue(on_disk(doc.store_image))
		self.assertEqual(file_urls(doc.name).count(second.share_image), 1)

	# covers: AC-11
	def test_photos_that_differ_only_in_metadata_keep_one_file(self):
		color = tuple(random.randbytes(3))
		doc = self.item_with_photo(content=photo(color=color, dpi=(72, 72)))
		self.run_job(doc.name)
		first = self.stored(doc.name)
		files = frappe.db.count("File")
		doc.reload()
		doc.image = self.upload(photo(color=color, dpi=(96, 96)))
		doc.save()
		self.commit()
		self.run_job(doc.name)
		second = self.stored(doc.name)
		self.assertNotEqual(second.share_source, first.share_source)
		self.assertEqual(second.share_image, first.share_image)
		self.assertTrue(on_disk(second.share_image))
		# Only the upload and its public copy are new.
		self.assertEqual(frappe.db.count("File"), files + 2)

	# covers: AC-11
	def test_a_photo_changed_while_the_job_runs_is_left_to_the_next_job(self):
		doc = self.item_with_photo()
		newer = self.upload()
		make = pictures.make_picture

		def change_meanwhile(content):
			doc.reload()
			doc.image = newer
			doc.save()
			self.commit()
			return make(content)

		with patch.object(pictures, "make_picture", change_meanwhile):
			self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertIsNone(row.share_image)
		self.assertIsNone(row.share_source)
		self.run_job(doc.name)
		self.assertEqual(self.stored(doc.name).share_source, doc.store_image)

	# covers: AC-11
	def test_two_jobs_at_once_leave_one_copy(self):
		doc = self.item_with_photo(content=photo((900, 800)))
		make = pictures.make_picture

		def other_job_first(content):
			with patch.object(pictures, "make_picture", make):
				self.run_job(doc.name)
			return make(content)

		with patch.object(pictures, "make_picture", other_job_first):
			self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertEqual(sorted(file_urls(doc.name)), sorted([row.store_image, *copies_of(row)]))

	# covers: AC-11
	def test_a_banner_changed_while_the_shops_job_runs_is_left_to_the_next_job(self):
		self.set_images(logo=self.upload(photo((10, 10))))
		newer = self.upload(photo((30, 10)))
		make = pictures.make_picture

		def change_meanwhile(content):
			self.set_images(banner=newer)
			return make(content)

		with patch.object(pictures, "make_picture", change_meanwhile):
			self.run_job(settings=True)
		row = self.stored()
		self.assertFalse(row.share_image or row.share_source)
		self.run_job(settings=True)
		row = self.stored()
		self.assertEqual((row.share_source, row.share_width), (row.banner, 30))

	# covers: AC-11
	def test_two_jobs_at_once_leave_the_shop_one_copy(self):
		self.set_images(logo=self.upload())
		before = file_urls(SETTINGS)
		make = pictures.make_picture

		def other_job_first(content):
			with patch.object(pictures, "make_picture", make):
				self.run_job(settings=True)
			return make(content)

		with patch.object(pictures, "make_picture", other_job_first):
			self.run_job(settings=True)
		row = self.stored()
		self.assertTrue(on_disk(row.share_image))
		self.assertEqual(sorted(file_urls(SETTINGS)), sorted([*before, *copies_of(row)]))

	# covers: AC-11, AC-13
	def test_a_copy_whose_file_is_gone_is_made_again(self):
		content = photo()
		names = [self.item_with_photo(name, content=content).name for name in ("A one", "B two")]
		self.run_job(*names)
		lost = self.stored(names[0]).share_image
		self.assertEqual(self.stored(names[1]).share_image, lost)
		# What is left when one job drops the shared bytes just before another commits its row for them.
		os.remove(frappe.get_site_path("public", lost.lstrip("/")))
		sharing.update_missing_share_images()
		for name in names:
			url = self.stored(name).share_image
			self.assertNotEqual(url, lost)
			self.assertTrue(on_disk(url))
			self.assertEqual(file_urls(name).count(url), 1)
		self.assertFalse(frappe.db.exists("File", {"file_url": lost}))

	# covers: AC-11
	def test_missing_and_unpublished_items_are_left_quietly(self):
		before = self.error_logs()
		doc = self.item_with_photo()
		self.run_job("No Such Item", doc.name)
		kept = self.stored(doc.name)
		doc.reload()
		doc.show_in_store = 0
		doc.save()
		self.commit()
		self.run_job(doc.name)
		self.assertEqual(self.stored(doc.name), kept)
		doc.image = self.upload()
		doc.save()
		self.commit()
		self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertEqual((row.share_image, row.share_source, row.share_width), (None, None, 0))
		self.assertFalse(on_disk(kept.share_image))
		self.assertEqual(self.error_logs(), before)

	# covers: AC-10, AC-11
	def test_the_banner_comes_before_the_logo(self):
		self.set_images(logo=self.upload(photo((10, 10))))
		self.run_job(settings=True)
		self.assertEqual(self.stored().share_width, 10)
		first = self.stored().share_image
		modified = frappe.db.get_single_value(SETTINGS, "modified")
		self.set_images(banner=self.upload(photo((30, 10))))
		self.run_job(settings=True)
		row = self.stored()
		self.assertEqual((row.share_source, row.share_width), (row.banner, 30))
		self.assertFalse(on_disk(first))
		self.assertNotEqual(frappe.db.get_single_value(SETTINGS, "modified"), modified)
		self.set_images(banner=None, logo=None)
		self.run_job(settings=True)
		row = self.stored()
		self.assertFalse(row.share_source or row.share_image)

	# covers: AC-12
	def test_a_bad_picture_is_logged_once_and_never_tried_again(self):
		doc = self.item_with_photo()
		self.run_job(doc.name)
		old = self.stored(doc.name).share_image
		content = noise((200, 200))
		doc.reload()
		doc.image = self.upload(content[: len(content) // 2])
		doc.save()
		self.commit()
		before = self.error_logs()
		self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertEqual((row.share_image, row.share_source, row.share_width), (None, doc.store_image, 0))
		self.assertFalse(on_disk(old))
		self.assertEqual(self.error_logs(), before + 1)
		with patch.object(pictures, "make_picture") as make:
			self.run_job(doc.name)
			sharing.update_missing_share_images()
			self.assertFalse(make.called)
		self.assertEqual(self.error_logs(), before + 1)

	# covers: AC-12
	def test_an_address_elsewhere_is_never_fetched(self):
		doc = self.item("Hammer")
		for url in ("https://example.com/x.jpg", "/private/files/x.jpg", "/files/../x.jpg"):
			with self.subTest(url):
				frappe.db.set_value(ITEM, doc.name, "store_image", url)
				self.commit()
				self.run_job(doc.name)
				row = self.stored(doc.name)
				self.assertEqual((row.share_source, row.share_image), (url, None))

	# covers: AC-12, AC-13
	def test_a_missing_file_is_tried_again(self):
		doc = self.item_with_photo()
		path = frappe.get_site_path("public", doc.store_image.lstrip("/"))
		os.rename(path, f"{path}.away")
		before = self.error_logs()
		self.run_job(doc.name)
		self.assertIsNone(self.stored(doc.name).share_source)
		self.assertEqual(self.error_logs(), before + 1)
		os.rename(f"{path}.away", path)
		sharing.update_missing_share_images()
		self.assertTrue(self.stored(doc.name).share_image)

	# covers: AC-12, AC-13
	def test_one_failure_leaves_the_others_and_a_timeout_ends_the_job(self):
		first, second = self.item_with_photo("A one"), self.item_with_photo("B two")
		save = images.save_public

		def fail_first(doctype, name, *args):
			url = save(doctype, name, *args)
			if name == first.name:
				raise frappe.db.OperationalError("lost")
			return url

		with patch.object(images, "save_public", fail_first):
			sharing.update_missing_share_images()
		self.assertIsNone(self.stored(first.name).share_source)
		self.assertEqual(file_urls(first.name), [first.store_image])
		self.assertTrue(self.stored(second.name).share_image)

		with patch.object(pictures, "make_picture", side_effect=JobTimeoutException):
			self.assertRaises(JobTimeoutException, sharing.update_missing_share_images)
		self.assertIsNone(self.stored(first.name).share_source)
		with patch.object(images, "save_public", side_effect=frappe.QueryDeadlockError):
			self.assertRaises(frappe.QueryDeadlockError, self.run_job, first.name)
			frappe.db.rollback()
			sharing.update_missing_share_images()
		self.assertIsNone(self.stored(first.name).share_source)

	# covers: AC-13
	def test_the_daily_check_stops_after_its_time(self):
		doc = self.item_with_photo()
		with patch.object(sharing, "CATCH_UP_SECONDS", -1):
			sharing.update_missing_share_images()
		self.assertIsNone(self.stored(doc.name).share_image)
		self.assertIn(sharing.CATCH_UP_JOB, frappe.get_hooks("scheduler_events")["daily_long"])
		with patch("frappe.enqueue") as enqueue:
			frappe.get_attr("frappe_books.patches.make_store_share_images.execute")()
		enqueue.assert_called_once_with(
			sharing.CATCH_UP_JOB, queue="long", job_id=sharing.CATCH_UP_JOB, deduplicate=True
		)

	# covers: AC-12
	def test_a_lock_that_arrives_while_a_job_runs_stops_it(self):
		names = [self.item_with_photo(name).name for name in ("A one", "B two")]
		self.addCleanup(unlock_site)
		make = pictures.make_picture

		def lock_meanwhile(content):
			# The control site's push is saved by another process, so this one keeps what it has read.
			kept = dict(frappe.local.cache)
			lock_site()
			self.commit()
			frappe.local.cache.update(kept)
			return make(content)

		for job in (lambda: self.run_job(*names), sharing.update_missing_share_images):
			with self.subTest(job), managed_site():
				unlock_site()
				self.commit()
				with patch.object(pictures, "make_picture", lock_meanwhile):
					job()
				self.assertTrue(self.stored(names[0]).share_image)
				self.assertIsNone(self.stored(names[1]).share_image)
			frappe.db.set_value(ITEM, names[0], emptied(ITEM))
			self.commit()

	# covers: AC-12, AC-13
	def test_a_locked_site_keeps_its_copies_as_they_are(self):
		doc = self.item_with_photo()
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.run_job(doc.name, settings=True)
			sharing.update_missing_share_images()
			self.assertIsNone(self.stored(doc.name).share_source)
			self.assertEqual(fetch("/item/Hammer").status_code, 200)
			unlock_site()
			sharing.update_missing_share_images()
		self.assertTrue(self.stored(doc.name).share_image)

	# covers: AC-14
	def test_nobody_but_the_job_writes_the_fields(self):
		make_user(MANAGER, "Books Manager")
		self.commit()
		sent = {
			"share_image": "/files/evil.jpg",
			"share_source": "/files/evil.jpg",
			"share_width": 9,
			"share_height": 9,
		}
		doc = self.item("Hammer", image=self.upload(), **sent)
		empty = {"share_image": None, "share_source": None, "share_width": 0, "share_height": 0}
		self.assertEqual({field: self.stored(doc.name)[field] for field in sent}, empty)

		opened_before = frappe.get_doc(ITEM, doc.name)
		settings_before = frappe.get_single(SETTINGS)
		settings_before.logo = self.upload()
		settings_before.save()
		self.commit()
		self.run_job(doc.name, settings=True)
		kept, kept_shop = self.stored(doc.name), self.stored()
		self.assertTrue(kept.share_image and kept_shop.share_image)
		for form in (opened_before, settings_before):
			form.update(sent)
			form.save()
		self.commit()
		self.assertEqual(self.stored(doc.name), kept)
		self.assertEqual(self.stored(), kept_shop)

		copy = frappe.copy_doc(frappe.get_doc(ITEM, doc.name), ignore_no_copy=False)
		self.assertFalse(any(copy.get(field) for field in sharing.JOB_FIELDS[ITEM]))
		sid = login_sid(MANAGER)
		response = call("put", f"/api/resource/{ITEM}/{doc.name}", sid, sent)
		self.assertEqual(response.status_code, 200)
		frappe.db.rollback()
		self.assertEqual(self.stored(doc.name), kept)

	# covers: AC-14
	def test_the_jobs_cannot_be_called_over_the_api(self):
		for job in (sharing.JOB, sharing.CATCH_UP_JOB):
			with self.subTest(job):
				self.assertEqual(fetch(f"/api/method/{job}").status_code, 403)


class IntegrationTestShareCopyDeleting(SharingTestCase):
	def delete(self, url, **filters):
		frappe.delete_doc("File", frappe.db.get_value("File", {"file_url": url, **filters}), force=True)
		self.commit()

	def ready(self, name="Hammer", **values):
		doc = self.item_with_photo(name, **values)
		self.run_job(doc.name)
		return self.stored(doc.name)

	def assert_gone(self, item, copy):
		row = self.stored(item)
		self.assertEqual((row.share_image, row.share_source, row.share_width), (None, None, 0))
		self.assertFalse(on_disk(copy))
		self.assertFalse(frappe.db.exists("File", {"file_url": copy}))

	# covers: AC-15
	def test_the_copy_goes_with_the_public_photo(self):
		row = self.ready()
		self.delete(row.store_image)
		self.assert_gone("Hammer", row.share_image)
		self.assertIsNone(self.stored("Hammer").store_image)

	# covers: AC-15
	def test_a_public_photo_attached_to_nothing_takes_the_copy_too(self):
		content = photo()
		first = frappe.get_doc(
			{"doctype": "File", "file_name": "pub.jpg", "content": content, "is_private": 0}
		).insert()
		second = frappe.copy_doc(first)
		second.flags.copy_from_existing_file = True
		second.insert()
		doc = self.item("Hammer", image=first.file_url)
		self.assertEqual(doc.store_image, first.file_url)
		self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assertTrue(row.share_image)
		# The save attached one of the two rows to the item.
		frappe.db.set_value(
			"File", {"file_url": first.file_url}, {"attached_to_doctype": None, "attached_to_name": None}
		)
		self.commit()
		self.delete(first.file_url, name=second.name)
		self.assertEqual(self.stored(doc.name), row)
		self.delete(first.file_url)
		self.assert_gone(doc.name, row.share_image)

	# covers: AC-15
	def test_a_deleted_copy_is_not_made_again_until_the_photo_changes(self):
		row = self.ready()
		self.delete(row.share_image)
		left = self.stored("Hammer")
		self.assertEqual((left.share_image, left.share_source, left.share_width), (None, row.share_source, 0))
		self.assertEqual(left.store_image, row.store_image)
		self.assertFalse(on_disk(row.share_image))
		self.assertTrue(on_disk(row.store_image))
		sharing.update_missing_share_images()
		self.assertIsNone(self.stored("Hammer").share_image)
		doc = frappe.get_doc(ITEM, "Hammer")
		doc.image = self.upload()
		doc.save()
		self.commit()
		self.run_job("Hammer")
		self.assertTrue(self.stored("Hammer").share_image)

	# covers: AC-15
	def test_an_item_that_shares_its_photo_keeps_its_own(self):
		content = photo()
		first, second = self.ready("A one", content=content), self.ready("B two", content=content)
		self.assertEqual((first.store_image, first.share_image), (second.store_image, second.share_image))
		self.delete(first.share_image, attached_to_name="A one")
		self.assertEqual(self.stored("B two"), second)
		self.assertTrue(on_disk(second.share_image))
		self.delete(first.store_image, attached_to_name="A one")
		self.assertEqual(self.stored("A one").share_source, None)
		self.assertEqual(self.stored("B two"), second)
		self.assertTrue(on_disk(second.share_image))
		self.delete(second.store_image, attached_to_name="B two")
		self.assert_gone("B two", second.share_image)

	# covers: AC-15
	def test_a_deleted_banner_gives_way_to_the_logo(self):
		self.set_images(logo=self.upload(photo((10, 10))), banner=self.upload(photo((30, 10))))
		self.run_job(settings=True)
		row = self.stored()
		self.delete(row.logo, attached_to_name=SETTINGS)
		self.assertEqual(self.stored().share_image, row.share_image)
		self.set_images(logo=self.upload(photo((10, 10))))
		with patch("frappe.enqueue") as enqueue:
			self.delete(row.banner, attached_to_name=SETTINGS)
		# Frappe queues a job of its own for a deleted record.
		ours = [call for call in enqueue.call_args_list if call.args[:1] == (sharing.JOB,)]
		self.assertEqual([call.kwargs for call in ours], [{"queue": "long", "items": [], "settings": True}])
		self.assertFalse(self.stored().share_image)
		self.assertFalse(on_disk(row.share_image))
		self.run_job(settings=True)
		self.assertEqual(self.stored().share_width, 10)

	# covers: AC-15
	def test_deleting_an_item_takes_its_copy_offline(self):
		row = self.ready("Never sold hammer", content=photo((900, 800)))
		self.assertEqual(len(copies_of(row)), 3)
		frappe.delete_doc(ITEM, "Never sold hammer")
		self.commit()
		for copy in copies_of(row):
			self.assertFalse(on_disk(copy))
		self.assertFalse(on_disk(row.store_image))
