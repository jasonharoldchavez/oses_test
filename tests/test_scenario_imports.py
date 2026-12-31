import math

from scenarios.generators import DynamicSensor
from streaming_guardian.detectors.framework_core import AbstractMeasurementLayer


def test_dynamic_sensor_imports_and_implements_measurement_contract():
    sensor = DynamicSensor(scale=0.0, drift=0.2, drift_type="gradual")

    assert isinstance(sensor, AbstractMeasurementLayer)
    values = [sensor.fetch_raw_data() for _ in range(52)]

    assert all(math.isfinite(value) for value in values)
    assert values[:50] == [10.0] * 50
    assert values[50] == 10.2
    assert values[51] == 10.4


def test_dynamic_sensor_step_change_occurs_at_defined_boundary():
    sensor = DynamicSensor(scale=0.0, drift=1.5, drift_type="step")
    values = [sensor.fetch_raw_data() for _ in range(50)]

    assert values[:49] == [10.0] * 49
    assert values[49] == 11.5
