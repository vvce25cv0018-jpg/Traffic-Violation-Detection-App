from datetime import datetime
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

from anpr import identify_vehicle
from database import get_connection, get_dashboard_stats, get_osd_violation_evidence, get_payment_receipt, get_violation, init_db, list_osd_violation_evidence, list_payment_receipts, list_violations, record_payment_and_clear, seed_demo_data
from detection import get_monitoring_points, get_vehicles_for_point
from lane_detection import evaluate_lane_movement
from lane_rules import LANE_DEFINITIONS, get_lane_definition, get_lane_use_status
from overtaking_monitor import apply_overtaking_time_rule
from overtaking_sight_distance import OSD_ROWS, ROAD_CLASSES, get_osd_row
from positive_records import get_positive_record
from toll_point import calculate_challan, simulated_settlement_status
from violation import record_violation

app = Flask(__name__)
app.config["SECRET_KEY"] = "academic-prototype"
TOLL_NAME = "ABG Toll Services"
TOLL_ADDRESS = "NH Demonstration Corridor, India (simulated address)"

with app.app_context():
    init_db()
    seed_demo_data()


@app.context_processor
def inject_context():
    return {
        "stats": get_dashboard_stats(),
        "monitoring_points": get_monitoring_points(),
        "lane_definitions": LANE_DEFINITIONS,
        "lane_definition": get_lane_definition,
        "lane_use_status": get_lane_use_status,
        "now": datetime.now().strftime("%d %b %Y, %H:%M"),
    }


@app.route("/")
def index():
    point_id = request.args.get("point", "MP-03")
    vehicles = get_vehicles_for_point(point_id)
    return render_template("index.html", active="dashboard", selected_point=point_id, vehicles=vehicles)


@app.route("/monitoring")
def monitoring():
    point_id = request.args.get("point", "MP-03")
    return render_template("monitoring.html", active="monitoring", selected_point=point_id, vehicles=get_vehicles_for_point(point_id))


@app.route("/violations")
def violations():
    violation_rows = list_violations()
    violations_for_page = []
    for row in violation_rows:
        violation = dict(row)
        if violation["challan_status"] == "CLEARED":
            continue
        violation["fine_amount"] = violation["total_penalty"]
        violation["toll_amount"] = 150
        violation["payable_amount"] = 150 + violation["total_penalty"]
        violations_for_page.append(violation)
    osd_evidence_by_violation = list_osd_violation_evidence()
    osd_violation_count = sum(
        1
        for violation in violations_for_page
        if (
            violation["violation_status"]
            in ("OSD VIOLATION", "OVERTAKING SIGHT DISTANCE VIOLATION")
            or osd_evidence_by_violation.get(
                violation["violation_id"], {}
            ).get("evidence_type")
            == "osd_violation"
        )
    )
    return render_template(
        "violations.html",
        active="violations",
        violations=violations_for_page,
        osd_evidence_by_violation=osd_evidence_by_violation,
        osd_violation_count=osd_violation_count,
        payment_receipts=list_payment_receipts(),
        cleared=request.args.get("cleared") == "1",
        payment_method="FASTag",
    )


@app.route("/evidence")
def evidence_archive():
    registration = request.args.get("registration", "").strip().upper()
    archived_violations = [
        row for row in list_violations()
        if row["challan_status"] == "CLEARED"
        and (not registration or row["registration_number"] == registration)
    ]
    return render_template(
        "evidence_archive.html",
        active="evidence",
        registration=registration,
        violations=archived_violations,
        payment_receipts=list_payment_receipts(),
        positive_record=get_positive_record(registration) if registration else None,
        cleared=request.args.get("cleared") == "1",
        payment_method="FASTag",
    )


@app.post("/violations/<violation_id>/clear")
def clear_violation_challan(violation_id):
    if get_violation(violation_id) is None:
        return redirect(url_for("violations"))
    if not record_payment_and_clear(violation_id):
        return redirect(url_for("violations"))
    return redirect(url_for("evidence_archive", cleared="1"))


@app.post("/toll-point/<violation_id>/clear")
def clear_toll_challan(violation_id):
    record = get_violation(violation_id)
    if record is None:
        return redirect(url_for("toll_point"))
    if not record_payment_and_clear(violation_id):
        return redirect(url_for("toll_point", registration=record["registration_number"]))
    return redirect(
        url_for(
            "toll_point",
            registration=record["registration_number"],
            cleared="1",
        )
    )


