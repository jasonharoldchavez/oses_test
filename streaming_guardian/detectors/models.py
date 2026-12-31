from collections import deque
import math
from numbers import Integral, Real

import numpy as np

from .framework_core import AbstractDecisionLayer


def _finite_real(value, name):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (Real, np.floating)):
        raise ValueError(f"{name} must be a finite real scalar.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite real scalar.")
    return result


class CUSUMDecisionEngine(AbstractDecisionLayer):
    """One-sided CUSUM using a fixed, caller-calibrated noise floor."""

    def __init__(self, threshold_h=4.605, noise_floor=10.8):
        self.h = _finite_real(threshold_h, "threshold_h")
        self.floor = _finite_real(noise_floor, "noise_floor")
        if self.h < 0:
            raise ValueError("threshold_h must be >= 0.")
        self.tracker = 0.0

    def reset(self):
        self.tracker = 0.0

    def update(self, isolated_signal):
        value = _finite_real(isolated_signal, "isolated_signal")
        self.tracker = max(0.0, self.tracker + value - self.floor)
        return bool(self.tracker > self.h), float(self.tracker)


class SimpleMovingAverageDetector(AbstractDecisionLayer):
    """Score each sample against the preceding bounded window."""

    def __init__(self, window_size=15, threshold_multiplier=2.5, min_std=0.1):
        if isinstance(window_size, bool) or not isinstance(window_size, Integral) or window_size < 1:
            raise ValueError("window_size must be an integer >= 1.")
        self.window_size = int(window_size)
        self.m = _finite_real(threshold_multiplier, "threshold_multiplier")
        self.min_std = _finite_real(min_std, "min_std")
        if self.m < 0 or self.min_std < 0:
            raise ValueError("threshold_multiplier and min_std must be >= 0.")
        self.history = deque(maxlen=self.window_size)

    def reset(self):
        self.history.clear()

    def update(self, signal):
        value = _finite_real(signal, "signal")
        if len(self.history) < self.window_size:
            self.history.append(value)
            return False, 0.0
        arr = np.asarray(self.history, dtype=float)
        mean = float(np.mean(arr))
        std = max(float(np.std(arr)), self.min_std)
        alarm = bool(value > mean + self.m * std)
        self.history.append(value)
        return alarm, float(value - mean)


class EWMADetector(AbstractDecisionLayer):
    """Upper-tail EWMA with independently configurable variance smoothing."""

    def __init__(self, alpha=0.15, threshold_multiplier=2.5,
                 min_variance=1e-6, variance_alpha=0.1):
        self.alpha = _finite_real(alpha, "alpha")
        self.m = _finite_real(threshold_multiplier, "threshold_multiplier")
        self.min_variance = _finite_real(min_variance, "min_variance")
        self.variance_alpha = _finite_real(variance_alpha, "variance_alpha")
        if not 0 < self.alpha <= 1:
            raise ValueError("alpha must be in (0, 1].")
        if self.m < 0 or self.min_variance < 0:
            raise ValueError("threshold_multiplier and min_variance must be >= 0.")
        if not 0 < self.variance_alpha <= 1:
            raise ValueError("variance_alpha must be in (0, 1].")
        self.ewma = None
        self.variance = max(0.1, self.min_variance)

    def reset(self):
        self.ewma = None
        self.variance = max(0.1, self.min_variance)

    def update(self, signal):
        value = _finite_real(signal, "signal")
        if self.ewma is None:
            self.ewma = value
            return False, 0.0
        self.ewma = self.alpha * value + (1.0 - self.alpha) * self.ewma
        diff = value - self.ewma
        self.variance = max(
            self.variance_alpha * diff**2
            + (1.0 - self.variance_alpha) * self.variance,
            self.min_variance,
        )
        limit = self.ewma + self.m * math.sqrt(self.variance)
        return bool(value > limit), float(diff)
