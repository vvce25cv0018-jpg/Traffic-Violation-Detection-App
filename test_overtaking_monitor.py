import unittest
import uuid
from unittest.mock import patch

from app import app
from database import get_connection, get_osd_violation_evidence, seed_demo_data
from lane_detection import evaluate_lane_movement
from overtaking_monitor import apply_overtaking_time_rule
from violation import record_violation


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
                "DELETE FROM payment_receipts WHERE violation_id = ?",
                [(row["violation_id"],) for row in violation_ids],
            )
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
        started = self._evaluate(2, 3, "2->3", now=100, speed_kmh=40)
        self.assertEqual(started["permitted_overtaking_time_s"], 9.0)
        self.assertFalse(started["violation"])

        completed = self._evaluate(3, 2, "2->3->2", now=108, speed_kmh=40)
        self.assertEqual(completed["review_status"], "OVERTAKING COMPLETED")
        self.assertEqual(completed["overtaking_elapsed_s"], 8)
        self.assertFalse(completed["violation"])

    def test_exceeding_limit_while_in_overtaking_lane_is_flagged_once(self):
        self._evaluate(2, 3, "2->3", now=100, speed_kmh=40)

        overdue = self._evaluate(3, 3, "2->3->3", now=109.1, speed_kmh=40)
        self.assertTrue(overdue["violation"])
        self.assertEqual(overdue["review_status"], "POSSIBLE VIOLATION")
        self.assertTrue(overdue["record_violation"])

        repeated = self._evaluate(3, 3, "2->3->3", now=110, speed_kmh=40)
        self.assertTrue(repeated["violation"])
        self.assertFalse(repeated["record_violation"])

    def test_return_after_deadline_is_flagged(self):
        self._evaluate(2, 3, "2->3", now=100, speed_kmh=40)

        completed_late = self._evaluate(3, 2, "2->3->2", now=109.1, speed_kmh=40)
        self.assertTrue(completed_late["violation"])
        self.assertIn("exceeding the permitted overtaking time", completed_late["reason"])

    def test_unlisted_speed_is_not_interpolated(self):
        result = self._evaluate(2, 3, "2->3", now=100, speed_kmh=45)

        self.assertEqual(result["review_status"], "NEEDS REVIEW")
        self.assertIn("no entry for 45 km/h", result["reason"])
        self.assertFalse(result["violation"])

    def test_api_does_not_create_osd_violation_without_speed(self):
        response = app.test_client().post(
            "/api/evaluate",
            json={
                "vehicle_type": "Car",
                "previous_lane": 2,
                "current_lane": 3,
                "lane_trajectory": "2->3",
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
        self._evaluate(2, 3, "2->3", now=100, speed_kmh=40)
        payload = {
            "registration": self.registration,
            "camera_id": "TEST-CAM",
            "vehicle_type": "Car",
            "speed_kmh": 40,
        }
        result = evaluate_lane_movement(
            vehicle_type="Car",
            previous_lane=3,
            current_lane=3,
            monitoring_point="MP-TEST",
            identified=False,
            occluded=True,
            lane_trajectory="2->3->3",
        )

        checked = apply_overtaking_time_rule(result, payload, now=120)
        self.assertEqual(checked["review_status"], "NEEDS REVIEW")
        self.assertFalse(checked["violation"])

    def test_osd_violation_saves_and_displays_observation_evidence(self):
        client = app.test_client()
        start_payload = {
            "vehicle_type": "Car",
            "previous_lane": 2,
            "current_lane": 3,
            "lane_trajectory": "2->3",
            "registration": self.registration,
            "camera_id": "TEST-CAM",
            "monitoring_point": "MP-TEST",
            "speed_kmh": 40,
            "road_type": "Eight-lane divided highway",
            "overtaken_vehicle_registration": "TARGET-456",
            "overtaken_vehicle_type": "Truck",
            "overtaken_vehicle_lane": 2,
        }
        with patch("overtaking_monitor.time.time", return_value=100):
            start = client.post("/api/evaluate", json=start_payload)
        self.assertEqual(start.status_code, 200)

        overdue_payload = {
            **start_payload,
            "previous_lane": 3,
            "current_lane": 3,
            "lane_trajectory": "2->3->3",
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
        self.assertEqual(evidence["overtaking_lane"], 3)
        self.assertEqual(evidence["overtaken_vehicle_registration"], "TARGET-456")
        self.assertEqual(evidence["overtaken_vehicle_type"], "Truck")
        self.assertEqual(evidence["overtaken_vehicle_lane"], "2")

        page = client.get(f"/evidence/{violation_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Vehicle being overtaken", page.data)
        self.assertIn(b"TARGET-456", page.data)
        self.assertIn(b"Truck", page.data)
        self.assertNotIn(b"OVERTAKING VEHICLE SPEED", page.data)
        self.assertNotIn(b"Vehicle speed at entry", page.data)
        self.assertNotIn(b"40 km/h", page.data)
        self.assertIn(b"BEING OVERTAKEN / L2", page.data)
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

    def test_seeded_osd_example_is_visible_with_timing_evidence(self):
        registration = "KA-09-4321"
        seed_demo_data()
        with get_connection() as connection:
            record = connection.execute(
                "SELECT violation_id, current_lane, challan_status, evidence_reference "
                "FROM violations WHERE registration_number = ?",
                (registration,),
            ).fetchone()
            example_count = connection.execute(
                "SELECT COUNT(*) FROM violations WHERE registration_number = ?",
                (registration,),
            ).fetchone()[0]

        self.assertIsNotNone(record)
        self.assertEqual(example_count, 1)
        self.assertEqual(record["current_lane"], 3)
        self.assertEqual(record["challan_status"], "GENERATED")
        evidence = get_osd_violation_evidence(record["violation_id"])
        self.assertEqual(evidence["evidence_type"], "osd_violation")
        self.assertEqual(evidence["vehicle_speed_kmh"], 40)
        self.assertEqual(evidence["elapsed_time_s"], 15.0)
        self.assertEqual(evidence["permitted_overtaking_time_s"], 9.0)
        self.assertEqual(evidence["distance_in_overtaking_lane_m"], 166.7)
        self.assertEqual(evidence["permitted_osd_m"], 165)

        client = app.test_client()
        detail = client.get(f"/evidence/{record['violation_id']}")
        active_violations = client.get("/violations")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"OSD time-limit exceedance", detail.data)
        self.assertIn(b"166.7 m", detail.data)
        self.assertIn(b"KA-09-4321", active_violations.data)
        self.assertIn(b"OSD VIOLATIONS</span><strong>1</strong>", active_violations.data)
        asset = client.get(record["evidence_reference"])
        self.assertEqual(asset.status_code, 200)
        asset.close()

    def test_violation_board_illustrates_safe_overtaking_without_counting_a_violation(self):
        client = app.test_client()
        response = client.get("/violations")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Safe overtaking example", response.data)
        self.assertIn(b"KA-XX-2468", response.data)
        self.assertIn(b"Lane 2 \xe2\x86\x92 Lane 3 \xe2\x86\x92 Lane 2 in 8 seconds", response.data)
        self.assertIn(b"OVERTAKING COMPLETED - NO VIOLATION", response.data)
        self.assertIn(b"No fine or challan is generated", response.data)
        self.assertIn(b"separate from the violation counts and records", response.data)
        self.assertIn(b"/static/evidence/safe-overtaking-example.svg", response.data)
        image = client.get("/static/evidence/safe-overtaking-example.svg")
        self.assertEqual(image.status_code, 200)
        self.assertIn(b"LANE 2 - LANE 3 - LANE 2", image.data)
        image.close()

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

    def test_cleared_fine_remains_visible_but_is_not_counted_as_outstanding(self):
        violation_id = record_violation(
            {
                "registration": self.registration,
                "vehicle_type": "Car",
                "monitoring_point": "MP-TEST",
                "previous_lane": 2,
                "current_lane": 3,
                "lane_trajectory": "2->3->3",
            },
            {
                "violation_status": "LANE DISCIPLINE VIOLATION",
                "violation_count": 1,
                "penalty_per_violation": 500,
                "total_penalty": 500,
                "challan_status": "GENERATED",
                "reason": "Test violation",
            },
        )
        with get_connection() as connection:
            connection.execute(
                "UPDATE violations SET challan_status = 'CLEARED' WHERE violation_id = ?",
                (violation_id,),
            )

        client = app.test_client()
        active_records = client.get("/violations")
        archive = client.get("/evidence")
        detail = client.get(f"/evidence/{violation_id}")

        self.assertEqual(detail.status_code, 200)
        self.assertNotIn(self.registration.encode(), active_records.data)
        self.assertIn(self.registration.encode(), archive.data)
        self.assertIn(b"Fine assessed", detail.data)
        self.assertIn("₹500".encode(), detail.data)
        self.assertIn(b"Remaining payable", detail.data)
        self.assertIn("₹150".encode(), detail.data)

    def test_paid_violation_moves_from_active_list_to_evidence_archive(self):
        violation_id = record_violation(
            {
                "registration": self.registration,
                "vehicle_type": "Car",
                "monitoring_point": "MP-TEST",
                "previous_lane": 2,
                "current_lane": 3,
                "lane_trajectory": "2->3->3",
            },
            {
                "violation_status": "LANE DISCIPLINE VIOLATION",
                "violation_count": 1,
                "penalty_per_violation": 500,
                "total_penalty": 500,
                "challan_status": "GENERATED",
                "reason": "Test violation",
            },
        )
        client = app.test_client()

        response = client.post(f"/violations/{violation_id}/clear")
        active_records = client.get("/violations")
        archive = client.get("/evidence")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/evidence?cleared=1", response.location)
        self.assertNotIn(self.registration.encode(), active_records.data)
        self.assertIn(self.registration.encode(), archive.data)
        self.assertIn(f"/evidence/{violation_id}".encode(), archive.data)
        self.assertEqual(client.get(f"/evidence/{violation_id}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
