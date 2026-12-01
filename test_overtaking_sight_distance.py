import unittest

from app import app
from overtaking_sight_distance import OSD_ROWS, ROAD_CLASSES, get_osd_row


class OvertakingSightDistanceTests(unittest.TestCase):
    def test_reference_osd_distances(self):
        self.assertEqual(
            [(row["speed_kmh"], row["osd_m"]) for row in OSD_ROWS],
            [(40, 165), (50, 235), (60, 300), (65, 340), (80, 470), (100, 640)],
        )

    def test_plain_terrain_design_speeds(self):
        self.assertEqual(
            [
                (
                    road_class["name"],
                    road_class["ruling_speed_kmh"],
                    road_class["minimum_speed_kmh"],
                )
                for road_class in ROAD_CLASSES
            ],
            [
                ("Expressways", 120, 100),
                ("National & State Highways", 100, 80),
                ("Major District Roads", 80, 65),
                ("Other District Roads", 65, 50),
                ("Village Roads", 50, 40),
            ],
        )

    def test_speed_without_reference_value_is_unavailable(self):
        self.assertIsNone(get_osd_row(120))

    def test_lookup_page_shows_selected_osd(self):
        response = app.test_client().get(
            "/overtaking-sight-distance"
            "?road_class=national-state-highways&speed_basis=ruling"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"100 <small>km/h</small>", response.data)
        self.assertIn(b"640 <small>m</small>", response.data)

    def test_lookup_page_does_not_extrapolate_120_kmh(self):
        response = app.test_client().get(
            "/overtaking-sight-distance"
            "?road_class=expressways&speed_basis=ruling"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Not listed", response.data)
        self.assertIn(b"No value is estimated.", response.data)

    def test_lane_use_guide_includes_osd_reference(self):
        response = app.test_client().get("/lane-use-guide")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"165 m at 40 km/h", response.data)
        self.assertIn(b"640 m at 100 km/h", response.data)


if __name__ == "__main__":
    unittest.main()
