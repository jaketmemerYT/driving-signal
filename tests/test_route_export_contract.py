from __future__ import annotations

from trailsignal.demo_data import synthetic_route_export
from trailsignal.models import RouteExport, SCHEMA_VERSION


def test_contract_round_trip() -> None:
    export_a = synthetic_route_export(10)
    payload = export_a.to_dict()
    assert payload["schema_version"] == SCHEMA_VERSION
    export_b = RouteExport.from_dict(payload)
    assert export_b.schema_version == SCHEMA_VERSION
    assert len(export_b.points) == 10
    assert export_b.run["id"] == "synthetic-run-001"

