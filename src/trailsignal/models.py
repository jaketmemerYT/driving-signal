from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SCHEMA_VERSION = "trailsignal.route-export.v1"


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

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "exported_at": self.exported_at,
            "source": self.source,
            "run": self.run,
            "trail": self.trail,
            "points": [
                {
                    "index": p.index,
                    "latitude": p.latitude,
                    "longitude": p.longitude,
                    "speed_mps": p.speed_mps,
                    "timestamp_s": p.timestamp_s,
                    "gps_accuracy_m": p.gps_accuracy_m,
                    "signal_score": p.signal_score,
                    "source_timestamp": p.source_timestamp,
                }
                for p in self.points
            ],
            "timing_mode": self.timing_mode,
            "assumptions": self.assumptions,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "RouteExport":
        if value.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported schema_version={value.get('schema_version')!r}; expected {SCHEMA_VERSION!r}"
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
            )
            for p in value.get("points", [])
        ]
        return cls(
            schema_version=value["schema_version"],
            exported_at=str(value["exported_at"]),
            source=dict(value.get("source", {})),
            run=dict(value.get("run", {})),
            trail=dict(value.get("trail", {})),
            points=points,
            timing_mode=str(value.get("timing_mode", "unknown")),
            assumptions=list(value.get("assumptions", [])),
        )
