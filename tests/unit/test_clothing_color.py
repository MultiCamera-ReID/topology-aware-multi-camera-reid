from unittest.mock import MagicMock

import pytest
from app.api import archive_search
from app.search import clothing_color
from app.search.appearance import parse_appearance
from app.search.clothing_color import torso_matches, upper_color
from PIL import Image


@pytest.mark.parametrize(
    "prompt,expected",
    [
        ("white shirt", "white"),
        ("a red t-shirt and blue jeans", "red"),
        ("white trousers", None),
        ("red or white shirt", None),
        ("red jacket and white shirt", None),
        ("striped blue shirt", None),
    ],
)
def test_upper_color(prompt, expected):
    parsed = {"appearance": parse_appearance(prompt)}
    assert upper_color(parsed) == expected
    assert upper_color(dict(parsed, input_mode="combined")) is None


@pytest.mark.parametrize("color", ["red", "white", "blue", "black", "green", "yellow"])
def test_visible_color(tmp_path, monkeypatch, color):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    path = tmp_path / "site/person.jpg"
    locator = "v2_media/site/person.jpg"
    assert not torso_matches("site", locator, color)
    path.write_bytes(b"bad")
    assert not torso_matches("site", locator, color)
    other = "black" if color != "black" else "white"
    crop = Image.new("RGB", (80, 160), color)
    crop.paste(other, (12, 30, 68, 86))
    crop.save(path)
    assert not torso_matches("site", locator, color)
    crop.paste(color, (20, 30, 60, 86))
    crop.paste(other, (27, 30, 33, 86))
    crop.save(path)
    assert torso_matches("site", locator, color)
    assert not torso_matches("other", locator, color)
    crop.resize((20, 42)).save(path)
    assert not torso_matches("site", locator, color)


def test_color_before_limit_and_no_padding(monkeypatch):
    db = MagicMock()
    db.scalars.return_value.all.return_value = ["a"]
    rows = [dict(locator=i, similarity=s) for i, s in enumerate([0.29, 0.27, 0.25])]
    monkeypatch.setattr(archive_search, "_rank_slice", lambda *a, **kw: rows[: a[6]])
    monkeypatch.setattr(archive_search, "hydrate", lambda db, site, rows, *args: rows)
    monkeypatch.setattr(
        archive_search, "torso_matches", lambda site, i, c: i and c == "white"
    )

    def search(color, limit):
        return archive_search.retrieve(
            db, None, None, None, [1], "relevance", limit, None, upper_color=color
        )

    assert search("white", 1) == rows[1:2]
    assert search("white", 3) == rows[1:]
    assert search("red", 3) == []
    assert search(None, 1) == rows[:1]


def test_distant_wide_detection_with_red_sign(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    crop = Image.new("RGB", (45, 90), "red")
    crop.paste("black", (29, 20, 44, 90))
    crop.save(tmp_path / "site/sign.jpg")
    assert not torso_matches("site", "v2_media/site/sign.jpg", "red")


@pytest.mark.parametrize(
    "background,patch,expected",
    [
        # Light pavement at one edge, or above a dark top in a loose box.
        ("lightgray", (42, 0, 80, 160), False),
        ("lightgray", (0, 56, 80, 160), False),
        # White top filling the crop, or offset by a bag on the left.
        ("black", (0, 30, 80, 82), True),
        ("black", (39, 30, 66, 82), True),
    ],
)
def test_white_shirt_foreground(tmp_path, monkeypatch, background, patch, expected):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    crop = Image.new("RGB", (80, 160), background)
    crop.paste("white" if expected else "black", patch)
    crop.save(tmp_path / "site/person.jpg")
    assert torso_matches("site", "v2_media/site/person.jpg", "white") is expected


@pytest.mark.parametrize("color", sorted(clothing_color.SUPPORTED))
def test_indexed_and_legacy_colors_agree(tmp_path, monkeypatch, color):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    path = tmp_path / "site/crop.jpg"
    Image.new("RGB", (80, 180), color).save(path)
    colors = list(clothing_color.crop_colors(path))
    assert colors == [color]
    row = dict(locator="v2_media/site/crop.jpg", media_id=str(tmp_path))
    indexed = dict(row, evidence={clothing_color.COLOR_KEY: colors})
    for target in sorted(clothing_color.SUPPORTED):
        expected = torso_matches("site", row["locator"], target)
        assert archive_search._visible_color("site", row, target) == expected
        assert archive_search._visible_color("site", indexed, target) == expected
    path.unlink()
    assert not archive_search._visible_color("site", row, color)
    assert not archive_search._visible_color("site", indexed, color)


def test_negative_hint_skips_open_and_bad_hint_recovers(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    path = tmp_path / "site/crop.jpg"
    row = dict(locator="v2_media/site/crop.jpg", media_id=str(tmp_path))
    read = MagicMock(wraps=clothing_color.crop_colors)
    monkeypatch.setattr(clothing_color, "crop_colors", read)
    row["evidence"] = {clothing_color.COLOR_KEY: []}
    assert not archive_search._visible_color("site", row, "red")
    read.assert_not_called()
    row["evidence"] = {clothing_color.COLOR_KEY: ["unknown"]}
    path.write_bytes(b"damaged")
    assert not archive_search._visible_color("site", row, "red")
    Image.new("RGB", (80, 180), "red").save(path)
    assert archive_search._visible_color("site", row, "red")
    assert not archive_search._visible_color("site", row, "blue")
    assert read.call_count == 2
    assert not archive_search._visible_color("other", row, "red")


def test_legacy_cache_miss_reads_crop_once_and_preserves_unlink_safety(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("ARCHIVE_MEDIA_ROOT", str(tmp_path))
    (tmp_path / "site").mkdir()
    path = tmp_path / "site/single_read.jpg"
    Image.new("RGB", (80, 180), "red").save(path)
    row = dict(locator="v2_media/site/single_read.jpg", media_id=str(tmp_path) + ":1")
    read_legacy = MagicMock(wraps=clothing_color.crop_colors)
    read_torso = MagicMock(wraps=clothing_color.torso_matches)
    monkeypatch.setattr(clothing_color, "crop_colors", read_legacy)
    monkeypatch.setattr(archive_search, "torso_matches", read_torso)

    assert archive_search._visible_color("site", row, "red")
    assert read_legacy.call_count == 1
    read_torso.assert_not_called()

    # Repeat uses cache for negative/positive, still verifies disk on positive
    assert not archive_search._visible_color("site", row, "blue")
    assert archive_search._visible_color("site", row, "red")
    assert read_torso.call_count == 1

    path.unlink()
    assert not archive_search._visible_color("site", row, "red")


def test_sliding_window_color_filter_preserves_order(monkeypatch):
    db = MagicMock()
    db.scalars.return_value.all.return_value = ["a"]
    rows = [dict(locator=i, similarity=1.0 - i * 0.01) for i in range(45)]
    monkeypatch.setattr(archive_search, "_rank_slice", lambda *a, **kw: rows[: a[6]])
    monkeypatch.setattr(archive_search, "hydrate", lambda db, site, rows, *args: rows)
    monkeypatch.setattr(
        archive_search, "_visible_color", lambda site, row, c: row["locator"] % 5 == 0
    )

    got = archive_search.retrieve(
        db, None, None, None, [1], "relevance", 4, None, upper_color="red"
    )
    assert [row["locator"] for row in got] == [0, 5, 10, 15]
