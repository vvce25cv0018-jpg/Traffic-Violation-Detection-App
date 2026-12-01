from lane_rules import (
    LANE_DEFINITIONS,
    get_lane_definition,
    is_emergency_vehicle,
    is_heavy_vehicle,
)


LANE_RULES = {
    "lanes": [lane["number"] for lane in LANE_DEFINITIONS],
    "normal_lane": 3,
    "left_lane": LANE_DEFINITIONS[0],
    "middle_lane": LANE_DEFINITIONS[1],
    "cruising_lane": LANE_DEFINITIONS[2],
    "overtaking_lane": LANE_DEFINITIONS[3],
    "prototype_only": True,
}


def _coerce_lane(value, default=2):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _base_result(monitoring_point, lane_trajectory, previous_lane, current_lane, *, status, decision, detected_action, overtaking_status, violation_status, reason, rule, movement, violation, penalty, challan_status):
    current_lane_definition = get_lane_definition(current_lane)
    return {
        "violation": violation,
        "reliable_identification": True,
        "decision": decision,
        "detected_action": detected_action,
        "overtaking_status": overtaking_status,
        "violation_status": violation_status,
        "review_status": status,
        "reason": reason,
        "rule": rule,
        "movement": movement,
        "monitoring_point": monitoring_point,
        "lane_trajectory": lane_trajectory,
        "violation_count": 1 if violation else 0,
        "penalty_per_violation": 100,
        "total_penalty": penalty,
        "penalty": penalty,
        "challan_status": challan_status,
        "evidence_reference": "",
        "previous_lane": _coerce_lane(previous_lane),
        "current_lane": _coerce_lane(current_lane),
        "previous_lane_designation": (get_lane_definition(previous_lane) or {}).get("designation", "Unknown lane"),
        "current_lane_designation": (current_lane_definition or {}).get("designation", "Unknown lane"),
        "lane_rules_are_prototype_only": True,
    }


def _normal_result(monitoring_point, lane_trajectory, previous_lane, current_lane):
    return _base_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        status="NORMAL",
        decision="No violation",
        detected_action="NORMAL DRIVING",
        overtaking_status="NORMAL DRIVING",
        violation_status="NO VIOLATION",
        reason="Vehicle maintained a lane pattern designated for its class in the four-lane prototype model.",
        rule="Lane designation is illustrative only; vehicle speed, signs, road context, and applicable rules are not available to this prototype.",
        movement=f"Lane {previous_lane} to Lane {current_lane}",
        violation=False,
        penalty=0,
        challan_status="NOT GENERATED",
    )


def _overtaking_action_result(monitoring_point, lane_trajectory, previous_lane, current_lane):
    return _base_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        status="OVERTAKING IN PROGRESS",
        decision="Overtaking action recorded",
        detected_action="OVERTAKING ACTION",
        overtaking_status="OVERTAKING ACTION",
        violation_status="NO VIOLATION",
        reason="The vehicle has moved into a passing lane and remains under observation. This is not an automatic violation while the move is being monitored.",
        rule="The prototype records the observed passing sequence; road context and applicable rules still require independent review.",
        movement=f"Lane {previous_lane} to Lane {current_lane}",
        violation=False,
        penalty=0,
        challan_status="NOT GENERATED",
    )


def _overtaking_completed_result(monitoring_point, lane_trajectory, previous_lane, current_lane):
    return _base_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        status="OVERTAKING COMPLETED",
        decision="No violation",
        detected_action="OVERTAKING COMPLETED",
        overtaking_status="OVERTAKING COMPLETED",
        violation_status="NO VIOLATION",
        reason="The vehicle completed the overtaking action and returned to an appropriate lane without evidence of an unsafe or incomplete manoeuvre.",
        rule="A completed safe return is treated as compliant and is not penalised.",
        movement=f"Lane {previous_lane} to Lane {current_lane}",
        violation=False,
        penalty=0,
        challan_status="NOT GENERATED",
    )


def _needs_review_result(monitoring_point, lane_trajectory, previous_lane, current_lane, reason):
    return _base_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        status="NEEDS REVIEW",
        decision="Needs review",
        detected_action="NEEDS REVIEW",
        overtaking_status="NEEDS REVIEW",
        violation_status="NEEDS REVIEW",
        reason=reason,
        rule="The prototype does not issue a penalty without sufficient evidence. Ambiguous lane movements are held for review.",
        movement=f"Lane {previous_lane} to Lane {current_lane}",
        violation=False,
        penalty=0,
        challan_status="NOT GENERATED",
    )


