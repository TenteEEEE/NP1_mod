"""Small CPU checks for kana crop geometry and sampling."""
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/plate/train'))
from kana_encoder import KANA, kana_view, order_quad, plate_width, to_input
from finetune_kana_encoder import sampling


class KanaEncoderTest(unittest.TestCase):
    def test_view_is_reproducible(self):
        image = np.full((100, 180, 3), 127, np.uint8)
        quad = order_quad([[20, 20], [160, 20], [160, 80], [20, 80]])
        self.assertEqual(plate_width(quad), 140)
        a = to_input(kana_view(image, quad, 70, np.random.RandomState(3)))
        b = to_input(kana_view(image, quad, 70, np.random.RandomState(3)))
        self.assertEqual(a.shape, (3, 48, 112))
        np.testing.assert_array_equal(a, b)

    def test_sampling_group_balance(self):
        self.assertEqual(len(KANA), 42)
        rows = [(None, None, 0), (None, None, 0), (None, None, 1)]
        _, p = sampling(rows, [('real', 'a'), ('real', 'a'), ('real', 'b')], {'real': 1})
        np.testing.assert_allclose(p, [.25, .25, .5])


if __name__ == '__main__':
    unittest.main()
