import numpy as np
import pytest

from streaming_guardian.detectors import (
    AbstractDecisionLayer, AdaptiveCUSUMDetector, CUSUMDecisionEngine,
    EWMADetector, SimpleMovingAverageDetector, StandardizedCUSUMDetector,
)


@pytest.mark.parametrize("factory", [
    CUSUMDecisionEngine,
    lambda: SimpleMovingAverageDetector(window_size=2),
    EWMADetector,
    lambda: AdaptiveCUSUMDetector(burn_in=2),
    lambda: StandardizedCUSUMDetector(burn_in=2),
])
def test_all_public_detectors_share_lifecycle_and_result_contract(factory):
    detector = factory()
    assert isinstance(detector, AbstractDecisionLayer)
    alarm, score = detector.update(np.float64(1.0))
    assert type(alarm) is bool and type(score) is float
    detector.reset()


def test_adaptive_history_is_bounded_and_resettable():
    detector = AdaptiveCUSUMDetector(burn_in=2)
    for value in range(500):
        alarm, score = detector.update(np.float64(value))
        assert type(alarm) is bool and type(score) is float
        assert len(detector.history) <= 15
    detector.reset()
    assert detector.step == 0 and detector.tracker == 0.0
    assert len(detector.history) == 0


def test_adaptive_history_shrinks_after_large_burn_in_and_reset_restores_capacity():
    burn_in = 40
    detector = AdaptiveCUSUMDetector(burn_in=burn_in)

    for _ in range(burn_in):
        alarm, score = detector.update(10.0)
        assert alarm is False and score == 0.0

    assert detector.step == burn_in
    assert detector.history.maxlen == 15
    assert len(detector.history) == 15

    for _ in range(100):
        detector.update(10.0)
    assert detector.history.maxlen == 15
    assert len(detector.history) == 15

    detector.reset()
    assert detector.history.maxlen == burn_in
    assert len(detector.history) == 0

    for _ in range(burn_in):
        detector.update(10.0)
    assert detector.history.maxlen == 15
    assert len(detector.history) == 15


def test_package_root_reexports_same_detector_objects():
    import streaming_guardian as package
    import streaming_guardian.detectors as detectors

    assert package.__all__ == detectors.__all__
    for name in detectors.__all__:
        assert getattr(package, name) is getattr(detectors, name)


def test_fixed_cusum_detects_upward_step_and_reset_clears_accumulator():
    detector = CUSUMDecisionEngine(threshold_h=2.0, noise_floor=10.0)
    alarm, score = detector.update(13.0)
    assert alarm is True and score == 3.0

    detector.reset()
    assert detector.tracker == 0.0
    assert detector.update(10.0) == (False, 0.0)


def test_sma_detects_step_and_reset_clears_window():
    detector = SimpleMovingAverageDetector(
        window_size=2, threshold_multiplier=1.0, min_std=0.0
    )
    assert detector.update(1.0) == (False, 0.0)
    assert detector.update(1.0) == (False, 0.0)
    assert detector.update(10.0) == (True, 9.0)

    detector.reset()
    assert len(detector.history) == 0
    assert detector.update(1.0) == (False, 0.0)


def test_ewma_detects_step_and_reset_restores_seed_state():
    detector = EWMADetector(
        alpha=0.5, threshold_multiplier=1.0,
        min_variance=0.1, variance_alpha=0.1,
    )
    assert detector.update(0.0) == (False, 0.0)
    assert detector.update(0.0) == (False, 0.0)
    alarm, score = detector.update(10.0)
    assert alarm is True and score == 5.0

    detector.reset()
    assert detector.ewma is None
    assert detector.variance == 0.1
    assert detector.update(0.0) == (False, 0.0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True, np.bool_(True), None, "x"])
def test_invalid_values_do_not_mutate_each_detector(bad):
    for detector in (CUSUMDecisionEngine(), SimpleMovingAverageDetector(2),
                     EWMADetector(), AdaptiveCUSUMDetector(2),
                     StandardizedCUSUMDetector(2)):
        detector.update(1.0)
        before = repr(detector.__dict__)
        with pytest.raises(ValueError):
            detector.update(bad)
        assert repr(detector.__dict__) == before


def test_sma_uses_prior_window_and_bounds_memory():
    detector = SimpleMovingAverageDetector(3, threshold_multiplier=2.0)
    for value in (1.0, 1.0, 1.0):
        assert detector.update(value) == (False, 0.0)
    assert detector.update(10.0) == (True, 9.0)
    for value in range(100):
        detector.update(float(value))
        assert len(detector.history) <= 3


def test_ewma_variance_floor_applies_on_seed_and_reset():
    detector = EWMADetector(min_variance=2.0)
    assert detector.variance == 2.0
    detector.update(3.0)
    detector.reset()
    assert detector.variance == 2.0 and detector.ewma is None


def test_submodule_imports_are_safe():
    import streaming_guardian.detectors.framework_core
    import streaming_guardian.detectors.models
    import streaming_guardian.detectors.standardized_cusum