def _violation_result(monitoring_point, lane_trajectory, previous_lane, current_lane, reason):
    return _base_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        status="CONFIRMED VIOLATION",
        decision="Lane-discipline violation",
        detected_action="LANE DISCIPLINE VIOLATION",
        overtaking_status="LANE DISCIPLINE VIOLATION",
        violation_status="LANE DISCIPLINE VIOLATION",
        reason=reason,
        rule="A confirmed lane-use rule breach is required before the simulation generates a challan.",
        movement=f"Lane {previous_lane} to Lane {current_lane}",
        violation=True,
        penalty=100,
        challan_status="GENERATED",
    )


def _parse_lanes(lane_trajectory, previous_lane, current_lane):
    if lane_trajectory:
        items = [piece.strip() for piece in str(lane_trajectory).split("->") if piece.strip()]
        if items and all(item.isdigit() for item in items):
            return [int(item) for item in items]
        return []
    return [_coerce_lane(previous_lane), _coerce_lane(current_lane)]


def evaluate_lane_movement(vehicle_type, previous_lane, current_lane, monitoring_point, identified=True, occluded=False, lane_trajectory=None, registration=None, camera_id=None, location=None):
    reliable = bool(identified and not occluded)
    previous_lane = _coerce_lane(previous_lane, default=0)
    current_lane = _coerce_lane(current_lane, default=0)
    lane_trajectory = str(lane_trajectory) if lane_trajectory is not None else f"{previous_lane}->{current_lane}"

    if not reliable:
        result = _needs_review_result(
            monitoring_point,
            lane_trajectory,
            previous_lane,
            current_lane,
            "The vehicle is not reliably identified or is temporarily occluded; the event cannot be confirmed without sufficient evidence.",
        )
        result["reliable_identification"] = False
        return result

    if previous_lane not in LANE_RULES["lanes"] or current_lane not in LANE_RULES["lanes"]:
        return _needs_review_result(
            monitoring_point,
            lane_trajectory,
            previous_lane,
            current_lane,
            "The lane number is outside the configured four-lane prototype model; no rule decision was made.",
        )

    points = _parse_lanes(lane_trajectory, previous_lane, current_lane)

    if not points or any(point not in LANE_RULES["lanes"] for point in points) or points[-1] != current_lane:
        return _needs_review_result(
            monitoring_point,
            lane_trajectory,
            previous_lane,
            current_lane,
            "The recorded trajectory does not match the configured four-lane model or current lane; the event needs review.",
        )

    if is_heavy_vehicle(vehicle_type):
        if points == [1, 2, 1]:
            return _overtaking_completed_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
        if points == [1, 2]:
            return _overtaking_action_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
        if points == [1, 2, 2]:
            return _needs_review_result(
                monitoring_point,
                lane_trajectory,
                previous_lane,
                current_lane,
                "The heavy vehicle remained in the passing lane, but measured speed and elapsed-time evidence are required before determining an OSD violation.",
            )
        if previous_lane == current_lane == 1:
            return _normal_result(monitoring_point, lane_trajectory, previous_lane, current_lane)

    if is_emergency_vehicle(vehicle_type) and previous_lane == current_lane == 4:
        return _normal_result(monitoring_point, lane_trajectory, previous_lane, current_lane)

    if not is_heavy_vehicle(vehicle_type) and not is_emergency_vehicle(vehicle_type):
        if points == [3, 4, 3]:
            return _overtaking_completed_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
        if points == [3, 4]:
            return _overtaking_action_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
        if points == [3, 4, 4]:
            return _needs_review_result(
                monitoring_point,
                lane_trajectory,
                previous_lane,
                current_lane,
                "The vehicle remained in the overtaking lane, but measured speed and elapsed-time evidence are required before determining an OSD violation.",
            )

    if previous_lane == current_lane == 2 and not is_heavy_vehicle(vehicle_type):
        return _normal_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
    if previous_lane == current_lane == 3 and not is_heavy_vehicle(vehicle_type):
        return _normal_result(monitoring_point, lane_trajectory, previous_lane, current_lane)
    if previous_lane == current_lane == 4:
        return _needs_review_result(
            monitoring_point,
            lane_trajectory,
            previous_lane,
            current_lane,
            "Lane 4 is marked for overtaking in the prototype model. Without evidence of the pass, elapsed time, emergency status, and road context, the observation needs review.",
        )
    if previous_lane == current_lane == 1:
        return _needs_review_result(
            monitoring_point,
            lane_trajectory,
            previous_lane,
            current_lane,
            "Lane 1 is designated for heavy/slow or exit traffic in the prototype model; vehicle speed and exit intent are unavailable, so the observation needs review.",
        )

    return _needs_review_result(
        monitoring_point,
        lane_trajectory,
        previous_lane,
        current_lane,
        "The observed movement does not match a supported safe lane-keeping or overtaking pattern; without additional evidence, the prototype keeps the event under review instead of issuing a penalty.",
    )
