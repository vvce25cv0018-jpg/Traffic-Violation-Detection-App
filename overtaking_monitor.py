import math
import time
from datetime import datetime, timezone

from database import get_connection
from lane_rules import is_emergency_vehicle, is_heavy_vehicle
from overtaking_sight_distance import get_osd_row


def _set_review(result, message):
    result.update(
        violation=False,
        decision="Needs review",
        detected_action="NEEDS REVIEW",
        overtaking_status="NEEDS REVIEW",
        violation_status="NEEDS REVIEW",
        review_status="NEEDS REVIEW",
        reason=message,
        total_penalty=0,
        penalty=0,
        challan_status="NOT GENERATED",
        violation_count=0,
        timed_overtaking=True,
        record_violation=False,
    )
    return result


def _set_possible_violation(result, reason, *, record=True):
    result.update(
        violation=True,
        decision="Possible lane-discipline violation",
        detected_action="OVERTAKING TIME EXCEEDED",
        overtaking_status="OVERTAKING TIME EXCEEDED",
        violation_status="OSD VIOLATION",
        review_status="POSSIBLE VIOLATION",
        reason=reason,
        total_penalty=100,
        penalty=100,
        challan_status="GENERATED",
        violation_count=1,
        timed_overtaking=True,
        record_violation=record,
    )
    return result


def _build_evidence(state, observed_at, elapsed):
    speed = state["speed_kmh"]
    distance_m = speed * (1000 / 3600) * elapsed
    osd_row = get_osd_row(speed)
    started_at = state["started_at"]
    return {
        "evidence_type": "osd_violation",
        "event_type": "OSD overtaking-time exceedance",
        "road_type": state["road_type"],
        "vehicle_speed_kmh": speed,
        "original_lane": state["original_lane"],
        "overtaking_lane": state["overtaking_lane"],
        "elapsed_time_s": round(elapsed, 2),
        "permitted_overtaking_time_s": state["permitted_time_s"],
        "permitted_osd_m": osd_row["osd_m"],
        "distance_in_overtaking_lane_m": round(distance_m, 1),
        "distance_basis": "Estimated as recorded entry speed × elapsed time; assumes constant speed.",
        "overtake_started_at": datetime.fromtimestamp(started_at, timezone.utc).astimezone().isoformat(timespec="seconds"),
        "exceedance_observed_at": datetime.fromtimestamp(observed_at, timezone.utc).astimezone().isoformat(timespec="seconds"),
        "camera_id": state["camera_id"],
        "registration_number": state["registration_number"],
        "overtaken_vehicle_registration": state["overtaken_vehicle_registration"] or "Not recorded",
        "overtaken_vehicle_type": state["overtaken_vehicle_type"] or "Not recorded",
        "overtaken_vehicle_lane": state["overtaken_vehicle_lane"] or "Not recorded",
    }


def _reason_with_evidence(reason, evidence):
    return (
        f"{reason} Road type: {evidence['road_type']}; time in Lane {evidence['overtaking_lane']}: "
        f"{evidence['elapsed_time_s']:.2f} seconds (permitted "
        f"{evidence['permitted_overtaking_time_s']:g} seconds); estimated OSD travelled in that lane: "
        f"{evidence['distance_in_overtaking_lane_m']:.1f} m; permitted safe OSD from the reference table: "
        f"{evidence['permitted_osd_m']} m."
    )


def _overtake_lanes(vehicle_type):
    if is_emergency_vehicle(vehicle_type):
        return None
    if is_heavy_vehicle(vehicle_type):
        return 1, 2
    return 2, 3


