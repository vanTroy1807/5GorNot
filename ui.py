"""Single-screen network instrument. Canvas contains display only; controls are Tk buttons."""

import sys
import time
import tkinter as tk
from tkinter import messagebox

BG = "#101310"
PANEL = "#181d19"
LINE = "#303b32"
TEXT = "#e6eadf"
MUTED = "#899387"
GREEN = "#c4ed64"
AMBER = "#e7ad55"
RED = "#d97165"


class App:
    def __init__(self, monitor):
        self.monitor = monitor
        self.root = tk.Tk()
        self.root.title("5GorNot — traffic gate")
        self.root.configure(bg=BG)
        self.root.geometry("1000x760")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = []
        self.timeline = []
        self.state = None
        self.closing = False
        self.canvas = tk.Canvas(self.root, width=1000, height=682, bg=BG, highlightthickness=0)
        self.canvas.pack()
        bar = tk.Frame(self.root, bg=BG, height=74)
        bar.pack(fill="x", padx=30)
        self.start_button = self.button(bar, "START PROTECTION", lambda: self.monitor.command("start"), GREEN, BG)
        self.stop_button = self.button(bar, "STOP + RESTORE", lambda: self.monitor.command("stop"), PANEL, TEXT)
        self.restore_button = self.button(bar, "EMERGENCY RESTORE", lambda: self.monitor.command("restore"), BG, AMBER)
        self.start_button.pack(side="left", padx=(0, 10), pady=10)
        self.stop_button.pack(side="left", padx=(0, 10), pady=10)
        self.restore_button.pack(side="right", pady=10)
        self.root.after(100, self.tick)

    def button(self, parent, label, command, bg, fg):
        return tk.Button(parent, text=label, command=command, bg=bg, fg=fg,
                         activebackground=LINE, activeforeground=TEXT, relief="flat",
                         font=("DejaVu Sans Mono", 10, "bold"), padx=17, pady=11,
                         cursor="hand2", highlightthickness=1, highlightbackground=LINE)

    def close(self):
        if not self.closing:
            self.closing = True
            self.monitor.command("quit")

    def tick(self):
        while not self.monitor.updates.empty():
            item = self.monitor.updates.get_nowait()
            if item[0] == "reset":
                self.timeline = []
            elif item[0] == "event":
                self.events.insert(0, (item[1], item[2]))
                self.events = self.events[:5]
            elif item[0] == "state":
                old = self.state["network"] if self.state else None
                self.state = item[1]
                if self.state["network"] != old and self.state["active"]:
                    self.timeline.append((self.state["network"], time.monotonic()))
                    self.timeline = self.timeline[-48:]
            elif item[0] == "closed":
                self.root.destroy()
                return
            elif item[0] == "close_failed":
                self.closing = False
                messagebox.showerror("Traffic gate still active", "Firewall restoration failed. Use Emergency Restore or the recovery command in README before closing.")
        self.draw()
        self.root.after(250, self.tick)

    def t(self, x, y, text, size=11, color=TEXT, weight="normal", anchor="nw", family="DejaVu Sans Mono"):
        self.canvas.create_text(x, y, text=text, anchor=anchor, fill=color,
                                font=(family, size, weight))

    def rect(self, x1, y1, x2, y2, fill=PANEL, outline=""):
        self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline=outline)

    @staticmethod
    def duration(seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"

    def draw(self):
        c = self.canvas
        c.delete("all")
        s = self.state or {"active": False, "network": "UNKNOWN", "connected": False,
                           "gate": "UNKNOWN", "phase": "IDLE", "error": "",
                           "sub_id": None, "phone_id": None, "started": None, "stopped": None,
                           "network_since": time.monotonic(), "last_accounted": None, "durations": {"5G": 0, "LTE": 0},
                           "blocks": 0, "pending_start": None, "recovery_seconds": 10}
        now = time.monotonic()
        network = s["network"]
        gate = s["gate"]
        color = {"5G": GREEN, "LTE": RED, "UNKNOWN": AMBER, "DISCONNECTED": AMBER}.get(network, AMBER)
        self.t(30, 19, "5G", 25, GREEN, "bold", family="DejaVu Sans Mono")
        self.t(80, 27, "/ OR NOT", 15, TEXT, "bold")
        self.t(303, 29, "CELLULAR TRAFFIC INSTRUMENT   /   01", 10, MUTED)
        self.t(970, 29, "MONITORING" if s["active"] else "STANDBY", 10,
               GREEN if s["active"] else MUTED, anchor="ne")
        self.rect(30, 66, 970, 67, LINE)
        self.t(30, 84, "01  CELLULAR REPORT", 10, MUTED, "bold")
        self.t(625, 84, "02  TRAFFIC GATE", 10, MUTED, "bold")
        self.rect(30, 110, 603, 360)
        self.rect(615, 110, 970, 360)
        self.rect(30, 110, 36, 360, color)
        main_size = 94 if len(network) <= 3 else 42
        self.t(56, 133, network, main_size, color, "bold")
        self.t(56, 285, "ANDROID DISPLAY STATE", 10, MUTED)
        if s["active"]:
            self.t(307, 285, "FOR " + self.duration(now - s["network_since"]), 10, MUTED)
        self.t(56, 311, f"ADB  {'CONNECTED' if s['connected'] else 'OFFLINE'}", 12,
               GREEN if s["connected"] else AMBER, "bold")
        if s["sub_id"] is not None:
            self.t(56, 336, f"SUB {s['sub_id']}  /  PHONE {s['phone_id'] or '?'}", 10, MUTED)
        # Segment pattern follows reported state; it does not imply measured signal strength.
        for i in range(11):
            fill = color if network == "5G" and i < 9 else RED if network == "LTE" and i < 3 else LINE
            self.rect(440 + i * 13, 315 - (i % 4) * 12, 449 + i * 13, 348, fill)
        gate_color = RED if gate == "BLOCKED" else GREEN if gate == "OPEN" else AMBER
        self.t(640, 129, "OUTBOUND", 11, MUTED)
        self.t(640, 162, gate, 37 if gate != "UNKNOWN" else 31, gate_color, "bold")
        phase = s["phase"]
        if phase == "PENDING_UNBLOCK" and s["pending_start"] is not None:
            remaining = max(0, s["recovery_seconds"] - (now - s["pending_start"]))
            detail = f"RECOVERY IN {remaining:04.1f}S"
        elif phase == "ERROR":
            detail = "ACTION REQUIRED"
        elif gate == "BLOCKED":
            detail = "TRAFFIC HELD"
        elif s["active"]:
            detail = "TRAFFIC PASSING"
        else:
            detail = "PROTECTION OFF"
        self.t(640, 242, detail, 12, AMBER if phase in {"PENDING_UNBLOCK", "ERROR"} else MUTED, "bold")
        self.rect(640, 282, 944, 284, LINE)
        if gate == "BLOCKED":
            self.rect(640, 282, 944, 284, RED)
        elif gate == "OPEN":
            self.rect(640, 282, 944, 284, GREEN)
        self.t(640, 307, "WINDOWS DEFENDER FIREWALL" if sys.platform == "win32" else "NFTABLES  /  OUTPUT", 10, MUTED)
        self.t(30, 379, "03  SESSION COUNTERS", 10, MUTED, "bold")
        self.rect(30, 404, 970, 480)
        elapsed = ((now if s["active"] else s["stopped"] or now) - s["started"]) if s["started"] is not None else 0
        current = min(now - s["last_accounted"], 1) if s["active"] and s["last_accounted"] is not None else 0
        stats = [("SESSION", self.duration(elapsed)),
                 ("5G TIME", self.duration(s["durations"]["5G"] + (current if network == "5G" else 0))),
                 ("LTE TIME", self.duration(s["durations"]["LTE"] + (current if network == "LTE" else 0))),
                 ("BLOCK EVENTS", f"{s['blocks']:02}")]
        for i, (label, value) in enumerate(stats):
            x = 50 + i * 232
            self.t(x, 416, label, 10, MUTED)
            self.t(x, 439, value, 20, TEXT if i != 3 else RED, "bold")
            if i:
                self.rect(x - 20, 416, x - 19, 470, LINE)
        self.t(30, 499, "04  STATE TRACE", 10, MUTED, "bold")
        self.t(970, 499, "EVENTS  /  NOT THROUGHPUT", 9, MUTED, anchor="ne")
        self.rect(30, 524, 970, 563)
        for i in range(48):
            item = self.timeline[-48 + i] if i >= 48 - len(self.timeline) else None
            fill = {"5G": GREEN, "LTE": RED, "UNKNOWN": AMBER, "DISCONNECTED": AMBER}.get(item[0], LINE) if item else LINE
            self.rect(42 + i * 19, 535, 54 + i * 19, 551, fill)
        self.t(30, 581, "05  SYSTEM EVENTS", 10, MUTED, "bold")
        self.rect(30, 605, 970, 678)
        for i, (stamp, message) in enumerate(self.events[:3]):
            self.t(45, 613 + i * 19, stamp, 10, MUTED)
            self.t(145, 613 + i * 19, message[:91], 10,
                   RED if "error" in message.lower() else AMBER if "disconnected" in message.lower() else TEXT)
        if s["error"]:
            self.t(970, 583, s["error"][:80], 9, AMBER, anchor="ne")
        self.start_button.configure(state="disabled" if s["active"] else "normal",
                                    bg=LINE if s["active"] else GREEN,
                                    fg=MUTED if s["active"] else BG)
        self.stop_button.configure(state="normal" if s["active"] or gate == "BLOCKED" else "disabled")

    def run(self):
        self.root.mainloop()
