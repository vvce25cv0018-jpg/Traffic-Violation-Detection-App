import sqlite3
import unittest
from unittest.mock import patch

from violation import record_violation


class ViolationRecordTests(unittest.TestCase):
    def test_saves_three_lane_movement_with_all_evidence_fields(self):
        connection = sqlite3.connect(":memory:")
        connection.execute(
            """CREATE TABLE violations (
                violation_id TEXT PRIMARY KEY,
                registration_number TEXT,
                vehicle_type TEXT,
                monitoring_point TEXT,
                recorded_at TEXT,
                previous_lane INTEGER,
                current_lane INTEGER,
                lane_trajectory TEXT,
                detected_action TEXT,
                overtaking_status TEXT,
                violation_status TEXT,
                violation_count INTEGER,
                penalty_per_violation INTEGER,
                total_penalty INTEGER,
                challan_status TEXT,
                evidence_reference TEXT,
                camera_id TEXT,
                location TEXT,
                violation_description TEXT
            )"""
        )
        payload = {
            "registration": "TEST-123",
            "vehicle_type": "Car",
            "monitoring_point": "MP-03",
            "previous_lane": 3,
            "current_lane": 3,
            "lane_trajectory": "2->3->3",
        }
        result = {
            "detected_action": "LANE DISCIPLINE VIOLATION",
            "overtaking_status": "LANE DISCIPLINE VIOLATION",
            "violation_status": "LANE DISCIPLINE VIOLATION",
            "violation_count": 1,
            "penalty_per_violation": 100,
            "total_penalty": 100,
            "challan_status": "GENERATED",
            "reason": "Returned to the configured prototype lane was not observed.",
        }

        with patch("violation.get_connection", return_value=connection):
            violation_id = record_violation(payload, result)

        row = connection.execute(
            "SELECT previous_lane, current_lane, lane_trajectory, evidence_reference FROM violations WHERE violation_id = ?",
            (violation_id,),
        ).fetchone()
        self.assertEqual(row[:3], (3, 3, "2->3->3"))
        self.assertTrue(row[3].endswith(f"{violation_id}.svg"))
        connection.close()


if __name__ == "__main__":
    unittest.main()
