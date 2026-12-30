import json
import unittest
from copy import deepcopy
from benchmark import HERE, train, verify, threadpool_limits


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with threadpool_limits(limits=1):
            cls.model, cls.x, cls.scores, cls.expected = train()
        cls.saved = json.loads((HERE / "run.js").read_text()[12:-2])

    def test_saved(self):
        verify(self.saved, self.expected)

    def test_edits_rejected(self):
        for key in [("weights", 0, 0), ("examples", 0, "pixels", 0),
                    ("examples", 10, "scores", 2), ("confusion", 8, 1),
                    ("timing", "p95_ns"), ("timing", "elapsed_ns", 0)]:
            with self.subTest(key=key):
                changed = deepcopy(self.saved)
                node = changed
                for k in key[:-1]:
                    node = node[k]
                node[key[-1]] = -100
                with self.assertRaises((ValueError, AssertionError)):
                    verify(changed, self.expected)
