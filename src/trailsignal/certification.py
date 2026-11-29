from __future__ import annotations

from .evaluate import Evaluation


CRITERIA_VERSION = "trailsignal.cert.v1"


def _metric_value(metrics: dict[str, float | None], key: str) -> float | None:
    value = metrics.get(key)
    if value is None:
        return None
    return float(value)


def summarize_certification(
    evaluations: list[Evaluation],
    preferred_detector: str = "tone-smooth",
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

    return {
        "status": status,
        "badge": badge,
        "detector": selected.name,
        "criteriaVersion": CRITERIA_VERSION,
        "detectionRate": detection_rate,
        "falseAlarmRate": false_alarm_rate,
        "missRate": miss_rate,
        "firstDetectionLatencyS": first_detection_latency_s,
        "availableFrames": None if available_frames is None else int(available_frames),
        "unavailableFrames": None if unavailable_frames is None else int(unavailable_frames),
        "notes": notes,
    }
