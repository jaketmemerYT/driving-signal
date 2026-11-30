from __future__ import annotations

from .evaluate import Evaluation


CRITERIA_VERSION = "trailsignal.cert.v1"
CRITERIA_VERSION_RF = "trailsignal.cert.v2"
RF_MIN_AVAILABILITY = 0.80
RF_MAX_P95_LATENCY_MS = 1500.0
RF_MIN_BEACON_MARGIN_DB = 6.0


def _metric_value(metrics: dict[str, float | None], key: str) -> float | None:
    value = metrics.get(key)
    if value is None:
        return None
    return float(value)


def summarize_certification(
    evaluations: list[Evaluation],
    preferred_detector: str = "tone-smooth",
    waypoint_summary: dict[str, object] | None = None,
    strict_waypoints: bool = True,
    rf_summary: dict[str, object] | None = None,
) -> dict[str, object]:
    if not evaluations:
        raise ValueError("No detector evaluations were provided.")

    selected = next((ev for ev in evaluations if ev.name == preferred_detector), evaluations[0])
    m = selected.metrics
    detection_rate = _metric_value(m, "detection_rate")
    false_alarm_rate = _metric_value(m, "false_alarm_rate")
    miss_rate = _metric_value(m, "miss_rate")
    first_detection_latency_s = _metric_value(m, "first_detection_latency_s")
    available_frames = _metric_value(m, "available_frames")
    unavailable_frames = _metric_value(m, "unavailable_frames")

    if (
        detection_rate is not None
        and false_alarm_rate is not None
        and miss_rate is not None
        and detection_rate >= 0.90
        and false_alarm_rate <= 0.15
        and miss_rate <= 0.10
    ):
        status = "pass"
        badge = "RF Certified"
        notes = "Detector met certification thresholds."
    elif (
        detection_rate is not None
        and false_alarm_rate is not None
        and detection_rate >= 0.75
        and false_alarm_rate <= 0.30
    ):
        status = "needs_review"
        badge = "RF Review"
        notes = "Detector met baseline thresholds but missed strict certification criteria."
    else:
        status = "fail"
        badge = "RF Incomplete"
        notes = "Detector did not meet baseline thresholds."

    waypoint_coverage_rate = None
    waypoint_missed = None
    if waypoint_summary:
        raw_coverage = waypoint_summary.get("coverageRate")
        waypoint_coverage_rate = None if raw_coverage is None else float(raw_coverage)
        raw_missed = waypoint_summary.get("missedWaypoints")
        waypoint_missed = None if raw_missed is None else int(raw_missed)
        if strict_waypoints and waypoint_missed is not None and waypoint_missed > 0:
            status = "fail"
            badge = "RF Incomplete"
            notes = "Failed strict waypoint coverage requirements."
        elif waypoint_coverage_rate is not None and waypoint_coverage_rate < 0.8 and status == "pass":
            status = "needs_review"
            badge = "RF Review"
            notes = "Detector passed but waypoint coverage needs review."

    rf_availability = None
    rf_latency_p95 = None
    rf_min_margin = None
    if rf_summary:
        link = rf_summary.get("link") if isinstance(rf_summary.get("link"), dict) else None
        beacon = rf_summary.get("beacon") if isinstance(rf_summary.get("beacon"), dict) else None
        if link:
            rf_availability = link.get("availability")
            rf_latency_p95 = link.get("latencyP95Ms")
        if beacon:
            rf_min_margin = beacon.get("minMarginDb")
        concerns = []
        if rf_availability is not None and float(rf_availability) < RF_MIN_AVAILABILITY:
            concerns.append(f"link availability {float(rf_availability):.0%}")
        if rf_latency_p95 is not None and float(rf_latency_p95) > RF_MAX_P95_LATENCY_MS:
            concerns.append(f"p95 latency {float(rf_latency_p95):.0f} ms")
        if rf_min_margin is not None and float(rf_min_margin) < RF_MIN_BEACON_MARGIN_DB:
            concerns.append(f"beacon margin {float(rf_min_margin):.1f} dB")
        # Observed RF can only downgrade a pass; it never promotes or overrides a failure.
        if concerns and status == "pass":
            status = "needs_review"
            badge = "RF Review"
            notes = "Detector passed but observed RF needs review: " + ", ".join(concerns) + "."

    return {
        "status": status,
        "badge": badge,
        "detector": selected.name,
        "criteriaVersion": CRITERIA_VERSION_RF if rf_summary else CRITERIA_VERSION,
        "detectionRate": detection_rate,
        "falseAlarmRate": false_alarm_rate,
        "missRate": miss_rate,
        "firstDetectionLatencyS": first_detection_latency_s,
        "availableFrames": None if available_frames is None else int(available_frames),
        "unavailableFrames": None if unavailable_frames is None else int(unavailable_frames),
        "waypointCoverageRate": waypoint_coverage_rate,
        "waypointMissed": waypoint_missed,
        "rfAvailability": rf_availability,
        "rfDataSource": ((rf_summary or {}).get("provenance") or {}).get("label") if rf_summary else None,
        "rfLatencyP95Ms": rf_latency_p95,
        "rfMinBeaconMarginDb": rf_min_margin,
        "notes": notes,
    }
