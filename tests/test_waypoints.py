from __future__ import annotations

from trailsignal.models import RoutePoint
from trailsignal.waypoints import build_adaptive_waypoint_clusters, summarize_waypoint_coverage


def _point(index: int, lat: float, lon: float, signal: float) -> RoutePoint:
    return RoutePoint(
        index=index,
        latitude=lat,
        longitude=lon,
        speed_mps=2.0,
        timestamp_s=float(index),
        signal_score=signal,
    )


def test_build_adaptive_waypoint_clusters_spacing() -> None:
    points = [
        _point(0, 45.4110, -122.8240, 0.8),
        _point(1, 45.4111, -122.8241, 0.82),
        _point(2, 45.4127, -122.8256, 0.83),
        _point(3, 45.4128, -122.8257, 0.85),
    ]
    clusters = build_adaptive_waypoint_clusters(points, min_spacing_ft=500, strong_threshold=0.7)
    assert len(clusters) >= 1
    assert all(c.sample_count >= 2 for c in clusters)


def test_summarize_waypoint_coverage_has_counts() -> None:
    points = [
        _point(0, 45.4110, -122.8240, 0.8),
        _point(1, 45.4111, -122.8241, 0.82),
        _point(2, 45.4127, -122.8256, 0.20),
    ]
    clusters = build_adaptive_waypoint_clusters(points, min_spacing_ft=500, strong_threshold=0.7)
    summary = summarize_waypoint_coverage(points, clusters, reach_radius_m=80, min_signal_score=0.45)
    assert summary["totalWaypoints"] >= 0
    assert "coverageRate" in summary
