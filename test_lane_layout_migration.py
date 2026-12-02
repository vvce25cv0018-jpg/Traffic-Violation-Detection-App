import json
import sqlite3
import unittest

from database import _migrate_lane_layout


class LaneLayoutMigrationTests(unittest.TestCase):
    def test_maps_saved_lanes_and_clears_active_overtakes_once(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE violations (
                violation_id TEXT PRIMARY KEY,
                previous_lane INTEGER NOT NULL,
                current_lane INTEGER NOT NULL,
                lane_trajectory TEXT NOT NULL,
                violation_description TEXT NOT NULL
            );
            CREATE TABLE osd_violation_evidence (
                violation_id TEXT PRIMARY KEY,
                evidence_json TEXT NOT NULL
            );
            CREATE TABLE active_overtakes (registration_number TEXT);
            INSERT INTO violations VALUES (
                'V001', 3, 4, '2->3->4',
                'Moved from Lane 3 to Lane 4 and did not return to Lane 3.'
            );
            INSERT INTO osd_violation_evidence VALUES (
                'V001',
                '{"original_lane":2,"overtaking_lane":4,"overtaken_vehicle_lane":"3"}'
            );
            INSERT INTO active_overtakes VALUES ('KA-01-0001');
            """
        )

        _migrate_lane_layout(connection)

        violation = connection.execute(
            "SELECT previous_lane, current_lane, lane_trajectory, violation_description "
            "FROM violations WHERE violation_id = 'V001'"
        ).fetchone()
        evidence = json.loads(
            connection.execute(
                "SELECT evidence_json FROM osd_violation_evidence WHERE violation_id = 'V001'"
            ).fetchone()["evidence_json"]
        )
        self.assertEqual(violation["previous_lane"], 2)
        self.assertEqual(violation["current_lane"], 3)
        self.assertEqual(violation["lane_trajectory"], "1->2->3")
        self.assertEqual(
            violation["violation_description"],
            "Moved from Lane 2 to Lane 3 and did not return to Lane 2.",
        )
        self.assertEqual(evidence, {
            "original_lane": 1,
            "overtaking_lane": 3,
            "overtaken_vehicle_lane": "2",
        })
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM active_overtakes").fetchone()[0], 0)
        self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)

        _migrate_lane_layout(connection)
        self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
        connection.close()


if __name__ == "__main__":
    unittest.main()
