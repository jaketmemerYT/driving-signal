from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .scenario import Scenario


@dataclass(slots=True)
class Observation:
    frame_index: int
    iq: np.ndarray
    beacon_active: bool
    interferer_active: bool
    receiver_available: bool
    timestamp_s: float


def _tone(sample_rate: float, frame_samples: int, offset_hz: float, amplitude: float, phase0: float) -> np.ndarray:
    t = np.arange(frame_samples, dtype=np.float64) / sample_rate
    phase = 2 * np.pi * offset_hz * t + phase0
    return amplitude * np.exp(1j * phase)


def generate_observations(scenario: Scenario) -> list[Observation]:
    cfg = scenario.config
    rng = np.random.default_rng(cfg.random_seed)
    observations: list[Observation] = []

    for frame in scenario.frames:
        noise = (
            rng.normal(0.0, frame.noise_sigma, cfg.frame_samples)
            + 1j * rng.normal(0.0, frame.noise_sigma, cfg.frame_samples)
        ) / np.sqrt(2.0)
        iq = noise.astype(np.complex128)

        if frame.beacon_active:
            iq += _tone(
                sample_rate=cfg.sample_rate_hz,
                frame_samples=cfg.frame_samples,
                offset_hz=cfg.beacon_offset_hz,
                amplitude=frame.beacon_amplitude,
                phase0=rng.uniform(0, 2 * np.pi),
            )

        if frame.interferer_active:
            iq += _tone(
                sample_rate=cfg.sample_rate_hz,
                frame_samples=cfg.frame_samples,
                offset_hz=cfg.interferer_offset_hz,
                amplitude=frame.beacon_amplitude * cfg.interferer_gain,
                phase0=rng.uniform(0, 2 * np.pi),
            )
            iq += _tone(
                sample_rate=cfg.sample_rate_hz,
                frame_samples=cfg.frame_samples,
                offset_hz=cfg.beacon_offset_hz + 18.0,
                amplitude=frame.beacon_amplitude * cfg.interferer_gain * cfg.interferer_leakage_gain,
                phase0=rng.uniform(0, 2 * np.pi),
            )

        observations.append(
            Observation(
                frame_index=frame.index,
                iq=iq,
                beacon_active=frame.beacon_active,
                interferer_active=frame.interferer_active,
                receiver_available=frame.receiver_available,
                timestamp_s=frame.timestamp_s,
            )
        )
    return observations
