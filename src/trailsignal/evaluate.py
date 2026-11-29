from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .detectors import DetectionResult
from .signalgen import Observation


@dataclass(slots=True)
class Evaluation:
    name: str
    metrics: dict[str, float | None]
    per_frame: list[dict[str, Any]]


def _safe_rate(numer: int, denom: int) -> float | None:
    if denom == 0:
        return None
    return numer / denom


def evaluate_detector(
    detector_name: str,
    observations: list[Observation],
    detections: list[DetectionResult],
) -> Evaluation:
    if len(observations) != len(detections):
        raise ValueError("observations and detections length mismatch")

    available = 0
    active = 0
    absent = 0
    tp = fp = tn = fn = 0
    first_active_time = None
    first_detect_time = None
    per_frame: list[dict[str, Any]] = []

    for obs, det in zip(observations, detections):
        if not obs.receiver_available:
            per_frame.append(
                {
                    "frame_index": obs.frame_index,
                    "timestamp_s": obs.timestamp_s,
                    "receiver_available": False,
                    "beacon_active": obs.beacon_active,
                    "interferer_active": obs.interferer_active,
                    "score": det.score,
                    "detected": det.detected,
                    "outcome": "unavailable",
                }
            )
            continue

        available += 1
        truth = bool(obs.beacon_active)
        pred = bool(det.detected)
        outcome = "tn"
        if truth:
            active += 1
            if first_active_time is None:
                first_active_time = obs.timestamp_s
            if pred:
                tp += 1
                outcome = "tp"
                if first_detect_time is None:
                    first_detect_time = obs.timestamp_s
            else:
                fn += 1
                outcome = "fn"
        else:
            absent += 1
            if pred:
                fp += 1
                outcome = "fp"
            else:
                tn += 1
                outcome = "tn"

        per_frame.append(
            {
                "frame_index": obs.frame_index,
                "timestamp_s": obs.timestamp_s,
                "receiver_available": True,
                "beacon_active": truth,
                "interferer_active": obs.interferer_active,
                "score": det.score,
                "detected": pred,
                "outcome": outcome,
            }
        )

    latency = None
    if first_active_time is not None and first_detect_time is not None:
        latency = first_detect_time - first_active_time

    metrics = {
        "available_frames": float(available),
        "unavailable_frames": float(len(observations) - available),
        "active_frames": float(active),
        "absent_frames": float(absent),
        "true_positive": float(tp),
        "false_positive": float(fp),
        "true_negative": float(tn),
        "false_negative": float(fn),
        "detection_rate": _safe_rate(tp, active),
        "miss_rate": _safe_rate(fn, active),
        "false_alarm_rate": _safe_rate(fp, absent),
        "first_detection_latency_s": latency,
    }
    return Evaluation(name=detector_name, metrics=metrics, per_frame=per_frame)

