"""Read the printed labels after a 90° counterclockwise capture."""
import unittest

from PIL import Image

from counter import SALE, counter
from extract import extract, issues


def read_slip(**changes):
    paper = counter({**SALE, **changes})
    return extract(paper.transpose(Image.Transpose.ROTATE_90))


class CounterSlip(unittest.TestCase):
    def test_labels_survive_rotation(self):
        result = read_slip()
        # Guard against accidentally testing the existing preset twice.
        labels = [line.split()[0].rstrip(":").lower() for line in result["lines"]]
        self.assertEqual([key for key in labels if key in SALE],
                         ["total", "tax", "subtotal", "date", "receipt"])
        self.assertEqual(result["fields"], {
            "receipt": "426831", "date": "2026-04-17",
            "subtotal": "19.87", "tax": "1.13", "total": "21.00",
        })
        self.assertEqual(issues(result["fields"]), [])

    def test_balancing_does_not_prove_provenance(self):
        # Both versions balance. Only the labels say which amount is tax.
        result = read_slip(subtotal="1.13", tax="19.87")
        self.assertEqual(issues(result["fields"]), [])
        self.assertEqual(result["fields"]["subtotal"], "1.13")
        self.assertEqual(result["fields"]["tax"], "19.87")
        self.assertEqual(result["fields"]["total"], "21.00")

    def test_cent_short_is_read_and_rejected(self):
        result = read_slip(total="20.99")
        self.assertEqual(result["fields"]["total"], "20.99")
        self.assertIn("unbalanced", result["review"])
