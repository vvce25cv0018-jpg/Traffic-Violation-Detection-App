VEHICLE_DIRECTORY = {
    "KA-09-1234": {"registration": "KA-09-1234", "type": "Car", "record": "Consistent"},
    "KA-XX-1001": {"registration": "KA-XX-1001", "type": "Car", "record": "Positive"},
    "KA-XX-1002": {"registration": "KA-XX-1002", "type": "Truck", "record": "Consistent"},
    "KA-XX-1003": {"registration": "KA-XX-1003", "type": "Heavy Vehicle", "record": "Consistent"},
    "KA-XX-1234": {"registration": "KA-XX-1234", "type": "Truck", "record": "Review required"},
    "KA-XX-5678": {"registration": "KA-XX-5678", "type": "Car", "record": "Positive"},
}


def identify_vehicle(registration):
    return VEHICLE_DIRECTORY.get(
        registration.upper(),
        {"registration": registration.upper(), "type": "Unknown", "record": "No record"},
    )
