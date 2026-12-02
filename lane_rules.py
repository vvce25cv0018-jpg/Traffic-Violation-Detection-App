LANE_DEFINITIONS = (
    {
        "number": 1,
        "position": "Leftmost",
        "designation": "Combined Heavy / Cargo Lane 1",
        "vehicle_types": "Heavy commercial vehicles, cargo traffic, and slower-moving passenger vehicles",
        "prototype_use": "Combined former Lanes 1 and 2; heavy vehicles may briefly pass slower traffic from Lane 1 into Lane 2.",
    },
    {
        "number": 2,
        "position": "",
        "designation": "Fast / Cruiser Lane",
        "vehicle_types": "Standard passenger cars, SUVs, and light motor vehicles",
        "prototype_use": "Steady cruising; passenger vehicles may overtake in Lane 3 and return to Lane 2.",
    },
    {
        "number": 3,
        "position": "Rightmost",
        "designation": "Overtaking / Express Lane",
        "vehicle_types": "Vehicles overtaking slower traffic; emergency vehicles as applicable",
        "prototype_use": "Overtaking only in this model; passenger vehicles return to Lane 2 after passing.",
    },
)

_LANES_BY_NUMBER = {lane["number"]: lane for lane in LANE_DEFINITIONS}
_HEAVY_TYPES = {"truck", "trailer", "bus", "heavy vehicle", "heavy commercial vehicle"}
_MID_SPEED_TYPES = {"delivery van", "van", "mini-bus", "minibus", "slow car"}
_EMERGENCY_TYPES = {"emergency", "emergency vehicle", "ambulance", "police", "fire engine"}


def is_heavy_vehicle(vehicle_type):
    return str(vehicle_type).strip().lower() in _HEAVY_TYPES


def is_emergency_vehicle(vehicle_type):
    return str(vehicle_type).strip().lower() in _EMERGENCY_TYPES


def get_lane_definition(lane_number):
    try:
        return _LANES_BY_NUMBER.get(int(lane_number))
    except (TypeError, ValueError):
        return None


def get_lane_use_status(vehicle_type, lane_number):
    definition = get_lane_definition(lane_number)
    if definition is None:
        return "Unknown lane"

    vehicle_class = str(vehicle_type).strip().lower()
    lane = definition["number"]

    if lane == 3:
        if vehicle_class in _EMERGENCY_TYPES:
            return "Emergency vehicle / context applies"
        return "Overtaking only in prototype model"
    if lane == 1:
        return "Combined heavy/cargo lane"
    if lane == 2:
        if vehicle_class in _HEAVY_TYPES:
            return "Brief passing only; return to Lane 1"
        if vehicle_class in _MID_SPEED_TYPES:
            return "Cruising lane; speed context may apply"
        return "Fast/cruiser lane"
    return "Lane-use context required"
