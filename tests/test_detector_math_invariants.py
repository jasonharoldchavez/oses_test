"""Small, explicit recurrence tests for detector mathematics."""
import numpy as np
import pytest

from streaming_guardian.detectors import (
    AdaptiveCUSUMDetector,
    CUSUMDecisionEngine,
    EWMADetector,
    SimpleMovingAverageDetector,
    StandardizedCUSUMDetector,
)


def test_fixed_cusum_matches_hand_calculated_accumulator():
    detector = CUSUMDecisionEngine(threshold_h=3.0, noise_floor=1.0)
    assert detector.update(2.0) == (False, 1.0)
    assert detector.update(5.0) == (True, 5.0)
    detector.reset()
    assert detector.update(0.0) == (False, 0.0)


def test_sma_scores_current_sample_against_previous_window():
    detector = SimpleMovingAverageDetector(
        window_size=2, threshold_multiplier=2.0, min_std=0.0
    )
    assert detector.update(1.0) == (False, 0.0)
    assert detector.update(3.0) == (False, 0.0)
    alarm, score = detector.update(10.0)
    assert alarm is True
    assert score == pytest.approx(8.0)


def test_ewma_matches_hand_calculated_mean_and_residual():
    detector = EWMADetector(
        alpha=0.25,
        threshold_multiplier=100.0,
        min_variance=0.01,
        variance_alpha=0.5,
    )
    assert detector.update(0.0) == (False, 0.0)
    alarm, score = detector.update(4.0)
    assert alarm is False
    assert score == pytest.approx(3.0)
    assert detector.ewma == pytest.approx(1.0)
    assert detector.variance == pytest.approx(4.55)


def test_standardized_cusum_calibration_and_two_sided_recurrence():
    detector = StandardizedCUSUMDetector(
        burn_in=3, k=0.5, h=100.0, min_std=1e-6
    )
    for value in (1.0, 2.0, 3.0):
        assert detector.update(value) == (False, 0.0)

    assert detector.ready is True
    assert detector.baseline_mean == pytest.approx(2.0)
    assert detector.baseline_std == pytest.approx(1.0)

    # z=+2: positive CUSUM = 2 - 0.5 = 1.5
    assert detector.update(4.0) == (False, pytest.approx(1.5))
    # z=-2: negative CUSUM = 2 - 0.5 = 1.5
    assert detector.update(0.0) == (False, pytest.approx(1.5))


def test_adaptive_calibration_uses_only_burn_in_samples_and_reset_restarts_it():
    detector = AdaptiveCUSUMDetector(burn_in=3)
    for value in (1.0, 2.0, 3.0):
        assert detector.update(value) == (False, 0.0)

    expected_floor = float(np.mean([1.0, 2.0, 3.0]) + 0.5 * np.std([1.0, 2.0, 3.0]))
    assert detector.floor == pytest.approx(expected_floor)
    assert detector.step == 3

    detector.reset()
    assert detector.step == 0
    assert detector.tracker == 0.0
    assert detector.floor == 0.0
    assert len(detector.history) == 0
    assert detector.history.maxlen == 15  # Bounded rolling buffer after reset.


@pytest.mark.parametrize("bad_burn_in", [0, 1, -1, 2.5, True, "30", None])
def test_standardized_cusum_rejects_invalid_burn_in(bad_burn_in):
    with pytest.raises(ValueError):
        StandardizedCUSUMDetector(burn_in=bad_burn_in)
