import copy, json, sys, pathlib, subprocess
ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "simulator"))
import pytest
from model import ModelStore, predict, health_check, sign_update

GOOD = {"version": 1, "w": [-9.39, -4.79, -1.42], "b": -5.23}


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    d = tmp_path_factory.mktemp("certs")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_certs.py"), str(d)], check=True, capture_output=True)
    return d


def msg(keys, version, model, tamper=False):
    sig = sign_update(str(keys / "ota_signing.key"), version, model)
    m = {"version": version, "model": copy.deepcopy(model), "sig": sig}
    if tamper: m["model"]["b"] += 1
    return m


def test_prediction_makes_sense():
    assert predict(GOOD, 95, 0, 0) < 0.1          # full tank
    assert predict(GOOD, 12, -2, 0) > 0.9         # nearly empty and draining
    assert predict(GOOD, 15, 1.5, 1) < 0.5        # low but pump is filling

def test_health_check_accepts_good_rejects_bad():
    assert health_check(GOOD)[0]
    assert not health_check({"w": [1, 2], "b": 0})[0]
    assert not health_check({"w": [float("nan"), 0, 0], "b": 0})[0]
    assert not health_check({"w": [9.39, 4.79, 1.42], "b": 5.23})[0]       # inverted behaviour

def test_good_update_is_applied_and_slot_flips(tmp_path, keys):
    s = ModelStore(str(tmp_path), GOOD); assert s.active_slot == "A"
    r, v = s.apply_update(str(keys / "ota_public.pem"), msg(keys, 2, {"w": GOOD["w"], "b": GOOD["b"] - 0.1}))
    assert (r, v) == ("applied", 2) and s.active_slot == "B" and s.model["version"] == 2

def test_tampered_update_rejected(tmp_path, keys):
    s = ModelStore(str(tmp_path), GOOD)
    r, _ = s.apply_update(str(keys / "ota_public.pem"), msg(keys, 2, GOOD, tamper=True))
    assert r == "rejected_signature" and s.active_slot == "A"

def test_replay_and_downgrade_rejected(tmp_path, keys):
    s = ModelStore(str(tmp_path), GOOD)
    assert s.apply_update(str(keys / "ota_public.pem"), msg(keys, 1, GOOD))[0] == "rejected_version"

def test_signed_but_broken_update_rolls_back(tmp_path, keys):
    s = ModelStore(str(tmp_path), GOOD)
    bad = {"w": [-w for w in GOOD["w"]], "b": -GOOD["b"]}
    r, _ = s.apply_update(str(keys / "ota_public.pem"), msg(keys, 5, bad))
    assert r == "rolled_back" and s.active_slot == "A" and s.model["version"] == 1

def test_garbage_message_does_not_crash(tmp_path, keys):
    s = ModelStore(str(tmp_path), GOOD)
    assert s.apply_update(str(keys / "ota_public.pem"), {"hello": 1})[0] == "rejected_format"
