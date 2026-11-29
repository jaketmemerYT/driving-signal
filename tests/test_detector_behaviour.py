from __future__ import annotations

from trailsignal.demo_data import synthetic_route_export
from trailsignal.detectors import detect_energy, detect_tone_matched
from trailsignal.evaluate import evaluate_detector
from trailsignal.scenario import ScenarioConfig, build_scenario
from trailsignal.signalgen import generate_observations


def test_detectors_have_reasonable_detection_and_false_alarm() -> None:
    route_export = synthetic_route_export(120)
    cfg = ScenarioConfig(
        random_seed=123,
        noise_sigma=0.45,
        interferer_gain=2.8,
        unavailable_start_ratio=0.90,
        unavailable_end_ratio=0.94,
    )
    scenario = build_scenario(route_export, cfg)
    observations = generate_observations(scenario)

    energy_eval = evaluate_detector(
        "energy",
        observations,
        detect_energy(observations, cfg, threshold_ratio=1.4),
    )
    tone_eval = evaluate_detector(
        "tone",
        observations,
        detect_tone_matched(observations, cfg, threshold_db=2.5, smooth=0.35),
    )

    assert energy_eval.metrics["detection_rate"] is not None
    assert tone_eval.metrics["detection_rate"] is not None
    assert energy_eval.metrics["detection_rate"] > 0.90
    assert tone_eval.metrics["detection_rate"] > 0.90
    assert energy_eval.metrics["false_alarm_rate"] is not None
    assert tone_eval.metrics["false_alarm_rate"] is not None
    assert energy_eval.metrics["false_alarm_rate"] >= tone_eval.metrics["false_alarm_rate"]
    assert energy_eval.metrics["false_alarm_rate"] > 0.0
    assert tone_eval.metrics["false_alarm_rate"] <= 0.10
