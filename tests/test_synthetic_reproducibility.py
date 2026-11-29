from __future__ import annotations

from trailsignal.demo_data import synthetic_route_export
from trailsignal.scenario import ScenarioConfig, build_scenario
from trailsignal.signalgen import generate_observations


def test_observations_are_reproducible_with_seed() -> None:
    route_export = synthetic_route_export(32)
    scenario_a = build_scenario(route_export, ScenarioConfig(random_seed=1234))
    scenario_b = build_scenario(route_export, ScenarioConfig(random_seed=1234))
    obs_a = generate_observations(scenario_a)
    obs_b = generate_observations(scenario_b)
    assert len(obs_a) == len(obs_b)
    for a, b in zip(obs_a, obs_b):
        assert a.frame_index == b.frame_index
        assert (a.iq == b.iq).all()

