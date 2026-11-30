from __future__ import annotations

from trailsignal.certification import summarize_certification
from trailsignal.demo_data import synthetic_route_export
from trailsignal.evaluate import Evaluation
from trailsignal.models import RouteExport, RoutePoint
from trailsignal.rf_telemetry import summarize_rf_telemetry


def _good_eval() -> Evaluation:
    return Evaluation(
        name="tone-smooth",
        metrics={"detection_rate": 0.95, "false_alarm_rate": 0.05, "miss_rate": 0.05},
        per_frame=[],
    )


def test_no_rf_returns_none() -> None:
    pts = [RoutePoint(index=0, latitude=1.0, longitude=1.0, speed_mps=1.0, timestamp_s=0.0)]
    assert summarize_rf_telemetry(pts) is None


def test_synthetic_summary_has_dead_zone_and_beacon() -> None:
    export = synthetic_route_export()
    summary = summarize_rf_telemetry(export.points, export.beacons)
    assert summary is not None
    assert summary["link"]["deadZones"]
    assert summary["link"]["handoffs"] >= 2
    assert summary["beacon"]["source"] == "modeled"
    assert summary["beacon"]["perBeacon"][0]["id"] == "wp_1"
    assert summary["beacon"]["pathLossFit"]["pathLossExponent"] == 2.2
    assert 0 <= summary["health"]["score"] <= 100


def test_round_trip_preserves_rf() -> None:
    export = synthetic_route_export(20)
    again = RouteExport.from_dict(export.to_dict())
    assert again.points[3].beacon_rssi_dbm == export.points[3].beacon_rssi_dbm
    assert again.beacons == export.beacons


def test_v1_export_still_loads() -> None:
    data = synthetic_route_export(5).to_dict()
    data["schema_version"] = "trailsignal.route-export.v1"
    for p in data["points"]:
        p.pop("rf", None)
    data.pop("beacons")
    assert RouteExport.from_dict(data).points[0].has_rf is False


def test_rf_only_downgrades_pass() -> None:
    weak = {"link": {"availability": 0.5, "latencyP95Ms": 200}, "beacon": {"minMarginDb": 20}}
    cert = summarize_certification([_good_eval()], rf_summary=weak)
    assert cert["status"] == "needs_review"
    assert cert["criteriaVersion"] == "trailsignal.cert.v2"
    assert cert["rfAvailability"] == 0.5

    healthy = {"link": {"availability": 0.99, "latencyP95Ms": 200}, "beacon": {"minMarginDb": 20}}
    assert summarize_certification([_good_eval()], rf_summary=healthy)["status"] == "pass"
    assert summarize_certification([_good_eval()])["criteriaVersion"] == "trailsignal.cert.v1"


def test_provenance_and_checkpoint_rollup() -> None:
    export = synthetic_route_export()
    summary = summarize_rf_telemetry(export.points, export.beacons, checkpoints=export.checkpoints)
    assert summary["provenance"]["label"] == "simulated"
    assert len(summary["checkpoints"]) == 10
    assert summary["checkpoints"][-1]["label"] == "Finish"
    assert summary["link"]["cellularRssiMinDbm"] <= -110

    export.points[5].rf_source = "measured"
    mixed = summarize_rf_telemetry(export.points, export.beacons)
    assert mixed["provenance"]["label"] == "mixed"
    assert summarize_certification([_good_eval()], rf_summary=mixed)["rfDataSource"] == "mixed"
