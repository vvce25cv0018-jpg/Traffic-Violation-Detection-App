"""Toll-point workflow helpers are kept separate for future integration."""

import time

TOLL_CHARGE = 150


def settlement_label(status):
    return "PROPOSED / SIMULATED PENALTY" if status == "Pending settlement" else status


def simulated_settlement_status():
    states = ("PENDING SETTLEMENT", "SETTLEMENT WINDOW OPEN", "SIMULATED SETTLED")
    return states[int(time.time() // 8) % len(states)]


def calculate_challan(records):
    toll_charge = TOLL_CHARGE if records else 0
    violation_charge = sum(
        record["total_penalty"] for record in records if record.get("challan_status") != "CLEARED"
    )
    return {
        "status": "GENERATED" if any(record.get("challan_status") != "CLEARED" for record in records) else "CLEARED" if records else "NOT GENERATED",
        "toll_charge": toll_charge,
        "violation_charge": violation_charge,
        "total": toll_charge + violation_charge,
    }
