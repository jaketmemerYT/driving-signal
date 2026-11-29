from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from ..models import RouteExport, RoutePoint, SCHEMA_VERSION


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
    )
