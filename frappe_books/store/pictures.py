"""Making the store's small pictures, and taking hidden data out of a photo (specs 0047 and 0048).

Bytes in, bytes out: nothing here knows of records or files. `sharing.py` decides which copies to make and
`images.py` which photos to clean.
"""

import re
import struct
import zlib
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageCms, ImageFile, ImageOps
from rq.timeouts import JobTimeoutException

KB = 1024
MAX_PIXELS = 64_000_000
# What browsers show in a store. Pillow opens more, some by running another program.
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP")


class BadPicture(Exception):
	"""The picture will never make a copy, however often it is tried."""


def image_kind(content: bytes) -> str | None:
	"""The file extension for a JPEG, PNG or WebP, read from the content itself; None for anything else."""
	if content.startswith(b"\xff\xd8\xff"):
		return "jpg"
	if content.startswith(PNG_SIGNATURE):
		return "png"
	if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
		return "webp"
	return None


# Reading a photo


@contextmanager
def _opened(content: bytes):
	"""The photo in `content`, not decoded yet; `BadPicture` for one that can't be read whole.

	Only decode it inside: an error in making a copy may pass, so it must not count as a bad picture, which is
	never tried again.
	"""
	try:
		with _whole_files_only(), Image.open(BytesIO(content), formats=FORMATS) as photo:
			if photo.width * photo.height > MAX_PIXELS:
				raise BadPicture("Too many pixels")
			yield photo
	except (BadPicture, MemoryError, JobTimeoutException):
		raise
	except Exception as error:
		raise BadPicture("Not a picture") from error


@contextmanager
def _whole_files_only():
	"""Frappe tells Pillow to fill in what is missing of a cut off photo; here that is a bad picture."""
	before = ImageFile.LOAD_TRUNCATED_IMAGES
	ImageFile.LOAD_TRUNCATED_IMAGES = False
	try:
		yield
	finally:
		ImageFile.LOAD_TRUNCATED_IMAGES = before


def _grey_in_8_bits(photo: Image.Image) -> Image.Image:
	"""16 bits of grey, which Pillow would cut off at 255 rather than scale."""
	if not photo.mode.startswith("I;16"):
		return photo
	clear = photo.info.get("transparency")
	photo = photo.point(lambda value: value * (1 / 256)).convert("L")
	if clear is not None:
		photo.info["transparency"] = clear >> 8
	return photo


# The picture of a shared link (spec 0047 AC-10)

SHARE_BYTES = 300 * KB
# The box the picture is fitted to and the JPEG quality, tried in this order.
SHARE_ATTEMPTS = ((1200, 82), (1200, 70), (1200, 60), (800, 60))


def make_picture(content: bytes) -> tuple[bytes, int, int]:
	"""A small JPEG of the whole picture with its width and height, upright, on white, and with none of the
	photo's own data, which can say where it was taken."""
	with _opened(content) as photo:
		photo.load()
	small = _on_white(photo)

	data = b""
	for side, quality in SHARE_ATTEMPTS:
		small.thumbnail((side, side), Image.Resampling.LANCZOS)
		output = BytesIO()
		small.save(output, "JPEG", quality=quality, optimize=True)
		data = output.getvalue()
		if len(data) <= SHARE_BYTES:
			break
	return data, small.width, small.height


def _on_white(photo: Image.Image) -> Image.Image:
	photo = _grey_in_8_bits(photo)
	# A picture with no alpha of its own can still name one colour as see through.
	if photo.has_transparency_data:
		photo = photo.convert("RGBA")
	elif photo.mode not in ("RGB", "L"):
		photo = photo.convert("RGB")
	# Made small first, since turning or pasting a full size photo takes far more memory.
	side = SHARE_ATTEMPTS[0][0]
	photo.thumbnail((side, side), Image.Resampling.LANCZOS)
	photo = ImageOps.exif_transpose(photo)
	# A new picture, since Pillow can carry a comment or a place from the old one into the saved file.
	clean = Image.new("RGB", photo.size, "white")
	clean.paste(photo, mask=photo if photo.mode == "RGBA" else None)
	return clean


# The small WebP copies the pages show (spec 0048 AC-5)

QUALITIES = (75, 65, 55, 45)
# A taller banner is cut to this many times its width.
BANNER_HEIGHT = 1.5
ORIENTATION = 0x0112
TURNS = {
	2: Image.Transpose.FLIP_LEFT_RIGHT,
	3: Image.Transpose.ROTATE_180,
	4: Image.Transpose.FLIP_TOP_BOTTOM,
	5: Image.Transpose.TRANSPOSE,
	6: Image.Transpose.ROTATE_270,
	7: Image.Transpose.TRANSVERSE,
	8: Image.Transpose.ROTATE_90,
}
SIDEWAYS = (5, 6, 7, 8)


