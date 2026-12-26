"""The small copies the store's pages show, and photos with nothing hidden in them (spec 0048)."""

import os
import random
import re
import zlib
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase
from PIL import Image, ImageCms, ImageDraw
from rq.timeouts import JobTimeoutException

from frappe_books.store import catalogue, images, pages, pictures, sharing
from frappe_books.store.cart import build_cart
from frappe_books.store.items import set_published
from frappe_books.store.settings import public_settings
from frappe_books.tests.subscription import lock_site, managed_site, unlock_site
from frappe_books.tests.test_store_look import private_file
from frappe_books.tests.test_store_sharing import (
	GPS_TAG,
	ITEM,
	ORIENTATION_TAG,
	SETTINGS,
	SharingTestCase,
	copies_of,
	emptied,
	facts,
	noise,
	on_disk,
	opened,
	photo,
	tags,
)

KB = 1024
SECRET = b"home at 6.82 south"
PIXEL_KINDS = ("JPEG", "PNG", "WEBP")
HIGH = 'fetchpriority="high"'


def halves(size, left="red", right="blue", kind="PNG", mode="RGB", **save):
	"""A picture with a colour on each side, so a turn or a cut shows."""
	picture = Image.new(mode, size, left)
	ImageDraw.Draw(picture).rectangle((size[0] // 2, 0, size[0], size[1]), fill=right)
	output = BytesIO()
	picture.save(output, kind, **save)
	return output.getvalue()


def turned(turn=6, place=True):
	exif = Image.Exif()
	exif[ORIENTATION_TAG] = turn
	if place:
		exif.get_ifd(GPS_TAG)[1] = "S"
	return exif


def jpeg_block(marker, body):
	return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2) + body


def png_block(name, body):
	return len(body).to_bytes(4) + name + body + zlib.crc32(name + body).to_bytes(4)


def webp_block(name, body):
	return name + len(body).to_bytes(4, "little") + body + b"\x00" * (len(body) % 2)


def with_hidden(kind, **save):
	"""A photo that says where it was taken in every place its format has, and goes on after its end."""
	picture = Image.effect_noise((60, 40), 80).convert("RGB")
	output = BytesIO()
	if kind == "JPEG":
		picture.save(output, kind, exif=turned(), comment=SECRET, xmp=SECRET, **save)
		content = output.getvalue()
		content = content[:2] + jpeg_block(0xE2, b"MPF\x00" + SECRET) + content[2:]
		return content + photo((20, 20), comment=SECRET)
	if kind == "PNG":
		picture.save(output, kind, exif=turned(), **save)
		content = output.getvalue()
		# After the signature and IHDR.
		hidden = png_block(b"tEXt", b"Comment\x00" + SECRET) + png_block(b"zzZz", SECRET)
		return content[:33] + hidden + content[33:] + SECRET
	picture.save(output, kind, exif=turned(), xmp=SECRET, **save)
	content = output.getvalue() + webp_block(b"ZZZZ", SECRET)
	return b"RIFF" + (len(content) - 8).to_bytes(4, "little") + content[8:] + SECRET


def picture_starts(kind, content):
	"""Where the first byte of the picture's own data is."""
	if kind == "JPEG":
		at = content.index(b"\xff\xda")
		return at + 2 + int.from_bytes(content[at + 2 : at + 4])
	return content.index(b"IDAT") + 4 if kind == "PNG" else content.index(b"VP8 ") + 8


def near(first, second, delta=12):
	return all(abs(a - b) <= delta for a, b in zip(first, second, strict=True))


class UnitTestSmallCopies(UnitTestCase):
	def one(self, content, copy):
		[(data, width, height)] = pictures.make_copies(content, copy)
		made = opened(data)
		self.assertEqual((made.format, made.size), ("WEBP", (width, height)))
		return made, len(data)

	# covers: AC-5
	def test_a_heavy_photo_steps_down_and_a_plain_one_stays_full_size(self):
		plain, size = self.one(photo((900, 700)), pictures.SMALL)
		self.assertEqual(plain.size, (360, 360))
		self.assertLessEqual(size, 10 * KB)
		busy = noise((250, 250))
		made, size = self.one(busy, pictures.SMALL)
		# Pure noise fits nowhere, so the last try is kept.
		self.assertEqual(made.size, (240, 240))
		self.assertGreater(size, 10 * KB)

	# covers: AC-5
	def test_quality_goes_down_before_size_does(self):
		content = noise((800, 800))
		tried = []
		save = Image.Image.save

		def remember(self, target, kind=None, **values):
			tried.append((self.width, values.get("quality")))
			return save(self, target, kind, **values)

		with patch.object(Image.Image, "save", remember):
			pictures.make_copies(content, pictures.SMALL)
		self.assertEqual(tried, [(side, q) for side in (360, 300, 240) for q in (75, 65, 55, 45)])

	# covers: AC-5
	def test_every_shape_is_cut_from_the_centre_and_never_enlarged(self):
		for copy, size, expected in (
			(pictures.SMALL, (4000, 1000), (360, 360)),
			(pictures.MEDIUM, (4000, 1000), (720, 720)),
			(pictures.MEDIUM, (500, 900), (500, 500)),
			(pictures.SMALL, (200, 200), (200, 200)),
			(pictures.LOGO, (800, 200), (176, 44)),
			(pictures.LOGO, (100, 40), (100, 40)),
			(pictures.LOGO, (3000, 1), (176, 1)),
			(pictures.BANNER_SMALL, (3000, 1000), (720, 240)),
			(pictures.BANNER_LARGE, (3000, 1000), (1440, 480)),
			(pictures.BANNER_LARGE, (1000, 300), (1000, 300)),
			(pictures.BANNER_SMALL, (800, 4000), (720, 1080)),
		):
			for kind in ("JPEG", "PNG"):
				with self.subTest(size=size, kind=kind):
					made, _size = self.one(photo(size, kind=kind), copy)
					self.assertEqual(made.size, expected)

		wide = Image.new("RGB", (400, 100), "red")
		wide.paste("lime", (150, 0, 250, 100))
		output = BytesIO()
		wide.save(output, "PNG")
		made = self.one(output.getvalue(), pictures.SMALL)[0].convert("RGB")
		for point in ((3, 50), (50, 50), (96, 50)):
			self.assertTrue(near(made.getpixel(point), (0, 255, 0), 30), made.getpixel(point))

	# covers: AC-5
	def test_a_turned_photo_is_upright_in_every_direction(self):
		for turn in range(1, 9):
			with self.subTest(turn):
				plain = halves((400, 200), exif=turned(turn))
				expected = pictures.ImageOps.exif_transpose(opened(plain))
				made, _size = self.one(plain, pictures.LOGO)
				self.assertEqual(made.size, (176, 88) if turn < 5 else (88, 176))
				self.assertFalse(made.getexif())
				for x, y in ((0.1, 0.1), (0.9, 0.1), (0.1, 0.9)):
					here = made.convert("RGB").getpixel((int(x * made.width), int(y * made.height)))
					there = expected.getpixel((int(x * expected.width), int(y * expected.height)))
					self.assertTrue(near(here, there, 40), (here, there))

	# covers: AC-5
	def test_a_tall_banner_turned_by_its_photo_is_cut_upright(self):
		made, _size = self.one(photo((3000, 1000), exif=turned(6)), pictures.BANNER_SMALL)
		self.assertEqual(made.size, (720, 1080))

	# covers: AC-5
	def test_see_through_parts_stay_see_through(self):
		content = halves((300, 300), (0, 0, 0, 0), (200, 30, 30, 255), mode="RGBA")
		made, _size = self.one(content, pictures.LOGO)
		self.assertEqual(made.mode, "RGBA")
		self.assertEqual(made.getpixel((10, 80))[3], 0)
		self.assertEqual(made.getpixel((160, 80))[3], 255)
		palette = Image.new("P", (200, 200), 0)
		palette.putpalette([0, 0, 0, 255, 0, 0])
		output = BytesIO()
		palette.save(output, "PNG", transparency=0)
		self.assertEqual(self.one(output.getvalue(), pictures.SMALL)[0].getpixel((5, 5))[3], 0)

	# covers: AC-5
	def test_colours_are_the_standard_ones(self):
		cmyk, _size = self.one(photo(mode="CMYK", color=(0, 255, 255, 0)), pictures.SMALL)
		self.assertTrue(near(cmyk.getpixel((5, 5)), (255, 0, 0), 30), cmyk.getpixel((5, 5)))
		grey, _size = self.one(photo(kind="PNG", mode="I;16", color=(120 * 257,)[0]), pictures.SMALL)
		self.assertTrue(near(grey.getpixel((5, 5)), (120, 120, 120), 4))

		# A profile whose red and green are the other way round, so using it shows.
		lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
		swapped = lab.replace(b"rXYZ", b"tmpX").replace(b"gXYZ", b"rXYZ").replace(b"tmpX", b"gXYZ")
		plain = photo(color=(200, 40, 40), kind="PNG")
		for profile, changes in ((swapped, True), (b"not a profile", False), (lab, False)):
			with self.subTest(profile[:12]):
				content = photo(color=(200, 40, 40), kind="PNG", icc_profile=profile)
				made, _size = self.one(content, pictures.SMALL)
				same = near(made.getpixel((5, 5)), self.one(plain, pictures.SMALL)[0].getpixel((5, 5)), 6)
				self.assertEqual(same, not changes)
				self.assertNotIn("icc_profile", made.info)

	# covers: AC-5
	def test_what_cannot_be_read_whole_is_a_bad_picture(self):
		whole = noise((200, 200))
		for bad in (b"", b"text", whole[: len(whole) // 2]):
			with self.subTest(len(bad)), self.assertRaises(pictures.BadPicture):
				pictures.make_copies(bad, pictures.SMALL)
		with patch.object(pictures, "MAX_PIXELS", 99), self.assertRaises(pictures.BadPicture):
			pictures.make_copies(photo((10, 10)), pictures.SMALL)
		with (
			patch.object(pictures, "_made", side_effect=JobTimeoutException),
			self.assertRaises(JobTimeoutException),
		):
			pictures.make_copies(photo(), pictures.SMALL)


class UnitTestCleanPhotos(UnitTestCase):
	# covers: AC-16
	def test_nothing_hidden_is_left_and_not_a_pixel_changes(self):
		for kind, save in (
			("JPEG", {}),
			("JPEG", {"progressive": True}),
			("JPEG", {"restart_marker_blocks": 1}),
			("PNG", {}),
			("WEBP", {}),
			("WEBP", {"lossless": True}),
		):
			with self.subTest(kind, **save):
				content = with_hidden(kind, **save)
				self.assertIn(SECRET, content)
				self.assertTrue(opened(content).getexif().get_ifd(GPS_TAG))
				clean = pictures.clean(content)
				self.assertNotIn(SECRET, clean)
				self.assertNotIn(b"MPF", clean)
				self.assertNotIn(b"ZZZZ", clean)
				self.assertNotIn(b"zzZz", clean)
				before, after = opened(content), opened(clean)
				self.assertEqual(after.tobytes(), before.tobytes())
				self.assertEqual(dict(after.getexif()), {ORIENTATION_TAG: 6})
				self.assertEqual(pictures.clean(clean), clean)

	# covers: AC-16
	def test_a_photo_that_needs_no_turn_gets_no_new_block(self):
		for kind in PIXEL_KINDS:
			for turn in (1, 9):
				with self.subTest(kind, turn=turn):
					clean = pictures.clean(photo(kind=kind, exif=turned(turn)))
					self.assertFalse(opened(clean).getexif())
					self.assertEqual(pictures.clean(clean), clean)

	# covers: AC-16
	def test_a_clean_file_keeps_its_bytes_and_its_colours(self):
		profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
		for kind in PIXEL_KINDS:
			with self.subTest(kind):
				plain = photo(kind=kind)
				self.assertEqual(pictures.clean(plain), plain)
				coloured = pictures.clean(photo(kind=kind, icc_profile=profile, exif=turned()))
				self.assertEqual(opened(coloured).info["icc_profile"], profile)
		see_through = photo(kind="WEBP", mode="RGBA", color=(9, 9, 9, 50))
		self.assertEqual(opened(pictures.clean(see_through)).mode, "RGBA")

	# covers: AC-16
	def test_the_header_of_a_webp_is_put_right(self):
		clean = pictures.clean(photo(kind="WEBP", exif=turned(1), xmp=SECRET))
		self.assertEqual(clean[12:16], b"VP8X")
		self.assertEqual(clean[20] & 0x2C, 0)
		self.assertEqual(int.from_bytes(clean[4:8], "little"), len(clean) - 8)

	# covers: AC-16
	def test_odd_exif_never_stops_a_photo(self):
		for exif in (b"", b"II", b"XX*\x00", b"MM\x00*\xff\xff\xff\xff", b"II*\x00\x08\x00\x00\x00\xff\xff"):
			with self.subTest(exif):
				plain = photo()
				content = plain[:2] + jpeg_block(0xE1, b"Exif\x00\x00" + exif) + plain[2:]
				self.assertEqual(pictures.clean(content), plain)

	# covers: AC-17
	def test_a_photo_cut_off_inside_its_picture_is_kept_as_far_as_it_goes(self):
		for kind in PIXEL_KINDS:
			output = BytesIO()
			Image.effect_noise((200, 200), 90).convert("RGB").save(output, kind)
			whole = output.getvalue()
			start = picture_starts(kind, whole)
			for end in (start + 1, (start + len(whole)) // 2, len(whole) - 1):
				with self.subTest(kind, end=end):
					cut = whole[:end]
					clean = pictures.clean(cut)
					self.assertEqual(clean, cut)

	# covers: AC-17
	def test_a_file_that_ends_in_a_dropped_block_loses_only_that_block(self):
		plain = photo()
		self.assertEqual(
			pictures.clean(plain[:-2] + jpeg_block(0xE1, SECRET * 9)[:40]), plain[:-2], "after the picture"
		)
		with self.assertRaises(pictures.BadPicture):
			pictures.clean(plain[:2] + jpeg_block(0xE1, SECRET * 9)[:40])

		plain = photo(kind="PNG")
		self.assertEqual(pictures.clean(plain[:-12] + png_block(b"tEXt", SECRET)[:-9]), plain[:-12])
		with self.assertRaises(pictures.BadPicture):
			pictures.clean(plain[:33] + png_block(b"tEXt", SECRET)[:-9])

		plain = photo(kind="WEBP")
		cut = plain + webp_block(b"XMP ", SECRET)[:-3]
		cut = b"RIFF" + (len(cut) - 5).to_bytes(4, "little") + cut[8:]
		self.assertEqual(pictures.clean(cut), plain)
		with self.assertRaises(pictures.BadPicture):
			pictures.clean(plain[:12] + webp_block(b"XMP ", SECRET)[:-3])

	# covers: AC-17
	def test_blocks_that_cannot_be_followed_before_the_picture_refuse_it(self):
		jpeg, png, webp = (photo(kind=kind) for kind in PIXEL_KINDS)
		tall = webp_block(b"VP8X", b"\x00" * 10)
		for name, bad in {
			"jpeg junk": jpeg[:2] + b"junk" + jpeg[2:],
			"jpeg wrong length": jpeg[:2] + b"\xff\xe1\x00\x01" + jpeg[2:],
			"jpeg second start": jpeg[:2] + jpeg,
			"jpeg tables only": jpeg[: jpeg.index(b"\xff\xda")],
			"jpeg cut table": jpeg[: jpeg.index(b"\xff\xdb") + 9],
			"jpeg ends at once": jpeg[:2] + b"\xff\xd9" + jpeg[2:],
			"png junk": png[:8] + frappe.generate_hash(length=24).encode(),
			"png no header first": png[:8] + png_block(b"tEXt", SECRET) + png[8:],
			"png no picture": png[:33] + png[-12:],
			"png cut header": png[:20],
			"webp empty": webp[:12],
			"webp header only": webp[:12] + tall,
			"webp cut profile": webp[:12] + webp_block(b"ICCP", SECRET)[:-4],
			"gif": photo(kind="GIF"),
		}.items():
			with self.subTest(name), self.assertRaises(pictures.BadPicture):
				pictures.clean(bad)

	# covers: AC-16
	def test_no_file_however_odd_breaks_it_or_keeps_its_secret(self):
		random.seed(48)
		for kind in PIXEL_KINDS:
			content = with_hidden(kind)
			for _ in range(400):
				odd = bytearray(content)
				for _change in range(random.randint(1, 4)):
					odd[random.randrange(12, len(odd))] = random.randrange(256)
				try:
					clean = pictures.clean(bytes(odd))
				except pictures.BadPicture:
					continue
				self.assertEqual(pictures.clean(clean), clean)


class PictureTestCase(SharingTestCase):
	def ready(self, name="Hammer", content=None, **values):
		doc = self.item_with_photo(name, content or photo((900, 800)), **values)
		self.run_job(doc.name)
		return doc, self.stored(doc.name)

	def shop(self, **values):
		self.set_images(**{field: self.upload(content) for field, content in values.items()})
		self.run_job(settings=True)
		return self.stored()

	def sources(self, path="/"):
		return re.findall(r'<(?:img|source)[^>]* src(?:set)?="([^"]+)"', self.html(path))


class IntegrationTestSmallStoreCopies(PictureTestCase):
	# covers: AC-5, AC-6, AC-10, AC-13
	def test_a_photo_ends_up_as_a_light_card_and_item_page(self):
		doc = self.item_with_photo(content=photo((900, 800)))
		full = doc.store_image
		for path in ("/", "/item/Hammer"):
			self.assertEqual(self.sources(path), [full])
		self.run_job(doc.name)
		row = self.stored(doc.name)
		# The run cleared the kept list, so the next page has the copy without a minute's wait.
		for path in ("/", "/group/_more", "/search?q=hammer"):
			self.assertEqual(self.sources(path), [row.store_image_small])
		self.assertEqual(self.sources("/item/Hammer"), [row.store_image_medium])
		for field, side in (("store_image_small", 360), ("store_image_medium", 720)):
			made = opened(images.read_public(row[field]))
			self.assertEqual((made.format, made.size), ("WEBP", (side, side)))
		self.assertTrue(os.path.basename(row.store_image_small).startswith("small-"))
		self.assertTrue(os.path.basename(row.store_image_medium).startswith("medium-"))
		raw = self.raw("/item/Hammer")
		self.assertTrue(facts(raw)["Product"]["image"].endswith(full))
		self.assertTrue(tags(raw)["og:image"].endswith(row.share_image))

	# covers: AC-10
	def test_cart_lines_show_the_small_copy_only_while_it_is_current(self):
		doc, row = self.ready()
		line = [{"item": doc.name, "qty": 1}]
		self.assertEqual(build_cart(line, None)["lines"][0]["image_small"], row.store_image_small)
		doc.reload()
		doc.image = self.upload(photo((500, 400)))
		doc.save()
		self.commit()
		self.assertIsNone(build_cart(line, None)["lines"][0]["image_small"])
		for path in ("/", "/item/Hammer"):
			self.assertEqual(self.sources(path), [doc.store_image])

	# covers: AC-10
	def test_rows_kept_by_the_old_code_break_no_page(self):
		self.item("Hammer")
		old = frappe.cache.make_key("books_store:catalogue")
		frappe.cache.set(old, '[{"name": "Old", "price": "1"}]', ex=60)
		self.addCleanup(frappe.cache.delete, old)
		self.assertNotEqual(catalogue.CACHE_KEY, "books_store:catalogue")
		self.assertIn("Hammer", self.html())

	# covers: AC-6, AC-10, AC-11, AC-13, AC-14
	def test_the_logo_and_banner_have_copies_of_their_own(self):
		self.item("Hammer")
		self.set_images(logo=self.upload(photo((600, 300))), banner=self.upload(photo((3000, 1000))))
		row = self.stored()
		self.assertEqual(self.sources()[:2], [row.logo, row.banner])
		self.assertNotIn("<picture>", self.html())
		before = public_settings()
		self.assertEqual((before["logo_small"], before["banner_copies"]), (None, None))

		self.run_job(settings=True)
		row = self.stored()
		self.assertEqual((row.logo_source, row.banner_source), (row.logo, row.banner))
		self.assertEqual((row.banner_width, row.banner_height), (1440, 480))
		self.assertEqual(opened(images.read_public(row.logo_small)).size, (176, 88))
		self.assertEqual(opened(images.read_public(row.banner_small)).size, (720, 240))
		html = self.html()
		self.assertIn(
			f'<picture><source media="(min-width: 720px)" srcset="{row.banner_large}"><img class="banner" '
			f'src="{row.banner_small}" alt="" width="1440" height="480" {HIGH}></picture>',
			html,
		)
		self.assertIn(f'<link rel="icon" href="{row.logo_small}">', html)
		self.assertIn(f'<img class="logo" src="{row.logo_small}"', html)
		self.assertTrue(facts(self.raw())["OnlineStore"]["logo"].endswith(row.logo))
		public = public_settings()
		self.assertEqual(public["logo_small"], row.logo_small)
		self.assertEqual(
			public["banner_copies"],
			{"small": row.banner_small, "large": row.banner_large, "width": 1440, "height": 480},
		)
		self.assertFalse({"logo_source", "banner_source", "share_source"} & set(public))

		self.save_store(store_enabled=0, logo=row.logo, banner=row.banner)
		self.assertEqual(self.sources(), [row.logo_small])
		self.save_store(logo=self.upload(), banner=self.upload())
		public = public_settings()
		self.assertEqual((public["logo_small"], public["banner_copies"]), (None, None))

	# covers: AC-12
	def test_one_picture_on_a_page_loads_first_and_never_waits(self):
		for n in range(7):
			self.item(f"Item {n}")
		frappe.db.set_value(ITEM, "Item 5", "store_image", "/files/five.png")
		frappe.db.set_value(ITEM, "Item 6", "store_image", "/files/six.png")
		self.commit()
		self.drop_catalogue()
		for path in ("/", "/group/_more", "/search?q=item"):
			with self.subTest(path):
				found = re.findall(r"<img [^>]*>", self.html(path))
				self.assertEqual([HIGH in tag for tag in found], [True, False])
				self.assertEqual(['loading="lazy"' in tag for tag in found], [False, True])
		self.assertEqual(self.html("/item/Item 5").count(HIGH), 1)
		self.assertEqual(self.html("/item/Item 0").count(HIGH), 0)

		self.shop(banner=photo((300, 100)))
		html = self.html()
		self.assertEqual(html.count(HIGH), 1)
		self.assertIn(HIGH, re.search(r'<img class="banner"[^>]*>', html)[0])
		self.assertEqual(self.html("/group/_more").count(HIGH), 1)

	# covers: AC-6
	def test_a_failed_small_copy_leaves_the_share_picture_and_is_tried_the_next_day(self):
		doc = self.item_with_photo(content=photo((900, 800)))
		before = self.error_logs()
		with patch.object(pictures, "make_copies", side_effect=ValueError):
			self.run_job(doc.name)
			row = self.stored(doc.name)
			self.assertEqual(row.share_source, doc.store_image)
			self.assertEqual(copies_of(row), {row.share_image})
			self.assertEqual(self.error_logs(), before + 1)
			# Once a run, though it looks again until nothing is left.
			sharing.update_missing_share_images()
			self.assertEqual(self.error_logs(), before + 2)
			self.assertEqual(self.stored(doc.name), row)
		sharing.update_missing_share_images()
		after = self.stored(doc.name)
		self.assertEqual(len(copies_of(after)), 3)
		self.assertEqual(after.share_image, row.share_image)
		with patch.object(pictures, "make_copies", side_effect=JobTimeoutException):
			other = self.item_with_photo("Saw")
			self.assertRaises(JobTimeoutException, self.run_job, other.name)

	# covers: AC-6, AC-7
	def test_a_passing_error_is_tried_the_next_day_and_a_bad_picture_is_not(self):
		self.set_images(logo=self.upload(photo((90, 90))))
		with patch.object(pictures.Image.Image, "resize", side_effect=OSError("encoder")):
			self.run_job(settings=True)
		row = self.stored()
		self.assertFalse(row.logo_small or row.logo_source)
		sharing.update_missing_share_images()
		self.assertTrue(self.stored().logo_small)

		content = noise((200, 200))
		self.set_images(logo=self.upload(content[: len(content) // 2]))
		self.run_job(settings=True)
		row = self.stored()
		self.assertFalse(row.logo_small)
		self.assertEqual(row.logo_source, row.logo)

	# covers: AC-7
	def test_an_item_taken_off_the_store_meanwhile_gets_no_copies(self):
		doc = self.item_with_photo()
		make = pictures.make_picture

		def unpublish_meanwhile(content):
			doc.reload()
			doc.show_in_store = 0
			doc.save()
			self.commit()
			return make(content)

		with patch.object(pictures, "make_picture", unpublish_meanwhile):
			self.run_job(doc.name)
		self.assertFalse(copies_of(self.stored(doc.name)))

	# covers: AC-6
	def test_one_failing_settings_set_leaves_the_other_two_done(self):
		self.set_images(logo=self.upload(photo((90, 90))), banner=self.upload(photo((300, 100))))
		before = self.error_logs()
		with patch.object(pictures, "BANNER_SMALL", None):
			sharing.update_missing_share_images()
		row = self.stored()
		self.assertTrue(row.share_image and row.logo_small)
		self.assertFalse(row.banner_small or row.banner_large or row.banner_width)
		self.assertEqual(self.error_logs(), before + 1)

	# covers: AC-6
	def test_a_run_that_is_stopped_still_clears_the_kept_list(self):
		first, second = self.item_with_photo("A one"), self.item_with_photo("B two")
		self.html()
		make = pictures.make_picture
		calls = []

		def stop_at_the_second(content):
			calls.append(1)
			if len(calls) > 1:
				raise JobTimeoutException
			return make(content)

		with patch.object(pictures, "make_picture", stop_at_the_second):
			self.assertRaises(JobTimeoutException, self.run_job, first.name, second.name)
		self.assertIn(self.stored(first.name).store_image_small, self.html())

	# covers: AC-6, AC-10
	def test_a_locked_site_writes_nothing(self):
		doc = self.item_with_photo()
		self.set_images(logo=self.upload(), banner=self.upload())
		self.addCleanup(unlock_site)
		with managed_site():
			lock_site()
			self.run_job(doc.name, settings=True)
			sharing.update_missing_share_images()
		self.assertFalse(copies_of(self.stored(doc.name)) or copies_of(self.stored()))

	# covers: AC-7
	def test_an_item_from_before_gets_its_small_copies_and_an_unlisted_one_none(self):
		for name in ("Listed", "Unlisted"):
			self.ready(name)
			row = self.stored(name)
			for url in (row.store_image_small, row.store_image_medium):
				frappe.db.delete("File", {"file_url": url})
			frappe.db.set_value(ITEM, name, {"store_image_small": None, "store_image_medium": None})
		doc = frappe.get_doc(ITEM, "Unlisted")
		doc.show_in_store = 0
		doc.save()
		self.commit()
		before = {name: self.stored(name) for name in ("Listed", "Unlisted")}
		with patch.object(pictures, "make_picture", wraps=pictures.make_picture) as make:
			sharing.update_missing_share_images()
			self.assertEqual(make.call_count, 1)
		self.assertEqual(self.stored("Unlisted"), before["Unlisted"])
		self.assertTrue(on_disk(before["Unlisted"].share_image))
		listed = self.stored("Listed")
		self.assertEqual(listed.share_image, before["Listed"].share_image)
		self.assertEqual(len(copies_of(listed)), 3)

	# covers: AC-7
	def test_a_lost_file_of_any_copy_is_made_again(self):
		_doc, first = self.ready()
		for field in ("store_image_small", "store_image_medium"):
			with self.subTest(field):
				lost = self.stored("Hammer")[field]
				os.remove(frappe.get_site_path("public", lost.lstrip("/")))
				sharing.update_missing_share_images()
				row = self.stored("Hammer")
				self.assertNotEqual(row[field], lost)
				self.assertTrue(all(on_disk(url) for url in copies_of(row)))
				self.assertEqual(row.share_image, first.share_image)
				self.assertFalse(frappe.db.exists("File", {"file_url": lost}))

	# covers: AC-7
	def test_two_patches_queue_one_job(self):
		before = self.jobs_before()
		listed = frappe.get_file_items(frappe.get_app_path("frappe_books", "patches.txt"))
		for patch_name in ("make_store_share_images", "make_store_small_images"):
			self.assertIn(f"frappe_books.patches.{patch_name}", listed)
			frappe.get_attr(f"frappe_books.patches.{patch_name}.execute")()
		queued = [job.kwargs["method"] for job in self.waiting_jobs() if job.id not in before]
		self.assertEqual(queued, [sharing.CATCH_UP_JOB])

	# covers: AC-9
	def test_nobody_but_the_job_writes_the_shops_fields(self):
		row = self.shop(logo=photo((90, 90)), banner=photo((300, 100)))
		settings = frappe.get_single(SETTINGS)
		settings.update(
			{field: "/files/evil.webp" for field in ("logo_small", "logo_source", "banner_large")}
		)
		settings.banner_width = 9
		settings.save()
		self.commit()
		self.assertEqual(self.stored(), row)
		for doctype, fields in sharing.JOB_FIELDS.items():
			for field in fields:
				df = frappe.get_meta(doctype).get_field(field)
				self.assertTrue(df.hidden and df.read_only and df.no_copy, field)


class IntegrationTestSmallCopyDeleting(PictureTestCase):
	def delete(self, url, name):
		row = frappe.db.get_value("File", {"file_url": url, "attached_to_name": name})
		frappe.delete_doc("File", row, force=True)
		self.commit()

	def assert_offline(self, *urls):
		for url in urls:
			self.assertFalse(on_disk(url), url)
			self.assertFalse(frappe.db.exists("File", {"file_url": url}), url)

	# covers: AC-8
	def test_one_deleted_copy_takes_its_whole_set_and_none_comes_back(self):
		for field in ("share_image", "store_image_small", "store_image_medium"):
			with self.subTest(field):
				name = f"Item {field}"
				doc, row = self.ready(name, photo((900, 800)))
				self.html()
				self.delete(row[field], name)
				self.assertEqual(
					self.stored(name),
					{**emptied(ITEM), "share_source": doc.store_image, "store_image": doc.store_image},
				)
				self.assert_offline(*copies_of(row))
				self.assertTrue(on_disk(doc.store_image))
				sharing.update_missing_share_images()
				self.assertFalse(copies_of(self.stored(name)))
				# The kept list went with it.
				self.assertIn(doc.store_image, self.html())

	# covers: AC-8
	def test_the_photo_takes_every_copy_with_it(self):
		doc, row = self.ready()
		self.delete(doc.store_image, doc.name)
		self.assert_offline(doc.store_image, *copies_of(row))
		self.assertEqual(self.stored(doc.name), {**emptied(ITEM), "store_image": None})

	# covers: AC-8
	def test_items_with_equal_photos_keep_their_own_copies(self):
		content = photo((900, 800))
		_one, first = self.ready("A one", content)
		_two, second = self.ready("B two", content)
		self.assertEqual(copies_of(first), copies_of(second))
		self.delete(first.store_image_small, "A one")
		self.assertFalse(copies_of(self.stored("A one")))
		self.assertEqual(self.stored("B two"), second)
		self.assertTrue(all(on_disk(url) for url in copies_of(second)))
		self.delete(second.store_image_small, "B two")
		self.assert_offline(*copies_of(second))

	# covers: AC-8
	def test_a_tiny_photo_whose_copies_are_one_file(self):
		doc, row = self.ready(content=photo((40, 40)))
		self.assertEqual(row.store_image_small, row.store_image_medium)
		self.assertTrue(on_disk(row.store_image_small))
		doc.reload()
		doc.image = self.upload(photo((900, 800)))
		doc.save()
		self.commit()
		self.run_job(doc.name)
		new = self.stored(doc.name)
		self.assertEqual(len(copies_of(new)), 3)
		self.assert_offline(*copies_of(row))
		doc.reload()
		doc.image = self.upload(photo((30, 30)))
		doc.save()
		self.commit()
		self.run_job(doc.name)
		row = self.stored(doc.name)
		self.assert_offline(*copies_of(new))
		self.delete(row.store_image_small, doc.name)
		self.assert_offline(*copies_of(row))

	# covers: AC-8
	def test_one_tiny_picture_as_logo_and_banner(self):
		content = photo((40, 40), kind="WEBP")
		row = self.shop(logo=content, banner=content)
		self.assertEqual(row.logo, row.banner)
		self.assertEqual({row.banner_small, row.banner_large}, {row.logo_small})
		self.set_images(banner=self.upload(photo((3000, 1000))))
		self.run_job(settings=True)
		after = self.stored()
		self.assertEqual(after.logo_small, row.logo_small)
		self.assertTrue(on_disk(after.logo_small) and on_disk(after.logo))
		self.assertTrue(all(on_disk(url) for url in copies_of(after)))

		self.set_images(banner=self.upload(content))
		self.run_job(settings=True)
		row = self.stored()
		self.delete(row.logo_small, SETTINGS)
		left = self.stored()
		# The address was in two sets, and the share picture is in neither.
		self.assertEqual(copies_of(left), {row.share_image})
		self.assert_offline(row.logo_small)
		self.assertTrue(on_disk(row.logo) and on_disk(row.share_image))

	# covers: AC-8
	def test_a_banner_set_to_the_stores_own_large_copy_stays(self):
		row = self.shop(banner=noise((900, 300)))
		self.set_images(banner=row.banner_large)
		self.assertEqual(self.stored().banner, row.banner_large)
		self.run_job(settings=True)
		after = self.stored()
		self.assertEqual(after.banner_source, row.banner_large)
		self.assertTrue(on_disk(after.banner) and frappe.db.exists("File", {"file_url": after.banner}))
		self.assertTrue(all(on_disk(url) for url in copies_of(after)))
		self.assert_offline(row.banner_small)

	# covers: AC-8
	def test_a_deleted_logo_takes_only_its_own_copy(self):
		row = self.shop(logo=photo((600, 300)), banner=photo((3000, 1000)))
		self.delete(row.logo, SETTINGS)
		left = self.stored()
		self.assertFalse(left.logo or left.logo_small or left.logo_source)
		self.assert_offline(row.logo_small)
		self.assertEqual(copies_of(left), copies_of(row) - {row.logo_small})
		self.assertTrue(all(on_disk(url) for url in copies_of(left)))


class IntegrationTestCleanStorePhotos(PictureTestCase):
	def public(self, content, file_name="mine.jpg"):
		return private_file(content, file_name, is_private=0).file_url

	def keep_exif(self):
		"""Frappe's own setting off, so its upload leaves the photo as it is."""
		field = "strip_exif_metadata_from_uploaded_images"
		before = frappe.db.get_single_value("System Settings", field)
		frappe.db.set_single_value("System Settings", field, 0)
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.set_single_value, "System Settings", field, before)
		self.commit()

	# covers: AC-15, AC-16
	def test_every_picture_of_the_store_is_clean_whatever_frappes_setting(self):
		self.keep_exif()
		for kind in PIXEL_KINDS:
			for is_private in (1, 0):
				with self.subTest(kind, is_private=is_private):
					content = with_hidden(kind)
					upload = private_file(content, f"mine.{kind.lower()}", is_private=is_private)
					doc = self.item(f"{kind} {is_private}", image=upload.file_url)
					self.assertNotEqual(doc.store_image, upload.file_url)
					shown = images.read_public(doc.store_image)
					self.assertEqual(shown, pictures.clean(content))
					self.assertNotIn(SECRET, shown)
					self.assertEqual(frappe.get_doc("File", upload.name).get_content(), content)
					self.run_job(doc.name)
					self.assertEqual(self.stored(doc.name).share_height, 60)
		self.set_images(
			logo=self.public(with_hidden("PNG"), "a.png"), banner=self.public(with_hidden("WEBP"), "b.webp")
		)
		row = self.stored()
		for url in (row.logo, row.banner):
			self.assertNotIn(SECRET, images.read_public(url))

	# covers: AC-16
	def test_with_frappes_setting_on_a_turned_photo_is_upright_and_clean(self):
		self.keep_exif()
		content = with_hidden("JPEG")
		url = self.public(content)
		frappe.db.set_single_value("System Settings", "strip_exif_metadata_from_uploaded_images", 1)
		self.commit()
		doc = self.item("Hammer", image=url)
		shown = images.read_public(doc.store_image)
		self.assertNotIn(SECRET, shown)
		self.assertEqual(opened(shown).size, (40, 60))
		self.assertFalse(opened(shown).getexif())

	# covers: AC-15
	def test_a_clean_public_photo_keeps_its_address(self):
		for kind in PIXEL_KINDS:
			with self.subTest(kind):
				url = self.public(photo(kind=kind), f"mine.{kind.lower()}")
				self.assertEqual(self.item(kind, image=url).store_image, url)

	# covers: AC-15
	def test_deleting_the_shops_own_public_file_leaves_the_clean_copy(self):
		self.keep_exif()
		url = self.public(with_hidden("JPEG"))
		doc = self.item("Hammer", image=url)
		for name in frappe.get_all("File", {"file_url": url}, pluck="name"):
			if frappe.db.exists("File", name):
				frappe.delete_doc("File", name, force=True)
		self.commit()
		self.assertFalse(on_disk(url))
		self.assertEqual(self.stored("Hammer").store_image, doc.store_image)
		self.assertTrue(on_disk(doc.store_image))

	# covers: AC-15
	def test_the_shops_own_public_file_is_never_written_over(self):
		# Frappe keeps these signs in a File's name but not in its address, so it doesn't see that the name is taken.
		self.keep_exif()
		for sign in "#%?\\":
			with self.subTest(sign):
				content = with_hidden("PNG")
				url = self.public(content, f"IMG {sign}2.png")
				self.commit()
				doc = self.item(f"Sign {ord(sign)}", image=url)
				self.assertNotEqual(doc.store_image, url)
				self.assertEqual(images.read_public(url), content)
				frappe.db.rollback()
				self.assertEqual(images.read_public(url), content)

	# covers: AC-15
	def test_a_refused_save_leaves_the_shops_own_public_file(self):
		self.keep_exif()
		content = with_hidden("PNG")
		url = self.public(content, "logo #2.png")
		bad = self.public(photo(kind="GIF"), "bad.gif")
		self.commit()
		with self.assertRaises(images.StoreImageError):
			self.set_images(logo=url, banner=bad)
		frappe.db.rollback()
		self.assertTrue(on_disk(url))
		self.assertEqual(images.read_public(url), content)

	# covers: AC-15
	def test_two_private_photos_with_one_name_have_two_copies(self):
		first, second = photo(), photo((30, 30))
		urls = [
			self.item(name, image=self.upload(content, "IMG #3.jpg")).store_image
			for name, content in (("One", first), ("Two", second))
		]
		self.assertEqual([images.read_public(url) for url in urls], [first, second])

	# covers: AC-15, AC-17
	def test_a_public_file_the_store_cannot_clean_is_refused_and_never_filled_in(self):
		svg = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
		big = photo() + b"0" * images.MAX_BYTES
		broken = photo()[:20]
		for content, name in (
			(photo(kind="GIF"), "a.gif"),
			(svg, "a.svg"),
			(big, "a.jpg"),
			(broken, "b.png"),
		):
			with self.subTest(name):
				url = self.public(content, name)
				self.assertFalse(images.is_usable(url))
				with self.assertRaisesRegex(images.StoreImageError, "could not be prepared"):
					self.set_images(logo=url)
				frappe.db.rollback()
		self.assertTrue(images.is_usable(self.public(photo())))

	# covers: AC-17
	def test_a_cut_off_photo_still_saves(self):
		content = noise((200, 200))
		cut = content[: len(content) // 2]
		doc = self.item("Hammer", image=self.upload(cut))
		self.assertEqual(images.read_public(doc.store_image), cut)

	# covers: AC-16
	def test_publishing_many_heavy_photos_decodes_none(self):
		names = [
			self.item(f"Bulk {n}", image=self.upload(with_hidden("PNG"), f"{n}.png"), show_in_store=0).name
			for n in range(3)
		]
		with patch.object(pictures.Image, "open", side_effect=AssertionError("decoded")):
			result = set_published(names, True)
		self.assertEqual(result, {"changed": 3, "skipped": []})
		self.assertTrue(all(pages.item_page(name)["item"]["image"] for name in names))
