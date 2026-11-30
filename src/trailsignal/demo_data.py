from __future__ import annotations

from datetime import datetime, timezone
import math

from .models import RouteExport, RoutePoint, SCHEMA_VERSION


def synthetic_route_export(num_points: int = 140) -> RouteExport:
    lat0 = 45.4113
    lon0 = -122.8243
    points: list[RoutePoint] = []
    beacon_lat = lat0 + 0.0050 + 0.0012 * math.sin(3.0)
    beacon_lon = lon0 + 0.0060 + 0.0010 * math.cos(2.0)
    for i in range(num_points):
        x = i / max(num_points - 1, 1)
        lat = lat0 + 0.010 * x + 0.0012 * math.sin(6.0 * x)
        lon = lon0 + 0.012 * x + 0.0010 * math.cos(4.0 * x)
        speed = 8.0 + 4.0 * math.sin(2.0 * math.pi * x)
        # Synthetic RF: a dead zone mid-route and one virtual beacon at the route midpoint.
        in_dead_zone = 0.55 <= x <= 0.65
        dlat_m = (lat - beacon_lat) * 111_320.0
        dlon_m = (lon - beacon_lon) * 111_320.0 * math.cos(math.radians(lat0))
        dist_m = max(1.0, math.hypot(dlat_m, dlon_m))
        rssi = 0.0 - 25.2 - 22.0 * math.log10(dist_m)
        points.append(
            RoutePoint(
                index=i,
                latitude=lat,
                longitude=lon,
                speed_mps=speed,
                timestamp_s=float(i),
                source_timestamp=None,
                gps_accuracy_m=6.0 + 4.0 * abs(math.sin(5.0 * x)),
                is_connected=True,
                network_type="cellular",
                cellular_generation="3g" if in_dead_zone else "5g",
                link_latency_ms=1400.0 if in_dead_zone else 90.0 + 40.0 * abs(math.sin(9.0 * x)),
                link_score=0.2 if in_dead_zone else 0.85,
                beacon_id="wp_1",
                beacon_kind="planned-physical",
                beacon_distance_m=dist_m,
                beacon_rssi_dbm=rssi,
                beacon_rssi_source="modeled",
                cellular_rssi_dbm=-112.0 if in_dead_zone else -80.0 - 6.0 * abs(math.sin(5.0 * x)),
                snr_db=2.0 if in_dead_zone else 18.0,
                rf_source="simulated",
            )
        )
    checkpoint_idx = [min(num_points - 1, round((k + 1) * (num_points - 1) / 10)) for k in range(10)]
    checkpoints = [
        {
            "seq": k + 1,
            "kind": "auto",
            "label": "Finish" if k == 9 else f"CP {k + 1}",
            "sampleIndex": i,
            "latitude": points[i].latitude,
            "longitude": points[i].longitude,
        }
        for k, i in enumerate(checkpoint_idx)
    ]
    return RouteExport(
        schema_version=SCHEMA_VERSION,
        checkpoints=checkpoints,
        beacons=[
            {"id": "wp_1", "latitude": beacon_lat, "longitude": beacon_lon, "kind": "planned-physical"}
        ],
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

