from chaosnet.experiments.profiles import (
    PRESET_PROFILES,
    interpolate_profile,
    seeded_random_profile,
)


def test_profile_interpolation_is_linear_between_points():
    profile = PRESET_PROFILES["Bad Wi-Fi"]
    impairment = interpolate_profile(profile, 7.5)
    assert impairment.latency_ms == 50
    assert impairment.loss_percent == 1


def test_random_profile_is_deterministic_for_seed():
    first = seeded_random_profile("CN-123")
    second = seeded_random_profile("CN-123")
    different = seeded_random_profile("CN-456")
    assert first.model_dump() == second.model_dump()
    assert first.model_dump() != different.model_dump()
