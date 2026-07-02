from datetime import datetime

from firewall import do_block, do_unblock

LOG_FILE = "network.log"
CONFIRM_SECONDS = 10

IDLE = "IDLE"
PENDING_BLOCK = "PENDING_BLOCK"
BLOCKED = "BLOCKED"
PENDING_UNBLOCK = "PENDING_UNBLOCK"


def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(f"{datetime.now().strftime('%H:%M')} {msg}\n")


class StateMachine:

    def __init__(self):
        self.state = None
        self.pending_start = None

    def initialize(self, network):

        if network == "5G":
            self.state = IDLE

        else:
            self.state = PENDING_BLOCK
            self.pending_start = datetime.now()

            log("LTE detected")
            log("ENTER PENDING_BLOCK")

            print(
                f"[{self.pending_start.strftime('%H:%M:%S')}] "
                "LTE detected -> Entering PENDING_BLOCK"
            )

    def update(self, network):

        now = datetime.now()

        if self.state == IDLE:

            if network == "LTE":

                self.state = PENDING_BLOCK
                self.pending_start = now

                log("LTE detected")
                log("ENTER PENDING_BLOCK")

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    "LTE detected -> Entering PENDING_BLOCK"
                )

        elif self.state == PENDING_BLOCK:

            if network == "5G":

                elapsed = int((now - self.pending_start).total_seconds())

                self.state = IDLE

                log("ENTER IDLE")

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    f"5G detected after {elapsed}s -> Back to IDLE"
                )

            elif (now - self.pending_start).total_seconds() >= CONFIRM_SECONDS:

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    "LTE persisted for 10s -> Entering BLOCKED"
                )

                do_block()

                log("BLOCK")
                log("ENTER BLOCKED")

                self.state = BLOCKED

        elif self.state == BLOCKED:

            if network == "5G":

                self.state = PENDING_UNBLOCK
                self.pending_start = now

                log("5G detected")
                log("ENTER PENDING_UNBLOCK")

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    "5G detected -> Entering PENDING_UNBLOCK"
                )

        elif self.state == PENDING_UNBLOCK:

            if network == "LTE":

                elapsed = int((now - self.pending_start).total_seconds())

                self.state = BLOCKED

                log("ENTER BLOCKED")

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    f"LTE detected after {elapsed}s -> Back to BLOCKED"
                )

            elif (now - self.pending_start).total_seconds() >= CONFIRM_SECONDS:

                print(
                    f"[{now.strftime('%H:%M:%S')}] "
                    "5G persisted for 10s -> Entering IDLE"
                )

                do_unblock()

                log("UNBLOCK")
                log("ENTER IDLE")

                self.state = IDLE
