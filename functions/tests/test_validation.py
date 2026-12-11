from common.validation import validate_measurement

def good(**over):
    m = {"sensor_id": "temp-01", "sensor_type": "temperature", "value": 21.5, "unit": "°C",
         "location": {"lat": 49.84, "lon": 24.03}, "measured_at": "2026-12-11T12:00:00.123Z"}
    m.update(over)
    return m

def test_valid_message_normalizes_time():
    msg, errors = validate_measurement(good(measured_at="2026-12-11T14:00:00+02:00"))
    assert not errors
    assert msg["measured_at"] == "2026-12-11T12:00:00.000000Z"

def test_missing_and_wrong_fields_are_all_reported():
    _, errors = validate_measurement({"sensor_type": "nope", "value": "x"})
    fields = {e["field"] for e in errors}
    assert {"sensor_id", "sensor_type", "value", "unit", "location", "measured_at"} <= fields

def test_bool_and_nan_are_not_numbers():
    assert validate_measurement(good(value=True))[1]
    assert validate_measurement(good(value=float("nan")))[1]

def test_time_without_timezone_rejected():
    assert validate_measurement(good(measured_at="2026-12-11T12:00:00"))[1]

def test_coordinates_range():
    assert validate_measurement(good(location={"lat": 95, "lon": 0}))[1]

def test_camera_requires_object_key_in_own_prefix():
    cam = good(sensor_id="cam-01", sensor_type="camera", value=1000, unit="bytes")
    assert validate_measurement(cam)[1]
    assert validate_measurement({**cam, "object_key": "images/other/x.jpg"})[1]
    assert not validate_measurement({**cam, "object_key": "images/cam-01/x.jpg"})[1]

def test_object_key_forbidden_for_other_types():
    assert validate_measurement(good(object_key="images/temp-01/x.jpg"))[1]

def test_sensor_id_path_traversal_rejected():
    assert validate_measurement(good(sensor_id="../etc"))[1]
