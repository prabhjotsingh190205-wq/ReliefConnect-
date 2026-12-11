import sqlite3
import math
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).resolve().parent / "reliefconnect.db"


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _columns(conn, table_name):
    rows = conn.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()
    return {row["name"] for row in rows}


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

def initialize_database():
    conn = get_connection()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT,
                location TEXT,
                severity TEXT,
                people INTEGER DEFAULT 0,
                status TEXT DEFAULT 'Open',
                description TEXT,
                created_at TEXT,
                latitude REAL,
                longitude REAL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS resources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item TEXT NOT NULL,
                quantity INTEGER DEFAULT 0,
                location TEXT,
                latitude REAL,
                longitude REAL
            )
        """)

        # Add coordinate columns to older databases if necessary.
        incident_columns = _columns(conn, "incidents")
        for column in ("latitude", "longitude"):
            if column not in incident_columns:
                conn.execute(
                    f"ALTER TABLE incidents ADD COLUMN {column} REAL"
                )

        resource_columns = _columns(conn, "resources")
        for column in ("latitude", "longitude"):
            if column not in resource_columns:
                conn.execute(
                    f"ALTER TABLE resources ADD COLUMN {column} REAL"
                )

        # Add demo incidents only if the incidents table is empty.
        incident_count = conn.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

        if incident_count == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            demo_incidents = [
                (
                    "Flooding near residential homes",
                    "Flood",
                    "East Delhi",
                    "Critical",
                    120,
                    "Demo incident: flooding reported in a residential area.",
                    "Open",
                    now,
                    28.6692,
                    77.2490,
                ),
                (
                    "Medical supplies needed",
                    "Medical",
                    "Central Delhi",
                    "High",
                    45,
                    "Demo incident: medical supplies are requested.",
                    "In Progress",
                    now,
                    28.6675,
                    77.2273,
                ),
                (
                    "Food and drinking water",
                    "Food & Water",
                    "North Delhi",
                    "Medium",
                    80,
                    "Demo incident: food and drinking water are needed.",
                    "Open",
                    now,
                    28.6769,
                    77.2250,
                ),
            ]

            conn.executemany("""
                INSERT INTO incidents (
                    title, category, location, severity, people,
                    description, status, created_at, latitude, longitude
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, demo_incidents)

        # Add demo resources only if the resources table is empty.
        resource_count = conn.execute(
            "SELECT COUNT(*) FROM resources"
        ).fetchone()[0]

        if resource_count == 0:
            demo_resources = [
                ("Drinking Water", 500, "Central Relief Hub", 28.6500, 77.2300),
                ("Food Packets", 250, "North Delhi", 28.6800, 77.2200),
                ("First Aid Kits", 100, "Central Delhi", 28.6350, 77.2200),
            ]

            conn.executemany("""
                INSERT INTO resources (
                    item, quantity, location, latitude, longitude
                )
                VALUES (?, ?, ?, ?, ?)
            """, demo_resources)

        # Fill missing coordinates for known demo records.
        demo_incident_coordinates = {
            "Flooding near residential homes": (28.6692, 77.2490),
            "Medical supplies needed": (28.6675, 77.2273),
            "Food and drinking water": (28.6769, 77.2250),
        }

        for title, coordinates in demo_incident_coordinates.items():
            conn.execute("""
                UPDATE incidents
                SET latitude = ?, longitude = ?
                WHERE title = ?
                  AND (latitude IS NULL OR longitude IS NULL)
            """, (coordinates[0], coordinates[1], title))

        demo_resource_coordinates = {
            "Central Relief Hub": (28.6500, 77.2300),
            "North Delhi": (28.6800, 77.2200),
            "Central Delhi": (28.6350, 77.2200),
        }

        for location, coordinates in demo_resource_coordinates.items():
            conn.execute("""
                UPDATE resources
                SET latitude = ?, longitude = ?
                WHERE location = ?
                  AND (latitude IS NULL OR longitude IS NULL)
            """, (coordinates[0], coordinates[1], location))

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==================================================
# INCIDENT MANAGEMENT
# ==================================================

def get_incidents():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM incidents ORDER BY id DESC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def add_incident(
    title,
    category,
    location,
    severity,
    people,
    description,
    latitude=None,
    longitude=None,
):
    people = max(0, int(people))

    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO incidents (
                title, category, location, severity, people,
                status, description, created_at, latitude, longitude
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            category,
            location,
            severity,
            people,
            "Open",
            description,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            latitude,
            longitude,
        ))
        conn.commit()
    finally:
        conn.close()


def update_incident_status(incident_id, status):
    allowed_statuses = {
        "Open",
        "In Progress",
        "Resolved",
        "Closed",
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid incident status.")

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE incidents SET status = ? WHERE id = ?",
            (status, int(incident_id)),
        )
        conn.commit()
    finally:
        conn.close()


# ==================================================
# EMERGENCY PRIORITIZATION
# ==================================================

