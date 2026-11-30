from unittest import TestCase

from ai.pose import Landmark, LandmarkGroup
from ai.scientific_benchmark import diagnostics


class ScientificBenchmarkTests(TestCase):
    def test_missing_points_count_in_pck_denominator(self):
        points = tuple(Landmark(0.5, 0.5, None, 0.99, None) for _ in range(12))
        groups = (LandmarkGroup("pose", points),)
        result = diagnostics(groups, 100, 100, {"points": {"11": [53, 50], "12": [0, 0]},
                                                "scale_px": 10}, 0.5)
        self.assertEqual(result["accuracy"]["pck"], 0.5)
        self.assertEqual(result["accuracy"]["mean_error_px"], 3)
        self.assertEqual(result["accuracy"]["mean_error_normalized"], 0.3)

    def test_no_reference_keeps_accuracy_unmeasured(self):
        data = diagnostics((), 640, 480)
        self.assertEqual(data["core_missing"], 12)
        self.assertIsNone(data["accuracy"])
