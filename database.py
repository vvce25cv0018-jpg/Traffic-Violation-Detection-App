import sqlite3
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "violations.db"


def get_connection():
    DATABASE_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def _align_demo_receipt_times(connection):
    tables = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('violations', 'payment_receipts', 'osd_violation_evidence')"
        )
    }
    if not {"violations", "payment_receipts"}.issubset(tables):
        return

    receipts = connection.execute(
        """SELECT payment_receipts.violation_id, payment_receipts.paid_at
        FROM payment_receipts
        JOIN violations USING (violation_id)
        WHERE payment_receipts.is_simulated = 1
            AND payment_receipts.violation_id IN ('V001', 'V002', 'V003')
            AND violations.challan_status = 'CLEARED'"""
    ).fetchall()
    for receipt in receipts:
        try:
            paid_at = datetime.strptime(receipt["paid_at"], "%d/%m/%Y %H:%M:%S")
        except ValueError:
            continue

        violation_at = paid_at - timedelta(minutes=10)
        violation_at_text = violation_at.strftime("%d/%m/%Y %H:%M:%S")
        connection.execute(
            "UPDATE violations SET recorded_at = ? WHERE violation_id = ?",
            (violation_at_text, receipt["violation_id"]),
        )

        if receipt["violation_id"] == "V003" and "osd_violation_evidence" in tables:
            evidence_row = connection.execute(
                "SELECT evidence_json FROM osd_violation_evidence WHERE violation_id = ?",
                ("V003",),
            ).fetchone()
            if evidence_row is not None:
                evidence = json.loads(evidence_row["evidence_json"])
                evidence["overtake_started_at"] = (
                    violation_at - timedelta(seconds=18)
                ).strftime("%d/%m/%Y %H:%M:%S")
                evidence["exceedance_observed_at"] = violation_at_text
                connection.execute(
                    "UPDATE osd_violation_evidence SET evidence_json = ? WHERE violation_id = ?",
                    (json.dumps(evidence, ensure_ascii=True), "V003"),
                )


