"""Observed RF telemetry analysis.

Complements the simulated baseband bench (``scenario``/``signalgen``) with what the recording device actually
saw on the drive: GPS quality, data-link health and beacon proximity/RSSI. The summary mirrors the app-side
``trailsignal.rf-summary.v1`` rollup so the two implementations can corroborate each other.

Honesty rules baked into the output:
* Beacon RSSI carries a ``source`` of ``modeled`` (log-distance estimate from geometry) or ``measured``
  (a real receiver). Modeled values are never presented as field measurements.
* Cellular RSRP/RSRQ are not assumed; data-link quality is expressed through connectivity, technology and
  probe latency, which are portable across phones.
"""

from __future__ import annotations

from math import log10
from statistics import fmean

import numpy as np

from .models import RoutePoint, RouteExport

RF_SUMMARY_SCHEMA = "trailsignal.rf-summary.v1"
RECEIVER_SENSITIVITY_DBM = -100.0
MIN_USABLE_LINK_SCORE = 0.35
PLACEMENT_MARGIN_DB = 10.0
MIN_DEAD_ZONE_SAMPLES = 3


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.asarray(values, dtype=np.float64), q * 100.0))


def _mean(values: list[float]) -> float | None:
    return float(fmean(values)) if values else None


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(float(value), digits)


def has_rf_telemetry(points: list[RoutePoint]) -> bool:
    return any(p.has_rf or p.gps_accuracy_m is not None for p in points) and any(p.has_rf for p in points)


def _dead_zones(points: list[RoutePoint], min_link_score: float) -> list[dict[str, object]]:
    zones: list[dict[str, object]] = []
    start: int | None = None

    def close(end: int) -> None:
        nonlocal start
        if start is None:
            return
        count = end - start + 1
        if count >= MIN_DEAD_ZONE_SAMPLES:
            a, b = points[start], points[end]
            duration = None
            if a.timestamp_s is not None and b.timestamp_s is not None:
                duration = max(0.0, b.timestamp_s - a.timestamp_s)
            zones.append(
                {
                    "startIndex": a.index,
                    "endIndex": b.index,
                    "samples": count,
                    "durationS": _round(duration, 1),
                    "latitude": a.latitude,
                    "longitude": a.longitude,
                }
            )
        start = None

    for i, p in enumerate(points):
        weak = p.link_score is not None and (p.link_score < min_link_score or p.is_connected is False)
        if weak and start is None:
            start = i
        elif not weak and start is not None:
            close(i - 1)
    if start is not None:
        close(len(points) - 1)
    return zones


def _path_loss_fit(points: list[RoutePoint]) -> dict[str, object] | None:
    pairs = [
        (p.beacon_distance_m, p.beacon_rssi_dbm)
        for p in points
        if p.beacon_distance_m is not None and p.beacon_distance_m > 1.0 and p.beacon_rssi_dbm is not None
    ]
    if len(pairs) < 8:
        return None
    x = np.array([-10.0 * log10(d) for d, _ in pairs], dtype=np.float64)
    y = np.array([r for _, r in pairs], dtype=np.float64)
    if float(np.ptp(x)) < 1.0:
        return None
    slope, intercept = np.polyfit(x, y, 1)
    pred = slope * x + intercept
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    sources = {p.beacon_rssi_source or "modeled" for p in points if p.beacon_rssi_dbm is not None}
    return {
        "pathLossExponent": _round(slope, 2),
        "referenceRssiAt1mDbm": _round(intercept, 1),
        "rSquared": _round(r2, 3),
        "samples": len(pairs),
        "source": "mixed" if len(sources) > 1 else next(iter(sources), "modeled"),
    }


def _provenance(points: list[RoutePoint]) -> dict[str, object]:
    counts: dict[str, int] = {}
    for p in points:
        if p.has_rf:
            key = p.rf_source or "device"  # no table provenance: came from the recording device itself
            counts[key] = counts.get(key, 0) + 1
    if set(counts) == {"measured"}:
        label = "measured"
    elif "measured" in counts:
        label = "mixed"
    elif set(counts) <= {"simulated"}:
        label = "simulated"
    else:
        label = "device" if set(counts) == {"device"} else "mixed"
    return {"label": label, "sampleCounts": counts}


