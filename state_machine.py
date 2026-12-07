"""Immediate LTE block; stable 5G recovery. All times are monotonic."""

import time

from firewall import do_block, do_unblock, is_blocked, FirewallError

IDLE = "IDLE"
BLOCKED = "BLOCKED"
PENDING_UNBLOCK = "PENDING_UNBLOCK"
ERROR = "ERROR"


class StateMachine:
    def __init__(self, recovery_seconds=10, event=None, clock=time.monotonic):
        self.recovery_seconds = recovery_seconds
        self.event = event or (lambda message: None)
        self.clock = clock
        self.state = IDLE
        self.gate = "UNKNOWN"
        self.error = None
        self.pending_start = None
        self.sub_id = None
        self.block_events = 0

    def _failure(self, exc):
        message = str(exc)
        if message != self.error:
            self.event(f"Firewall error: {message}")
        self.error = message
        self.state = ERROR
        try:
            self.gate = "BLOCKED" if is_blocked() else "OPEN"
        except FirewallError:
            self.gate = "UNKNOWN"

    def observe(self, network, sub_id=None):
        now = self.clock()
        if sub_id != self.sub_id:
            self.sub_id = sub_id
            self.pending_start = None
            if sub_id is not None:
                self.event(f"Active data SIM: subscription {sub_id}")
        try:
            actual = "BLOCKED" if is_blocked() else "OPEN"
            if self.gate != "UNKNOWN" and actual != self.gate:
                self.event(f"Firewall changed outside application: {actual}")
            self.gate = actual
            self.error = None
            if network == "LTE":
                self.pending_start = None
                if self.gate == "OPEN":
                    do_block()
                    self.gate = "BLOCKED"
                    self.block_events += 1
                    self.event("LTE detected · traffic blocked")
            elif network == "5G" and self.gate == "BLOCKED":
                if self.pending_start is None:
                    self.pending_start = now
                    self.event("5G detected · recovery pending")
                elif now - self.pending_start >= self.recovery_seconds:
                    do_unblock()
                    self.gate = "OPEN"
                    self.pending_start = None
                    self.event("Stable 5G · traffic restored")
            else:
                self.pending_start = None
            self.state = (PENDING_UNBLOCK if self.pending_start is not None else
                          BLOCKED if self.gate == "BLOCKED" else IDLE)
        except FirewallError as exc:
            self._failure(exc)
        return self.state

    def release(self):
        try:
            do_unblock()
            self.gate = "OPEN"
            self.state = IDLE
            self.pending_start = None
            self.error = None
            self.event("Traffic restored")
            return True
        except FirewallError as exc:
            self._failure(exc)
            return False
