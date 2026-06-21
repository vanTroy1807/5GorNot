import subprocess
import time
from datetime import datetime

LOG_FILE = "network.log"
CONFIRM_SECONDS = 10

def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(f"{datetime.now().strftime('%H:%M')} {msg}\n")

IDLE = "IDLE"
PENDING_BLOCK = "PENDING_BLOCK"
BLOCKED = "BLOCKED"
PENDING_UNBLOCK = "PENDING_UNBLOCK"


def get_data_sub_id():
    return subprocess.check_output(
        ["adb", "shell", "settings", "get", "global", "multi_sim_data_call"],
        text=True
    ).strip()


def resolve_phone_id(sub_id):
    output = subprocess.check_output(
        ["adb", "shell", "dumpsys", "telephony.registry"],
        text=True
    )

    for line in output.splitlines():
        if f"subId={sub_id}" in line:
            parts = [p for p in line.split() if p.startswith("phoneId=")]
            if parts:
                return parts[0].split("=")[1]
    return None


def get_network_state(target_phone_id):
    output = subprocess.check_output(
        ["adb", "shell", "dumpsys", "telephony.registry"],
        text=True
    )

    in_target = False
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("Phone Id="):
            in_target = stripped.split("=")[1] == target_phone_id
        elif in_target and "mTelephonyDisplayInfo=" in stripped:
            return "5G" if "overrideNetwork=NR_NSA" in stripped else "LTE"

    return "LTE"


def do_block():
    log("BLOCK")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] BLOCK DOWNLOADS")


def do_unblock():
    log("UNBLOCK")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] UNBLOCK DOWNLOADS")


data_sub_id = get_data_sub_id()
data_phone_id = resolve_phone_id(data_sub_id)
log(f"Monitoring data SIM on phoneId={data_phone_id}")

start_net = get_network_state(data_phone_id)
if start_net == "5G":
    state = IDLE
    pending_start = None
else:
    state = PENDING_BLOCK
    pending_start = datetime.now()
    log("LTE detected")
    log("ENTER PENDING_BLOCK")
    print(f"[{pending_start.strftime('%H:%M:%S')}] LTE detected  ->  Entering PENDING_BLOCK")

while True:
    new_sub_id = get_data_sub_id()
    if new_sub_id != data_sub_id:
        data_sub_id = new_sub_id
        data_phone_id = resolve_phone_id(data_sub_id)
        log(f"Data SIM changed: subId={data_sub_id} phoneId={data_phone_id}")
        net = get_network_state(data_phone_id)
        if net == "5G":
            state = IDLE
            pending_start = None
            log("ENTER IDLE")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 5G detected  ->  Entering IDLE")
        else:
            state = PENDING_BLOCK
            pending_start = datetime.now()
            log("LTE detected")
            log("ENTER PENDING_BLOCK")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] LTE detected  ->  Entering PENDING_BLOCK")
        continue

    net = get_network_state(data_phone_id)
    now = datetime.now()

    if state == IDLE:
        if net == "LTE":
            state = PENDING_BLOCK
            pending_start = now
            log("LTE detected")
            log("ENTER PENDING_BLOCK")
            print(f"[{now.strftime('%H:%M:%S')}] LTE detected  ->  Entering PENDING_BLOCK")

    elif state == PENDING_BLOCK:
        if net == "5G":
            elapsed = int((now - pending_start).total_seconds())
            log("ENTER IDLE")
            print(f"[{now.strftime('%H:%M:%S')}] 5G detected after {elapsed}s  ->  Back to IDLE")
            state = IDLE
        elif (now - pending_start).total_seconds() >= CONFIRM_SECONDS:
            print(f"[{now.strftime('%H:%M:%S')}] LTE persisted for 10s  ->  Entering BLOCKED")
            do_block()
            log("ENTER BLOCKED")
            state = BLOCKED

    elif state == BLOCKED:
        if net == "5G":
            state = PENDING_UNBLOCK
            pending_start = now
            log("5G detected")
            log("ENTER PENDING_UNBLOCK")
            print(f"[{now.strftime('%H:%M:%S')}] 5G detected  ->  Entering PENDING_UNBLOCK")

    elif state == PENDING_UNBLOCK:
        if net == "LTE":
            elapsed = int((now - pending_start).total_seconds())
            log("ENTER BLOCKED")
            print(f"[{now.strftime('%H:%M:%S')}] LTE detected after {elapsed}s  ->  Back to BLOCKED")
            state = BLOCKED
        elif (now - pending_start).total_seconds() >= CONFIRM_SECONDS:
            print(f"[{now.strftime('%H:%M:%S')}] 5G persisted for 10s  ->  Entering IDLE")
            do_unblock()
            log("ENTER IDLE")
            state = IDLE

    time.sleep(1)
