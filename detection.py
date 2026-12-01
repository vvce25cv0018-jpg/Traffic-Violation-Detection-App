MONITORING_POINTS = [
    {"id": "MP-01", "label": "Entry gantry", "state": "complete"},
    {"id": "MP-02", "label": "Section A", "state": "complete"},
    {"id": "MP-03", "label": "Section B", "state": "active"},
    {"id": "MP-04", "label": "Section C", "state": "complete"},
    {"id": "MP-05", "label": "Section D", "state": "queued"},
]

SIMULATION_INTERVAL_SECONDS = 8

VEHICLES = {
    "MP-01": [
        {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:41:52"},
        {"registration": "KA-XX-1002", "type": "Truck", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:04"},
    ],
    "MP-02": [
        {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:09"},
        {"registration": "KA-XX-1003", "type": "Heavy Vehicle", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:12"},
    ],
    "MP-03": [
        {"registration": "KA-XX-1234", "type": "Truck", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:18"},
        {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:23"},
        {"registration": "KA-XX-1004", "type": "Car", "lane": 2, "previous_lane": 2, "movement": "Identification pending", "identified": False, "occluded": True, "time": "11:42:27"},
        {"registration": "MH-12-7621", "type": "Car", "lane": 4, "previous_lane": 3, "movement": "Lane 3 to Lane 4", "identified": True, "occluded": False, "time": "11:42:31"},
        {"registration": "DL-04-9187", "type": "SUV", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:35"},
        {"registration": "GJ-18-3056", "type": "Truck", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:39"},
    ],
    "MP-04": [
        {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:41"},
        {"registration": "KA-XX-5678", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:41"},
    ],
    "MP-05": [
        {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:42:56"},
    ],
}

LIVE_VARIANTS = {
    "MP-03": [
        VEHICLES["MP-03"],
        [
            {"registration": "KA-XX-1002", "type": "Truck", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:01"},
            {"registration": "KA-XX-1001", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:04"},
            {"registration": "KA-XX-1003", "type": "Heavy Vehicle", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:08"},
            {"registration": "MH-12-7621", "type": "Car", "lane": 4, "previous_lane": 3, "movement": "Lane 3 to Lane 4", "identified": True, "occluded": False, "time": "11:43:11"},
            {"registration": "DL-04-9187", "type": "SUV", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:14"},
        ],
        [
            {"registration": "KA-XX-5678", "type": "Car", "lane": 2, "previous_lane": 2, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:16"},
            {"registration": "KA-XX-1004", "type": "Car", "lane": 2, "previous_lane": 2, "movement": "Identification pending", "identified": False, "occluded": True, "time": "11:43:19"},
            {"registration": "GJ-18-3056", "type": "Truck", "lane": 1, "previous_lane": 1, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:22"},
            {"registration": "RJ-14-6620", "type": "Car", "lane": 3, "previous_lane": 3, "movement": "Maintained lane", "identified": True, "occluded": False, "time": "11:43:25"},
        ],
    ]
}


def get_monitoring_points():
    return MONITORING_POINTS


def get_vehicles_for_point(point_id):
    variants = LIVE_VARIANTS.get(point_id)
    if variants:
        import time
        return variants[int(time.time() // SIMULATION_INTERVAL_SECONDS) % len(variants)]
    return VEHICLES.get(point_id, VEHICLES["MP-03"])
