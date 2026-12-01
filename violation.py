from datetime import datetime
import json
from database import get_connection


def record_violation(payload, result):
    with get_connection() as connection:
        registration = payload.get("registration") or payload.get("registration_number") or "UNKNOWN"
        point = payload.get("monitoring_point") or "MP-03"
        lane_trajectory = payload.get("lane_trajectory") or f"{payload.get('previous_lane', 0)}->{payload.get('current_lane', 0)}"

        existing = connection.execute(
            "SELECT violation_id FROM violations WHERE registration_number = ? AND monitoring_point = ? AND lane_trajectory = ?",
            (registration, point, lane_trajectory),
        ).fetchone()
        if existing:
            osd_evidence = result.get("osd_evidence")
            if osd_evidence:
                connection.execute(
                    "UPDATE violations SET violation_description = ? WHERE violation_id = ?",
                    (result.get("reason", "OSD timed overtaking observation"), existing["violation_id"]),
                )
                connection.execute(
                    "INSERT OR REPLACE INTO osd_violation_evidence (violation_id, evidence_json) VALUES (?, ?)",
                    (existing["violation_id"], json.dumps(osd_evidence, ensure_ascii=True)),
                )
                connection.commit()
            return existing["violation_id"]

        count = connection.execute("SELECT COUNT(*) FROM violations").fetchone()[0] + 1
        violation_id = f"V{count:03d}"
        vehicle_type = payload.get("vehicle_type", "Unknown")
        previous_lane = payload.get("previous_lane", 0)
        current_lane = payload.get("current_lane", 0)
        camera_id = payload.get("camera_id", "CAM-01")
        location = payload.get("location", point)
        detected_action = result.get("detected_action", "LANE DISCIPLINE VIOLATION")
        overtaking_status = result.get("overtaking_status", "LANE DISCIPLINE VIOLATION")
        violation_status = result.get("violation_status", "LANE DISCIPLINE VIOLATION")
        violation_count = result.get("violation_count", 0 if violation_status == "NO VIOLATION" else 1)
        penalty_per_violation = result.get("penalty_per_violation", 100)
        total_penalty = result.get("total_penalty", 0 if violation_status == "NO VIOLATION" else 100)
        challan_status = result.get("challan_status", "NOT GENERATED" if violation_status == "NO VIOLATION" else "GENERATED")
        evidence_reference = result.get("evidence_reference") or f"/static/evidence/{violation_id}.svg"
        violation_description = result.get("reason", "Lane-discipline observation")

        connection.execute(
            "INSERT INTO violations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                violation_id,
                registration,
                vehicle_type,
                point,
                datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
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
        osd_evidence = result.get("osd_evidence")
        if osd_evidence:
            connection.execute(
                "INSERT OR REPLACE INTO osd_violation_evidence (violation_id, evidence_json) VALUES (?, ?)",
                (violation_id, json.dumps(osd_evidence, ensure_ascii=True)),
            )
        connection.commit()
        return violation_id
