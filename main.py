"""Desktop entry point and background monitor."""

import queue
import threading
import time
from datetime import datetime

from detector import detect, DetectorError
from firewall import is_blocked, FirewallError
from state_machine import StateMachine
from ui import App


class Monitor:
    def __init__(self):
        self.commands = queue.Queue()
        self.updates = queue.Queue()
        self.machine = StateMachine(event=self.event)
        self.active = False
        self.network = "UNKNOWN"
        self.sub_id = None
        self.phone_id = None
        self.connected = False
        self.started = None
        self.stopped = None
        self.network_since = time.monotonic()
        self.durations = {"5G": 0.0, "LTE": 0.0}
        self.last_poll = None
        self.last_accounted = None
        self.message = ""
        threading.Thread(target=self.run, daemon=True).start()

    def event(self, message):
        self.updates.put(("event", datetime.now().strftime("%H:%M:%S"), message))

    def snapshot(self):
        self.updates.put(("state", {
            "active": self.active, "network": self.network, "connected": self.connected,
            "gate": self.machine.gate, "phase": self.machine.state,
            "error": self.machine.error or self.message, "sub_id": self.sub_id,
            "phone_id": self.phone_id, "started": self.started, "stopped": self.stopped,
            "network_since": self.network_since, "last_accounted": self.last_accounted, "durations": self.durations.copy(),
            "blocks": self.machine.block_events, "pending_start": self.machine.pending_start,
            "recovery_seconds": self.machine.recovery_seconds,
        }))

    def command(self, action):
        self.commands.put(action)

    def run(self):
        try:
            self.machine.gate = "BLOCKED" if is_blocked() else "OPEN"
        except FirewallError as exc:
            self.machine._failure(exc)
        self.snapshot()
        while True:
            try:
                action = self.commands.get(timeout=0.2)
            except queue.Empty:
                action = None
            if action == "start":
                if not self.active:
                    self.active = True
                    self.started = time.monotonic()
                    self.stopped = None
                    self.durations = {"5G": 0.0, "LTE": 0.0}
                    self.machine.block_events = 0
                    self.machine.sub_id = None
                    self.machine.pending_start = None
                    self.network = "UNKNOWN"
                    self.connected = False
                    self.network_since = self.started
                    self.updates.put(("reset",))
                    self.last_poll = None
                    self.last_accounted = time.monotonic()
                    self.event("Protection started")
            elif action in {"stop", "restore", "quit"}:
                if self.active and self.last_accounted is not None and self.network in self.durations:
                    self.durations[self.network] += min(time.monotonic() - self.last_accounted, 2)
                self.active = False
                self.stopped = time.monotonic() if self.started is not None else None
                self.network = "UNKNOWN"
                self.connected = False
                self.sub_id = None
                self.phone_id = None
                if self.machine.release():
                    if action == "quit":
                        self.updates.put(("closed",))
                        return
                    self.event("Protection stopped" if action == "stop" else "Emergency restore completed")
                elif action == "quit":
                    self.updates.put(("close_failed",))
                self.snapshot()
            if self.active and (self.last_poll is None or time.monotonic() - self.last_poll >= 1):
                self.last_poll = time.monotonic()
                try:
                    network, sub_id, phone_id = detect()
                    connected = True
                    self.message = "" if phone_id is not None else "Active data SIM could not be resolved"
                except DetectorError as exc:
                    network, sub_id, phone_id, connected = "DISCONNECTED", None, None, False
                    self.message = str(exc)
                now = time.monotonic()
                if self.last_accounted is not None and self.network in self.durations:
                    self.durations[self.network] += min(now - self.last_accounted, 2)
                self.last_accounted = now
                if network != self.network:
                    self.network = network
                    self.network_since = now
                    self.event(f"Network: {network}")
                if connected != self.connected:
                    self.connected = connected
                    self.event("ADB connected" if connected else "ADB disconnected")
                self.sub_id, self.phone_id = sub_id, phone_id
                self.machine.observe(network, sub_id)
                self.snapshot()
            elif action:
                self.snapshot()


if __name__ == "__main__":
    App(Monitor()).run()
