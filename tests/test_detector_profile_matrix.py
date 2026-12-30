"""300 distinct detector/profile regression cases.

Five public detector implementations are exercised against sixty deterministic
stream profiles spanning no-change, step, ramp, spikes, oscillation, heavy-tail,
variance-change, flat-segment, alternating, and short-burst behavior.

This is an invariant/reproducibility matrix. Detection power and false-alarm
behavior are assessed separately in test_detector_behavior_matrix.py.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from streaming_guardian.detectors import (
    AdaptiveCUSUMDetector,
    CUSUMDecisionEngine,
    EWMADetector,
    SimpleMovingAverageDetector,
    StandardizedCUSUMDetector,
)


DETECTOR_CASES = [
    pytest.param(
        "fixed_cusum",
        lambda: CUSUMDecisionEngine(threshold_h=4.6, noise_floor=0.5),
        id="fixed-cusum",
    ),
    pytest.param(
        "adaptive_cusum",
        lambda: AdaptiveCUSUMDetector(burn_in=30),
        id="adaptive-cusum",
    ),
    pytest.param(
        "sma",
        lambda: SimpleMovingAverageDetector(
            window_size=12, threshold_multiplier=3.0, min_std=0.1
        ),
        id="sma",
    ),
    pytest.param(
        "ewma",
        lambda: EWMADetector(
            alpha=0.2,
            threshold_multiplier=3.0,
            min_variance=0.1,
            variance_alpha=0.1,
        ),
        id="ewma",
    ),
    pytest.param(
        "standardized_cusum",
        lambda: StandardizedCUSUMDetector(
            burn_in=30, k=0.5, h=8.0, min_std=1e-6
        ),
        id="standardized-cusum",
    ),
]


PROFILE_FAMILIES = (
    "no_change",
    "positive_step",
    "negative_step",
    "gradual_ramp",
    "isolated_spikes",
    "oscillating_baseline",
    "heavy_tailed_noise",
    "heteroscedastic_noise",
    "flat_segments",
    "short_bursts",
)


def make_profile(seed: int) -> tuple[str, list[float]]:
    """Return a distinct, seeded profile with varied length and signal shape."""
    rng = np.random.default_rng(seed)
    family = PROFILE_FAMILIES[seed % len(PROFILE_FAMILIES)]
    length = 48 + ((seed * 37) % 177)
    noise = 0.02 + (seed % 7) * 0.025
    values = rng.normal(0.0, noise, size=length)
    change = max(8, length // 3 + seed % max(1, length // 5))
    amplitude = 0.5 + (seed % 6) * 0.7
    direction = -1.0 if seed % 2 else 1.0

    if family == "positive_step":
        values[change:] += amplitude
    elif family == "negative_step":
        values[change:] -= amplitude
    elif family == "gradual_ramp":
        values[change:] += np.linspace(
            0.0, direction * amplitude * 2.0, length - change
        )
    elif family == "isolated_spikes":
        count = min(1 + seed % 5, length - change)
        positions = rng.choice(
            np.arange(change, length), size=count, replace=False
        )
        values[positions] += direction * amplitude * 5.0
    elif family == "oscillating_baseline":
        phase = np.linspace(0.0, 8.0 * np.pi, length)
        values += amplitude * 0.35 * np.sin(phase)
    elif family == "heavy_tailed_noise":
        values = rng.standard_t(df=2.5, size=length) * noise
    elif family == "heteroscedastic_noise":
        values[change:] = rng.normal(
            0.0, noise * (3.0 + seed % 3), size=length - change
        )
    elif family == "flat_segments":
        values[:change] = 0.0
        end = min(length, change + 5 + seed % 13)
        values[change:end] = direction * amplitude
        values[end:] = 0.0
    elif family == "short_bursts":
        burst_length = min(2 + seed % 7, length - change)
        values[change:change + burst_length] += direction * amplitude * 4.0
    # no_change intentionally retains only its low-amplitude seeded noise.

    assert np.isfinite(values).all(), f"invalid generated profile seed={seed}"
    return family, values.astype(float).tolist()


def run_and_check(detector_name: str, seed: int, detector, samples: list[float]):
    """Run a profile and annotate failures with exact replay coordinates."""
    results = []
    for sample_index, sample in enumerate(samples):
        try:
            alarm, score = detector.update(sample)
        except Exception as exc:  # pragma: no cover - failure path carries context
            pytest.fail(
                f"detector={detector_name}, seed={seed}, "
                f"sample_index={sample_index}: update raised {exc!r}"
            )
        assert type(alarm) is bool, (
            f"detector={detector_name}, seed={seed}, "
            f"sample_index={sample_index}: alarm must be bool"
        )
        assert type(score) is float and np.isfinite(score), (
            f"detector={detector_name}, seed={seed}, "
            f"sample_index={sample_index}: score must be finite float"
        )
        if hasattr(detector, "history"):
            history = detector.history
            assert history.maxlen is not None, (
                f"detector={detector_name}, seed={seed}: unbounded history"
            )
            assert len(history) <= history.maxlen, (
                f"detector={detector_name}, seed={seed}, "
                f"sample_index={sample_index}: history exceeded maxlen"
            )
        results.append((alarm, score))
    return results


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
@pytest.mark.parametrize("seed", range(60), ids=lambda seed: f"profile-{seed:02d}")
def test_detector_invariants_and_reset_replay(detector_name, factory, seed, record_property):
    """Five detector families × sixty different profiles = 300 real cases."""
    family, samples = make_profile(seed)
    started = time.perf_counter()

    detector = factory()
    first_results = run_and_check(detector_name, seed, detector, samples)

    # Reset in the same process and replay the identical profile. This checks
    # that calibration, accumulators, rolling windows, and counters are reset.
    detector.reset()
    replay_results = run_and_check(detector_name, seed, detector, samples)

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    record_property("profile_family", family)
    record_property("profile_seed", seed)
    record_property("sample_count", len(samples))
    record_property("elapsed_ms", round(elapsed_ms, 3))
    assert replay_results == first_results, (
        f"detector={detector_name}, family={family}, seed={seed}: "
        "output changed after reset/replay"
    )
