import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "bridge"))
from bridge import to_point

def test_telemetry_point():
    p = to_point("aq/node01/telemetry", b'{"level": 55.5, "state": "IDLE", "state_code": 0, "pump": 0, "empty_prob": 0.01, "model_ver": 1}')
    assert p == ("tank", {"node": "node01"}, {"pump": 0, "state_code": 0, "empty_prob": 0.01, "model_ver": 1, "level": 55.5})

def test_invalid_level_is_not_stored():
    p = to_point("aq/node01/telemetry", b'{"level": null, "state": "FAULT", "state_code": 2, "pump": 0, "empty_prob": 0.5, "model_ver": 1}')
    assert "level" not in p[2] and p[2]["state_code"] == 2

def test_status_and_ota_points():
    assert to_point("aq/node01/status", b"online")[2] == {"online": 1}
    assert to_point("aq/node01/status", b"offline")[2] == {"online": 0}
    assert to_point("aq/node01/ota_status", b'{"result":"applied","version":2,"active_version":2}')[1]["result"] == "applied"

def test_garbage_is_ignored():
    assert to_point("bad/topic", b"x") is None
    assert to_point("aq/n/telemetry", b"not json") is None
