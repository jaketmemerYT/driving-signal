from __future__ import annotations

import json

from trailsignal.exporters import driving_api


class _FakeResponse:
    def __init__(self, payload: object) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self) -> bytes:
        return self._bytes


def test_export_route_from_api_builds_contract(monkeypatch) -> None:
    routes = [
        {
            "id": "r1",
            "trailId": "t1",
            "coords": [
                {
                    "latitude": 45.1,
                    "longitude": -122.1,
                    "speed": 8.0,
                    "rf": {"networkType": "wifi", "beaconRssiDbm": -61.5, "beaconId": "wp_1"},
                }
            ],
            "duration": 10.0,
            "distance": 1200.0,
            "avgSpeed": 8.0,
            "minSpeed": 2.0,
            "maxSpeed": 12.0,
            "vehicleId": "v1",
            "userId": "u1",
            "groupId": "g1",
            "timestamp": 1700000000000,
        }
    ]
    trail = {
        "id": "t1",
        "name": "Trail One",
        "difficulty": "easy",
        "coords": {"latitude": 45.1, "longitude": -122.1},
        "endCoords": {"latitude": 45.2, "longitude": -122.2},
    }

    def fake_urlopen(url):
        if str(url).endswith("/api/routes"):
            return _FakeResponse(routes)
        if str(url).endswith("/api/trailheads/t1"):
            return _FakeResponse(trail)
        if str(url).endswith("/api/routes/r1/rf-telemetry?effective=1"):
            return _FakeResponse(
                {
                    "samples": [
                        {"sampleIndex": 0, "source": "measured", "cellularRssiDbm": -71.0, "snrDb": 20.0, "beaconRssiDbm": -60.0}
                    ]
                }
            )
        if str(url).endswith("/api/routes/r1/checkpoints"):
            return _FakeResponse({"checkpoints": [{"seq": 1, "label": "Finish", "kind": "auto", "sampleIndex": 0, "latitude": 45.1, "longitude": -122.1}]})
        if str(url).endswith("/api/routes/r1/signal-analysis"):
            return _FakeResponse(
                {
                    "waypointSummary": {
                        "perWaypoint": [
                            {"id": "wp_1", "latitude": 45.15, "longitude": -122.15, "beaconKind": "planned-physical"}
                        ]
                    }
                }
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(driving_api, "urlopen", fake_urlopen)
    result = driving_api.export_route_from_api(
        driving_api.ApiExportOptions(api_base="http://localhost:3000", route_id="r1")
    )
    payload = result.to_dict()
    assert payload["schema_version"] == "trailsignal.route-export.v2"
    assert payload["beacons"][0]["kind"] == "planned-physical"
    assert payload["points"][0]["rf"]["network_type"] == "wifi"
    assert payload["points"][0]["rf"]["beacon_rssi_dbm"] == -60.0  # RF table overrides embedded rf
    assert payload["points"][0]["rf"]["rf_source"] == "measured"
    assert payload["points"][0]["rf"]["beacon_rssi_source"] == "measured"
    assert payload["points"][0]["rf"]["cellular_rssi_dbm"] == -71.0
    assert payload["checkpoints"][0]["label"] == "Finish"
    assert any("RF table" in a for a in payload["assumptions"])
    assert payload["run"]["id"] == "r1"
    assert payload["trail"]["name"] == "Trail One"
    assert len(payload["points"]) == 1
