# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Reject a check-in photo that is blurry, dark, blown out, or not one face.

The face count uses the bundled OpenCV frontal Haar cascade. No OpenCV,
NumPy, or other machine-learning package is imported. Face identity is
compared in the browser; this module only checks that the picture is usable.

Thresholds, measured on a grayscale image whose longest side is 160 px:
- BLUR_MIN 300: variance of a 4-neighbour Laplacian. A heavy blur falls under it.
- DARK_MIN 40: mean luminance (0-255). Darker than this is too dark.
- HOT_LEVEL 245 and HOT_SHARE 0.30: that share of pixels at or above 245 is overexposed.
- One frontal face. Hits are grouped; a box needs MIN_NEIGHBORS overlapping hits.
"""

from __future__ import annotations

import base64
import math
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from PIL import Image

BLUR_MIN = 300
DARK_MIN = 40
HOT_LEVEL = 245
HOT_SHARE = 0.30
MATCH_MAX = 0.6
PREVIEW_SIDE = 160
SCAN_SIDE = 360
MIN_FACE = 48
MIN_NEIGHBORS = 3
MIN_LONG_SIDE = 480
MSG_SMALL = "This photo is too small. Move closer and take it again."
MSG_BLUR = "This photo is blurry. Hold the phone still and take it again."
MSG_DARK = "This photo is too dark. Face the light and take it again."
MSG_BRIGHT = "This photo is too bright. Move out of the glare and take it again."
MSG_NONE = "No face in this photo. Put your face in the oval and take it again."
MSG_MANY = "More than one face in this photo. Only you should be in the frame. Take it again."
MSG_LIVE = "Take a live photo. A saved picture is not accepted."

_CASCADE = None


def assess_photo(data_url) -> dict:
	"""Decode the live photo and return ok, or an error the person can act on."""
	image, failed = _decode(data_url)
	if failed:
		return _bad(failed)
	if max(image.size) < MIN_LONG_SIDE:
		return _bad(MSG_SMALL)
	sharpness, brightness, hot = _clarity(image)
	if brightness < DARK_MIN:
		return _bad(MSG_DARK, sharpness, brightness, hot)
	if hot >= HOT_SHARE:
		return _bad(MSG_BRIGHT, sharpness, brightness, hot)
	if sharpness < BLUR_MIN:
		return _bad(MSG_BLUR, sharpness, brightness, hot)
	faces = count_faces(image)
	if faces == 0:
		return _bad(MSG_NONE, sharpness, brightness, hot, faces)
	if faces > 1:
		return _bad(MSG_MANY, sharpness, brightness, hot, faces)
	return {
		"ok": True,
		"error": "",
		"sharpness": round(sharpness, 1),
		"brightness": round(brightness, 1),
		"hot": round(hot, 3),
		"faces": faces,
	}


def count_faces(image) -> int:
	"""How many frontal faces survive grouping. A lone false hit is dropped."""
	gray = image.convert("L")
	longest = max(gray.size)
	if longest > SCAN_SIDE:
		ratio = SCAN_SIDE / longest
		gray = gray.resize((max(24, int(gray.width * ratio)), max(24, int(gray.height * ratio))), Image.BILINEAR)
	width, height = gray.size
	pixels = list(gray.get_flattened_data()) if hasattr(gray, "get_flattened_data") else list(gray.getdata())
	integral, squares, stride = _integral(pixels, width, height)
	cascade = _cascade_data()
	window = cascade["width"]
	hits = []
	scale = MIN_FACE / window
	while window * scale < width - 1 and cascade["height"] * scale < height - 1:
		win_w = int(round(window * scale))
		win_h = int(round(cascade["height"] * scale))
		area = win_w * win_h
		scaled = _scale_features(cascade["features"], scale)
		step = max(2, int(round(scale)))
		y = 0
		while y + win_h < height:
			x = 0
			while x + win_w < width:
				total = _sum(integral, stride, x, y, win_w, win_h)
				square = _sum(squares, stride, x, y, win_w, win_h)
				spread = area * square - total * total
				if spread > 1:
					std_area = math.sqrt(spread)
					if area / std_area < 0.1:
						norm = 1.0 / std_area
						if _passes(cascade["stages"], scaled, integral, stride, x, y, norm):
							hits.append((x, y, win_w, win_h))
				x += step
			y += step
		scale *= 1.25
	return len(_group(hits))


def _bad(message, sharpness=0, brightness=0, hot=0, faces=0) -> dict:
	return {
		"ok": False,
		"error": message,
		"sharpness": round(sharpness, 1),
		"brightness": round(brightness, 1),
		"hot": round(hot, 3),
		"faces": faces,
	}


def _decode(data_url):
	raw = str(data_url or "").strip()
	if "," not in raw:
		return None, MSG_LIVE
	try:
		blob = base64.b64decode(raw.split(",", 1)[1], validate=False)
		image = Image.open(BytesIO(blob))
		image.load()
	except Exception:
		return None, MSG_LIVE
	return image, ""


def _clarity(image) -> tuple[float, float, float]:
	gray = image.convert("L")
	gray.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE))
	width, height = gray.size
	pixels = list(gray.get_flattened_data()) if hasattr(gray, "get_flattened_data") else list(gray.getdata())
	count = width * height
	if count == 0 or width < 3 or height < 3:
		return 0.0, 0.0, 0.0
	total = 0
	hot = 0
	for value in pixels:
		total += value
		if value >= HOT_LEVEL:
			hot += 1
	acc = 0.0
	acc2 = 0.0
	seen = 0
	for y in range(1, height - 1):
		row = y * width
		for x in range(1, width - 1):
			index = row + x
			value = pixels[index - width] + pixels[index - 1] + pixels[index + 1] + pixels[index + width] - 4 * pixels[index]
			acc += value
			acc2 += value * value
			seen += 1
	mean_edge = acc / seen
	variance = acc2 / seen - mean_edge * mean_edge
	return variance, total / count, hot / count


def _integral(pixels, width, height):
	stride = width + 1
	integral = [0] * (stride * (height + 1))
	squares = [0] * (stride * (height + 1))
	for y in range(height):
		running = 0
		running_sq = 0
		row = y * width
		for x in range(width):
			value = pixels[row + x]
			running += value
			running_sq += value * value
			integral[(y + 1) * stride + x + 1] = integral[y * stride + x + 1] + running
			squares[(y + 1) * stride + x + 1] = squares[y * stride + x + 1] + running_sq
	return integral, squares, stride


def _sum(table, stride, x, y, width, height):
	above = y * stride + x
	below = above + height * stride
	return table[above] + table[below + width] - table[above + width] - table[below]


def _scale_features(features, scale):
	scaled = []
	for rects in features:
		row = []
		for left, top, width, height, weight in rects:
			row.append(
				(
					int(round(left * scale)),
					int(round(top * scale)),
					max(1, int(round(width * scale))),
					max(1, int(round(height * scale))),
					weight,
				)
			)
		scaled.append(tuple(row))
	return scaled


def _passes(stages, features, integral, stride, origin_x, origin_y, norm) -> bool:
	for threshold, weaks in stages:
		score = 0.0
		for feature, limit, left, right in weaks:
			total = 0.0
			for rect_x, rect_y, rect_w, rect_h, weight in features[feature]:
				total += weight * _sum(integral, stride, origin_x + rect_x, origin_y + rect_y, rect_w, rect_h)
			score += left if total * norm < limit else right
		if score < threshold:
			return False
	return True


def _overlap(one, other) -> float:
	left = max(one[0], other[0])
	top = max(one[1], other[1])
	right = min(one[0] + one[2], other[0] + other[2])
	bottom = min(one[1] + one[3], other[1] + other[3])
	intersection = max(0, right - left) * max(0, bottom - top)
	if not intersection:
		return 0.0
	return intersection / min(one[2] * one[3], other[2] * other[3])


def _group(hits) -> list:
	groups = []
	for hit in hits:
		placed = False
		for group in groups:
			if _overlap(hit, group[0]) >= 0.3:
				group.append(hit)
				placed = True
				break
		if not placed:
			groups.append([hit])
	kept = []
	for group in groups:
		if len(group) < MIN_NEIGHBORS:
			continue
		left = min(rect[0] for rect in group)
		top = min(rect[1] for rect in group)
		right = max(rect[0] + rect[2] for rect in group)
		bottom = max(rect[1] + rect[3] for rect in group)
		kept.append((left, top, right - left, bottom - top))
	merged = []
	for rect in kept:
		placed = False
		for index, other in enumerate(merged):
			if _overlap(rect, other) >= 0.3:
				left = min(rect[0], other[0])
				top = min(rect[1], other[1])
				right = max(rect[0] + rect[2], other[0] + other[2])
				bottom = max(rect[1] + rect[3], other[1] + other[3])
				merged[index] = (left, top, right - left, bottom - top)
				placed = True
				break
		if not placed:
			merged.append(rect)
	return merged


def _cascade_data() -> dict:
	global _CASCADE
	if _CASCADE is not None:
		return _CASCADE
	path = Path(__file__).resolve().parent / "data" / "haarcascade_frontalface_default.xml"
	root = ET.parse(path).getroot().find("cascade")
	stages = []
	for stage in root.find("stages"):
		weaks = []
		for clf in stage.find("weakClassifiers"):
			parts = clf.findtext("internalNodes").split()
			leaves = clf.findtext("leafValues").split()
			weaks.append((int(float(parts[2])), float(parts[3]), float(leaves[0]), float(leaves[1])))
		stages.append((float(stage.findtext("stageThreshold")), tuple(weaks)))
	features = []
	for feat in root.find("features"):
		rects = []
		for rect in feat.find("rects"):
			left, top, width, height, weight = rect.text.split()
			rects.append((int(left), int(top), int(width), int(height), float(weight)))
		features.append(tuple(rects))
	_CASCADE = {
		"width": int(root.findtext("width")),
		"height": int(root.findtext("height")),
		"stages": tuple(stages),
		"features": tuple(features),
	}
	return _CASCADE