def init_db():
    with get_connection() as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS demo_violation_slots (
                slot INTEGER PRIMARY KEY,
                violation_id TEXT NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS active_overtakes (
                registration_number TEXT NOT NULL,
                camera_id TEXT NOT NULL,
                original_lane INTEGER NOT NULL,
                overtaking_lane INTEGER NOT NULL,
                speed_kmh REAL NOT NULL,
                road_type TEXT NOT NULL DEFAULT 'Eight-lane divided highway (user-provided context)',
                overtaken_vehicle_registration TEXT NOT NULL DEFAULT '',
                overtaken_vehicle_type TEXT NOT NULL DEFAULT '',
                overtaken_vehicle_lane TEXT NOT NULL DEFAULT '',
                permitted_time_s REAL NOT NULL,
                started_at REAL NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (registration_number, camera_id)
            )"""
        )
        active_overtake_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(active_overtakes)")
        }
        if "road_type" not in active_overtake_columns:
            connection.execute(
                """ALTER TABLE active_overtakes ADD COLUMN road_type TEXT NOT NULL
                DEFAULT 'Eight-lane divided highway (user-provided context)'"""
            )
        for column in (
            "overtaken_vehicle_registration",
            "overtaken_vehicle_type",
            "overtaken_vehicle_lane",
        ):
            if column not in active_overtake_columns:
                connection.execute(
                    f"ALTER TABLE active_overtakes ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS osd_violation_evidence (
                violation_id TEXT PRIMARY KEY,
                evidence_json TEXT NOT NULL,
                FOREIGN KEY (violation_id) REFERENCES violations (violation_id)
            )"""
        )
        payment_receipt_schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'payment_receipts'"
        ).fetchone()
        fastag_constraint = "CHECK (payment_method = 'FASTAG')"
        if payment_receipt_schema is None:
            connection.execute(
                """CREATE TABLE payment_receipts (
                    violation_id TEXT PRIMARY KEY,
                    payment_method TEXT NOT NULL CHECK (payment_method = 'FASTAG'),
                    paid_at TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    FOREIGN KEY (violation_id) REFERENCES violations (violation_id)
                )"""
            )
        elif fastag_constraint not in " ".join(payment_receipt_schema["sql"].split()):
            connection.execute("ALTER TABLE payment_receipts RENAME TO payment_receipts_legacy")
            connection.execute(
                """CREATE TABLE payment_receipts (
                    violation_id TEXT PRIMARY KEY,
                    payment_method TEXT NOT NULL CHECK (payment_method = 'FASTAG'),
                    paid_at TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    FOREIGN KEY (violation_id) REFERENCES violations (violation_id)
                )"""
            )
            connection.execute(
                """INSERT INTO payment_receipts
                (violation_id, payment_method, paid_at, amount, is_simulated)
                SELECT violation_id, 'FASTAG', paid_at, amount, is_simulated
                FROM payment_receipts_legacy"""
            )
            connection.execute("DROP TABLE payment_receipts_legacy")
        expected_columns = {
            "violation_id",
            "registration_number",
            "vehicle_type",
            "monitoring_point",
            "recorded_at",
            "previous_lane",
            "current_lane",
            "lane_trajectory",
            "detected_action",
            "overtaking_status",
            "violation_status",
            "violation_count",
            "penalty_per_violation",
            "total_penalty",
            "challan_status",
            "evidence_reference",
            "camera_id",
            "location",
            "violation_description",
        }

        exists = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='violations'"
        ).fetchone()

        if not exists:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS violations (
                    violation_id TEXT PRIMARY KEY,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    monitoring_point TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    previous_lane INTEGER NOT NULL,
                    current_lane INTEGER NOT NULL,
                    lane_trajectory TEXT NOT NULL,
                    detected_action TEXT NOT NULL,
                    overtaking_status TEXT NOT NULL,
                    violation_status TEXT NOT NULL,
                    violation_count INTEGER NOT NULL,
                    penalty_per_violation INTEGER NOT NULL,
                    total_penalty INTEGER NOT NULL,
                    challan_status TEXT NOT NULL,
                    evidence_reference TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    location TEXT NOT NULL,
                    violation_description TEXT NOT NULL
                )"""
            )
            connection.commit()
            _align_demo_receipt_times(connection)
            return

        columns = [row[1] for row in connection.execute("PRAGMA table_info(violations)")]
        if columns and set(columns) != expected_columns:
            # Legacy migration route: normalize older record rows from the earlier
            # single-table shape into the 19-column evidence row model.
            legacy_rows = connection.execute("SELECT * FROM violations ORDER BY violation_id ASC").fetchall()
            connection.execute("DROP TABLE IF EXISTS violations_tmp")
            connection.execute(
                """CREATE TABLE violations_tmp (
                    violation_id TEXT PRIMARY KEY,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    monitoring_point TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    previous_lane INTEGER NOT NULL,
                    current_lane INTEGER NOT NULL,
                    lane_trajectory TEXT NOT NULL,
                    detected_action TEXT NOT NULL,
                    overtaking_status TEXT NOT NULL,
                    violation_status TEXT NOT NULL,
                    violation_count INTEGER NOT NULL,
                    penalty_per_violation INTEGER NOT NULL,
                    total_penalty INTEGER NOT NULL,
                    challan_status TEXT NOT NULL,
                    evidence_reference TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    location TEXT NOT NULL,
                    violation_description TEXT NOT NULL
                )"""
            )

            for row in legacy_rows:
                keys = set(row.keys()) if hasattr(row, "keys") else set()
                violation_id = row["violation_id"] if "violation_id" in keys else "V000"
                registration_number = row["registration_number"] if "registration_number" in keys else "UNKNOWN"
                vehicle_type = row["vehicle_type"] if "vehicle_type" in keys else "Car"
                monitoring_point = row["monitoring_point"] if "monitoring_point" in keys else "MP-03"
                recorded_at = row["recorded_at"] if "recorded_at" in keys else datetime.now().strftime("%d/%m/%Y %H:%M:%S")
                previous_lane = int(row["previous_lane"] if "previous_lane" in keys else row.get("from_lane", 2))
                current_lane = int(row["current_lane"] if "current_lane" in keys else row.get("to_lane", 3))
                lane_trajectory = row["lane_trajectory"] if "lane_trajectory" in keys else f"{previous_lane}->{current_lane}"

                detected_action = row["detected_action"] if "detected_action" in keys else "LANE DISCIPLINE VIOLATION"
                overtaking_status = row["overtaking_status"] if "overtaking_status" in keys else "LANE DISCIPLINE VIOLATION"
                violation_status = row["violation_status"] if "violation_status" in keys else "LANE DISCIPLINE VIOLATION"
                if "status" in keys:
                    legacy_status = str(row["status"]).strip()
                    if legacy_status == "Pending review":
                        detected_action = "NORMAL DRIVING"
                        overtaking_status = "NORMAL DRIVING"
                        violation_status = "NO VIOLATION"
                    else:
                        detected_action = "LANE DISCIPLINE VIOLATION"
                        overtaking_status = "LANE DISCIPLINE VIOLATION"
                        violation_status = "LANE DISCIPLINE VIOLATION"

                violation_count = int(row["violation_count"] if "violation_count" in keys else 1)
                penalty_per_violation = int(row["penalty_per_violation"] if "penalty_per_violation" in keys else 100)
                total_penalty = int(row["total_penalty"] if "total_penalty" in keys else max(violation_count * penalty_per_violation, 0))
                challan_status = row["challan_status"] if "challan_status" in keys else "GENERATED"
                evidence_reference = row["evidence_reference"] if "evidence_reference" in keys else row["evidence_path"] if "evidence_path" in keys else f"/static/evidence/{violation_id}.svg"
                camera_id = row["camera_id"] if "camera_id" in keys else "CAM-01"
                location = row["location"] if "location" in keys else monitoring_point
                violation_description = row["violation_description"] if "violation_description" in keys else row["description"] if "description" in keys else "Applicable lane-use rule violation"

                connection.execute(
                    """INSERT INTO violations_tmp (
                        violation_id, registration_number, vehicle_type, monitoring_point,
                        recorded_at, previous_lane, current_lane, lane_trajectory,
                        detected_action, overtaking_status, violation_status,
                        violation_count, penalty_per_violation, total_penalty,
                        challan_status, evidence_reference, camera_id, location,
                        violation_description
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        violation_id,
                        registration_number,
                        vehicle_type,
                        monitoring_point,
                        recorded_at,
                        previous_lane,
                        current_lane,
                        lane_trajectory,
                        detected_action,
                        overtaking_status,
                        violation_status,
                        violation_count,
                        penalty_per_violation,
                        total_penalty,
                        challan_status,
                        evidence_reference,
                        camera_id,
                        location,
                        violation_description,
                    ),
                )

            connection.execute("DROP TABLE violations")
            connection.execute("ALTER TABLE violations_tmp RENAME TO violations")

        else:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS violations (
                    violation_id TEXT PRIMARY KEY,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    monitoring_point TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    previous_lane INTEGER NOT NULL,
                    current_lane INTEGER NOT NULL,
                    lane_trajectory TEXT NOT NULL,
                    detected_action TEXT NOT NULL,
                    overtaking_status TEXT NOT NULL,
                    violation_status TEXT NOT NULL,
                    violation_count INTEGER NOT NULL,
                    penalty_per_violation INTEGER NOT NULL,
                    total_penalty INTEGER NOT NULL,
                    challan_status TEXT NOT NULL,
                    evidence_reference TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    location TEXT NOT NULL,
                    violation_description TEXT NOT NULL
                )"""
            )

        _align_demo_receipt_times(connection)
        connection.commit()


def seed_demo_data(force=False):
    with get_connection() as connection:
        # Clear stale demonstration records whenever the caller explicitly asks
        # to re-seed or when the current database has an impossible NO_VIOLATION
        # row with a non-zero penalty or a generated challan state.
        if force:
            connection.execute("DELETE FROM payment_receipts")
            connection.execute("DELETE FROM osd_violation_evidence")
            connection.execute("DELETE FROM violations")
            connection.execute("DELETE FROM demo_violation_slots")

        rows = connection.execute("SELECT * FROM violations ORDER BY violation_id ASC").fetchall()
        payment_receipt_ids = {
            row["violation_id"]
            for row in connection.execute("SELECT violation_id FROM payment_receipts")
        }
        bad_row = False
        required_ids = {"V001", "V002", "V003"}
        current_ids = {row["violation_id"] for row in rows}
        if current_ids != required_ids:
            bad_row = True
        for row in rows:
            if row["violation_status"] in ("NO VIOLATION", "NEEDS REVIEW"):
                bad_row = True
                break
            if (
                row["challan_status"] not in ("GENERATED", "CLEARED")
                or row["total_penalty"] <= 0
                or (
                    row["challan_status"] == "CLEARED"
                    and row["violation_id"] not in payment_receipt_ids
                )
                or (
                    row["challan_status"] == "GENERATED"
                    and row["violation_id"] in payment_receipt_ids
                )
            ):
                bad_row = True
                break

        if bad_row:
            connection.execute("DELETE FROM payment_receipts")
            connection.execute("DELETE FROM osd_violation_evidence")
            connection.execute("DELETE FROM violations")

        records = [
            ("V001", "MH-12-7621", "Car", "MP-03", "08/09/2026 12:01:02", 3, 4, "3->4->4", "LANE VIOLATION", "LANE RETENTION", "LANE DISCIPLINE VIOLATION", 1, 500, 500, "GENERATED", "/static/evidence/V001.svg", "CAM-01", "MP-03", "Vehicle changed to Lane 4 and remained there instead of returning to Lane 3 after completing the pass."),
            ("V002", "TN-22-1908", "Truck", "MP-01", "08/09/2026 12:06:18", 1, 2, "1->2->2", "OVERTAKING ACTION", "UNSAFE OVERTAKING", "OVERTAKING VIOLATION", 1, 750, 750, "GENERATED", "/static/evidence/V002.svg", "CAM-04", "MP-01", "Heavy vehicle moved into the overtaking lane and did not complete a safe return to its designated lane."),
            ("V003", "KA-05-7314", "SUV", "MP-04", "08/09/2026 12:11:42", 3, 4, "3->4", "OVERTAKING VIOLATION", "OSD TIME EXCEEDED", "OVERTAKING SIGHT DISTANCE VIOLATION", 1, 1000, 1000, "GENERATED", "/static/evidence/V003.svg", "CAM-03", "MP-04", "Vehicle exceeded the permitted overtaking time and travelled beyond the sight-distance limit for the recorded road speed."),
        ]

        connection.executemany(
            """INSERT OR IGNORE INTO violations VALUES
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            records,
        )
        connection.executemany(
            """UPDATE violations
            SET previous_lane = ?, current_lane = ?, lane_trajectory = ?, violation_description = ?
            WHERE violation_id = ? AND registration_number = ?""",
            [
                (record[5], record[6], record[7], record[18], record[0], record[1])
                for record in records
            ],
        )
        evidence_entries = [
            (
                "V001",
                {
                    "evidence_type": "lane_violation",
                    "registration_number": "MH-12-7621",
                    "overtaken_vehicle_type": "SUV",
                    "overtaken_vehicle_registration": "DL-04-9187",
                    "overtaken_vehicle_lane": "3",
                    "original_lane": 3,
                    "overtaking_lane": 4,
                    "camera_id": "CAM-01",
                },
            ),
            (
                "V002",
                {
                    "evidence_type": "overtaking_violation",
                    "registration_number": "TN-22-1908",
                    "overtaken_vehicle_type": "Truck",
                    "overtaken_vehicle_registration": "KA-XX-1002",
                    "overtaken_vehicle_lane": "1",
                    "original_lane": 1,
                    "overtaking_lane": 2,
                    "camera_id": "CAM-04",
                },
            ),
            (
                "V003",
                {
                    "evidence_type": "osd_violation",
                    "registration_number": "KA-05-7314",
                    "overtaken_vehicle_type": "Car",
                    "overtaken_vehicle_registration": "KA-XX-1001",
                    "overtaken_vehicle_lane": "3",
                    "original_lane": 3,
                    "overtaking_lane": 4,
                    "road_type": "National highway - eight-lane divided road",
                    "elapsed_time_s": 18.40,
                    "permitted_overtaking_time_s": 12.00,
                    "distance_in_overtaking_lane_m": 204.0,
                    "permitted_osd_m": 160,
                    "distance_basis": "Entry speed 40 km/h assumed constant for elapsed time",
                    "overtake_started_at": "08/09/2026 12:11:42",
                    "exceedance_observed_at": "08/09/2026 12:12:00",
                    "camera_id": "CAM-03",
                },
            ),
        ]
        connection.executemany(
            "INSERT OR REPLACE INTO osd_violation_evidence (violation_id, evidence_json) VALUES (?, ?)",
            [
                (violation_id, json.dumps(evidence, ensure_ascii=True))
                for violation_id, evidence in evidence_entries
            ],
        )
        connection.commit()


