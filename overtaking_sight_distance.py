ROAD_CLASSES = (
    {
        "slug": "expressways",
        "name": "Expressways",
        "ruling_speed_kmh": 120,
        "minimum_speed_kmh": 100,
    },
    {
        "slug": "national-state-highways",
        "name": "National & State Highways",
        "ruling_speed_kmh": 100,
        "minimum_speed_kmh": 80,
    },
    {
        "slug": "major-district-roads",
        "name": "Major District Roads",
        "ruling_speed_kmh": 80,
        "minimum_speed_kmh": 65,
    },
    {
        "slug": "other-district-roads",
        "name": "Other District Roads",
        "ruling_speed_kmh": 65,
        "minimum_speed_kmh": 50,
    },
    {
        "slug": "village-roads",
        "name": "Village Roads",
        "ruling_speed_kmh": 50,
        "minimum_speed_kmh": 40,
    },
)

OSD_ROWS = (
    {
        "speed_kmh": 40,
        "overtaking_time_s": 9.0,
        "opposing_time_s": 6.0,
        "total_time_s": 15,
        "osd_m": 165,
    },
    {
        "speed_kmh": 50,
        "overtaking_time_s": 10.0,
        "opposing_time_s": 7.0,
        "total_time_s": 17,
        "osd_m": 235,
    },
    {
        "speed_kmh": 60,
        "overtaking_time_s": 10.8,
        "opposing_time_s": 7.2,
        "total_time_s": 18,
        "osd_m": 300,
    },
    {
        "speed_kmh": 65,
        "overtaking_time_s": 11.5,
        "opposing_time_s": 7.5,
        "total_time_s": 19,
        "osd_m": 340,
    },
    {
        "speed_kmh": 80,
        "overtaking_time_s": 12.5,
        "opposing_time_s": 8.5,
        "total_time_s": 21,
        "osd_m": 470,
    },
    {
        "speed_kmh": 100,
        "overtaking_time_s": 14.0,
        "opposing_time_s": 9.0,
        "total_time_s": 23,
        "osd_m": 640,
    },
)

OSD_BY_SPEED = {row["speed_kmh"]: row for row in OSD_ROWS}


def get_osd_row(speed_kmh):
    return OSD_BY_SPEED.get(speed_kmh)
