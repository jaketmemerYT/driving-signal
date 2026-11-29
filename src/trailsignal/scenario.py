from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import math

import numpy as np

from .models import RouteExport


EARTH_RADIUS_M = 6_371_000.0


@dataclass(slots=True)
class ScenarioConfig:
    random_seed: int = 20261128
    sample_rate_hz: int = 4096
    frame_samples: int = 2048
    center_frequency_hz: float = 433_920_000.0
    beacon_offset_hz: float = 210.0
    interferer_offset_hz: float = 670.0
    beacon_power_reference: float = 120.0
    path_loss_exponent: float = 2.2
    noise_sigma: float = 0.45
    interferer_gain: float = 2.8
    interferer_leakage_gain: float = 0.22
    beacon_start_ratio: float = 0.12
    beacon_end_ratio: float = 0.88
    fade_start_ratio: float = 0.40
    fade_end_ratio: float = 0.58
    fade_depth_db: float = 12.0
    interferer_start_ratio: float = 0.04
    interferer_end_ratio: float = 0.22
    interferer_second_start_ratio: float = 0.50
    interferer_second_end_ratio: float = 0.80
    unavailable_start_ratio: float = 0.86
    unavailable_end_ratio: float = 0.92


@dataclass(slots=True)
class ScenarioFrame:
    index: int
    timestamp_s: float
    latitude: float
    longitude: float
    distance_to_beacon_m: float
    beacon_active: bool
    interferer_active: bool
    receiver_available: bool
    beacon_amplitude: float
    noise_sigma: float


@dataclass(slots=True)
class Scenario:
    config: ScenarioConfig
    route_export: RouteExport
    beacon_latitude: float
    beacon_longitude: float
    frames: list[ScenarioFrame]
    assumptions: list[str]


def _to_xy_m(lat: float, lon: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    o_lat = math.radians(origin_lat)
    o_lon = math.radians(origin_lon)
    x = (lon_rad - o_lon) * math.cos((lat_rad + o_lat) * 0.5) * EARTH_RADIUS_M
    y = (lat_rad - o_lat) * EARTH_RADIUS_M
    return x, y


def _pick_beacon_location(route_export: RouteExport) -> tuple[float, float]:
    trail_start = route_export.trail.get("start_coords")
    if isinstance(trail_start, dict) and "latitude" in trail_start and "longitude" in trail_start:
        return float(trail_start["latitude"]), float(trail_start["longitude"])
    first = route_export.points[0]
    return first.latitude, first.longitude


def _segment_ratio(index: int, total: int) -> float:
    if total <= 1:
        return 0.0
    return float(index) / float(total - 1)


def build_scenario(route_export: RouteExport, config: ScenarioConfig | None = None) -> Scenario:
    if not route_export.points:
        raise ValueError("Route export has no points.")
    cfg = config or ScenarioConfig()
    beacon_lat, beacon_lon = _pick_beacon_location(route_export)
    fade_multiplier = 10 ** (-cfg.fade_depth_db / 20.0)
    frames: list[ScenarioFrame] = []
    assumptions = list(route_export.assumptions)
    assumptions.extend(
        [
            f"Baseband center frequency metadata: {cfg.center_frequency_hz:.0f} Hz.",
            f"Path loss model is synthetic with exponent {cfg.path_loss_exponent:.2f}.",
            "Beacon activity is simulated and independent from detector outputs.",
        ]
    )

    for idx, point in enumerate(route_export.points):
        ratio = _segment_ratio(idx, len(route_export.points))
        x, y = _to_xy_m(point.latitude, point.longitude, beacon_lat, beacon_lon)
        d = max(math.hypot(x, y), 1.0)
        beacon_active = cfg.beacon_start_ratio <= ratio <= cfg.beacon_end_ratio
        beacon_amplitude = cfg.beacon_power_reference / (d ** (cfg.path_loss_exponent / 2.0))

        if beacon_active and cfg.fade_start_ratio <= ratio <= cfg.fade_end_ratio:
            beacon_amplitude *= fade_multiplier

        interferer_active = (
            (cfg.interferer_start_ratio <= ratio <= cfg.interferer_end_ratio)
            or (cfg.interferer_second_start_ratio <= ratio <= cfg.interferer_second_end_ratio)
        )
        receiver_available = not (cfg.unavailable_start_ratio <= ratio <= cfg.unavailable_end_ratio)

        frames.append(
            ScenarioFrame(
                index=idx,
                timestamp_s=float(point.timestamp_s if point.timestamp_s is not None else idx),
                latitude=point.latitude,
                longitude=point.longitude,
                distance_to_beacon_m=d,
                beacon_active=beacon_active,
                interferer_active=interferer_active,
                receiver_available=receiver_available,
                beacon_amplitude=beacon_amplitude,
                noise_sigma=cfg.noise_sigma,
            )
        )

    return Scenario(
        config=cfg,
        route_export=route_export,
        beacon_latitude=beacon_lat,
        beacon_longitude=beacon_lon,
        frames=frames,
        assumptions=assumptions,
    )


def scenario_metadata(scenario: Scenario) -> dict[str, Any]:
    cfg = scenario.config
    return {
        "random_seed": cfg.random_seed,
        "sample_rate_hz": cfg.sample_rate_hz,
        "frame_samples": cfg.frame_samples,
        "center_frequency_hz": cfg.center_frequency_hz,
        "beacon_offset_hz": cfg.beacon_offset_hz,
        "interferer_offset_hz": cfg.interferer_offset_hz,
        "interferer_leakage_gain": cfg.interferer_leakage_gain,
        "noise_sigma": cfg.noise_sigma,
        "path_loss_exponent": cfg.path_loss_exponent,
        "beacon_start_ratio": cfg.beacon_start_ratio,
        "beacon_end_ratio": cfg.beacon_end_ratio,
        "fade_depth_db": cfg.fade_depth_db,
    }