def get_dashboard_stats():
    with get_connection() as connection:
        violation_count = connection.execute("SELECT COUNT(*) FROM violations").fetchone()[0]
    from positive_records import get_reward_totals

    reward_totals = get_reward_totals()
    return {
        "vehicles_monitored": 24,
        "vehicles_identified": 21,
        "movements_analysed": 18,
        "violations_detected": violation_count,
        "pending_records": violation_count,
        "positive_records": reward_totals["positive_records"],
        "reward_points": reward_totals["reward_points"],
    }


def list_violations():
    with get_connection() as connection:
        return connection.execute("SELECT * FROM violations ORDER BY recorded_at DESC").fetchall()


def get_violation(violation_id):
    with get_connection() as connection:
        return connection.execute("SELECT * FROM violations WHERE violation_id = ?", (violation_id,)).fetchone()


def get_osd_violation_evidence(violation_id):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT evidence_json FROM osd_violation_evidence WHERE violation_id = ?",
            (violation_id,),
        ).fetchone()
    return json.loads(row["evidence_json"]) if row else None


def list_osd_violation_evidence():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT violation_id, evidence_json FROM osd_violation_evidence"
        ).fetchall()
    return {row["violation_id"]: json.loads(row["evidence_json"]) for row in rows}


def clear_challan(violation_id):
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE violations SET challan_status = ? WHERE violation_id = ? AND challan_status != ?",
            ("CLEARED", violation_id, "CLEARED"),
        )
        connection.commit()
        return cursor.rowcount > 0


