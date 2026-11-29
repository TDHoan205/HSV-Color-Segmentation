"""Verify independent geometric labels and actual BGR/HSV pipeline semantics."""
import unittest
import cv2
import numpy as np
from scripts.calibrate_color_segmentation import synthetic, pipeline
from src.hsv_segment import build_hsv_config

class CalibrationTests(unittest.TestCase):
    def test_geometric_truth_does_not_depend_on_thresholds(self):
        bgr, hsv, gt = synthetic('red', 10001)
        np.testing.assert_array_equal(hsv, cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV))
        wrong = build_hsv_config('blue')
        correct = build_hsv_config('red')
        before = gt.copy()
        red = pipeline(hsv, correct)[-1]
        blue = pipeline(hsv, wrong)[-1]
        np.testing.assert_array_equal(gt, before)
        self.assertGreater(np.count_nonzero(red & gt), np.count_nonzero(blue & gt))
        self.assertEqual(set(np.unique(gt)), {0, 255})

    def test_train_and_holdout_are_distinct_and_reproducible(self):
        train = synthetic('purple', 100)
        held = synthetic('purple', 10000)
        repeat = synthetic('purple', 10000)
        self.assertFalse(np.array_equal(train[0], held[0]))
        self.assertFalse(np.array_equal(train[2], held[2]))
        for a,b in zip(held,repeat):
            np.testing.assert_array_equal(a,b)

if __name__ == '__main__':
    unittest.main()
