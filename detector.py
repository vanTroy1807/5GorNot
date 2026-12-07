"""Current Android display state for the active mobile-data subscription."""

import re
import subprocess


class DetectorError(RuntimeError):
    pass


def _adb(*args):
    try:
        result = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DetectorError(f"ADB unavailable: {exc}") from exc
    if result.returncode:
        raise DetectorError((result.stderr or result.stdout).strip() or "ADB command failed")
    return result.stdout


def get_data_sub_id():
    value = _adb("shell", "settings", "get", "global", "multi_sim_data_call").strip()
    return value if value.isdecimal() else None


def resolve_phone_id(sub_id, dump=None):
    if sub_id is None:
        return None
    dump = dump if dump is not None else _adb("shell", "dumpsys", "telephony.registry")
    # Mapping events are historical; use the latest matching event and require a current phone section.
    current = re.split(r"(?im)^\s*local logs:", dump, maxsplit=1)[0]
    events = []
    for line in dump.splitlines():
        subscription = re.search(r"\bsubId=(\d+)\b", line, re.I)
        phone = re.search(r"\bphoneId=(\d+)\b", line, re.I)
        if subscription and phone:
            events.append((subscription.group(1), phone.group(1)))
    matches = [phone for subscription, phone in events if subscription == sub_id]
    phone_id = matches[-1] if matches else None
    latest_owner = next((subscription for subscription, phone in reversed(events) if phone == phone_id), None)
    return phone_id if phone_id and latest_owner == sub_id and re.search(r"(?m)^\s*Phone Id=" + phone_id + r"\s*$", current) else None


def get_network_state(target_phone_id, dump=None):
    if target_phone_id is None:
        return "UNKNOWN"
    dump = dump if dump is not None else _adb("shell", "dumpsys", "telephony.registry")
    current = re.split(r"(?im)^\s*local logs:", dump, maxsplit=1)[0]
    section = None
    for line in current.splitlines():
        match = re.match(r"\s*Phone Id=(\d+)\s*$", line)
        if match:
            section = match.group(1)
            continue
        if section != target_phone_id or "mTelephonyDisplayInfo=" not in line:
            continue
        match = re.search(r"mTelephonyDisplayInfo=TelephonyDisplayInfo\s*\{network=(\w+),\s*overrideNetwork=(\w+)", line)
        if not match:
            return "UNKNOWN"
        network, override = match.groups()
        if network == "NR" or (network == "LTE" and override in {"NR_NSA", "NR_ADVANCED"}):
            return "5G"
        if network == "LTE" and override == "NONE":
            return "LTE"
        return "UNKNOWN"
    return "UNKNOWN"


def detect():
    sub_id = get_data_sub_id()
    dump = _adb("shell", "dumpsys", "telephony.registry")
    phone_id = resolve_phone_id(sub_id, dump)
    return get_network_state(phone_id, dump), sub_id, phone_id