def record_payment_and_clear(violation_id):
    with get_connection() as connection:
        record = connection.execute(
            "SELECT total_penalty FROM violations WHERE violation_id = ? AND challan_status = ?",
            (violation_id, "GENERATED"),
        ).fetchone()
        if record is None:
            return False

        paid_at = datetime.now()
        paid_at_text = paid_at.strftime("%d/%m/%Y %H:%M:%S")
        violation_at = paid_at - timedelta(minutes=10)
        violation_at_text = violation_at.strftime("%d/%m/%Y %H:%M:%S")
        cursor = connection.execute(
            "UPDATE violations SET challan_status = ? WHERE violation_id = ? AND challan_status = ?",
            ("CLEARED", violation_id, "GENERATED"),
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return False

        if violation_id in {"V001", "V002", "V003"}:
            connection.execute(
                "UPDATE violations SET recorded_at = ? WHERE violation_id = ?",
                (violation_at_text, violation_id),
            )
            if violation_id == "V003":
                evidence_row = connection.execute(
                    "SELECT evidence_json FROM osd_violation_evidence WHERE violation_id = ?",
                    (violation_id,),
                ).fetchone()
                if evidence_row is not None:
                    evidence = json.loads(evidence_row["evidence_json"])
                    evidence["overtake_started_at"] = (
                        violation_at - timedelta(seconds=18)
                    ).strftime("%d/%m/%Y %H:%M:%S")
                    evidence["exceedance_observed_at"] = violation_at_text
                    connection.execute(
                        "UPDATE osd_violation_evidence SET evidence_json = ? WHERE violation_id = ?",
                        (json.dumps(evidence, ensure_ascii=True), violation_id),
                    )

        connection.execute(
            """INSERT INTO payment_receipts
            (violation_id, payment_method, paid_at, amount, is_simulated)
            VALUES (?, ?, ?, ?, 1)""",
            (
                violation_id,
                "FASTAG",
                paid_at_text,
                record["total_penalty"],
            ),
        )
        connection.commit()
        return True


def get_payment_receipt(violation_id):
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM payment_receipts WHERE violation_id = ?",
            (violation_id,),
        ).fetchone()


