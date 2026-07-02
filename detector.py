import subprocess


def get_data_sub_id():
    return subprocess.check_output(
        ["adb", "shell", "settings", "get", "global", "multi_sim_data_call"],
        text=True,
    ).strip()


def resolve_phone_id(sub_id):
    output = subprocess.check_output(
        ["adb", "shell", "dumpsys", "telephony.registry"],
        text=True,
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
        text=True,
    )

    in_target = False

    for line in output.splitlines():
        stripped = line.strip()

        if stripped.startswith("Phone Id="):
            in_target = stripped.split("=")[1] == target_phone_id

        elif in_target and "mTelephonyDisplayInfo=" in stripped:
            return (
                "5G"
                if "overrideNetwork=NR_NSA" in stripped
                else "LTE"
            )

    return "LTE"