def _square(width: int, height: int) -> tuple[int, int, int]:
	side = min(width, height)
	return side, side, side


def _whole(width: int, height: int) -> tuple[int, int, int]:
	return width, height, max(width, height)


def _wide(width: int, height: int) -> tuple[int, int, int]:
	return width, max(1, min(height, round(width * BANNER_HEIGHT))), width


def _fitted_two_to_one(width: int, height: int) -> tuple[int, int, int]:
	return width, height, max(width, height * 2)


@dataclass(frozen=True)
class Copy:
	"""One kind of small copy. `cut` takes the photo's upright size, and answers with the part to keep from its
	centre and the length that `sizes` limit."""

	cut: Callable[[int, int], tuple[int, int, int]]
	sizes: tuple[int, ...]
	limit: int
	qualities: tuple[int, ...] = QUALITIES
	# The copy is centred on white of this size.
	canvas: tuple[int, int] | None = None


SMALL = Copy(_square, (360, 300, 240), 10 * KB)
MEDIUM = Copy(_square, (720, 600, 480), 50 * KB)
LOGO = Copy(_whole, (176,), 6 * KB)
BANNER_SMALL = Copy(_wide, (720, 600, 480), 40 * KB)
BANNER_LARGE = Copy(_wide, (1440,), 150 * KB)

# The two pictures of a push (spec 0052 AC-6). Android cuts the large one to about 2 to 1, so the whole photo is
# fitted into that shape. Neither gets smaller to meet its limit, so the quality may go further down.
PUSH_QUALITIES = (*QUALITIES, 30, 15, 5)
PUSH_SMALL = Copy(_square, (192,), 10 * KB, PUSH_QUALITIES, (192, 192))
PUSH_WIDE = Copy(_fitted_two_to_one, (1024,), 60 * KB, PUSH_QUALITIES, (1024, 512))


def make_copies(content: bytes, *copies: Copy) -> list[tuple[bytes, int, int]]:
	"""Each of `copies` as an upright WebP in standard colours and with no hidden data, with its width and
	height. The photo is decoded once."""
	with _opened(content) as photo:
		turn = photo.getexif().get(ORIENTATION)
		upright = photo.size[::-1] if turn in SIDEWAYS else photo.size
		# A JPEG can be read at a half, a quarter or an eighth of its size, which is far quicker.
		photo.draft(None, _drafted_size(photo.size, upright, copies))
		photo.load()

	photo = _grey_in_8_bits(photo)
	if photo.has_transparency_data:
		photo = photo.convert("RGBA")
	elif photo.mode not in ("RGB", "L", "CMYK"):
		photo = photo.convert("RGB")
	profile = photo.info.get("icc_profile")
	return [_made(photo, upright, turn, profile, copy) for copy in copies]


