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
