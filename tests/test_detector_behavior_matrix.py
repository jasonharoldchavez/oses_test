"""Detector behavior, false-alarm, lifecycle, and isolation regression tests."""
from __future__ import annotations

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
            window_size=8, threshold_multiplier=2.5, min_std=0.1
        ),
        id="sma",
    ),
    pytest.param(
        "ewma",
        lambda: EWMADetector(
            alpha=0.5,
            threshold_multiplier=1.0,
            min_variance=0.01,
            variance_alpha=0.1,
        ),
        id="ewma",
    ),
    pytest.param(
        "standardized_cusum",
        lambda: StandardizedCUSUMDetector(
            burn_in=20, k=0.5, h=16.0, min_std=1e-6
        ),
        id="standardized-cusum",
    ),
]


def collect(detector, samples):
    outcomes = []
    for value in samples:
        alarm, score = detector.update(float(value))
        assert type(alarm) is bool
        assert type(score) is float and np.isfinite(score)
        outcomes.append((alarm, score))
    return outcomes


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
@pytest.mark.parametrize("seed", range(12), ids=lambda seed: f"quiet-seed-{seed:02d}")
def test_no_change_stream_stays_below_false_alarm_ceiling(detector_name, factory, seed):
    """Independent low-noise streams; tolerate at most one alarm per 300 samples."""
    rng = np.random.default_rng(8000 + seed)
    samples = rng.normal(0.0, 0.04, size=300)
    detector = factory()
    outcomes = collect(detector, samples)
    alarm_count = sum(alarm for alarm, _ in outcomes)
    assert alarm_count <= 1, (
        f"detector={detector_name}, no-change seed={seed}, "
        f"alarms={alarm_count}/300"
    )


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
@pytest.mark.parametrize("shift", [4.0, 8.0, 16.0], ids=["moderate", "large", "extreme"])
def test_sustained_positive_step_is_detected_with_bounded_delay(
    detector_name, factory, shift
):
    detector = factory()
    collect(detector, [0.0] * 40)
    post_change = collect(detector, [shift] * 8)
    detection_indices = [
        index for index, (alarm, _) in enumerate(post_change) if alarm
    ]
    assert detection_indices, (
        f"detector={detector_name}, shift={shift}: sustained positive step missed"
    )
    assert detection_indices[0] <= 2, (
        f"detector={detector_name}, shift={shift}: "
        f"first alarm delayed {detection_indices[0]} samples"
    )


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
def test_single_large_positive_spike_is_signalled(detector_name, factory):
    detector = factory()
    collect(detector, [0.0] * 40)
    alarm, score = detector.update(16.0)
    assert alarm is True, (
        f"detector={detector_name}: did not signal isolated large positive spike"
    )
    assert np.isfinite(score)


@pytest.mark.slow
@pytest.mark.parametrize("shift", [4.0, 8.0, 16.0], ids=["moderate", "large", "extreme"])
def test_standardized_cusum_detects_negative_shift(shift):
    detector = StandardizedCUSUMDetector(
        burn_in=20, k=0.5, h=5.0, min_std=1e-6
    )
    collect(detector, [0.0] * 30)
    alarm, score = detector.update(-shift)
    assert alarm is True
    assert np.isfinite(score)


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
def test_midstream_reset_matches_a_fresh_instance(detector_name, factory):
    detector = factory()
    # Contaminate every kind of state: calibration, score accumulators, and
    # rolling windows. Reset must discard this prefix completely.
    collect(detector, [0.0] * 35 + [12.0] * 9 + [-6.0] * 4)
    detector.reset()

    replay = [0.0] * 40 + [8.0] * 6 + [0.0] * 10
    after_reset = collect(detector, replay)
    fresh = collect(factory(), replay)
    assert after_reset == fresh, f"detector={detector_name}: reset leaked state"


@pytest.mark.slow
@pytest.mark.parametrize(("detector_name", "factory"), DETECTOR_CASES)
def test_interleaved_instances_are_isolated(detector_name, factory):
    left_stream = [0.0] * 35 + [8.0] * 15
    right_stream = [0.0] * 35 + [-8.0] * 15

    expected_left = collect(factory(), left_stream)
    expected_right = collect(factory(), right_stream)

    left = factory()
    right = factory()
    actual_left = []
    actual_right = []
    for left_value, right_value in zip(left_stream, right_stream):
        actual_left.append(left.update(left_value))
        actual_right.append(right.update(right_value))

    assert actual_left == expected_left, (
        f"detector={detector_name}: left instance changed when interleaved"
    )
    assert actual_right == expected_right, (
        f"detector={detector_name}: right instance changed when interleaved"
    )


def test_one_sample_sma_window_has_explicit_boundary_behavior():
    detector = SimpleMovingAverageDetector(
        window_size=1, threshold_multiplier=0.0, min_std=0.0
    )
    assert detector.update(1.0) == (False, 0.0)
    alarm, score = detector.update(2.0)
    assert alarm is True
    assert score == 1.0
