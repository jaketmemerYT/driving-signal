from __future__ import annotations

from pathlib import Path

from .certification import summarize_certification
from .detectors import detect_energy, detect_tone_matched
from .evaluate import Evaluation, evaluate_detector
from .io import write_route_export
from .models import RouteExport
from .report import write_report
from .rf_telemetry import summarize_export
from .scenario import ScenarioConfig, build_scenario
from .signalgen import generate_observations
from .waypoints import build_adaptive_waypoint_clusters, summarize_waypoint_coverage


def run_analysis(
    route_export: RouteExport,
    output_dir: str | Path,
    scenario_config: ScenarioConfig | None = None,
) -> dict[str, object]:
    scenario = build_scenario(route_export, scenario_config)
    observations = generate_observations(scenario)

    detector_configs = {
        "energy-fast": {"threshold_ratio": 1.4},
        "tone-smooth": {"threshold_db": 2.5, "smooth": 0.35},
    }
    evaluations: list[Evaluation] = [
        evaluate_detector(
            "energy-fast",
            observations,
            detect_energy(observations, scenario.config, **detector_configs["energy-fast"]),
        ),
        evaluate_detector(
            "tone-smooth",
            observations,
            detect_tone_matched(observations, scenario.config, **detector_configs["tone-smooth"]),
        ),
    ]
    waypoint_clusters = build_adaptive_waypoint_clusters(route_export.points, min_spacing_ft=500.0)
    waypoint_summary = summarize_waypoint_coverage(route_export.points, waypoint_clusters)
    rf_summary = summarize_export(route_export)
    certification = summarize_certification(
        evaluations,
        preferred_detector="tone-smooth",
        waypoint_summary=waypoint_summary,
        strict_waypoints=True,
        rf_summary=rf_summary,
    )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export_path = write_route_export(route_export, out_dir / "route_export.json")
    report_path, results_path = write_report(
        output_dir=out_dir,
        scenario=scenario,
        observations=observations,
        evaluations=evaluations,
        detector_configs=detector_configs,
        certification=certification,
        waypoint_summary=waypoint_summary,
        rf_summary=rf_summary,
    )
    return {
        "report_path": report_path,
        "results_path": results_path,
        "route_export_path": export_path,
        "metrics": {ev.name: ev.metrics for ev in evaluations},
        "certification": certification,
        "waypoint_summary": waypoint_summary,
        "rf_summary": rf_summary,
    }
