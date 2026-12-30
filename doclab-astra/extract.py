"""OCR inference for one grayscale receipt. Deliberately independent of fixtures."""
import csv
from datetime import date as CalendarDate
from decimal import Decimal
from io import BytesIO, StringIO
import json
import os
import re
import subprocess
from typing import Annotated

import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

MIN_CONFIDENCE = 80.0
Amount = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,7})\.[0-9]{2}$")]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    receipt: str = Field(pattern=r"^[0-9]{6}$")
    date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    subtotal: Amount
    tax: Amount
    total: Amount

    @field_validator("date")
    @classmethod
    def valid_day(cls, day):
        CalendarDate.fromisoformat(day)
        return day

    @model_validator(mode="after")
    def balanced(self):
        if Decimal(self.subtotal) + Decimal(self.tax) != Decimal(self.total):
            raise ValueError("subtotal plus tax must equal total")
        return self


KEYS = tuple(Fields.model_fields)


def issues(values):
    try:
        Fields.model_validate(values)
        return []
    except ValidationError as error:
        return [f"{e['loc'][0]}:{e['type']}" if e["loc"] else "unbalanced"
                for e in error.errors()]


def prepare(image):
    # Supported capture convention: landscape upright or counterclockwise portrait.
    if image.height > image.width:
        image = image.transpose(Image.Transpose.ROTATE_270)
    image = ImageOps.autocontrast(image, cutoff=1)
    thumb = image.copy()
    thumb.thumbnail((320, 250))
    # Choose the angle concentrating ink into the fewest horizontal bands.
    def score(degrees):
        rotated = thumb.rotate(degrees, expand=True, fillcolor=255)
        ink = np.asarray(rotated) < 130
        profile = ink.sum(axis=1)
        return int(profile @ profile)
    best = max(range(-6, 7), key=score)
    if best:
        image = image.rotate(best, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if image.width < 600:
        image = image.resize((image.width*2, image.height*2), Image.Resampling.LANCZOS)
    return image, best


def recognize(image):
    data = BytesIO()
    image.save(data, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
        input=data.getvalue(), capture_output=True, check=True, timeout=15,
        env={**os.environ, "OMP_THREAD_LIMIT":"1"})
    return result.stdout.decode("utf-8")


def parse_tsv(tsv):
    groups = {}
    for word in csv.DictReader(StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if word["level"] != "5" or not word["text"]:
            continue
        line = tuple(word[k] for k in ("page_num", "block_num", "par_num", "line_num"))
        groups.setdefault(line, []).append((word["text"], float(word["conf"])))
    values, confidence, lines, warnings = {}, {}, [], []
    for words in groups.values():
        lines.append(" ".join(text for text, _ in words))
        key = words[0][0].lower().strip(":")
        if key not in KEYS or len(words) == 1:
            continue
        if key in values:
            warnings.append(f"{key}:ambiguous")
            continue
        values[key] = "".join(text for text, _ in words[1:])
        confidence[key] = round(min(c for _, c in words), 2)
        if confidence[key] < MIN_CONFIDENCE:
            warnings.append(f"{key}:uncertain")
    return {"fields":values, "confidence":confidence, "lines":lines,
            "review":issues(values) + warnings}


def extract(image, enhanced=True):
    gray = image.convert("L")
    prepared, angle = prepare(gray) if enhanced else (gray, 0)
    return {**parse_tsv(recognize(prepared)), "deskew_degrees":angle}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    try:
        with Image.open(args.image) as scan:
            if scan.width * scan.height > 6_000_000:
                parser.error("Maximum size is six megapixels")
            print(json.dumps(extract(scan, not args.baseline), indent=2))
    except (OSError, ValueError, subprocess.SubprocessError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))
