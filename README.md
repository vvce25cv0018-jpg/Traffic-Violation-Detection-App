# AI-Based National Highway Lane-Discipline Monitoring System

An academic Flask and SQLite prototype for demonstrating overhead gantry camera monitoring, simulated vehicle detection, HSRP/ANPR identification, lane movement tracking, configurable lane-use evaluation, evidence records, and a proposed toll-point lookup.

## Features

- Overhead gantry visualization with three lanes and monitoring zones.
- One elevated wide-view camera is shown at each gantry, covering all monitored lanes.
- Simulated monitoring points MP-01 through MP-04.
- Simulated vehicle detection, vehicle type classification, lane state, and movement history.
- Smooth, illustrative vehicle movement within the displayed lane on the dashboard and live monitoring view, with reduced-motion support.
- Dashboard and monitoring lane positions are clearly labeled as simulated demo data, not live tracking or official lane assignments.
- Consistent three-lane prototype model across monitoring, lane labels, demo observations, and movement evaluation; the model is explicitly unverified and not official guidance.
- HSRP/ANPR-style registration lookup.
- Three-lane movement evaluation for cruising, heavy-vehicle passing, and the overtaking lane; ambiguous movements remain under review.
- Evidence-linked violation records stored in SQLite.
- Explicit handling for temporary vehicle or plate occlusion: no violation is generated when identity is unreliable.
- Authorized toll-point demonstration with proposed/simulated settlement status.
- Positive lane-discipline record display.
- Simulated positive reward tiers based only on reliable, compliant observations: +10 at 3 points, +25 at 5 points, and +50 at 10 points.
- Plain-terrain rural highway design-speed and overtaking sight distance (OSD) reference lookup.

## Installation

PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

```powershell
python app.py
```

Open http://127.0.0.1:5000 in a browser.

## Structure

- `app.py`: Flask routes and application entry point.
- `database.py`: SQLite schema, seed data, and queries.
- `detection.py`: simulated monitoring points and vehicles.
- `anpr.py`: simulated HSRP/ANPR directory.
- `lane_detection.py`: lane movement and section-rule evaluation.
- `lane_rules.py`: shared three-lane prototype designations and vehicle-class labels.
- `overtaking_sight_distance.py`: plain-terrain road-class speeds and the supplied OSD lookup table.
- `violation.py`: evidence-linked violation persistence.
- `templates/`: dashboard, monitoring, violations, evidence, toll point, and vehicle record pages.
- `static/`: CSS, JavaScript, and demonstration evidence frames.
- `database/violations.db`: created automatically on first run.

## Demonstration workflow

Select a monitoring point from the dashboard to view detected vehicles. The system presents registration, type, current lane designation, previous lane, movement, and identification state using the three-lane prototype model. Former Lanes 1 and 2 are combined as Lane 1; former Lane 3 becomes the cruising Lane 2; and former Lane 4 becomes the overtaking Lane 3. Passenger vehicles use Lane 2 → Lane 3 → Lane 2 to overtake; heavy vehicles may briefly pass from Lane 1 into Lane 2 and return. A lane change is evaluated against these illustrative lane roles and vehicle category; ambiguous movements remain under review. These demo observations and outcomes are not official lane assignments or determinations. The seeded Truck record `KA-XX-1234` demonstrates evidence and toll-point lookup. Search `KA-XX-1001` on Vehicle Records to see a five-point consistent lane history and the `+25` Prototype Reward tier.

On startup, the SQLite migration converts previously saved lane numbers, trajectories, descriptions, and OSD lane evidence to this three-lane mapping. Cleared statuses and payment receipts are retained; active timed-overtaking sessions are reset.

The seeded OSD example is `KA-09-4321`: 40 km/h observed for 15 seconds in Lane 3, beyond the 9-second manoeuvre limit and with an estimated 166.7 m travelled against the 165 m reference.

Positive rewards are academic demonstration values only. They are based only on reliable observations with no applicable lane-use violation; occluded observations are excluded and do not count as positive or negative events. This is not a government reward scheme.

## Toll-point demonstration

Open **Authorized Toll Point**, enter `KA-XX-1234`, and select **Check record**. The result is a pending record with linked evidence and a proposed/simulated penalty label.

## Lane-use guide

The navigation's **Lane-use guide** presents the merged three-lane prototype chart: combined heavy/cargo traffic in Lane 1, cruising in Lane 2, and overtaking in Lane 3. It also summarizes the supplied plain-terrain overtaking sight distance (OSD) reference. Lane designations are used consistently in the simulator's labels and illustrative movement evaluation. The model is unverified, not official government guidance, and cannot establish real-world compliance; ambiguous movements remain under review. Actual lane use must be determined from applicable current rules and road signage.

## Plain-terrain OSD reference

The **Overtaking sight distance** page provides a road-class selector and the supplied ruling/minimum rural highway design speeds, alongside the two-lane highway safe OSD lookup: 40 km/h = 165 m, 50 = 235 m, 60 = 300 m, 65 = 340 m, 80 = 470 m, and 100 = 640 m. The reference does not provide an OSD value for 120 km/h, so the page reports it as unavailable instead of extrapolating. These are lookup values, not calculated site-specific design approvals; use applicable current standards and site assessments for real road design.

Timed overtaking checks in `/api/evaluate` use the observation's measured `speed_kmh` and the table's **overtaking manoeuvre** time only (opposing-vehicle time is excluded). The timer starts when a reliably identified vehicle enters its configured overtaking lane and ends when it returns to its original lane; only a measured, table-supported speed followed by a recorded time-limit exceedance can be labeled an OSD violation. A missing or unlisted speed, including 120 km/h, is held for review rather than interpolated. Legacy seeded lane-stay examples without speed/time evidence are review-only and do not generate a fine. The API's observed vehicle registration and camera identify the timed manoeuvre across observations.

OSD violation evidence stores the road type (from `road_type`, defaulting to the user-provided eight-lane divided-highway context), entry speed, monitored lane, start and exceedance timestamps, elapsed versus permitted time, estimated OSD travelled (`entry speed × elapsed time`, assuming constant speed), and the permitted safe OSD distance looked up from the existing table for that speed. Provide the vehicle being overtaken with `overtaken_vehicle_registration`, `overtaken_vehicle_type`, and `overtaken_vehicle_lane` (or an `overtaken_vehicle` object with those values under `registration`, `type`, and `lane`) in the entry observation. The Violations list labels these records **OSD VIOLATION**, and the Evidence Archive compares estimated OSD travelled with permitted safe OSD; it displays the target vehicle when supplied, otherwise it says “Not recorded.” This evidence is observation-derived and is not a captured camera frame or direct distance measurement.

## Academic prototype disclaimer

**ACADEMIC PROTOTYPE**

This software is a conceptual academic prototype and is not an official government enforcement system. It is not connected to Indian government toll systems and cannot legally issue penalties. Actual deployment would require approval, legal authorization, technical validation, data protection measures, integration with authorized highway/toll infrastructure, and compliance with applicable traffic rules and standards.
