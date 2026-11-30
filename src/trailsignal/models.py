from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any


SCHEMA_VERSION = "trailsignal.route-export.v2"
SUPPORTED_SCHEMA_VERSIONS = ("trailsignal.route-export.v1", SCHEMA_VERSION)

# Per-point RF telemetry: python attribute -> JSON key inside the point's `rf` block.
RF_FIELD_KEYS: dict[str, str] = {
    "is_connected": "is_connected",
    "network_type": "network_type",
    "cellular_generation": "cellular_generation",
    "link_latency_ms": "link_latency_ms",
    "link_score": "link_score",
    "altitude_accuracy_m": "altitude_accuracy_m",
    "heading_deg": "heading_deg",
    "mocked_location": "mocked_location",
    "beacon_id": "beacon_id",
    "beacon_kind": "beacon_kind",
    "beacon_distance_m": "beacon_distance_m",
    "beacon_bearing_deg": "beacon_bearing_deg",
    "beacon_rssi_dbm": "beacon_rssi_dbm",
    "beacon_rssi_source": "beacon_rssi_source",
    "cellular_rssi_dbm": "cellular_rssi_dbm",
    "snr_db": "snr_db",
    "rf_source": "rf_source",
}


@dataclass(slots=True)
class RoutePoint:
    index: int
    latitude: float
    longitude: float
    speed_mps: float | None
    timestamp_s: float | None
    gps_accuracy_m: float | None = None
    signal_score: float | None = None
    source_timestamp: str | None = None
    # --- RF telemetry (all optional; absent for v1 exports and non-instrumented clients) ---
    is_connected: bool | None = None
    network_type: str | None = None
    cellular_generation: str | None = None
    link_latency_ms: float | None = None
    link_score: float | None = None
    altitude_accuracy_m: float | None = None
    heading_deg: float | None = None
    mocked_location: bool | None = None
    beacon_id: str | None = None
    beacon_kind: str | None = None
    beacon_distance_m: float | None = None
    beacon_bearing_deg: float | None = None
    beacon_rssi_dbm: float | None = None
    beacon_rssi_source: str | None = None
    cellular_rssi_dbm: float | None = None
    snr_db: float | None = None
    rf_source: str | None = None  # "simulated" | "measured": row-level provenance from the API RF table

    def rf_dict(self) -> dict[str, Any]:
        return {
            key: getattr(self, attr)
            for attr, key in RF_FIELD_KEYS.items()
            if getattr(self, attr) is not None
        }

    @property
    def has_rf(self) -> bool:
        return any(getattr(self, attr) is not None for attr in RF_FIELD_KEYS)


_RF_ATTRS = {f.name for f in fields(RoutePoint)} & set(RF_FIELD_KEYS)


def rf_kwargs_from_dict(rf: dict[str, Any] | None) -> dict[str, Any]:
    """Maps a JSON `rf` block (snake_case contract keys) onto RoutePoint keyword arguments."""
    if not isinstance(rf, dict):
        return {}
    out: dict[str, Any] = {}
    for attr, key in RF_FIELD_KEYS.items():
        if attr not in _RF_ATTRS or rf.get(key) is None:
            continue
        value = rf[key]
        if attr in {"is_connected", "mocked_location"}:
            out[attr] = bool(value)
        elif attr in {"network_type", "cellular_generation", "beacon_id", "beacon_kind", "beacon_rssi_source", "rf_source"}:
            out[attr] = str(value)
        else:
            out[attr] = float(value)
    return out


@dataclass(slots=True)
class RouteExport:
    schema_version: str
    exported_at: str
    source: dict[str, Any]
    run: dict[str, Any]
    trail: dict[str, Any]
    points: list[RoutePoint]
    timing_mode: str
    assumptions: list[str] = field(default_factory=list)
    # Beacon sites: [{id, latitude, longitude, kind, tx_power_dbm, frequency_mhz}]
    beacons: list[dict[str, Any]] = field(default_factory=list)
    # API checkpoints: [{seq, label, kind, sampleIndex, latitude, longitude, distanceM, elapsedS}]
    checkpoints: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        points: list[dict[str, Any]] = []
        for p in self.points:
            row: dict[str, Any] = {
                "index": p.index,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "speed_mps": p.speed_mps,
                "timestamp_s": p.timestamp_s,
                "gps_accuracy_m": p.gps_accuracy_m,
                "signal_score": p.signal_score,
                "source_timestamp": p.source_timestamp,
            }
            if p.has_rf:
                row["rf"] = p.rf_dict()
            points.append(row)
        return {
            "schema_version": self.schema_version,
            "exported_at": self.exported_at,
            "source": self.source,
            "run": self.run,
            "trail": self.trail,
            "beacons": self.beacons,
            "checkpoints": self.checkpoints,
            "points": points,
            "timing_mode": self.timing_mode,
            "assumptions": self.assumptions,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "RouteExport":
        if value.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
            raise ValueError(
                f"Unsupported schema_version={value.get('schema_version')!r}; expected one of {SUPPORTED_SCHEMA_VERSIONS!r}"
            )
        points = [
            RoutePoint(
                index=int(p["index"]),
                latitude=float(p["latitude"]),
                longitude=float(p["longitude"]),
                speed_mps=None if p.get("speed_mps") is None else float(p["speed_mps"]),
                timestamp_s=None if p.get("timestamp_s") is None else float(p["timestamp_s"]),
                gps_accuracy_m=None if p.get("gps_accuracy_m") is None else float(p["gps_accuracy_m"]),
                signal_score=None if p.get("signal_score") is None else float(p["signal_score"]),
                source_timestamp=p.get("source_timestamp"),
                **rf_kwargs_from_dict(p.get("rf")),
            )
            for p in value.get("points", [])
        ]
        return cls(
            schema_version=SCHEMA_VERSION,
            exported_at=str(value["exported_at"]),
            source=dict(value.get("source", {})),
            run=dict(value.get("run", {})),
            trail=dict(value.get("trail", {})),
            points=points,
            timing_mode=str(value.get("timing_mode", "unknown")),
            assumptions=list(value.get("assumptions", [])),
            beacons=[dict(b) for b in value.get("beacons", [])],
            checkpoints=[dict(c) for c in value.get("checkpoints", [])],
        )
