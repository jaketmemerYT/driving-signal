from __future__ import annotations

from trailsignal.certification import summarize_certification
from trailsignal.evaluate import Evaluation


def _evaluation(name: str, detection_rate: float, false_alarm_rate: float, miss_rate: float) -> Evaluation:
    return Evaluation(
        name=name,
        metrics={
            "detection_rate": detection_rate,
            "false_alarm_rate": false_alarm_rate,
            "miss_rate": miss_rate,
            "first_detection_latency_s": 1.5,
            "available_frames": 10.0,
            "unavailable_frames": 2.0,
        },
        per_frame=[],
    )


def test_certification_pass_for_strong_metrics() -> None:
    summary = summarize_certification([_evaluation("tone-smooth", 0.95, 0.05, 0.05)])
    assert summary["status"] == "pass"
    assert summary["badge"] == "RF Certified"
    assert summary["criteriaVersion"] == "trailsignal.cert.v1"


def test_certification_needs_review_for_baseline_metrics() -> None:
    summary = summarize_certification([_evaluation("tone-smooth", 0.80, 0.20, 0.20)])
    assert summary["status"] == "needs_review"
    assert summary["badge"] == "RF Review"


def test_certification_strict_waypoints_can_fail() -> None:
    summary = summarize_certification(
        [_evaluation("tone-smooth", 0.95, 0.05, 0.05)],
        waypoint_summary={"coverageRate": 0.75, "missedWaypoints": 1},
        strict_waypoints=True,
    )
    assert summary["status"] == "fail"
