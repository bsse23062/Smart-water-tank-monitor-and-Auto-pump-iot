"""Pump controller: a deterministic Finite State Machine (no sleeps, no wall-clock, easy to test).

States
  IDLE    pump OFF, waiting
  FILLING pump ON, tank filling
  FAULT   pump OFF (safe state): invalid sensor value, or pump ran but level did not rise (dry run)

Rules
  IDLE    -> FILLING  when level < LOW (20 %)
  FILLING -> IDLE     when level >= HIGH (90 %)           (gap 20..90 = hysteresis, stops relay chatter)
  FILLING -> FAULT    when level rose < MIN_RISE over NO_RISE_TICKS ticks (dry-run / pump failure)
  any     -> FAULT    when the sensor value is invalid (None, NaN, <0, >100)
  FAULT   -> IDLE     after RECOVER_TICKS consecutive valid readings
"""
import math

IDLE, FILLING, FAULT = "IDLE", "FILLING", "FAULT"
LOW, HIGH = 20.0, 90.0
NO_RISE_TICKS, MIN_RISE = 15, 2.0
RECOVER_TICKS = 10
STATE_CODE = {IDLE: 0, FILLING: 1, FAULT: 2}


def is_valid(level):
    return (isinstance(level, (int, float)) and not isinstance(level, bool)
            and not math.isnan(level) and 0.0 <= level <= 100.0)


class PumpFSM:
    def __init__(self):
        self.state = IDLE
        self._win_start = 0.0
        self._win_ticks = 0
        self._ok_ticks = 0

    @property
    def pump(self):
        return 1 if self.state == FILLING else 0

    def update(self, level):
        valid = is_valid(level)
        if self.state == FAULT:
            self._ok_ticks = self._ok_ticks + 1 if valid else 0
            if self._ok_ticks >= RECOVER_TICKS:
                self.state, self._ok_ticks = IDLE, 0
            return self.state
        if not valid:
            self.state, self._ok_ticks = FAULT, 0
        elif self.state == IDLE:
            if level < LOW:
                self.state, self._win_start, self._win_ticks = FILLING, level, 0
        elif self.state == FILLING:
            if level >= HIGH:
                self.state = IDLE
            else:
                self._win_ticks += 1
                if self._win_ticks >= NO_RISE_TICKS:
                    if level - self._win_start < MIN_RISE:
                        self.state, self._ok_ticks = FAULT, 0
                    else:
                        self._win_start, self._win_ticks = level, 0
        return self.state