def _checkpoint_rollup(points: list[RoutePoint], checkpoints: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    prev = -1
    for cp in sorted(checkpoints, key=lambda c: int(c.get("sampleIndex") or 0)):
        idx = int(cp.get("sampleIndex") or 0)
        leg = [p for p in points if prev < p.index <= idx and p.has_rf]
        rssi = [p.cellular_rssi_dbm for p in leg if p.cellular_rssi_dbm is not None]
        lat = [p.link_latency_ms for p in leg if p.link_latency_ms is not None]
        beacon = [p.beacon_rssi_dbm for p in leg if p.beacon_rssi_dbm is not None]
        rows.append(
            {
                "seq": cp.get("seq"),
                "label": cp.get("label"),
                "kind": cp.get("kind"),
                "sampleIndex": idx,
                "samples": len(leg),
                "sources": sorted({p.rf_source or "device" for p in leg}),
                "minCellularRssiDbm": _round(min(rssi) if rssi else None),
                "meanLatencyMs": _round(_mean(lat), 0),
                "bestBeaconRssiDbm": _round(max(beacon) if beacon else None),
                "disconnectedSamples": sum(1 for p in leg if p.is_connected is False),
            }
        )
        prev = idx
    return rows


def summarize_rf_telemetry(
    points: list[RoutePoint],
    beacons: list[dict[str, object]] | None = None,
    min_link_score: float = MIN_USABLE_LINK_SCORE,
    sensitivity_dbm: float = RECEIVER_SENSITIVITY_DBM,
    checkpoints: list[dict[str, object]] | None = None,
) -> dict[str, object] | None:
    """Returns the RF rollup for a route, or ``None`` when the export has no RF telemetry at all."""
    if not has_rf_telemetry(points):
        return None

    out: dict[str, object] = {
        "schema": RF_SUMMARY_SCHEMA,
        "sampleCount": sum(1 for p in points if p.has_rf),
        "provenance": _provenance(points),
        "checkpoints": _checkpoint_rollup(points, checkpoints or []),
        "receiverSensitivityDbm": sensitivity_dbm,
        "gps": None,
        "link": None,
        "beacon": None,
    }

    acc = [p.gps_accuracy_m for p in points if p.gps_accuracy_m is not None]
    if acc:
        out["gps"] = {
            "meanAccuracyM": _round(_mean(acc)),
            "p95AccuracyM": _round(_percentile(acc, 0.95)),
            "worstAccuracyM": _round(max(acc)),
            "mockedSamples": sum(1 for p in points if p.mocked_location),
        }

    link_pts = [p for p in points if p.link_score is not None]
    if link_pts:
        latencies = [p.link_latency_ms for p in link_pts if p.link_latency_ms is not None]
        connected = sum(1 for p in link_pts if p.is_connected is not False and (p.link_score or 0.0) > 0.0)
        mix: dict[str, int] = {}
        for p in link_pts:
            key = p.cellular_generation or p.network_type or "unknown"
            mix[key] = mix.get(key, 0) + 1
        handoffs = sum(
            1
            for a, b in zip(link_pts, link_pts[1:])
            if (a.cellular_generation or a.network_type) != (b.cellular_generation or b.network_type)
        )
        cell = [p.cellular_rssi_dbm for p in link_pts if p.cellular_rssi_dbm is not None]
        snr = [p.snr_db for p in link_pts if p.snr_db is not None]
        out["link"] = {
            "cellularRssiMinDbm": _round(min(cell) if cell else None),
            "cellularRssiMeanDbm": _round(_mean(cell)),
            "snrMeanDb": _round(_mean(snr)),
            "sampleCount": len(link_pts),
            "availability": _round(connected / len(link_pts), 3),
            "meanLinkScore": _round(_mean([p.link_score for p in link_pts if p.link_score is not None]), 3),
            "latencyMeanMs": _round(_mean(latencies), 0),
            "latencyP95Ms": _round(_percentile(latencies, 0.95), 0),
            "latencyMaxMs": _round(max(latencies) if latencies else None, 0),
            "technologyMix": mix,
            "handoffs": handoffs,
            "deadZones": _dead_zones(points, min_link_score),
        }

    beacon_pts = [p for p in points if p.beacon_id and p.beacon_rssi_dbm is not None and p.beacon_distance_m is not None]
    if beacon_pts:
        sites: dict[str, dict[str, object]] = {}
        planned = {str(b.get("id")): b for b in (beacons or []) if b.get("id") is not None}
        for p in beacon_pts:
            site = sites.setdefault(
                str(p.beacon_id),
                {
                    "id": str(p.beacon_id),
                    "kind": p.beacon_kind or "virtual",
                    "closestApproachM": float("inf"),
                    "peakRssiDbm": float("-inf"),
                    "samples": 0,
                },
            )
            site["samples"] = int(site["samples"]) + 1
            site["closestApproachM"] = min(float(site["closestApproachM"]), float(p.beacon_distance_m))
            site["peakRssiDbm"] = max(float(site["peakRssiDbm"]), float(p.beacon_rssi_dbm))
        per_beacon = []
        for site_id, site in sites.items():
            margin = float(site["peakRssiDbm"]) - sensitivity_dbm
            plan = planned.get(site_id, {})
            per_beacon.append(
                {
                    "id": site_id,
                    "kind": plan.get("kind") or site["kind"],
                    "latitude": plan.get("latitude"),
                    "longitude": plan.get("longitude"),
                    "samples": site["samples"],
                    "closestApproachM": _round(float(site["closestApproachM"])),
                    "peakRssiDbm": _round(float(site["peakRssiDbm"])),
                    "peakMarginDb": _round(margin),
                    "placementOk": margin >= PLACEMENT_MARGIN_DB,
                }
            )
        rssi = [float(p.beacon_rssi_dbm) for p in beacon_pts]
        sources = {p.beacon_rssi_source or "modeled" for p in beacon_pts}
        weakest = min(per_beacon, key=lambda b: float(b["peakRssiDbm"]))
        out["beacon"] = {
            "beaconCount": len(per_beacon),
            "meanRssiDbm": _round(_mean(rssi)),
            "minRssiDbm": _round(min(rssi)),
            "maxRssiDbm": _round(max(rssi)),
            "minMarginDb": _round(min(rssi) - sensitivity_dbm),
            "source": "mixed" if len(sources) > 1 else next(iter(sources)),
            "weakestBeaconId": weakest["id"],
            "unplaceableBeaconIds": [b["id"] for b in per_beacon if not b["placementOk"]],
            "perBeacon": per_beacon,
            "pathLossFit": _path_loss_fit(beacon_pts),
        }

    out["health"] = rf_health(out)
    return out


def rf_health(summary: dict[str, object]) -> dict[str, object] | None:
    """0-100 health score; same weighting as the app so numbers line up across repos."""
    parts: list[tuple[float, float]] = []
    link = summary.get("link")
    if isinstance(link, dict):
        parts.append((0.40, float(link.get("availability") or 0.0)))
        if link.get("latencyP95Ms") is not None:
            parts.append((0.25, max(0.0, min(1.0, 1.0 - (float(link["latencyP95Ms"]) - 80.0) / 720.0))))
    gps = summary.get("gps")
    if isinstance(gps, dict) and gps.get("p95AccuracyM") is not None:
        parts.append((0.35, max(0.0, min(1.0, 1.0 - float(gps["p95AccuracyM"]) / 45.0))))
    if not parts:
        return None
    total = sum(w for w, _ in parts)
    score = round(sum(w * v for w, v in parts) / total * 100.0)
    label = "Rock solid" if score >= 85 else "Strong" if score >= 70 else "Patchy" if score >= 50 else "Dead zones"
    return {"score": int(score), "label": label}


def summarize_export(route_export: RouteExport) -> dict[str, object] | None:
    return summarize_rf_telemetry(route_export.points, route_export.beacons, checkpoints=route_export.checkpoints)
