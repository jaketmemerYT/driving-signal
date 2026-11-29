from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

from .models import RoutePoint


FT_TO_M = 0.3048


@dataclass(slots=True)
class WaypointCluster:
    id: str
    latitude: float
    longitude: float
    sample_count: int
    mean_signal_score: float


def haversine_m(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    r = 6371000.0
    d_lat = radians(b_lat - a_lat)
    d_lon = radians(b_lon - a_lon)
    lat1 = radians(a_lat)
    lat2 = radians(b_lat)
    h = sin(d_lat / 2.0) ** 2 + sin(d_lon / 2.0) ** 2 * cos(lat1) * cos(lat2)
    return 2.0 * r * asin(sqrt(h))


def signal_score_from_point(point: RoutePoint) -> float:
    if point.signal_score is not None:
        return max(0.0, min(1.0, float(point.signal_score)))
    if point.gps_accuracy_m is None:
        return 0.0
    score = 1.0 - (float(point.gps_accuracy_m) / 45.0)
    return max(0.0, min(1.0, score))


def _route_distance_m(points: list[RoutePoint]) -> float:
    if len(points) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(points)):
        total += haversine_m(points[i - 1].latitude, points[i - 1].longitude, points[i].latitude, points[i].longitude)
    return total


def adaptive_spacing_ft(points: list[RoutePoint]) -> float:
    dist_m = _route_distance_m(points)
    if dist_m <= 0:
        return 500.0
    target_waypoints = max(4, min(18, round(dist_m / 450.0)))
    spacing_m = max(90.0, min(450.0, dist_m / float(target_waypoints)))
    return spacing_m / FT_TO_M


def build_adaptive_waypoint_clusters(
    points: list[RoutePoint],
    min_spacing_ft: float | None = None,
    strong_threshold: float = 0.55,
    min_samples_per_cluster: int = 2,
) -> list[WaypointCluster]:
    resolved_spacing_ft = adaptive_spacing_ft(points) if min_spacing_ft is None else float(min_spacing_ft)
    min_spacing_m = resolved_spacing_ft * FT_TO_M
    strong_points = [p for p in points if signal_score_from_point(p) >= strong_threshold]
    if not strong_points:
        return []

    clusters: list[WaypointCluster] = []
    for point in strong_points:
        score = signal_score_from_point(point)
        if not clusters:
            clusters.append(
                WaypointCluster(
                    id="wp_1",
                    latitude=point.latitude,
                    longitude=point.longitude,
                    sample_count=1,
                    mean_signal_score=score,
                )
            )
            continue

        nearest_idx = -1
        nearest_dist = float("inf")
        for i, cluster in enumerate(clusters):
            d = haversine_m(point.latitude, point.longitude, cluster.latitude, cluster.longitude)
            if d < nearest_dist:
                nearest_dist = d
                nearest_idx = i

        if nearest_dist <= (min_spacing_m / 2.0):
            c = clusters[nearest_idx]
            n = c.sample_count + 1
            c.latitude = ((c.latitude * c.sample_count) + point.latitude) / n
            c.longitude = ((c.longitude * c.sample_count) + point.longitude) / n
            c.mean_signal_score = ((c.mean_signal_score * c.sample_count) + score) / n
            c.sample_count = n
        elif nearest_dist >= min_spacing_m:
            clusters.append(
                WaypointCluster(
                    id=f"wp_{len(clusters) + 1}",
                    latitude=point.latitude,
                    longitude=point.longitude,
                    sample_count=1,
                    mean_signal_score=score,
                )
            )

    return [c for c in clusters if c.sample_count >= int(min_samples_per_cluster)]


def summarize_waypoint_coverage(
    points: list[RoutePoint],
    clusters: list[WaypointCluster],
    reach_radius_m: float = 60.0,
    min_signal_score: float = 0.45,
) -> dict[str, object]:
    if not clusters:
        return {
            "totalWaypoints": 0,
            "reachedWaypoints": 0,
            "missedWaypoints": 0,
            "coverageRate": None,
            "missedIds": [],
        }

    reached = 0
    missed_ids: list[str] = []
    for cluster in clusters:
        hit = False
        for point in points:
            if signal_score_from_point(point) < min_signal_score:
                continue
            d = haversine_m(point.latitude, point.longitude, cluster.latitude, cluster.longitude)
            if d <= reach_radius_m:
                hit = True
                break
        if hit:
            reached += 1
        else:
            missed_ids.append(cluster.id)

    total = len(clusters)
    return {
        "totalWaypoints": total,
        "reachedWaypoints": reached,
        "missedWaypoints": total - reached,
        "coverageRate": (reached / total) if total else None,
        "missedIds": missed_ids,
        "reachRadiusM": float(reach_radius_m),
        "minSignalScore": float(min_signal_score),
        "minSpacingFt": adaptive_spacing_ft(points),
    }
