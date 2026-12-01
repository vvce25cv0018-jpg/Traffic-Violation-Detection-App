from anpr import identify_vehicle
from detection import VEHICLES, get_monitoring_points
from lane_detection import evaluate_lane_movement
from database import get_connection


def _all_observations():
    observations = {}
    for point in get_monitoring_points():
        point_id = point["id"]
        for vehicle in VEHICLES.get(point_id, []):
            registration = vehicle.get("registration")
            if registration:
                observations.setdefault(registration, []).append({**vehicle, "monitoring_point": point_id})
    return observations


def _reward_for_points(point_count):
    if point_count >= 10:
        return 50, "Excellent Lane Discipline"
    if point_count >= 5:
        return 25, "Excellent Lane Discipline"
    if point_count >= 3:
        return 10, "Positive Lane Record"
    return 0, "Positive Lane Record"


def get_positive_record(registration):
    registration = registration.upper()
    observations = _all_observations().get(registration, [])
    reliable = [item for item in observations if item["identified"] and not item["occluded"]]
    reliable.sort(key=lambda item: item["monitoring_point"])

    violation_points = set()
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT monitoring_point FROM violations WHERE registration_number = ?",
            (registration,),
        ).fetchall()
        violation_points.update(row["monitoring_point"] for row in rows)

    evaluated = []
    for item in reliable:
        result = evaluate_lane_movement(
            vehicle_type=item["type"],
            previous_lane=item["previous_lane"],
            current_lane=item["lane"],
            monitoring_point=item["monitoring_point"],
        )
        evaluated.append({**item, "violation": result["violation"]})
        if result["violation"]:
            violation_points.add(item["monitoring_point"])

    positive = bool(reliable) and not violation_points
    reward_points, recognition = _reward_for_points(len(reliable)) if positive else (0, "Not eligible")
    vehicle = identify_vehicle(registration)
    return {
        "registration": registration,
        "type": vehicle["type"],
        "monitoring_points": len(reliable),
        "lane_history": evaluated,
        "status": "CONSISTENT" if positive else "REVIEW REQUIRED",
        "reward_points": reward_points,
        "recognition": recognition,
        "eligible": positive,
    }


def get_all_positive_records():
    records = []
    for registration in _all_observations():
        record = get_positive_record(registration)
        if record["eligible"]:
            records.append(record)
    return records


def get_reward_totals():
    records = get_all_positive_records()
    return {
        "positive_records": len(records),
        "reward_points": sum(record["reward_points"] for record in records),
    }
