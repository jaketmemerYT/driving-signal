from __future__ import annotations

from datetime import datetime, timezone
import math

from .models import RouteExport, RoutePoint, SCHEMA_VERSION


def synthetic_route_export(num_points: int = 140) -> RouteExport:
    lat0 = 45.4113
    lon0 = -122.8243
    points: list[RoutePoint] = []
    for i in range(num_points):
        x = i / max(num_points - 1, 1)
        lat = lat0 + 0.010 * x + 0.0012 * math.sin(6.0 * x)
        lon = lon0 + 0.012 * x + 0.0010 * math.cos(4.0 * x)
        speed = 8.0 + 4.0 * math.sin(2.0 * math.pi * x)
        points.append(
            RoutePoint(
                index=i,
                latitude=lat,
                longitude=lon,
                speed_mps=speed,
                timestamp_s=float(i),
                source_timestamp=None,
            )
        )
    return RouteExport(
        schema_version=SCHEMA_VERSION,
        exported_at=datetime.now(timezone.utc).isoformat(),
        source={"kind": "synthetic-demo"},
        run={
            "id": "synthetic-run-001",
            "trail_id": "synthetic-trail-001",
            "vehicle_id": "synthetic-vehicle",
            "group_id": "synthetic-group",
            "user_id": "synthetic-user",
            "duration_s": float(num_points - 1),
        },
        trail={
            "id": "synthetic-trail-001",
            "name": "Synthetic Ridge Loop",
            "difficulty": "intermediate",
            "start_coords": {"latitude": points[0].latitude, "longitude": points[0].longitude},
            "end_coords": {"latitude": points[-1].latitude, "longitude": points[-1].longitude},
        },
        points=points,
        timing_mode="synthetic",
        assumptions=["Synthetic demo route generated for repeatable clean-install validation."],
    )

