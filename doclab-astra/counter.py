"""Compare two layouts without adding any cases to the recorded benchmark."""
from PIL import Image, ImageDraw, ImageFont

from benchmark import metadata
from extract import extract
from fixtures import receipt

SALE = dict(receipt="426831", date="2026-04-17", subtotal="19.87", tax="1.13", total="21.00")


def counter(fields):
    """Total first, tax before subtotal, identifiers below a divider."""
    paper = Image.new("L", (720, 460), 255)
    pen = ImageDraw.Draw(paper)
    face = ImageFont.truetype("DejaVuSansMono.ttf", 32)
    heading = ImageFont.truetype("DejaVuSans-Bold.ttf", 25)
    pen.text((50, 22), "PAPER MOON   /   TEST ONLY", font=heading, fill=0)
    for key, y in [("total", 82), ("tax", 144), ("subtotal", 206),
                   ("date", 298), ("receipt", 360)]:
        pen.text((50, y), key.upper(), font=face, fill=0)
        pen.text((662, y), fields[key], anchor="ra", font=face, fill=0)
    pen.line((50, 272, 662, 272), fill=80, width=2)
    return paper


def compare():
    print(metadata())
    print("Font layout:", ImageFont.truetype("DejaVuSansMono.ttf", 32).layout_engine.name)
    # Each renderer receives the same invented values. OCR receives pixels only.
    for name, page in [("Birch", receipt("heldout", SALE)), ("Paper Moon", counter(SALE))]:
        for angle, scan in [("upright", page),
                            ("90 CCW", page.transpose(Image.Transpose.ROTATE_90)),
                            ("90 CW", page.transpose(Image.Transpose.ROTATE_270))]:
            for pipeline in ("raw", "prepared"):
                result = extract(scan, enhanced=pipeline == "prepared")
                fields = result["fields"]
                hits = sum(fields.get(k) == v for k, v in SALE.items())
                print(name, angle, pipeline, f"{hits}/5", fields, result["review"])


if __name__ == "__main__":
    compare()