def calculate_priority(incident):
    """
    Explainable rule-based priority score.
    This is not a trained machine-learning model.
    """
    severity = str(
        incident.get("severity") or "Medium"
    ).strip().lower()

    severity_scores = {
        "critical": 60,
        "high": 45,
        "medium": 25,
        "low": 10,
    }

    score = severity_scores.get(severity, 25)
    reasons = [f"Reported severity: {severity.title()}"]

    try:
        people = max(0, int(incident.get("people") or 0))
    except (ValueError, TypeError):
        people = 0

    if people >= 100:
        score += 20
        reasons.append("100 or more people affected")
    elif people >= 50:
        score += 15
        reasons.append("50 or more people affected")
    elif people >= 10:
        score += 10
        reasons.append("10 or more people affected")
    elif people > 0:
        score += 5
        reasons.append("People reported affected")

    category = str(
        incident.get("category") or ""
    ).strip().lower()

    high_risk_categories = {
        "fire",
        "flood",
        "medical",
        "earthquake",
        "building collapse",
        "rescue",
        "landslide",
        "chemical spill",
    }

    if category in high_risk_categories:
        score += 10
        reasons.append(
            f"Potentially high-risk incident: {category}"
        )

    score = min(score, 100)

    if score >= 80:
        priority = "Critical"
    elif score >= 60:
        priority = "High"
    elif score >= 35:
        priority = "Medium"
    else:
        priority = "Low"

    return {
        "priority_score": score,
        "ai_priority": priority,
        "priority_reasons": reasons,
    }


def get_prioritized_incidents():
    incidents = get_incidents()

    for incident in incidents:
        incident.update(calculate_priority(incident))

    priority_order = {
        "Critical": 0,
        "High": 1,
        "Medium": 2,
        "Low": 3,
    }

    incidents.sort(key=lambda item: (
        item.get("status") in ("Resolved", "Closed"),
        priority_order[item["ai_priority"]],
        -item["priority_score"],
    ))

    return incidents


# ==================================================
# DISTANCE CALCULATION
# ==================================================