@app.route("/bill/<violation_id>")
def bill(violation_id):
    violation = get_violation(violation_id)
    receipt = get_payment_receipt(violation_id)
    if violation is None or receipt is None or violation["challan_status"] != "CLEARED":
        abort(404)
    return render_template(
        "bill.html",
        active="violations",
        violation=violation,
        receipt=receipt,
        toll_name=TOLL_NAME,
        toll_address=TOLL_ADDRESS,
        bill_generated_at=receipt["paid_at"],
    )


@app.route("/evidence/<violation_id>")
def evidence(violation_id):
    violation = get_violation(violation_id)
    if violation is None:
        return render_template(
            "evidence.html",
            active="evidence",
            violation=None,
            archive_url=url_for("evidence_archive"),
        ), 404
    return render_template(
        "evidence.html",
        active="evidence",
        violation=violation,
        osd_evidence=get_osd_violation_evidence(violation_id),
        archive_url=url_for("evidence_archive"),
    )


@app.route("/toll-point", methods=["GET", "POST"])
def toll_point():
    source = request.form if request.method == "POST" else request.args
    registration = source.get("registration", "").strip().upper()
    records = []
    if registration:
        with get_connection() as connection:
            records = connection.execute(
                "SELECT * FROM violations WHERE registration_number = ? ORDER BY recorded_at DESC",
                (registration,),
            ).fetchall()
        records = [dict(record) for record in records]
        for record in records:
            record["display_toll_status"] = simulated_settlement_status()
            record["settlement_challan_status"] = record["challan_status"]
            record["payment_receipt"] = get_payment_receipt(record["violation_id"])
    challan = calculate_challan(records)
    return render_template(
        "toll_point.html",
        active="toll",
        registration=registration,
        records=records,
        challan=challan,
        positive_record=get_positive_record(registration) if registration else None,
        cleared=request.args.get("cleared") == "1",
        payment_method="FASTag",
    )


@app.route("/vehicle-record")
def vehicle_record():
    registration = request.args.get("registration", "KA-XX-1234").upper()
    vehicle = identify_vehicle(registration)
    with get_connection() as connection:
        history = connection.execute(
            "SELECT * FROM violations WHERE registration_number = ? ORDER BY recorded_at DESC",
            (registration,),
        ).fetchall()
    return render_template(
        "vehicle_record.html",
        active="records",
        vehicle=vehicle,
        history=history,
        positive_record=get_positive_record(registration),
    )


@app.route("/lane-use-guide")
def lane_use_guide():
    return render_template("lane_use_guide.html", active="lane_guide")


@app.route("/overtaking-sight-distance")
def overtaking_sight_distance():
    road_class_slug = request.args.get("road_class", "national-state-highways")
    speed_basis = request.args.get("speed_basis", "ruling")
    road_class = next(
        (item for item in ROAD_CLASSES if item["slug"] == road_class_slug),
        None,
    )
    if road_class is None or speed_basis not in ("ruling", "minimum"):
        abort(400)

    speed_key = f"{speed_basis}_speed_kmh"
    selected_speed_kmh = road_class[speed_key]
    return render_template(
        "overtaking_sight_distance.html",
        active="osd",
        road_classes=ROAD_CLASSES,
        osd_rows=OSD_ROWS,
        selected_road_class=road_class_slug,
        selected_road_class_name=road_class["name"],
        selected_speed_basis=speed_basis,
        selected_speed_kmh=selected_speed_kmh,
        selected_osd=get_osd_row(selected_speed_kmh),
    )


@app.post("/api/evaluate")
def evaluate():
    payload = request.get_json(silent=True) or {}
    result = evaluate_lane_movement(
        vehicle_type=payload.get("vehicle_type", "Car"),
        previous_lane=payload.get("previous_lane", 2),
        current_lane=payload.get("current_lane", 2),
        monitoring_point=payload.get("monitoring_point", "MP-03"),
        identified=bool(payload.get("identified", True)),
        occluded=bool(payload.get("occluded", False)),
        lane_trajectory=payload.get("lane_trajectory"),
        registration=payload.get("registration"),
        camera_id=payload.get("camera_id"),
        location=payload.get("location"),
    )
    result = apply_overtaking_time_rule(result, payload)
    result["lane_use_status"] = get_lane_use_status(
        payload.get("vehicle_type", "Car"),
        result["current_lane"],
    )
    if result["violation"] and result["reliable_identification"] and result.get("record_violation", True):
        result["violation_id"] = record_violation(payload, result)
    return jsonify(result)


@app.post("/api/seed-demo")
def seed_demo():
    seed_demo_data(force=True)
    return jsonify({"ok": True, "message": "Demonstration records refreshed."})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