def apply_overtaking_time_rule(result, payload, *, now=None):
    """Apply the reference table's manoeuvre-time limit to API lane observations."""
    if not result["reliable_identification"]:
        return result

    lanes = _overtake_lanes(payload.get("vehicle_type", "Car"))
    if lanes is None:
        return result

    original_lane, overtaking_lane = lanes
    previous_lane = result["previous_lane"]
    current_lane = result["current_lane"]
    entering_overtake = previous_lane == original_lane and current_lane == overtaking_lane
    returning_to_origin = previous_lane == overtaking_lane and current_lane == original_lane
    observing_overtake_lane = current_lane == overtaking_lane
    if not (entering_overtake or returning_to_origin or observing_overtake_lane):
        return result

    registration = str(payload.get("registration") or payload.get("registration_number") or "").strip().upper()
    camera_id = str(payload.get("camera_id") or "CAM-01").strip()
    if not registration:
        return _set_review(result, "A registration is required to track the timed overtaking manoeuvre.")

    current_time = time.time() if now is None else float(now)
    with get_connection() as connection:
        state = connection.execute(
            "SELECT * FROM active_overtakes WHERE registration_number = ? AND camera_id = ?",
            (registration, camera_id),
        ).fetchone()

        if entering_overtake:
            speed = payload.get("speed_kmh")
            try:
                speed = float(speed)
            except (TypeError, ValueError):
                return _set_review(result, "A measured speed_kmh from the OSD table is required to start overtaking-time monitoring.")
            if not math.isfinite(speed) or speed <= 0:
                return _set_review(result, "A finite positive speed_kmh from the OSD table is required to start overtaking-time monitoring.")

            osd_row = get_osd_row(speed)
            if osd_row is None:
                return _set_review(
                    result,
                    f"The OSD table has no entry for {speed:g} km/h; the timed manoeuvre cannot be assessed.",
                )

            road_type = str(payload.get("road_type") or "").strip()
            if not road_type:
                road_type = "Eight-lane divided highway (user-provided context)"
            target_vehicle = payload.get("overtaken_vehicle")
            if not isinstance(target_vehicle, dict):
                target_vehicle = {}
            target_registration = str(
                payload.get("overtaken_vehicle_registration")
                or target_vehicle.get("registration")
                or ""
            ).strip().upper()
            target_type = str(
                payload.get("overtaken_vehicle_type")
                or target_vehicle.get("type")
                or ""
            ).strip()
            target_lane = str(
                payload.get("overtaken_vehicle_lane")
                or target_vehicle.get("lane")
                or ""
            ).strip()
            if target_lane:
                try:
                    target_lane_number = int(target_lane)
                except ValueError:
                    target_lane_number = None
                if target_lane_number not in (1, 2, 3) or target_lane_number == overtaking_lane:
                    target_lane = str(original_lane)
                else:
                    target_lane = str(target_lane_number)
            connection.execute(
                """INSERT INTO active_overtakes (
                    registration_number, camera_id, original_lane, overtaking_lane,
                    speed_kmh, road_type, overtaken_vehicle_registration,
                    overtaken_vehicle_type, overtaken_vehicle_lane,
                    permitted_time_s, started_at, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
                ON CONFLICT(registration_number, camera_id) DO UPDATE SET
                    original_lane = excluded.original_lane,
                    overtaking_lane = excluded.overtaking_lane,
                    speed_kmh = excluded.speed_kmh,
                    road_type = excluded.road_type,
                    overtaken_vehicle_registration = excluded.overtaken_vehicle_registration,
                    overtaken_vehicle_type = excluded.overtaken_vehicle_type,
                    overtaken_vehicle_lane = excluded.overtaken_vehicle_lane,
                    permitted_time_s = excluded.permitted_time_s,
                    started_at = excluded.started_at,
                    status = 'active'""",
                (
                    registration,
                    camera_id,
                    original_lane,
                    overtaking_lane,
                    speed,
                    road_type,
                    target_registration,
                    target_type,
                    target_lane,
                    osd_row["overtaking_time_s"],
                    current_time,
                ),
            )
            result.update(
                timed_overtaking=True,
                original_lane=original_lane,
                overtaking_lane=overtaking_lane,
                speed_kmh=speed,
                permitted_overtaking_time_s=osd_row["overtaking_time_s"],
                overtaking_elapsed_s=0.0,
                record_violation=False,
            )
            return result

        if state is None:
            return _set_review(
                result,
                "No active timed overtaking record exists for this vehicle; the manoeuvre duration cannot be verified.",
            )

        elapsed = max(0.0, current_time - state["started_at"])
        permitted = state["permitted_time_s"]
        result.update(
            timed_overtaking=True,
            original_lane=state["original_lane"],
            overtaking_lane=state["overtaking_lane"],
            speed_kmh=state["speed_kmh"],
            permitted_overtaking_time_s=permitted,
            overtaking_elapsed_s=elapsed,
        )

        if state["status"] == "violated":
            if returning_to_origin:
                connection.execute(
                    "DELETE FROM active_overtakes WHERE registration_number = ? AND camera_id = ?",
                    (registration, camera_id),
                )
            evidence = _build_evidence(state, current_time, elapsed)
            result["osd_evidence"] = evidence
            return _set_possible_violation(
                result,
                _reason_with_evidence(
                    f"The vehicle returned to Lane {original_lane} after exceeding the permitted overtaking time of {permitted:g} seconds.",
                    evidence,
                ),
                record=False,
            )

        if returning_to_origin:
            connection.execute(
                "DELETE FROM active_overtakes WHERE registration_number = ? AND camera_id = ?",
                (registration, camera_id),
            )
            if elapsed <= permitted:
                result.update(
                    decision="No violation",
                    detected_action="OVERTAKING COMPLETED",
                    overtaking_status="OVERTAKING COMPLETED",
                    violation_status="NO VIOLATION",
                    review_status="OVERTAKING COMPLETED",
                    reason=f"The vehicle returned to Lane {original_lane} within the permitted overtaking time ({elapsed:.1f} of {permitted:g} seconds).",
                    total_penalty=0,
                    penalty=0,
                    challan_status="NOT GENERATED",
                    violation_count=0,
                    record_violation=False,
                )
                return result
            evidence = _build_evidence(state, current_time, elapsed)
            result["osd_evidence"] = evidence
            return _set_possible_violation(
                result,
                _reason_with_evidence(
                    f"The vehicle returned to Lane {original_lane} after {elapsed:.1f} seconds, exceeding the permitted overtaking time of {permitted:g} seconds.",
                    evidence,
                ),
            )

        if observing_overtake_lane and elapsed > permitted:
            connection.execute(
                """UPDATE active_overtakes SET status = 'violated'
                WHERE registration_number = ? AND camera_id = ?""",
                (registration, camera_id),
            )
            evidence = _build_evidence(state, current_time, elapsed)
            result["osd_evidence"] = evidence
            return _set_possible_violation(
                result,
                _reason_with_evidence(
                    f"The vehicle remained in the overtaking lane for {elapsed:.1f} seconds, exceeding the permitted time of {permitted:g} seconds.",
                    evidence,
                ),
            )

        result.update(
            decision="Overtaking action recorded",
            detected_action="OVERTAKING ACTION",
            overtaking_status="OVERTAKING IN PROGRESS",
            violation_status="NO VIOLATION",
            review_status="OVERTAKING IN PROGRESS",
            reason=f"The vehicle remains under observation ({elapsed:.1f} of {permitted:g} seconds permitted).",
            total_penalty=0,
            penalty=0,
            challan_status="NOT GENERATED",
            violation_count=0,
            record_violation=False,
        )
        return result
