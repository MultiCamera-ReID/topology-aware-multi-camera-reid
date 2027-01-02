"""Check explicit shirt colours against the same archived crop shown in search."""

from collections import OrderedDict, namedtuple
from threading import Lock

import numpy as np
from PIL import Image

from app.core.archive_media import media_path
from app.search.appearance import COLORS

TOPS = {
    "shirt",
    "t-shirt",
    "top",
    "jacket",
    "hoodie",
    "sweater",
    "blouse",
    "coat",
    "vest",
    "sweatshirt",
    "polo",
    "jumper",
    "blazer",
    "cardigan",
}
SUPPORTED = {"white", "red", "blue", "green", "black", "yellow"}
# Bump whenever the pixel rules change. Older observations use the fallback.
COLOR_KEY = "torso_colors_v1"


def upper_color(parsed):
    appearance = parsed.get("appearance") or {}
    if parsed.get("input_mode", "text") != "text" or appearance.get("alternatives"):
        return None
    items = [[token["word"] for token in item] for item in appearance.get("items", [])]
    tops = [words for words in items if TOPS.intersection(words)]
    if len(tops) != 1 or {"striped", "checked", "patterned"}.intersection(tops[0]):
        return None
    colors = [word for word in tops[0] if word in COLORS]
    return colors[0] if len(colors) == 1 and colors[0] in SUPPORTED else None


def _white_mask(rgb):
    return (rgb.min(axis=2) >= 125) & (np.ptp(rgb, axis=2) <= 42)


def _substantial_patch(mask):
    return bool(mask.mean() >= 0.35 and (mask.mean(axis=1) >= 0.30).sum() >= 9)


def _white_foreground(band):
    """Look for a light garment even when the wearer is off-centre."""
    mask = _white_mask(np.asarray(band.resize((32, 16)), dtype=np.int16))
    # A close-fitting crop may have no visible garment boundaries.
    if mask[8:, 12:20].mean() >= 0.75:
        return True
    # Pavement often runs right up to a crop edge. Count only white runs
    # bounded by darker or coloured pixels on both sides of the same row.
    left = np.logical_or.accumulate(~mask, axis=1)
    right = np.logical_or.accumulate(~mask[:, ::-1], axis=1)[:, ::-1]
    interior = (mask & left & right)[:, 6:26]
    runs = np.lib.stride_tricks.sliding_window_view(interior, 4, axis=1)
    return bool(runs.all(axis=2).any(axis=1).sum() >= 8)


def _colors(image, requested):
    w, h = image.size
    if w < 16 or h < 60 or (h < 100 and 2 * w >= h):
        return ()
    top, bottom = round(0.22 * h), round(0.50 * h)
    torso = image.crop((round(0.26 * w), top, round(0.74 * w), bottom))
    pixels = np.asarray(torso.convert("RGB").resize((16, 16)), dtype=np.int16)
    matches = []
    for color in requested:
        if color == "white":
            if _substantial_patch(_white_mask(pixels)) and _white_foreground(
                image.crop((0, top, w, bottom)).convert("RGB")
            ):
                matches.append(color)
        elif _matches_color(pixels, color):
            matches.append(color)
    return tuple(matches)


def _matches_color(pixels, color):
    r, g, b = pixels.transpose(2, 0, 1)
    high, low = pixels.max(axis=2), pixels.min(axis=2)
    if color == "black":
        mask = (high <= 70) & (high - low <= 24)
    elif color == "red":
        mask = (r >= 95) & (r > 1.5 * g) & (r > 1.35 * b) & (r - g >= 52)
    elif color == "green":
        mask = (g >= 55) & (g - r >= 20) & (g - b >= 12)
    elif color == "blue":
        mask = (b >= 60) & (b - r >= 25) & (b - g >= 12)
    elif color == "yellow":
        mask = (r >= 130) & (g >= 115) & (abs(r - g) < 55) & (g - b >= 50)
    else:
        return False
    # Require a substantial patch spanning several rows, not just a logo.
    return _substantial_patch(mask)


def crop_colors(path):
    """Read the encoded JPEG once. A failed read must never become a negative."""
    with Image.open(path) as image:
        return _colors(image, sorted(SUPPORTED))


CacheInfo = namedtuple("CacheInfo", ["hits", "misses", "maxsize", "currsize"])


class _LegacyColorCache:
    """Thread-safe bounded cache of legacy crop colours; errors stay uncached."""

    def __init__(self, maxsize=8192):
        self.maxsize = maxsize
        self._data = OrderedDict()
        self._lock = Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key):
        with self._lock:
            colors = self._data.get(key)
            if colors is not None:
                self._data.move_to_end(key)
                self._hits += 1
                return colors
            return None

    def put(self, key, colors):
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = colors
            if len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def __call__(self, site, media_id, locator):
        key = (site, media_id, locator)
        cached = self.get(key)
        if cached is not None:
            return cached
        with self._lock:
            self._misses += 1
        colors = crop_colors(media_path(locator, site))
        self.put(key, colors)
        return colors

    def cache_info(self):
        with self._lock:
            return CacheInfo(self._hits, self._misses, self.maxsize, len(self._data))

    def cache_clear(self):
        with self._lock:
            self._data.clear()
            self._hits = 0
            self._misses = 0


_legacy_colors = _LegacyColorCache(maxsize=8192)


def has_valid_hint(row):
    colors = (row.get("evidence") or {}).get(COLOR_KEY)
    return (
        colors
        if isinstance(colors, list)
        and all(isinstance(c, str) and c in SUPPORTED for c in colors)
        else None
    )


def legacy_check(site, media_id, locator, color):
    """Return (matched, verified_live_on_disk) without reading a miss twice."""
    key = (site, media_id, locator)
    cached = _legacy_colors.get(key)
    if cached is not None:
        return color in cached, False
    try:
        with _legacy_colors._lock:
            _legacy_colors._misses += 1
        colors = crop_colors(media_path(locator, site))
        _legacy_colors.put(key, colors)
        return color in colors, True
    except (OSError, ValueError, Image.DecompressionBombError):
        return False, True


def may_match(site, row, color):
    """Reject only known negatives. Always verify positives on current media."""
    colors = has_valid_hint(row)
    if colors is not None:
        return color in colors
    if not row.get("media_id"):
        return True
    try:
        return color in _legacy_colors(site, row["media_id"], row["locator"])
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def torso_matches(site, locator, color):
    """A local visibility heuristic, never an identity or probability score."""
    try:
        with Image.open(media_path(locator, site)) as image:
            return bool(_colors(image, (color,)))
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
