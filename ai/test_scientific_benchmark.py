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

    def test_rejects_out_of_frame_or_non_numeric_visible_reference(self):
        for point in ([640, 20], [20, -1], [float("nan"), 0], [True, 2], ["15", 6]):
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, "inside the oriented frame"):
                diagnostics((), 640, 480, {"points": {"11": point}, "scale_px": 100}, 0.2)
