"""Seeded synthetic receipts, with all derivatives grouped by original."""
from datetime import date, timedelta
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

CONDITIONS = ("clean", "skew", "sideways", "faded")


def money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def originals(seed=57):
    # Different vendor, font, field order and identifier range for holdout.
    for split, count, start in (("dev", 4, 100000), ("heldout", 12, 700000)):
        rng = Random(seed + start)
        for index, number in enumerate(rng.sample(range(start, start+99999), count)):
            net = rng.randrange(800, 90000)
            tax = (net * rng.choice([5, 8, 10, 12]) + 50) // 100
            day = date(2025, 1, 1) + timedelta(days=rng.randrange(365))
            fields = dict(receipt=str(number), date=day.isoformat(), subtotal=money(net),
                          tax=money(tax), total=money(net+tax))
            yield split, f"{split}-{index:02}", fields


def receipt(split, fields):
    dev = split == "dev"
    canvas = Image.new("L", (660, 438), 255)
    pen = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("DejaVuSansMono.ttf" if dev else "DejaVuSans.ttf", 32)
    header = ImageFont.truetype("DejaVuSans-Bold.ttf", 27)
    small = ImageFont.truetype("DejaVuSans.ttf", 18)
    pen.text((44, 29), "HARBOR  /  SUPPLY" if dev else "BIRCH  /  MARKET", font=header, fill=15)
    pen.text((532, 37), "USD", font=small, fill=40)
    pen.line((42, 84, 608, 84), fill=90, width=2)
    keys = ["receipt", "date"] if dev else ["date", "receipt"]
    for i, key in enumerate(keys + ["subtotal", "tax", "total"]):
        y = 105 + i*54
        pen.text((44, y), key.upper(), font=font, fill=18)
        pen.text((316 if dev else 351, y), fields[key], font=font, fill=18)
    pen.line((42, 374, 608, 374), fill=90, width=2)
    pen.text((44, 391), "SYNTHETIC TEST  /  NO PAYMENT", font=small, fill=60)
    return canvas


def variants(image, seed):
    rng = np.random.default_rng(seed)
    yield "clean", image.copy()
    resample = Image.Resampling.BICUBIC
    # Low-resolution print, sensor noise, small camera roll.
    reduced = image.resize((302, 200), resample).filter(ImageFilter.GaussianBlur(0.55))
    pixels = np.asarray(reduced).astype(float)*0.72 + 42 + rng.normal(0, 9, (200, 302))
    skew = Image.fromarray(np.clip(pixels, 0, 255).astype("uint8"))
    yield "skew", skew.rotate(int(rng.choice([-5,-4,3,5])), resample, expand=True, fillcolor=227)
    yield "sideways", image.transpose(Image.Transpose.ROTATE_90)
    # An unreadable digit in the total simulates damaged thermal paper.
    faded = image.copy()
    ImageDraw.Draw(faded).rectangle((314, 322, 372, 362), fill=249)
    yield "faded", faded
