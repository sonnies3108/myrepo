import pytest

from common.processing import process
from common.validation import validate_measurement

def msg(stype, value, unit, **extra):
    m = {"sensor_id": "s1", "sensor_type": stype, "value": value, "unit": unit,
         "location": {"lat": 1, "lon": 2}, "measured_at": "2026-12-11T12:00:00Z",
         "message_id": "11111111-1111-4111-8111-111111111111",
         "received_at": "2026-12-11T12:00:01Z", **extra}
    return msg_ok(m)

def msg_ok(m):
    cleaned, errors = validate_measurement(m)
    assert not errors, errors
    cleaned["received_at"] = m["received_at"]
    return cleaned

def test_fahrenheit_converted_to_celsius():
    r = process(msg("temperature", 212.0, "F"), None)
    assert r["value"] == 100.0 and r["unit"] == "°C" and r["raw_unit"] == "F"
    assert r["is_anomaly"] and r["anomaly_reason"] == "out_of_range"

def test_kelvin_and_normal_value():
    r = process(msg("temperature", 293.15, "K"), None)
    assert r["value"] == 20.0 and not r["is_anomaly"] and r["delta"] is None

def test_temperature_spike_detected_by_delta():
    r = process(msg("temperature", 30.0, "°C"), 20.0)
    assert r["delta"] == 10.0 and r["anomaly_reason"] == "spike"

def test_humidity_ratio_converted_and_range_checked():
    assert process(msg("humidity", 0.55, "ratio"), None)["value"] == 55.0
    assert process(msg("humidity", 105, "%"), None)["anomaly_reason"] == "out_of_range"

def test_light_klx_to_lux():
    assert process(msg("light", 2.5, "klx"), None)["value"] == 2500.0

def test_light_spike():
    assert process(msg("light", 60000, "lx"), 500)["anomaly_reason"] == "spike"

def test_combined_reasons():
    r = process(msg("humidity", 150, "%"), 50)
    assert r["anomaly_reason"] == "out_of_range,spike"

def test_unknown_unit_raises():
    with pytest.raises(ValueError):
        process(msg("temperature", 1, "parsec"), None)

def test_camera_uses_real_object_size():
    m = msg("camera", 5, "bytes", object_key="images/s1/a.jpg")
    r = process(m, None, object_size=lambda key: 123456)
    assert r["value"] == 123456.0 and not r["is_anomaly"] and r["object_key"] == "images/s1/a.jpg"

def test_camera_missing_object_raises():
    def missing(key):
        raise ValueError("not found")
    with pytest.raises(ValueError):
        process(msg("camera", 5, "bytes", object_key="images/s1/a.jpg"), None, object_size=missing)
