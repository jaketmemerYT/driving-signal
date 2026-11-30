from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from ..models import RouteExport, RoutePoint, SCHEMA_VERSION, rf_kwargs_from_dict


@dataclass(slots=True)
class ApiExportOptions:
    api_base: str
    route_id: str | None = None
    trail_id: str | None = None
    timing_mode: str = "prefer_observed"


def _fetch_json(url: str) -> dict | list:
    with urlopen(url) as response:
        return json.loads(response.read().decode("utf-8"))


def _normalize_base(api_base: str) -> str:
    return api_base.rstrip("/")


def _extract_route_timestamp(point: dict) -> float | None:
    for key in ("timestamp", "time", "recordedAt", "recorded_at"):
        if key in point and point[key] is not None:
            try:
                return float(point[key])
            except (TypeError, ValueError):
                return None
    return None


_RF_CAMEL_TO_SNAKE = {
    "isConnected": "is_connected",
    "networkType": "network_type",
    "cellularGeneration": "cellular_generation",
    "linkLatencyMs": "link_latency_ms",
    "linkScore": "link_score",
    "altitudeAccuracyM": "altitude_accuracy_m",
    "headingDeg": "heading_deg",
    "mockedLocation": "mocked_location",
    "beaconId": "beacon_id",
    "beaconKind": "beacon_kind",
    "beaconDistanceM": "beacon_distance_m",
    "beaconBearingDeg": "beacon_bearing_deg",
    "beaconRssiDbm": "beacon_rssi_dbm",
    "beaconRssiSource": "beacon_rssi_source",
    "cellularRssiDbm": "cellular_rssi_dbm",
    "snrDb": "snr_db",
    "source": "rf_source",
}


def _overlay_rf_table(points: list[RoutePoint], samples: list[dict]) -> int:
    """Applies rows of the API `routeRfSamples` table (effective view: measured beats simulated) onto points.

    The table is authoritative over the per-fix `rf` block embedded in coords. Alignment is by GPS sample index.
    """
    applied = 0
    for row in samples:
        idx = row.get("sampleIndex")
        if not isinstance(idx, int) or idx < 0 or idx >= len(points):
            continue
        kwargs = rf_kwargs_from_dict(
            {snake: row[camel] for camel, snake in _RF_CAMEL_TO_SNAKE.items() if row.get(camel) is not None}
        )
        point = points[idx]
        for attr, value in kwargs.items():
            setattr(point, attr, value)
        if row.get("gpsAccuracyM") is not None and point.gps_accuracy_m is None:
            point.gps_accuracy_m = float(row["gpsAccuracyM"])
        if row.get("beaconRssiDbm") is not None:
            point.beacon_rssi_source = "measured" if row.get("source") == "measured" else "modeled"
        applied += 1
    return applied


def _fetch_optional(url: str) -> dict | list | None:
    try:
        return _fetch_json(url)
    except Exception:  # older API without the endpoint, or transient failure: RF table is optional
        return None


def _rf_from_coord(c: dict) -> dict:
    """Reads the app's camelCase per-fix `rf` block into RoutePoint keyword arguments."""
    rf = c.get("rf")
    if not isinstance(rf, dict):
        return {}
    return rf_kwargs_from_dict({snake: rf[camel] for camel, snake in _RF_CAMEL_TO_SNAKE.items() if camel in rf})


def _beacons_from_signal_analysis(base: str, route_id: object) -> list[dict]:
    if route_id is None:
        return []
    try:
        analysis = _fetch_json(f"{base}/api/routes/{route_id}/signal-analysis")
    except Exception:  # not analyzed yet (404) or transient failure: beacons are optional context
        return []
    if not isinstance(analysis, dict):
        return []
    per_wp = (analysis.get("waypointSummary") or {}).get("perWaypoint") or []
    return [
        {
            "id": str(wp["id"]),
            "latitude": wp.get("latitude"),
            "longitude": wp.get("longitude"),
            "kind": wp.get("beaconKind") or "virtual",
        }
        for wp in per_wp
        if isinstance(wp, dict) and wp.get("id") is not None
    ]


