import math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "simulator"))
from fsm import PumpFSM, IDLE, FILLING, FAULT, NO_RISE_TICKS, RECOVER_TICKS


def test_starts_idle_pump_off():
    f = PumpFSM(); assert f.state == IDLE and f.pump == 0

def test_pump_starts_below_20():
    f = PumpFSM(); f.update(50); assert f.state == IDLE
    f.update(19.9); assert f.state == FILLING and f.pump == 1

def test_hysteresis_pump_keeps_running_until_90():
    f = PumpFSM(); f.update(15)
    for lv in (30, 50, 70, 89.9): assert f.update(lv) == FILLING
    assert f.update(90) == IDLE and f.pump == 0

def test_no_chatter_between_20_and_90():
    f = PumpFSM()
    for lv in (25, 22, 21, 80, 40): assert f.update(lv) == IDLE   # stays off while draining from full

def test_dry_run_goes_to_fault():
    f = PumpFSM(); f.update(15)
    for _ in range(NO_RISE_TICKS): f.update(15.0)                  # pump on, level does not rise
    assert f.state == FAULT and f.pump == 0

def test_slow_but_rising_is_not_a_fault():
    f = PumpFSM(); lv = 10.0; f.update(lv)
    for _ in range(40): lv += 0.5; f.update(lv)
    assert f.state == FILLING

def test_invalid_sensor_values_are_fault_and_never_crash():
    for bad in (None, float("nan"), -1.0, 255.0, "abc", True):
        f = PumpFSM(); f.update(50)
        assert f.update(bad) == FAULT and f.pump == 0

def test_fault_recovers_after_valid_readings():
    f = PumpFSM(); f.update(None)
    for _ in range(RECOVER_TICKS - 1): f.update(60); assert f.state == FAULT
    f.update(60); assert f.state == IDLE

def test_fault_recovery_counter_resets_on_bad_value():
    f = PumpFSM(); f.update(None)
    for _ in range(RECOVER_TICKS - 1): f.update(60)
    f.update(None)
    for _ in range(RECOVER_TICKS - 1): f.update(60)
    assert f.state == FAULT