def list_payment_receipts():
    with get_connection() as connection:
        rows = connection.execute("SELECT * FROM payment_receipts").fetchall()
    return {row["violation_id"]: row for row in rows}


def generate_live_violation():
    slot = int(time.time() // 10)
    examples = (
        ("UP-16-4820", "Car", "MP-02", 3, 4, "3->4->4", "Vehicle remained in the overtaking lane after an observed pass in the prototype model."),
        ("KA-05-7314", "SUV", "MP-04", 3, 4, "3->4->4", "Vehicle remained in the overtaking lane after an observed pass in the prototype model."),
        ("TN-22-1908", "Truck", "MP-01", 1, 2, "1->2->2", "Heavy vehicle remained in Lane 2 after the brief passing manoeuvre in the prototype model."),
        ("HR-26-6041", "Car", "MP-03", 3, 4, "3->4->4", "Vehicle remained in the overtaking lane after an observed pass in the prototype model."),
        ("MH-20-4472", "Car", "MP-03", 3, 4, "3->4->4", "Vehicle remained in the overtaking lane after an observed pass in the prototype model."),
        ("AP-09-8365", "Truck", "MP-02", 1, 2, "1->2->2", "Heavy vehicle remained in Lane 2 after the brief passing manoeuvre in the prototype model."),
    )
    registration, vehicle_type, point, previous_lane, current_lane, trajectory, description = examples[slot % len(examples)]

    with get_connection() as connection:
        existing_slot = connection.execute(
            "SELECT violation_id FROM demo_violation_slots WHERE slot = ?", (slot,)
        ).fetchone()
        if existing_slot:
            return existing_slot["violation_id"]

        next_number = connection.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(violation_id, 2) AS INTEGER)), 0) + 1 FROM violations"
        ).fetchone()[0]
        violation_id = f"V{next_number:03d}"
        recorded_at = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        connection.execute(
            """INSERT INTO violations VALUES
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                violation_id, registration, vehicle_type, point, recorded_at,
                previous_lane, current_lane, trajectory,
                "LANE DISCIPLINE VIOLATION", "LANE DISCIPLINE VIOLATION",
                "LANE DISCIPLINE VIOLATION", 1, 100, 100, "GENERATED",
                "/static/evidence/V004.svg", "CAM-LIVE", point, description,
            ),
        )
        connection.execute(
            "INSERT INTO demo_violation_slots (slot, violation_id) VALUES (?, ?)",
            (slot, violation_id),
        )
        connection.commit()
        return violation_id
