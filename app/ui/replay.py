"""Render recorded boxes using stable run-local group colours."""

import colorsys
import hashlib

from PIL import Image, ImageDraw, ImageFont


def label(value):
    return value.rsplit("-", 1)[-1].upper()


def colour(identity):
    hue = int(hashlib.sha256(identity.encode()).hexdigest()[:6], 16) / 16777216
    return tuple(round(v * 255) for v in colorsys.hsv_to_rgb(hue, 0.57, 1))


def overlay(path, items):
    with Image.open(path) as src:
        image = src.convert("RGB")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=13)
    for row in items:
        x, y, r, b = [
            int(v * scale)
            for v, scale in zip(
                row["detection"]["box"],
                [image.width / row["width"], image.height / row["height"]] * 2,
                strict=True,
            )
        ]
        color = colour(row["identity"])
        draw.rectangle((x, y, r, b), outline=color, width=2)
        name = label(row["track"]) + " / " + label(row["identity"])
        w = int(draw.textlength(name, font=font)) + 8
        x = max(0, min(x, image.width - w))
        y = max(0, y - 18)
        draw.rectangle((x, y, x + w, y + 17), fill=color)
        draw.text((x + 4, y + 1), name, font=font, fill="#071623")
    return image