def _build_points(coords: list[dict], duration_s: float | None, timing_mode: str) -> tuple[list[RoutePoint], str, list[str]]:
    assumptions: list[str] = []
    observed_count = sum(1 for c in coords if _extract_route_timestamp(c) is not None)
    use_observed = timing_mode == "prefer_observed" and observed_count == len(coords) and observed_count > 1

    points: list[RoutePoint] = []
    if use_observed:
        base = _extract_route_timestamp(coords[0]) or 0.0
        for i, c in enumerate(coords):
            ts = _extract_route_timestamp(c)
            points.append(
                RoutePoint(
                    index=i,
                    latitude=float(c["latitude"]),
                    longitude=float(c["longitude"]),
                    speed_mps=None if c.get("speed") is None else float(c["speed"]),
                    timestamp_s=(None if ts is None else float(ts) - base),
                    gps_accuracy_m=None if c.get("accuracy") is None else float(c["accuracy"]),
                    signal_score=None if c.get("signalScore") is None else float(c["signalScore"]),
                    source_timestamp=str(c.get("timestamp") or c.get("time") or c.get("recordedAt") or c.get("recorded_at")),
                    **_rf_from_coord(c),
                )
            )
        return points, "observed", assumptions

    if duration_s is None:
        assumptions.append("Run duration was unavailable; timestamps estimated at 1 second spacing.")
        step = 1.0
    elif len(coords) <= 1:
        step = 0.0
    else:
        step = float(duration_s) / float(len(coords) - 1)
        assumptions.append(
            f"Point timestamps estimated from run duration ({duration_s:.2f}s) with uniform spacing."
        )

    for i, c in enumerate(coords):
        points.append(
            RoutePoint(
                index=i,
                latitude=float(c["latitude"]),
                longitude=float(c["longitude"]),
                speed_mps=None if c.get("speed") is None else float(c["speed"]),
                timestamp_s=i * step,
                gps_accuracy_m=None if c.get("accuracy") is None else float(c["accuracy"]),
                signal_score=None if c.get("signalScore") is None else float(c["signalScore"]),
                source_timestamp=None,
                **_rf_from_coord(c),
            )
        )
    return points, "estimated", assumptions


def export_route_from_api(options: ApiExportOptions) -> RouteExport:
    base = _normalize_base(options.api_base)

    routes_url = f"{base}/api/routes"
    if options.trail_id:
        routes_url = f"{routes_url}?{urlencode({'trailId': options.trail_id})}"
    routes_raw = _fetch_json(routes_url)
    if not isinstance(routes_raw, list) or not routes_raw:
        raise ValueError("No routes were returned from the API.")

    route = None
    if options.route_id:
        route = next((r for r in routes_raw if str(r.get("id")) == options.route_id), None)
        if route is None:
            raise ValueError(f"Route id {options.route_id!r} was not found in /api/routes.")
    else:
        route = routes_raw[0]

    trail_id = route.get("trailId")
    trail = {}
    if trail_id:
        trail_url = f"{base}/api/trailheads/{trail_id}"
        trail_raw = _fetch_json(trail_url)
        if isinstance(trail_raw, dict):
            trail = trail_raw

    duration_s = None if route.get("duration") is None else float(route.get("duration"))
    coords = route.get("coords") or []
    if not isinstance(coords, list) or not coords:
        raise ValueError("Selected run has no route coordinates.")

    points, mode, assumptions = _build_points(coords, duration_s, options.timing_mode)

    rf_table = _fetch_optional(f"{base}/api/routes/{route.get('id')}/rf-telemetry?effective=1")
    rf_rows = rf_table.get("samples", []) if isinstance(rf_table, dict) else []
    applied = _overlay_rf_table(points, rf_rows)
    if applied:
        kinds = sorted({str(r.get("source")) for r in rf_rows if r.get("source")})
        assumptions.append(
            f"RF telemetry for {applied} GPS samples was read from the API RF table (sources: {', '.join(kinds)}); "
            "simulated rows are synthetic, not field measurements."
        )
    cp_raw = _fetch_optional(f"{base}/api/routes/{route.get('id')}/checkpoints")
    checkpoints = [
        {k: c.get(k) for k in ("seq", "kind", "label", "note", "sampleIndex", "latitude", "longitude", "distanceM", "elapsedS")}
        for c in (cp_raw.get("checkpoints", []) if isinstance(cp_raw, dict) else [])
    ]
    return RouteExport(
        schema_version=SCHEMA_VERSION,
        exported_at=datetime.now(timezone.utc).isoformat(),
        source={
            "kind": "driving-mvp-api",
            "api_base": base,
            "routes_endpoint": "/api/routes",
            "trail_endpoint": f"/api/trailheads/{trail_id}" if trail_id else None,
        },
        run={
            "id": route.get("id"),
            "trail_id": trail_id,
            "vehicle_id": route.get("vehicleId"),
            "group_id": route.get("groupId"),
            "user_id": route.get("userId"),
            "duration_s": duration_s,
            "distance_m": route.get("distance"),
            "avg_speed_mps": route.get("avgSpeed"),
            "min_speed_mps": route.get("minSpeed"),
            "max_speed_mps": route.get("maxSpeed"),
            "timestamp_ms": route.get("timestamp"),
        },
        trail={
            "id": trail.get("id"),
            "name": trail.get("name"),
            "difficulty": trail.get("difficulty"),
            "start_coords": trail.get("coords"),
            "end_coords": trail.get("endCoords"),
        },
        points=points,
        timing_mode=mode,
        assumptions=assumptions,
        beacons=_beacons_from_signal_analysis(base, route.get("id")),
        checkpoints=checkpoints,
    )
