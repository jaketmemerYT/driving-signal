from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .signalgen import Observation
from .scenario import ScenarioConfig


@dataclass(slots=True)
class DetectionResult:
    frame_index: int
    score: float
    detected: bool


def _target_bin(sample_rate_hz: float, frame_samples: int, offset_hz: float) -> int:
    freqs = np.fft.fftfreq(frame_samples, d=1.0 / sample_rate_hz)
    return int(np.argmin(np.abs(freqs - offset_hz)))


def _energy_ratio(iq: np.ndarray, target_bin: int, exclusion: int = 2) -> float:
    spectrum = np.fft.fft(iq)
    power = np.abs(spectrum) ** 2
    target = power[target_bin]
    mask = np.ones_like(power, dtype=bool)
    lo = max(target_bin - exclusion, 0)
    hi = min(target_bin + exclusion + 1, power.size)
    mask[lo:hi] = False
    noise = float(np.mean(power[mask]))
    return float(target / max(noise, 1e-12))


def detect_energy(
    observations: list[Observation],
    cfg: ScenarioConfig,
    threshold_ratio: float = 1.4,
) -> list[DetectionResult]:
    target_bin = _target_bin(cfg.sample_rate_hz, cfg.frame_samples, cfg.beacon_offset_hz)
    results: list[DetectionResult] = []
    for obs in observations:
        ratio = _energy_ratio(obs.iq, target_bin)
        results.append(
            DetectionResult(
                frame_index=obs.frame_index,
                score=10.0 * math.log10(max(ratio, 1e-12)),
                detected=ratio >= threshold_ratio,
            )
        )
    return results


def detect_tone_matched(
    observations: list[Observation],
    cfg: ScenarioConfig,
    threshold_db: float = 2.5,
    smooth: float = 0.35,
) -> list[DetectionResult]:
    target_bin = _target_bin(cfg.sample_rate_hz, cfg.frame_samples, cfg.beacon_offset_hz)
    ema = 0.0
    out: list[DetectionResult] = []
    for obs in observations:
        ratio = _energy_ratio(obs.iq, target_bin=target_bin, exclusion=4)
        ratio_db = 10.0 * math.log10(max(ratio, 1e-12))
        ema = (1.0 - smooth) * ema + smooth * ratio_db
        out.append(
            DetectionResult(
                frame_index=obs.frame_index,
                score=ema,
                detected=ema >= threshold_db,
            )
        )
    return out