def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate straight-line distance between two coordinates in km."""
    try:
        lat1, lon1, lat2, lon2 = map(
            float, (lat1, lon1, lat2, lon2)
        )
    except (ValueError, TypeError):
        return None

    values = (lat1, lon1, lat2, lon2)

    if not all(math.isfinite(value) for value in values):
        return None

    if not (
        -90 <= lat1 <= 90
        and -90 <= lat2 <= 90
        and -180 <= lon1 <= 180
        and -180 <= lon2 <= 180
    ):
        return None

    radius_km = 6371.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(delta_lambda / 2) ** 2
    )

    a = max(0.0, min(1.0, a))

    return radius_km * 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a),
    )


# ==================================================
# SMART EMERGENCY ROUTING
# ==================================================

def get_nearest_resources(incident_id, item_filter=None):
    """
    Rank stocked resources by straight-line distance.
    Only resources with valid coordinates are returned.
    """
    conn = get_connection()

    try:
        incident_row = conn.execute(
            "SELECT * FROM incidents WHERE id = ?",
            (int(incident_id),),
        ).fetchone()

        if incident_row is None:
            return []

        incident = dict(incident_row)

        if (
            incident.get("latitude") is None
            or incident.get("longitude") is None
        ):
            return []

        query = """
            SELECT * FROM resources
            WHERE quantity > 0
              AND latitude IS NOT NULL
              AND longitude IS NOT NULL
        """

        params = []

        if item_filter:
            query += " AND LOWER(item) LIKE LOWER(?)"
            params.append(f"%{item_filter}%")

        resource_rows = conn.execute(
            query, params
        ).fetchall()

        recommendations = []

        for row in resource_rows:
            resource = dict(row)

            distance = haversine_distance(
                incident["latitude"],
                incident["longitude"],
                resource["latitude"],
                resource["longitude"],
            )

            if distance is None:
                continue

            resource["distance_km"] = round(distance, 2)
            resource["incident_id"] = int(incident_id)
            recommendations.append(resource)

        recommendations.sort(
            key=lambda item: item["distance_km"]
        )

        return recommendations

    finally:
        conn.close()


# ==================================================
# RESOURCE MANAGEMENT
# ==================================================

def get_resources():
    conn = get_connection()

    try:
        rows = conn.execute(
            "SELECT * FROM resources ORDER BY id DESC"
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def add_resource(
    item,
    quantity,
    location,
    latitude=None,
    longitude=None,
):
    quantity = int(quantity)

    if quantity < 0:
        raise ValueError("Quantity cannot be negative.")

    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO resources (
                item, quantity, location, latitude, longitude
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            item,
            quantity,
            location,
            latitude,
            longitude,
        ))

        conn.commit()

    finally:
        conn.close()


def update_resource_quantity(resource_id, quantity):
    """Manually update stock; allocation suggestions do not call this."""
    quantity = int(quantity)

    if quantity < 0:
        raise ValueError("Quantity cannot be negative.")

    conn = get_connection()

    try:
        conn.execute(
            "UPDATE resources SET quantity = ? WHERE id = ?",
            (quantity, int(resource_id)),
        )
        conn.commit()

    finally:
        conn.close()


# ==================================================
# AUTOMATIC RESOURCE ALLOCATION
# ==================================================

def _supply_group(item_name):
    """
    Return supply category, illustrative demand rate, and explanation.
    Demand rates are demonstration assumptions, not official standards.
    """
    name = str(item_name or "").strip().lower()

    if any(word in name for word in ("water", "drinking")):
        return (
            "water",
            2.0,
            "Illustrative estimate: 2 water units per affected person",
        )

    if any(word in name for word in ("food", "meal", "ration", "packet")):
        return (
            "food",
            1.0,
            "Illustrative estimate: 1 food packet per affected person",
        )

    if any(word in name for word in (
        "first aid", "medical", "medicine", "bandage"
    )):
        return (
            "medical",
            1 / 25,
            "Illustrative estimate: 1 medical/first-aid unit per 25 people",
        )

    if any(word in name for word in (
        "blanket", "tent", "shelter", "sleeping"
    )):
        return (
            "shelter",
            0.5,
            "Illustrative estimate: 1 shelter/blanket unit per 2 people",
        )

    return (
        "other",
        0.1,
        "Illustrative estimate: 1 unit per 10 people; verify actual need",
    )


def get_allocation_suggestions(incident_id):
    """
    Build a reviewable allocation plan.

    This function DOES NOT reserve, deduct, or dispatch inventory.
    It estimates demand by supply group and recommends available stock.
    """

    conn = get_connection()

    try:
        incident_row = conn.execute(
            "SELECT * FROM incidents WHERE id = ?",
            (int(incident_id),),
        ).fetchone()

        if incident_row is None:
            return []

        incident = dict(incident_row)

        people = max(
            0,
            int(incident.get("people") or 0),
        )

        severity = str(
            incident.get("severity") or "Medium"
        ).strip().lower()

        resource_rows = conn.execute("""
            SELECT * FROM resources
            WHERE quantity > 0
            ORDER BY id
        """).fetchall()

        resources = [dict(row) for row in resource_rows]

    finally:
        conn.close()

    # Prepare inventory and calculate distances when possible.
    stocked_resources = []

    for resource in resources:
        try:
            quantity = max(
                0,
                int(resource.get("quantity") or 0),
            )
        except (TypeError, ValueError):
            quantity = 0

        if quantity <= 0:
            continue

        distance = None

        if (
            incident.get("latitude") is not None
            and incident.get("longitude") is not None
            and resource.get("latitude") is not None
            and resource.get("longitude") is not None
        ):
            distance = haversine_distance(
                incident["latitude"],
                incident["longitude"],
                resource["latitude"],
                resource["longitude"],
            )

        resource["quantity"] = quantity
        resource["distance_km"] = (
            round(distance, 2)
            if distance is not None
            else None
        )

        stocked_resources.append(resource)

    # Group resources by type.
    groups = {}

    for resource in stocked_resources:
        group_name, rate, reason = _supply_group(
            resource.get("item")
        )

        if group_name not in groups:
            groups[group_name] = {
                "rate": rate,
                "reason": reason,
                "resources": [],
            }

        groups[group_name]["resources"].append(resource)

    suggestions = []

    for group_name, group_data in groups.items():
        rate = group_data["rate"]

        demand = (
            math.ceil(people * rate)
            if people > 0
            else 0
        )

        group_resources = group_data["resources"]

        # Prefer nearby resources when distance is available.
        group_resources.sort(key=lambda item: (
            item["distance_km"] is None,
            item["distance_km"]
            if item["distance_km"] is not None
            else float("inf"),
            -item["quantity"],
        ))

        remaining_demand = demand
        group_suggestions = []

        for resource in group_resources:
            suggested_quantity = min(
                resource["quantity"],
                remaining_demand,
            )

            remaining_demand -= suggested_quantity

            reason = group_data["reason"]

            if severity in ("critical", "high"):
                reason += (
                    f"; {severity.title()} severity requires urgent review"
                )

            group_suggestions.append({
                "resource_id": resource.get("id"),
                "item": resource.get("item") or "Unknown resource",
                "quantity": resource["quantity"],
                "suggested_quantity": int(suggested_quantity),
                "location": (
                    resource.get("location")
                    or "Location not provided"
                ),
                "distance_km": resource.get("distance_km"),
                "unmet_demand": 0,
                "reason": reason,
                "supply_group": group_name,
                "incident_category": incident.get("category"),
            })

        # Attach any unmet demand to the first row of this supply group.
        if remaining_demand > 0 and group_suggestions:
            group_suggestions[0]["unmet_demand"] = int(
                remaining_demand
            )

        suggestions.extend(group_suggestions)

    return suggestions
