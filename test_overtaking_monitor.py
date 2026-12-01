import unittest
import uuid
from unittest.mock import patch

from app import app
from database import get_connection, get_osd_violation_evidence
from lane_detection import evaluate_lane_movement
from overtaking_monitor import apply_overtaking_time_rule


class OvertakingTimeRuleTests(unittest.TestCase):
    def setUp(self):
        self.registration = f"TEST-{uuid.uuid4().hex[:12]}"

    def tearDown(self):
        with get_connection() as connection:
            connection.execute(
                "DELETE FROM active_overtakes WHERE registration_number = ?",
                (self.registration,),
            )
            violation_ids = connection.execute(
                "SELECT violation_id FROM violations WHERE registration_number = ?",
                (self.registration,),
            ).fetchall()
            connection.executemany(
                "DELETE FROM osd_violation_evidence WHERE violation_id = ?",
                [(row["violation_id"],) for row in violation_ids],
            )
            connection.execute(
                "DELETE FROM violations WHERE registration_number = ?",
                (self.registration,),
            )

    def _evaluate(self, previous_lane, current_lane, trajectory, *, now, speed_kmh=None, vehicle_type="Car"):
        payload = {
            "registration": self.registration,
            "camera_id": "TEST-CAM",
            "vehicle_type": vehicle_type,
            "speed_kmh": speed_kmh,
            "previous_lane": previous_lane,
            "current_lane": current_lane,
            "lane_trajectory": trajectory,
        }
        result = evaluate_lane_movement(
            vehicle_type=vehicle_type,
            previous_lane=previous_lane,
            current_lane=current_lane,
            monitoring_point="MP-TEST",
            lane_trajectory=trajectory,
        )
        return apply_overtaking_time_rule(result, payload, now=now)

    def test_return_within_permitted_time_is_compliant(self):
        started = self._evaluate(3, 4, "3->4", now=100, speed_kmh=40)
        self.assertEqual(started["permitted_overtaking_time_s"], 9.0)
        self.assertFalse(started["violation"])

        completed = self._evaluate(4, 3, "3->4->3", now=108, speed_kmh=40)
        self.assertEqual(completed["review_status"], "OVERTAKING COMPLETED")
        self.assertEqual(completed["overtaking_elapsed_s"], 8)
        self.assertFalse(completed["violation"])

    def test_exceeding_limit_while_in_overtaking_lane_is_flagged_once(self):
        self._evaluate(3, 4, "3->4", now=100, speed_kmh=40)

        overdue = self._evaluate(4, 4, "3->4->4", now=109.1, speed_kmh=40)
        self.assertTrue(overdue["violation"])
        self.assertEqual(overdue["review_status"], "POSSIBLE VIOLATION")
        self.assertTrue(overdue["record_violation"])

        repeated = self._evaluate(4, 4, "3->4->4", now=110, speed_kmh=40)
        self.assertTrue(repeated["violation"])
        self.assertFalse(repeated["record_violation"])

    def test_return_after_deadline_is_flagged(self):
        self._evaluate(3, 4, "3->4", now=100, speed_kmh=40)

        completed_late = self._evaluate(4, 3, "3->4->3", now=109.1, speed_kmh=40)
        self.assertTrue(completed_late["violation"])
        self.assertIn("exceeding the permitted overtaking time", completed_late["reason"])

    def test_unlisted_speed_is_not_interpolated(self):
        result = self._evaluate(3, 4, "3->4", now=100, speed_kmh=45)

        self.assertEqual(result["review_status"], "NEEDS REVIEW")
        self.assertIn("no entry for 45 km/h", result["reason"])
        self.assertFalse(result["violation"])

    def test_api_does_not_create_osd_violation_without_speed(self):
        response = app.test_client().post(
            "/api/evaluate",
            json={
                "vehicle_type": "Car",
                "previous_lane": 3,
                "current_lane": 4,
                "lane_trajectory": "3->4",
                "registration": self.registration,
                "camera_id": "TEST-CAM",
                "monitoring_point": "MP-TEST",
            },
        )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["review_status"], "NEEDS REVIEW")
        self.assertFalse(result["violation"])
        self.assertEqual(result["challan_status"], "NOT GENERATED")
        self.assertNotIn("violation_id", result)

    def test_heavy_vehicle_uses_lane_two_manoeuvre_time(self):
        started = self._evaluate(1, 2, "1->2", now=100, speed_kmh=50, vehicle_type="Truck")
        self.assertEqual(started["overtaking_lane"], 2)
        self.assertEqual(started["permitted_overtaking_time_s"], 10.0)

        overdue = self._evaluate(2, 2, "1->2->2", now=110.1, speed_kmh=50, vehicle_type="Truck")
        self.assertTrue(overdue["violation"])
        self.assertIn("permitted time of 10 seconds", overdue["reason"])

    def test_unreliable_observation_does_not_trigger_timed_violation(self):
        self._evaluate(3, 4, "3->4", now=100, speed_kmh=40)
        payload = {
            "registration": self.registration,
            "camera_id": "TEST-CAM",
            "vehicle_type": "Car",
            "speed_kmh": 40,
        }
        result = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=4,
            current_lane=4,
            monitoring_point="MP-TEST",
            identified=False,
            occluded=True,
            lane_trajectory="3->4->4",
        )

        checked = apply_overtaking_time_rule(result, payload, now=120)
        self.assertEqual(checked["review_status"], "NEEDS REVIEW")
        self.assertFalse(checked["violation"])

    def test_osd_violation_saves_and_displays_observation_evidence(self):
        client = app.test_client()
        start_payload = {
            "vehicle_type": "Car",
            "previous_lane": 3,
            "current_lane": 4,
            "lane_trajectory": "3->4",
            "registration": self.registration,
            "camera_id": "TEST-CAM",
            "monitoring_point": "MP-TEST",
            "speed_kmh": 40,
            "road_type": "Eight-lane divided highway",
            "overtaken_vehicle_registration": "TARGET-456",
            "overtaken_vehicle_type": "Truck",
            "overtaken_vehicle_lane": 3,
        }
        with patch("overtaking_monitor.time.time", return_value=100):
            start = client.post("/api/evaluate", json=start_payload)
        self.assertEqual(start.status_code, 200)

        overdue_payload = {
            **start_payload,
            "previous_lane": 4,
            "current_lane": 4,
            "lane_trajectory": "3->4->4",
        }
        with patch("overtaking_monitor.time.time", return_value=110):
            overdue = client.post("/api/evaluate", json=overdue_payload)
        self.assertEqual(overdue.status_code, 200)
        violation_id = overdue.get_json()["violation_id"]
        evidence = get_osd_violation_evidence(violation_id)

        self.assertEqual(evidence["road_type"], "Eight-lane divided highway")
        self.assertEqual(evidence["vehicle_speed_kmh"], 40)
        self.assertEqual(evidence["elapsed_time_s"], 10)
        self.assertEqual(evidence["permitted_overtaking_time_s"], 9)
        self.assertEqual(evidence["distance_in_overtaking_lane_m"], 111.1)
        self.assertEqual(evidence["permitted_osd_m"], 165)
        self.assertEqual(evidence["overtaking_lane"], 4)
        self.assertEqual(evidence["overtaken_vehicle_registration"], "TARGET-456")
        self.assertEqual(evidence["overtaken_vehicle_type"], "Truck")
        self.assertEqual(evidence["overtaken_vehicle_lane"], "3")

        page = client.get(f"/evidence/{violation_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Vehicle being overtaken", page.data)
        self.assertIn(b"TARGET-456", page.data)
        self.assertIn(b"Truck", page.data)
        self.assertNotIn(b"OVERTAKING VEHICLE SPEED", page.data)
        self.assertNotIn(b"Vehicle speed at entry", page.data)
        self.assertNotIn(b"40 km/h", page.data)
        self.assertIn(b"BEING OVERTAKEN / L3", page.data)
        self.assertIn(b"OVERTAKING", page.data)
        self.assertIn(b"OSD VIOLATION", page.data)
        self.assertIn(b"OSD time-limit exceedance", page.data)
        self.assertIn(b"111.1 m", page.data)
        self.assertIn(b"Estimated OSD travelled", page.data)
        self.assertIn(b"Permitted safe OSD at this speed", page.data)
        self.assertIn(b"165 m", page.data)
        self.assertIn(b"Eight-lane divided highway", page.data)
        self.assertIn(b"assumes constant speed", page.data)
        self.assertIn(b"permitted safe OSD from the reference table: 165 m", page.data)

        records = client.get("/violations")
        self.assertEqual(records.status_code, 200)
        self.assertIn(b"OSD VIOLATION", records.data)
        self.assertIn(b"TARGET-456", records.data)

    def test_legacy_evidence_page_omits_speed_and_keeps_target_layout(self):
        with get_connection() as connection:
            record = connection.execute(
                "SELECT violation_status, challan_status, total_penalty, violation_description "
                "FROM violations WHERE violation_id = 'V002'"
            ).fetchone()
        self.assertEqual(record["violation_status"], "NEEDS REVIEW")
        self.assertEqual(record["challan_status"], "NOT GENERATED")
        self.assertEqual(record["total_penalty"], 0)
        self.assertIn("not confirmed as an OSD violation", record["violation_description"])

        response = app.test_client().get("/evidence/V002")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Overtaking vehicle speed", response.data)
        self.assertIn(b"BEING OVERTAKEN / L1", response.data)
        self.assertIn(b"NOT RECORDED", response.data)
        self.assertNotIn(b"OVERTAKING VEHICLE SPEED:", response.data)

if __name__ == "__main__":
    unittest.main()
