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
            "coords": [{"latitude": 45.1, "longitude": -122.1, "speed": 8.0}],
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
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(driving_api, "urlopen", fake_urlopen)
    result = driving_api.export_route_from_api(
        driving_api.ApiExportOptions(api_base="http://localhost:3000", route_id="r1")
    )
    payload = result.to_dict()
    assert payload["schema_version"] == "trailsignal.route-export.v1"
    assert payload["run"]["id"] == "r1"
    assert payload["trail"]["name"] == "Trail One"
    assert len(payload["points"]) == 1
