import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import emulator

def cfg(**over):
    c = {"base_url": "http://x", "api_key": "k", "run_seconds": 0, "log_interval_seconds": 5,
         "max_in_flight": 10,
         "sensors": [{"sensor_id": "t", "sensor_type": "temperature", "interval_ms": 20, "lat": 1, "lon": 2}]}
    c.update(over)
    return c

def test_valid_config_passes():
    emulator.validate_config(cfg())

@pytest.mark.parametrize("ms", [19, 101, 0])
def test_scalar_interval_out_of_range(ms):
    c = cfg()
    c["sensors"][0]["interval_ms"] = ms
    with pytest.raises(SystemExit):
        emulator.validate_config(c)

def test_camera_interval_range():
    c = cfg(sensors=[{"sensor_id": "c", "sensor_type": "camera", "interval_ms": 5000, "lat": 1, "lon": 2}])
    with pytest.raises(SystemExit):
        emulator.validate_config(c)

def test_missing_key_and_bad_url():
    with pytest.raises(SystemExit):
        emulator.validate_config(cfg(api_key=""))
    with pytest.raises(SystemExit):
        emulator.validate_config(cfg(base_url="localhost:8080"))

def test_signal_stays_in_physical_bounds_without_spikes():
    s = emulator.Signal("temperature", spike_probability=0)
    assert all(15 <= s.next() <= 30 for _ in range(2000))

def test_jpeg_is_small_enough():
    assert 1000 < len(emulator.make_jpeg("test")) < 1024 * 1024