def _drafted_size(
	size: tuple[int, int], upright: tuple[int, int], copies: tuple[Copy, ...]
) -> tuple[int, int]:
	"""The least the whole photo may be read at, so that no copy is made larger than what is read."""
	scale = max(min(1, copy.sizes[0] / copy.cut(*upright)[2]) for copy in copies)
	return -int(-size[0] * scale // 1), -int(-size[1] * scale // 1)


def _made(photo: Image.Image, upright: tuple, turn: int | None, profile: bytes | None, copy: Copy):
	width, height, length = copy.cut(*upright)
	# Worked out from the photo's own size, since a drafted one is rounded.
	sizes = [
		(max(1, round(width * scale)), max(1, round(height * scale)))
		for scale in dict.fromkeys(min(1, size / length) for size in copy.sizes)
	]
	first = _small(photo, upright, turn, (width, height), sizes[0])
	first = _standard_colours(first, profile)
	data, made = b"", first
	for size in sizes:
		made = first if size == first.size else first.resize(size, Image.Resampling.LANCZOS)
		if copy.canvas:
			made = _on_canvas(made, copy.canvas)
		for quality in copy.qualities:
			output = BytesIO()
			made.save(output, "WEBP", quality=quality)
			data = output.getvalue()
			if len(data) <= copy.limit:
				return data, made.width, made.height
	return data, made.width, made.height


def _small(photo: Image.Image, upright: tuple, turn: int | None, kept: tuple, size: tuple) -> Image.Image:
	"""The centre of the photo, `kept` of its upright size, made `size` and turned the right way up. Turned last,
	since turning a full size photo takes far more memory."""
	if turn in SIDEWAYS:
		upright, kept, size = upright[::-1], kept[::-1], size[::-1]
	part_width = photo.width * kept[0] / upright[0]
	part_height = photo.height * kept[1] / upright[1]
	left, top = (photo.width - part_width) / 2, (photo.height - part_height) / 2
	small = photo.resize(
		size,
		Image.Resampling.LANCZOS,
		box=(left, top, left + part_width, top + part_height),
		reducing_gap=3.0,
	)
	return small.transpose(TURNS[turn]) if turn in TURNS else small


def _on_canvas(small: Image.Image, size: tuple[int, int]) -> Image.Image:
	canvas = Image.new("RGB", size, "white")
	place = ((size[0] - small.width) // 2, (size[1] - small.height) // 2)
	canvas.paste(small, place, small if small.mode == "RGBA" else None)
	return canvas


def _standard_colours(small: Image.Image, profile: bytes | None) -> Image.Image:
	"""The picture in sRGB, as a new one, since Pillow can carry the photo's own data into the saved file."""
	alpha = small.getchannel("A") if small.mode == "RGBA" else None
	colours = small.convert("RGB") if alpha else small
	if profile:
		try:
			colours = ImageCms.profileToProfile(
				colours,
				ImageCms.ImageCmsProfile(BytesIO(profile)),
				ImageCms.createProfile("sRGB"),
				outputMode="RGB",
			)
		except (ImageCms.PyCMSError, OSError, TypeError, ValueError):
			pass  # One that can't be read, or is for other colours than the photo has, is ignored.
	clean = Image.new("RGB", small.size)
	clean.paste(colours.convert("RGB"))
	if alpha:
		clean.putalpha(alpha)
	return clean


# Taking the hidden data out of a photo, without encoding it again (spec 0048 AC-16, AC-17)

EXIF_HEADER = b"Exif\x00\x00"
ICC_HEADER = b"ICC_PROFILE\x00"

SOI, EOI, SOS = 0xD8, 0xD9, 0xDA
APP0, APP1, APP2, APP14 = 0xE0, 0xE1, 0xE2, 0xEE
# The frame (C0 to CF, its tables among them) and the blocks a scan needs.
JPEG_PICTURE = frozenset((*range(0xC0, 0xC8), *range(0xC9, 0xD0), SOS, 0xDB, 0xDC, 0xDD, 0xDE, 0xDF))
# What ends the data of a scan: a marker that is neither a stuffed byte nor a restart.
AFTER_SCAN = re.compile(rb"\xff[^\x00\xff\xd0-\xd7]")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_KEPT = frozenset(
	(
		b"IHDR",
		b"PLTE",
		b"IDAT",
		b"IEND",
		b"tRNS",
		b"cHRM",
		b"gAMA",
		b"iCCP",
		b"sBIT",
		b"sRGB",
		b"cICP",
		b"pHYs",
	)
)

WEBP_PICTURE = frozenset((b"VP8 ", b"VP8L", b"ALPH", b"ANMF"))
WEBP_KEPT = WEBP_PICTURE | {b"VP8X", b"ANIM", b"ICCP"}
WEBP_HAS_ICC, WEBP_HAS_EXIF, WEBP_HAS_XMP = 0x20, 0x08, 0x04


def clean(content: bytes) -> bytes:
	"""The same picture with nothing hidden in the file: only the blocks that draw it, and which way up it goes.

	One that ends too soon is kept as far as it goes, since browsers show that much. `BadPicture` when the
	blocks before the picture can't be followed, so nothing hidden is ever let through unseen.
	"""
	match image_kind(content):
		case "jpg":
			return _clean_jpeg(content)
		case "png":
			return _clean_png(content)
		case "webp":
			return _clean_webp(content)
	raise BadPicture("Not a JPEG, PNG or WebP")


def _clean_jpeg(content: bytes) -> bytes:
	leading, kept = [], []
	turn = None
	seen_picture = False
	at, end = 2, len(content)
	while at < end:
		start = at
		while at < end and content[at] == 0xFF:
			at += 1
		if at == start or at == end:
			break
		marker = content[at]
		at += 1
		if marker == EOI:
			kept.append(b"\xff\xd9")
			break
		if marker < 0xC0 or 0xD0 <= marker <= SOI:
			break  # The start of another picture, a restart outside a scan, or no marker at all.
		# Every marker left is followed by its length, or the file is not what it says.
		size = int.from_bytes(content[at : at + 2]) if at + 2 <= end else 0
		if size < 2:
			break
		block = b"\xff" + content[at - 1 : at + size]
		body = content[at + 2 : at + size]
		is_whole = at + size <= end
		if marker == APP1 and body.startswith(EXIF_HEADER) and turn is None:
			turn = _orientation(body[len(EXIF_HEADER) :])
		if not is_whole and not seen_picture:
			break
		at += size
		if marker == APP0 and not kept:
			leading.append(block)
		elif (
			marker in JPEG_PICTURE
			or marker in (APP0, APP14)
			or (marker == APP2 and body.startswith(ICC_HEADER))
		):
			kept.append(block)
		if marker == SOS and is_whole:
			seen_picture = True
			after = AFTER_SCAN.search(content, at)
			stop = after.start() if after else end
			kept.append(content[at:stop])
			at = stop
	if not seen_picture:
		raise BadPicture("No picture could be followed in the JPEG")
	exif = EXIF_HEADER + _only_orientation(turn) if turn else b""
	if exif:
		leading.append(b"\xff\xe1" + (len(exif) + 2).to_bytes(2) + exif)
	return b"".join((b"\xff\xd8", *leading, *kept))


def _clean_png(content: bytes) -> bytes:
	kept = []
	turn = None
	seen_picture = False
	at, end = len(PNG_SIGNATURE), len(content)
	while at + 8 <= end:
		size, name = int.from_bytes(content[at : at + 4]), content[at + 4 : at + 8]
		stop = at + 12 + size
		if not kept and name != b"IHDR":
			break
		if name == b"IDAT":
			seen_picture = True
		if stop > end and not seen_picture:
			break
		if name == b"eXIf" and turn is None:
			turn = _orientation(content[at + 8 : at + 8 + size])
		if name in PNG_KEPT:
			kept.append(content[at:stop])
		at = stop
		if name == b"IEND":
			break
	if not seen_picture:
		raise BadPicture("No picture could be followed in the PNG")
	if turn:
		body = b"eXIf" + _only_orientation(turn)
		kept.insert(1, (len(body) - 4).to_bytes(4) + body + zlib.crc32(body).to_bytes(4))
	return PNG_SIGNATURE + b"".join(kept)


def _clean_webp(content: bytes) -> bytes:
	kept = []
	turn = None
	seen_picture = False
	at, end = 12, min(len(content), 8 + int.from_bytes(content[4:8], "little"))
	total = 4
	while at + 8 <= end:
		name, size = content[at : at + 4], int.from_bytes(content[at + 4 : at + 8], "little")
		body = content[at + 8 : min(at + 8 + size, end)]
		is_whole = len(body) == size
		if name in WEBP_PICTURE:
			seen_picture = True
		if not is_whole and not seen_picture:
			break
		if name == b"EXIF" and turn is None:
			turn = _orientation(body.removeprefix(EXIF_HEADER))
		at += 8 + size + size % 2
		if name in WEBP_KEPT:
			kept.append([name, size, body + (b"\x00" if is_whole and size % 2 else b"")])
			# As the block says and not as it is, so a browser still sees that a cut off file goes on.
			total += 8 + size + size % 2
	if not seen_picture:
		raise BadPicture("No picture could be followed in the WebP")

	header = next((block for block in kept if block[0] == b"VP8X" and block[1] >= 10), None)
	# Only a file with this header can say which way up it goes.
	turn = turn if header else None
	if header:
		flags = header[2][0] & ~(WEBP_HAS_ICC | WEBP_HAS_EXIF | WEBP_HAS_XMP)
		flags |= WEBP_HAS_ICC if any(block[0] == b"ICCP" for block in kept) else 0
		flags |= WEBP_HAS_EXIF if turn else 0
		header[2] = bytes([flags]) + header[2][1:]
	if turn:
		exif = _only_orientation(turn)
		kept.append([b"EXIF", len(exif), exif])
		total += 8 + len(exif)
	blocks = b"".join(name + size.to_bytes(4, "little") + body for name, size, body in kept)
	return b"RIFF" + total.to_bytes(4, "little") + b"WEBP" + blocks


def _orientation(tiff: bytes) -> int | None:
	"""Which way the photo must be turned, 2 to 8, from its EXIF data; None when it needs no turn."""
	order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
	try:
		(start,) = struct.unpack_from(f"{order}4xL", tiff)
		(count,) = struct.unpack_from(f"{order}H", tiff, start)
		for number in range(count):
			tag, kind, values, value = struct.unpack_from(f"{order}HHLH", tiff, start + 2 + number * 12)
			if tag == ORIENTATION:
				return value if (kind, values) == (3, 1) and value in TURNS else None
	except struct.error:
		pass  # EXIF data that can't be read is dropped with the rest.
	return None


def _only_orientation(turn: int) -> bytes:
	"""EXIF data that says which way the photo must be turned, and nothing else."""
	return struct.pack(">2sHLHHHLHHL", b"MM", 42, 8, 1, ORIENTATION, 3, 1, turn, 0, 0)
