import unittest

from lane_detection import evaluate_lane_movement


class OvertakingLogicTests(unittest.TestCase):
    def test_cruising_lane_is_normal_for_passenger_vehicle(self):
        result = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=3,
            current_lane=3,
            monitoring_point="MP-03",
            lane_trajectory="3->3",
        )
        self.assertEqual(result["detected_action"], "NORMAL DRIVING")
        self.assertEqual(result["current_lane_designation"], "Fast / Cruiser Lane")
        self.assertFalse(result["violation"])

    def test_lane_two_is_normal_for_passenger_and_cargo_traffic(self):
        result = evaluate_lane_movement(
            vehicle_type="Delivery Van",
            previous_lane=2,
            current_lane=2,
            monitoring_point="MP-03",
            lane_trajectory="2->2",
        )
        self.assertEqual(result["detected_action"], "NORMAL DRIVING")
        self.assertEqual(result["current_lane_designation"], "Cargo & Passenger Lane")

    def test_safe_lane_three_overtaking_sequence_is_not_a_violation(self):
        action = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=3,
            current_lane=4,
            monitoring_point="MP-03",
            lane_trajectory="3->4",
        )
        self.assertEqual(action["detected_action"], "OVERTAKING ACTION")
        self.assertEqual(action["penalty"], 0)
        self.assertFalse(action["violation"])

        completed = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=4,
            current_lane=3,
            monitoring_point="MP-03",
            lane_trajectory="3->4->3",
        )
        self.assertEqual(completed["detected_action"], "OVERTAKING COMPLETED")
        self.assertEqual(completed["penalty"], 0)
        self.assertFalse(completed["violation"])

    def test_heavy_vehicle_can_briefly_pass_from_lane_one_through_lane_two(self):
        action = evaluate_lane_movement(
            vehicle_type="Truck",
            previous_lane=1,
            current_lane=2,
            monitoring_point="MP-03",
            lane_trajectory="1->2",
        )
        self.assertEqual(action["detected_action"], "OVERTAKING ACTION")

        completed = evaluate_lane_movement(
            vehicle_type="Truck",
            previous_lane=2,
            current_lane=1,
            monitoring_point="MP-03",
            lane_trajectory="1->2->1",
        )
        self.assertEqual(completed["detected_action"], "OVERTAKING COMPLETED")
        self.assertFalse(completed["violation"])

    def test_vehicle_remaining_in_overtaking_lane_without_timing_needs_review(self):
        result = evaluate_lane_movement(
            vehicle_type="SUV",
            previous_lane=4,
            current_lane=4,
            monitoring_point="MP-03",
            lane_trajectory="3->4->4",
        )
        self.assertEqual(result["review_status"], "NEEDS REVIEW")
        self.assertFalse(result["violation"])
        self.assertEqual(result["penalty"], 0)

    def test_heavy_vehicle_remaining_in_lane_two_without_timing_needs_review(self):
        result = evaluate_lane_movement(
            vehicle_type="Truck",
            previous_lane=2,
            current_lane=2,
            monitoring_point="MP-03",
            lane_trajectory="1->2->2",
        )
        self.assertEqual(result["review_status"], "NEEDS REVIEW")
        self.assertFalse(result["violation"])
        self.assertEqual(result["penalty"], 0)

    def test_unsignalled_lane_four_stay_needs_review(self):
        result = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=4,
            current_lane=4,
            monitoring_point="MP-03",
            lane_trajectory="4->4",
        )
        self.assertEqual(result["detected_action"], "NEEDS REVIEW")
        self.assertFalse(result["violation"])
        self.assertEqual(result["penalty"], 0)

    def test_unsupported_and_out_of_range_movements_need_review(self):
        abrupt = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=1,
            current_lane=4,
            monitoring_point="MP-03",
            lane_trajectory="1->4",
        )
        self.assertEqual(abrupt["detected_action"], "NEEDS REVIEW")
        self.assertFalse(abrupt["violation"])

        invalid_lane = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=3,
            current_lane=5,
            monitoring_point="MP-03",
        )
        self.assertEqual(invalid_lane["detected_action"], "NEEDS REVIEW")
        self.assertFalse(invalid_lane["violation"])

    def test_occluded_and_unreliable_observations_are_reviewed(self):
        result = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=3,
            current_lane=4,
            monitoring_point="MP-03",
            identified=True,
            occluded=True,
            lane_trajectory="3->4",
        )
        self.assertEqual(result["detected_action"], "NEEDS REVIEW")
        self.assertFalse(result["violation"])
        self.assertEqual(result["penalty"], 0)


if __name__ == "__main__":
    unittest.main()
