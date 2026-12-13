"""Small CPU checks for kana crop geometry and sampling."""
import sys
from pathlib import Path
import unittest

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/plate/train'))
from kana_encoder import KANA, KanaNet, RuntimeKana, kana_view, order_quad, plate_width, runtime_view, to_input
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

    def test_runtime_view(self):
        image = np.full((100, 180, 3), 127, np.uint8)
        quad = order_quad([[20, 20], [160, 20], [160, 80], [20, 80]])
        a = runtime_view(image, quad, 70, np.random.RandomState(3))
        b = runtime_view(image, quad, 70, np.random.RandomState(3))
        self.assertEqual(a.shape, (48, 40, 3))
        self.assertEqual(a.dtype, np.uint8)
        np.testing.assert_array_equal(a, b)

    def test_runtime_model_matches_training_path(self):
        class Encoder(nn.Module):
            def forward(self, x):
                return nn.functional.adaptive_avg_pool2d(x.mean(1, keepdim=True), (14, 120)).squeeze(1)

        net = KanaNet.__new__(KanaNet)
        nn.Module.__init__(net)
        net.enc, net.freeze_encoder = Encoder(), False
        net.proj = nn.Sequential(nn.LayerNorm(120), nn.Linear(120, 128), nn.GELU())
        net.fc = nn.Sequential(nn.LayerNorm(256), nn.Dropout(.35), nn.Linear(256, 42))
        net.eval()
        x = torch.rand(2, 3, 48, 40)
        expected = nn.functional.pad((nn.functional.pad(x, (24, 24, 0, 0), mode='replicate') - .5) / .5, (0, 24, 0, 0))
        torch.testing.assert_close(RuntimeKana.preprocess(x), expected)
        logits = RuntimeKana(net)(x)
        self.assertEqual(tuple(logits.shape), (2, 43))
        self.assertTrue(torch.all(logits[:, 0] == -20))
        torch.testing.assert_close(logits[:, 1:], net(expected))

    def test_sampling_group_balance(self):
        self.assertEqual(len(KANA), 42)
        rows = [(None, None, 0), (None, None, 0), (None, None, 1)]
        _, p = sampling(rows, [('real', 'a'), ('real', 'a'), ('real', 'b')], {'real': 1})
        np.testing.assert_allclose(p, [.25, .25, .5])


if __name__ == '__main__':
    unittest.main()
